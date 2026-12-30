"""Catalogue des articles vendus : produits (matériel, licences) et services.

Socle minimal du module Produits/Services, rempli à la main ou par l'import CSV
(Réglages > Importation). Le catalogue des prestations du module commercial reste
en place pour les propositions ; les deux seront rapprochés avec le module complet.
"""
import re
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Count, IntegerField, Max
from django.db.models.functions import Cast, Substr
from django.utils.translation import gettext as _, gettext_lazy


CENTIME = Decimal("0.01")


def _n(d):
    """Décimal lisible : 12.50 → « 12,5 »."""
    return f"{Decimal(d).normalize():f}".replace(".", ",")


class CategorieCarbone(models.Model):
    """Facteur d'émission d'une famille de matériel (cycle de vie complet, ADEME par défaut)."""
    class Base(models.TextChoices):
        APPAREIL = "appareil", gettext_lazy("par appareil")
        KG = "kg", gettext_lazy("par kg (poids de l'article)")

    nom = models.CharField(max_length=100, unique=True)
    facteur = models.DecimalField(gettext_lazy("facteur (kg CO2e)"), max_digits=10, decimal_places=3)
    base = models.CharField(gettext_lazy("base de calcul"), max_length=8, choices=Base.choices,
                            default=Base.APPAREIL)
    source = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = gettext_lazy("catégorie carbone")
        verbose_name_plural = gettext_lazy("catégories carbone")

    def __str__(self):
        return self.nom


class Article(models.Model):
    class ModeTarif(models.TextChoices):
        UNITAIRE = "unitaire", gettext_lazy("Prix unitaire fixe")
        PALIERS_UNITAIRE = "paliers_unitaire", gettext_lazy("Prix unitaire selon la quantité (dégressif)")
        PALIERS_FORFAIT = "paliers_forfait", gettext_lazy("Prix total selon la quantité (table de correspondance)")
        PLANCHER = "plancher", gettext_lazy("Forfait plancher, puis prix par unité en plus")

    class Type(models.TextChoices):
        PRODUIT = "produit", gettext_lazy("Produit")
        SERVICE = "service", gettext_lazy("Service")

    class Decimales(models.TextChoices):
        AUTO = "auto", gettext_lazy("Selon le type")
        OUI = "oui", gettext_lazy("Autorisées")
        NON = "non", gettext_lazy("Interdites")

    class Unite(models.TextChoices):
        PIECE = "piece", gettext_lazy("pièce")
        HEURE = "heure", "heure"
        JOUR = "jour", "jour"
        FORFAIT = "forfait", "forfait"
        MOIS = "mois", "mois"
        AN = "an", "an"
        POSTE_MOIS = "poste_mois", gettext_lazy("poste / mois")
        UTILISATEUR_MOIS = "utilisateur_mois", gettext_lazy("utilisateur / mois")

    type = models.CharField(max_length=8, choices=Type.choices, default=Type.PRODUIT)
    reference = models.CharField(
        gettext_lazy("référence"), max_length=40, unique=True, blank=True,
        help_text=gettext_lazy("Référence interne. Laissée vide, elle est attribuée automatiquement (ART-00001)."))
    libelle = models.CharField(gettext_lazy("libellé"), max_length=200)
    description = models.TextField(blank=True)
    marque = models.CharField(max_length=100, blank=True)
    reference_fabricant = models.CharField(gettext_lazy("référence fabricant"), max_length=80, blank=True)
    ean = models.CharField(gettext_lazy("code EAN"), max_length=14, blank=True)
    fournisseur = models.CharField(max_length=100, blank=True)
    prix_achat_ht = models.DecimalField(gettext_lazy("prix d'achat HT (€)"), max_digits=10, decimal_places=2, null=True, blank=True)
    prix_vente_ht = models.DecimalField(gettext_lazy("prix de vente HT (€)"), max_digits=10, decimal_places=2, null=True, blank=True)
    taux_tva = models.DecimalField(gettext_lazy("TVA (%)"), max_digits=4, decimal_places=2, default=Decimal("20.00"))
    unite = models.CharField(gettext_lazy("unité"), max_length=16, choices=Unite.choices, default=Unite.PIECE)
    recurrent = models.BooleanField(gettext_lazy("récurrent"), default=False, help_text=gettext_lazy("Facturé chaque mois ou chaque année."))
    decimales = models.CharField(
        gettext_lazy("quantités à virgule"), max_length=4, choices=Decimales.choices, default=Decimales.AUTO,
        help_text=gettext_lazy("Selon le type : interdites pour un produit, autorisées pour un service (1,5 heure)."))
    # Tarif dégressif : le calcul n'est visible que dans les écrans internes, jamais par le client.
    mode_tarif = models.CharField(gettext_lazy("tarif"), max_length=16, choices=ModeTarif.choices,
                                  default=ModeTarif.UNITAIRE)
    forfait_plancher = models.DecimalField(gettext_lazy("forfait plancher HT"), max_digits=10, decimal_places=2,
                                           null=True, blank=True)
    unites_incluses = models.DecimalField(gettext_lazy("unités incluses"), max_digits=8, decimal_places=2,
                                          null=True, blank=True)
    prix_unite_sup = models.DecimalField(gettext_lazy("prix par unité en plus HT"), max_digits=10,
                                         decimal_places=2, null=True, blank=True)
    heures_distance = models.DecimalField(
        gettext_lazy("heures d'assistance à distance"), max_digits=6, decimal_places=2, null=True, blank=True,
        help_text=gettext_lazy("Pour un forfait : heures incluses, reprises dans le contrat du client. Vide pour les "
                               "autres articles."))
    # Bilan carbone : valeur du fabricant (PCF) si connue, sinon facteur ADEME de la catégorie.
    categorie_carbone = models.ForeignKey(CategorieCarbone, on_delete=models.SET_NULL, null=True, blank=True,
                                          related_name="articles", verbose_name=gettext_lazy("catégorie carbone"))
    empreinte_fabricant = models.DecimalField(
        gettext_lazy("empreinte du fabricant (kg CO2e)"), max_digits=10, decimal_places=3, null=True, blank=True,
        help_text=gettext_lazy("Fiche environnementale du fabricant (PCF), cycle de vie complet. Prioritaire sur la "
                               "catégorie."))
    # Données de la fiche fabricant (colis compris) : serviront au bilan carbone et aux frais de port.
    longueur_cm = models.DecimalField(gettext_lazy("longueur (cm)"), max_digits=7, decimal_places=1, null=True, blank=True)
    largeur_cm = models.DecimalField(gettext_lazy("largeur (cm)"), max_digits=7, decimal_places=1, null=True, blank=True)
    hauteur_cm = models.DecimalField(gettext_lazy("hauteur (cm)"), max_digits=7, decimal_places=1, null=True, blank=True)
    poids_kg = models.DecimalField(gettext_lazy("poids (kg)"), max_digits=8, decimal_places=3, null=True, blank=True)
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(gettext_lazy("créé le"), auto_now_add=True)
    modifie_le = models.DateTimeField(gettext_lazy("modifié le"), auto_now=True)

    class Meta:
        ordering = ["libelle"]
        verbose_name = "article"
        verbose_name_plural = gettext_lazy("catalogue des articles")

    def __str__(self):
        return f"{self.reference} · {self.libelle}" if self.reference else self.libelle

    @property
    def quantite_decimale(self):
        """L'article se vend-il par fraction (1,5 heure) ou seulement à l'unité (un ordinateur) ?"""
        if self.decimales == self.Decimales.AUTO:
            return self.type == self.Type.SERVICE
        return self.decimales == self.Decimales.OUI

    def verifier_quantite(self, quantite):
        """Lève ValidationError si la quantité a une virgule alors que l'article se compte en unités entières."""
        if quantite is None or self.quantite_decimale:
            return
        quantite = Decimal(quantite)
        if quantite != quantite.to_integral_value():
            raise ValidationError(_("« %(article)s » se compte en unités entières : pas de virgule dans la quantité.")
                                  % {"article": self.libelle})

    @property
    def prix_mensuel_ht(self):
        """Prix de vente ramené au mois pour un contrat (un prix annuel est divisé par 12)."""
        if self.prix_vente_ht is None or self.unite != self.Unite.AN:
            return self.prix_vente_ht
        return (self.prix_vente_ht / 12).quantize(CENTIME)

    @property
    def marge(self):
        if self.prix_achat_ht is None or self.prix_vente_ht is None:
            return None
        return self.prix_vente_ht - self.prix_achat_ht

    @property
    def taux_marque(self):
        """Marge rapportée au prix de vente, en % (25 % : on vend 100, on a acheté 75)."""
        if self.marge is None or not self.prix_vente_ht:
            return None
        return (self.marge * 100 / self.prix_vente_ht).quantize(Decimal("0.1"))

    @property
    def prix_vente_ttc(self):
        if self.prix_vente_ht is None:
            return None
        return (self.prix_vente_ht * (1 + self.taux_tva / 100)).quantize(Decimal("0.01"))

    @property
    def dimensions(self):
        """« 30 × 20 × 4,5 cm » si les trois dimensions sont connues."""
        d = (self.longueur_cm, self.largeur_cm, self.hauteur_cm)
        if any(x is None for x in d):
            return ""
        return " × ".join(f"{x.normalize():f}".replace(".", ",") for x in d) + " cm"

    @property
    def volume_dm3(self):
        d = (self.longueur_cm, self.largeur_cm, self.hauteur_cm)
        if any(x is None for x in d):
            return None
        return (d[0] * d[1] * d[2] / 1000).quantize(Decimal("0.01"))

    def calculer_prix(self, quantite):
        """Prix d'une ligne pour `quantite` selon le tarif de l'article.

        Renvoie {quantite, prix_unitaire, total, suffixe, detail} : `quantite` et `prix_unitaire` sont ceux
        de la ligne du devis. Quand le total ne se divise pas au centime par la quantité, la ligne passe
        à 1 au prix total et le libellé reçoit « (8 appareils) ». `detail` est le calcul, réservé à l'équipe.
        """
        q = Decimal(quantite or 0)
        if q <= 0:
            raise ValidationError(_("Quantité positive attendue."))
        unite = self.get_unite_display()
        mode = self.mode_tarif
        if mode == self.ModeTarif.UNITAIRE:
            if self.prix_vente_ht is None:
                raise ValidationError(_("Pas de prix de vente sur l'article."))
            # Une ligne récurrente se chiffre au mois : un abonnement vendu à l'année est ramené au mois.
            prix = self.prix_mensuel_ht if self.recurrent else self.prix_vente_ht
            total = (q * prix).quantize(CENTIME)
            detail = f"{_n(q)} × {_n(prix)} €"
        elif mode == self.ModeTarif.PLANCHER:
            if None in (self.forfait_plancher, self.unites_incluses, self.prix_unite_sup):
                raise ValidationError(_("Tarif plancher incomplet sur l'article."))
            sup = max(q - self.unites_incluses, Decimal("0"))
            total = (self.forfait_plancher + sup * self.prix_unite_sup).quantize(CENTIME)
            detail = (_("Forfait %(forfait)s € pour %(inclus)s %(unite)s") %
                      {"forfait": _n(self.forfait_plancher), "inclus": _n(self.unites_incluses), "unite": unite})
            if sup:
                detail += " + " + (_("%(sup)s × %(prix)s € au-delà") % {"sup": _n(sup), "prix": _n(self.prix_unite_sup)})
        else:
            paliers = list(self.paliers.all())
            if not paliers:
                raise ValidationError(_("Aucun palier de prix sur l'article."))
            if mode == self.ModeTarif.PALIERS_UNITAIRE:
                applicables = [p for p in paliers if p.seuil <= q]
                palier = applicables[-1] if applicables else paliers[0]
                total = (q * palier.prix).quantize(CENTIME)
                detail = (_("%(q)s × %(prix)s € (palier à partir de %(seuil)s)") %
                          {"q": _n(q), "prix": _n(palier.prix), "seuil": _n(palier.seuil)})
            else:
                palier = next((p for p in paliers if p.seuil >= q), None)
                if palier is None:
                    raise ValidationError(_("Au-delà du dernier palier (%(seuil)s) : prix sur devis.") %
                                          {"seuil": _n(paliers[-1].seuil)})
                total = palier.prix.quantize(CENTIME)
                detail = (_("Palier jusqu'à %(seuil)s %(unite)s : %(prix)s €") %
                          {"seuil": _n(palier.seuil), "unite": unite, "prix": _n(palier.prix)})
        prix = (total / q).quantize(CENTIME)
        if prix * q == total:
            return {"quantite": q, "prix_unitaire": prix, "total": total, "suffixe": "", "detail": detail}
        return {"quantite": Decimal("1"), "prix_unitaire": total, "total": total,
                "suffixe": f" ({_n(q)} {unite})", "detail": detail}

    @property
    def empreinte_kgco2e(self):
        """Empreinte d'une unité (kg CO2e) : fabricant, sinon catégorie (par appareil ou × poids)."""
        if self.empreinte_fabricant is not None:
            return self.empreinte_fabricant
        c = self.categorie_carbone
        if c is None:
            return None
        if c.base == CategorieCarbone.Base.KG:
            return (c.facteur * self.poids_kg).quantize(Decimal("0.001")) if self.poids_kg is not None else None
        return c.facteur

    @property
    def source_empreinte(self):
        if self.empreinte_fabricant is not None:
            return _("Fabricant")
        c = self.categorie_carbone
        if c is None or self.empreinte_kgco2e is None:
            return ""
        return f"{c.nom} · {c.source}" if c.source else c.nom

    def doublons(self):
        """Articles qui semblent être le même : même référence fabricant (à la marque près) ou même EAN."""
        return chercher_doublons(self.reference_fabricant, self.marque, self.ean, exclure=self.pk)

    def save(self, *args, **kwargs):
        self.marque = marque_connue(self.marque)
        ancien = None
        if self.pk:
            ancien = Article.objects.filter(pk=self.pk).values_list("prix_achat_ht", flat=True).first()
        self._enregistrer(*args, **kwargs)
        if self.prix_achat_ht is not None and self.prix_achat_ht != ancien:
            PrixAchat.objects.create(article=self, prix=self.prix_achat_ht, fournisseur=self.fournisseur[:100],
                                     source=getattr(self, "_source_prix", PrixAchat.Source.FICHE),
                                     par=getattr(self, "_par", None))

    def _enregistrer(self, *args, **kwargs):
        if self.reference:
            return super().save(*args, **kwargs)
        for _x in range(5):
            dernier = (Article.objects.filter(reference__regex=r"^ART-[0-9]+$")
                       .aggregate(n=Max(Cast(Substr("reference", 5), IntegerField())))["n"] or 0)
            self.reference = f"ART-{dernier + 1:05d}"
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                if not Article.objects.filter(reference=self.reference).exclude(pk=self.pk).exists():
                    raise
                self.reference = ""
        raise IntegrityError(_("Impossible d'attribuer une référence d'article unique."))


class PalierTarif(models.Model):
    """Palier d'un tarif dégressif. Seuil « à partir de » (prix unitaire) ou « jusqu'à » (prix total)."""
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="paliers")
    seuil = models.DecimalField(gettext_lazy("quantité"), max_digits=10, decimal_places=2)
    prix = models.DecimalField(gettext_lazy("prix HT"), max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["seuil"]
        verbose_name = gettext_lazy("palier de prix")
        verbose_name_plural = gettext_lazy("paliers de prix")
        constraints = [models.UniqueConstraint(fields=["article", "seuil"], name="catalogue_palier_unique")]

    def __str__(self):
        return f"{self.article} · {self.seuil} → {self.prix}"


# --- Marques apprises et doublons ----------------------------------------------------------------

def marques_connues():
    """Marques déjà saisies, les plus utilisées d'abord : proposées à la saisie d'un article."""
    return list(Article.objects.exclude(marque="").values("marque").annotate(n=Count("id"))
                .order_by("-n", "marque").values_list("marque", flat=True)[:300])


def marque_connue(marque):
    """Reprend l'écriture d'une marque déjà connue (« ubiquiti » → « Ubiquiti »)."""
    marque = " ".join((marque or "").split())
    if not marque:
        return ""
    existante = (Article.objects.filter(marque__iexact=marque).values("marque").annotate(n=Count("id"))
                 .order_by("-n").values_list("marque", flat=True).first())
    return existante or marque


def cle_reference(reference):
    """Référence comparable : sans espaces, tirets, points ni barres, en majuscules (« MW-123 fn/a » = « MW123FNA »)."""
    return re.sub(r"[^0-9A-Z]", "", (reference or "").upper())


def chercher_doublons(reference_fabricant="", marque="", ean="", exclure=None):
    trouves = []
    cle = cle_reference(reference_fabricant)
    if len(cle) >= 3:
        marque = (marque or "").strip().lower()
        for a in Article.objects.exclude(reference_fabricant="").exclude(pk=exclure).only(
                "pk", "reference", "libelle", "marque", "reference_fabricant", "ean", "actif"):
            if cle_reference(a.reference_fabricant) != cle:
                continue
            if marque and a.marque and a.marque.strip().lower() != marque:
                continue  # même référence chez deux marques différentes : pas un doublon
            trouves.append(a)
    ean = (ean or "").strip()
    if ean:
        for a in Article.objects.filter(ean=ean).exclude(pk=exclure):
            if a not in trouves:
                trouves.append(a)
    return trouves


# --- Historique des prix d'achat ---------------------------------------------------------------

class PrixAchat(models.Model):
    """Chaque prix d'achat connu d'un article, daté : fiche, prix fournisseur, réception, import."""
    class Source(models.TextChoices):
        FICHE = "fiche", gettext_lazy("Fiche article")
        FOURNISSEUR = "fournisseur", gettext_lazy("Prix fournisseur")
        RECEPTION = "reception", gettext_lazy("Réception")
        IMPORT = "import", gettext_lazy("Import")
        SYNCHRO = "synchro", gettext_lazy("Synchronisation")

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="historique_prix")
    prix = models.DecimalField(gettext_lazy("prix d'achat HT"), max_digits=12, decimal_places=4)
    devise = models.CharField(max_length=3, default="EUR")
    fournisseur = models.CharField(max_length=100, blank=True)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.FICHE)
    libelle = models.CharField(gettext_lazy("détail"), max_length=200, blank=True)
    date = models.DateTimeField(auto_now_add=True)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                            related_name="+")

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = gettext_lazy("prix d'achat")
        verbose_name_plural = gettext_lazy("historique des prix d'achat")

    def __str__(self):
        return f"{self.article} : {self.prix} {self.devise} ({self.date:%d/%m/%Y})"

"""Facturation d'un devis accepté : acomptes, mensualités, solde (ou facture totale) et avoirs.

Le PSA prépare, Pennylane émet. Chaque devis accepté reçoit un Échéancier qui dit comment le facturer
(pourcentage d'acompte, début et fin des mensualités, terme à échoir ou échu). Les Factures en découlent :
le PSA calcule leurs lignes, puis les crée dans Pennylane, qui leur donne leur numéro (numérotation
continue et unique), les finalise avec les mentions légales réglées chez lui et les envoie au client.

Une facture ne se modifie plus une fois émise : on la corrige par un avoir. Le PSA ne fabrique jamais de
numéro de facture ; sa « référence » (ex. P2027-004-AC1) sert seulement à retrouver la facture chez
Pennylane (external_reference) et à éviter les doublons.
"""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from clients.models import Client, Contrat
from commercial.models import Proposition
from django.utils.translation import gettext as _, gettext_lazy

CENTIME = Decimal("0.01")

# Code de taux Pennylane → (taux, libellé)
TAUX_TVA = {
    "FR_200": (Decimal("0.20"), "20 %"),
    "FR_100": (Decimal("0.10"), "10 %"),
    "FR_55": (Decimal("0.055"), "5,5 %"),
    "exempt": (Decimal("0"), gettext_lazy("Exonéré")),
}
CHOIX_TVA = [(code, libelle) for code, (_, libelle) in TAUX_TVA.items()]


def arrondi(valeur):
    return Decimal(valeur).quantize(CENTIME, rounding=ROUND_HALF_UP)


def ajouter_mois(d, n=1):
    """Même jour n mois plus tard (ramené au dernier jour du mois si besoin : 31/01 + 1 → 28/02)."""
    mois = d.month - 1 + n
    annee, mois = d.year + mois // 12, mois % 12 + 1
    for jour in (d.day, 30, 29, 28):
        try:
            return d.replace(year=annee, month=mois, day=jour)
        except ValueError:
            continue
    raise ValueError(d)


class Echeancier(models.Model):
    """Plan de facturation d'un devis accepté (un seul par devis)."""

    class Terme(models.TextChoices):
        ECHOIR = "echoir", gettext_lazy("À échoir (début de mois)")
        ECHU = "echu", gettext_lazy("Échu (mois passé)")

    proposition = models.OneToOneField(Proposition, on_delete=models.PROTECT, related_name="echeancier",
                                       verbose_name="devis")
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="echeanciers")
    acompte_pourcentage = models.DecimalField(
        gettext_lazy("acompte à la commande (%)"), max_digits=5, decimal_places=2, default=Decimal("30"),
        help_text=gettext_lazy("Part du montant ponctuel HT facturée en acompte. 0 : pas d'acompte."))
    mensuel_debut = models.DateField(
        gettext_lazy("début des mensualités"), null=True, blank=True,
        help_text=gettext_lazy("Premier jour facturé des lignes mensuelles. Vide : pas encore commencé."))
    mensuel_fin = models.DateField(gettext_lazy("fin des mensualités"), null=True, blank=True,
                                   help_text=gettext_lazy("Vide : jusqu'à résiliation."))
    terme = models.CharField(max_length=6, choices=Terme.choices, default=Terme.ECHOIR)
    delai_paiement = models.PositiveSmallIntegerField(
        gettext_lazy("délai de paiement (jours)"), default=30,
        help_text=gettext_lazy("Échéance des factures. La loi plafonne à 60 jours (ou 45 jours fin de mois) entre pros."))
    taux_tva = models.CharField(gettext_lazy("taux de TVA"), max_length=8, choices=CHOIX_TVA, default="FR_200")
    finaliser_mensualites = models.BooleanField(
        gettext_lazy("émettre les mensualités sans relecture"), default=False,
        help_text=gettext_lazy("Coché : chaque mensualité est créée finalisée dans Pennylane. Sinon, elle arrive en "
                  "brouillon à relire."))
    actif = models.BooleanField(gettext_lazy("mensualités en cours"), default=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = gettext_lazy("échéancier de facturation")
        verbose_name_plural = gettext_lazy("échéanciers de facturation")
        ordering = ["-cree_le"]

    def __str__(self):
        return (_("Facturation du devis %(numero)s") % {"numero": self.proposition.numero})

    # --- Montants du devis ----------------------------------------------------------------------
    @property
    def bon_commande_ajuste(self):
        """Bon de commande du devis dont les quantités réalisées ont été saisies (BL validé ou à la main)."""
        bc = getattr(self.proposition, "bon_commande", None)
        return bc if bc is not None and bc.quantites_ajustees else None

    @property
    def lignes_ponctuelles(self):
        """Lignes du solde : celles du bon de commande si ses quantités sont ajustées, sinon celles du devis."""
        bc = self.bon_commande_ajuste
        source = bc.lignes.all() if bc else self.proposition.lignes.all()
        return [l for l in source if not l.recurrent and (not bc or l.quantite_facturable)]

    @property
    def lignes_mensuelles(self):
        return [l for l in self.proposition.lignes.all() if l.recurrent]

    @property
    def total_ponctuel(self):
        bc = self.bon_commande_ajuste
        return bc.total_ponctuel_realise if bc else self.proposition.total_ponctuel

    @property
    def total_ponctuel_devis(self):
        """Ponctuel signé au devis : base des acomptes."""
        return self.proposition.total_ponctuel

    @property
    def total_mensuel(self):
        return self.proposition.total_mensuel

    def factures_valides(self):
        return self.factures.exclude(statut=Facture.Statut.ANNULEE)

    @property
    def acomptes(self):
        return self.factures_valides().filter(genre=Facture.Genre.ACOMPTE)

    @property
    def facture_finale(self):
        """Facture de solde ou facture totale, si elle existe."""
        return self.factures_valides().filter(genre__in=(Facture.Genre.SOLDE, Facture.Genre.TOTALE)).first()

    @property
    def pourcentage_acomptes(self):
        return sum((f.pourcentage or 0 for f in self.acomptes), Decimal("0"))

    @property
    def deja_facture_ponctuel(self):
        """HT du ponctuel déjà facturé (acomptes, puis solde qui les déduit), avoirs retranchés."""
        valides = self.factures_valides()
        total = Decimal("0")
        for f in valides:
            if f.genre in (Facture.Genre.ACOMPTE, Facture.Genre.SOLDE, Facture.Genre.TOTALE):
                total += f.total_ht
            elif f.genre == Facture.Genre.AVOIR and f.facture_origine and \
                    f.facture_origine.genre != Facture.Genre.MENSUELLE:
                total += f.total_ht  # négatif
        return total

    @property
    def reste_ponctuel(self):
        return self.total_ponctuel - self.deja_facture_ponctuel

    # --- Mensualités ----------------------------------------------------------------------------
    def periodes(self, jusquau=None):
        """Périodes mensuelles (début, fin) dues à la date donnée, dans l'ordre."""
        if self.client.cesu or not (self.mensuel_debut and self.lignes_mensuelles):
            return []
        jusquau = jusquau or timezone.localdate()
        resultat, debut, n = [], self.mensuel_debut, 0
        while True:
            fin = ajouter_mois(self.mensuel_debut, n + 1) - timedelta(days=1)
            if self.mensuel_fin and debut > self.mensuel_fin:
                break
            if self.mensuel_fin and fin > self.mensuel_fin:
                fin = self.mensuel_fin
            due = debut <= jusquau if self.terme == self.Terme.ECHOIR else fin < jusquau
            if not due:
                break
            resultat.append((debut, fin))
            n += 1
            debut = ajouter_mois(self.mensuel_debut, n)
            if n > 600:  # garde-fou : 50 ans
                break
        return resultat

    def periodes_a_facturer(self, jusquau=None):
        faites = set(self.factures.filter(genre=Facture.Genre.MENSUELLE)
                     .exclude(statut=Facture.Statut.ANNULEE).values_list("periode_debut", flat=True))
        return [p for p in self.periodes(jusquau) if p[0] not in faites]


class Facture(models.Model):
    """Facture (ou avoir) préparée par le PSA, émise et numérotée par Pennylane."""

    class Genre(models.TextChoices):
        ACOMPTE = "acompte", gettext_lazy("Facture d'acompte")
        SOLDE = "solde", gettext_lazy("Facture de solde")
        TOTALE = "totale", gettext_lazy("Facture")
        MENSUELLE = "mensuelle", gettext_lazy("Mensualité")
        TICKETS = "tickets", gettext_lazy("Facture d'interventions")
        CONTRAT = "contrat", gettext_lazy("Échéance de contrat")
        FORFAIT = "forfait", gettext_lazy("Forfait d'assistance")
        AVOIR = "avoir", gettext_lazy("Avoir")

    class Statut(models.TextChoices):
        A_EMETTRE = "a_emettre", gettext_lazy("À émettre")
        BROUILLON = "brouillon", gettext_lazy("Brouillon Pennylane")
        EMISE = "emise", gettext_lazy("Émise")
        ERREUR = "erreur", gettext_lazy("Erreur d'envoi")
        ANNULEE = "annulee", gettext_lazy("Annulée")

    echeancier = models.ForeignKey(Echeancier, on_delete=models.PROTECT, related_name="factures", null=True,
                                   blank=True, help_text=gettext_lazy("Vide pour une facture d'interventions (tickets du mois)."))
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="factures_psa")
    genre = models.CharField(max_length=10, choices=Genre.choices)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.A_EMETTRE)
    reference = models.CharField(
        gettext_lazy("référence PSA"), max_length=60, unique=True,
        help_text=gettext_lazy("Référence externe chez Pennylane. Ce n'est pas le numéro de facture."))
    objet = models.CharField(max_length=250, blank=True)
    date = models.DateField(gettext_lazy("date de facture"), default=timezone.localdate)
    pourcentage = models.DecimalField(gettext_lazy("pourcentage d'acompte"), max_digits=5, decimal_places=2,
                                      null=True, blank=True)
    periode_debut = models.DateField(gettext_lazy("période du"), null=True, blank=True)
    periode_fin = models.DateField(gettext_lazy("période au"), null=True, blank=True)
    contrat = models.ForeignKey(Contrat, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="factures_psa",
                                help_text="Échéance d'un contrat récurrent (option contrats_recurrents).")
    facture_origine = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True,
                                        related_name="avoirs", verbose_name=gettext_lazy("facture corrigée"))
    mentions = models.TextField(gettext_lazy("texte libre du PDF"), blank=True,
                                help_text=gettext_lazy("Références des acomptes, de la facture corrigée, du devis."))
    # Retour de Pennylane
    numero = models.CharField(gettext_lazy("numéro"), max_length=60, blank=True)
    pennylane_id = models.PositiveBigIntegerField(gettext_lazy("identifiant Pennylane"), null=True, blank=True, unique=True)
    statut_pennylane = models.CharField(max_length=30, blank=True)
    payee = models.BooleanField(gettext_lazy("payée"), default=False)
    erreur = models.TextField(gettext_lazy("dernière erreur"), blank=True)
    emise_le = models.DateTimeField(gettext_lazy("envoyée à Pennylane le"), null=True, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = "facture"

    def __str__(self):
        return f"{self.get_genre_display()} {self.numero or self.reference}"

    @property
    def est_avoir(self):
        return self.genre == self.Genre.AVOIR

    @property
    def proposition(self):
        """Devis d'origine ; None pour une facture d'interventions (ou son avoir)."""
        return self.echeancier.proposition if self.echeancier_id else None

    @property
    def est_interventions(self):
        origine = self.facture_origine if self.est_avoir else self
        return origine is not None and origine.genre == self.Genre.TICKETS

    @property
    def modifiable(self):
        """Lignes et dates modifiables tant que rien n'est parti chez Pennylane."""
        return self.statut in (self.Statut.A_EMETTRE, self.Statut.ERREUR)

    @property
    def bloquee_cesu(self):
        """Facture préparée avant que le client soit employeur CESU : à abandonner, elle ne part plus.
        Le forfait d'assistance à distance fait exception : il ne relève pas du CESU."""
        return bool(self.client.cesu and not self.est_avoir and self.genre != self.Genre.FORFAIT and (self.envoyable or self.finalisable))

    @property
    def envoyable(self):
        return self.statut in (self.Statut.A_EMETTRE, self.Statut.ERREUR)

    @property
    def finalisable(self):
        return self.statut == self.Statut.BROUILLON and self.pennylane_id

    @property
    def total_ht(self):
        return sum((l.total for l in self.lignes.all()), Decimal("0"))

    @property
    def total_tva(self):
        par_taux = {}
        for l in self.lignes.all():
            par_taux[l.taux_tva] = par_taux.get(l.taux_tva, Decimal("0")) + l.total
        return sum((arrondi(base * TAUX_TVA.get(code, (Decimal("0"),))[0]) for code, base in par_taux.items()),
                   Decimal("0"))

    @property
    def total_ttc(self):
        return self.total_ht + self.total_tva

    @property
    def echeance(self):
        if self.echeancier_id:
            delai = self.echeancier.delai_paiement
        elif self.contrat_id and hasattr(self.contrat, "conditions"):
            delai = self.contrat.conditions.delai_paiement
        else:
            delai = getattr(settings, "FACTURATION_DELAI_PAIEMENT", 30)
        return self.date + timedelta(days=delai)

    @property
    def ton(self):
        if self.statut == self.Statut.EMISE:
            return "ok" if self.payee or self.est_avoir else "info"
        return {"a_emettre": "attention", "brouillon": "neutre", "erreur": "alerte"}.get(self.statut, "neutre")

    @property
    def statut_lisible(self):
        if self.statut == self.Statut.EMISE and self.payee and not self.est_avoir:
            return _("Payée")
        return self.get_statut_display()


class LigneFacture(models.Model):
    facture = models.ForeignKey(Facture, on_delete=models.CASCADE, related_name="lignes")
    libelle = models.CharField(gettext_lazy("libellé"), max_length=250)
    description = models.TextField(gettext_lazy("précisions"), blank=True)
    quantite = models.DecimalField(gettext_lazy("quantité"), max_digits=10, decimal_places=2, default=1)
    prix_unitaire = models.DecimalField(gettext_lazy("prix unitaire HT"), max_digits=12, decimal_places=2,
                                        help_text=gettext_lazy("Négatif pour une déduction ou un avoir."))
    unite = models.CharField(gettext_lazy("unité"), max_length=30, blank=True)
    taux_tva = models.CharField("TVA", max_length=8, choices=CHOIX_TVA, default="FR_200")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "pk"]
        verbose_name = gettext_lazy("ligne de facture")

    def __str__(self):
        return self.libelle

    @property
    def total(self):
        return arrondi(self.quantite * self.prix_unitaire)


# --- Contrats récurrents (option « contrats_recurrents ») ----------------------------------------

def option_active(code):
    """Option activée à l'installation (PSA_OPTIONS ou case cochée dans l'assistant)."""
    from installation.options import option_active as active
    return active(code)


class ConditionsContrat(models.Model):
    """Conditions de facturation d'un contrat : périodicité, engagement, lignes, arrondis, contrôle du parc.

    Un contrat sans conditions se comporte comme avant (pas d'échéance facturée, arrondis par défaut).
    Les lignes (LigneContrat) ont un prix mensuel HT : une échéance trimestrielle facture 3 mois,
    une échéance annuelle 12 mois. Toutes les lignes partagent les dates du contrat.
    """

    class Periodicite(models.IntegerChoices):
        MENSUELLE = 1, "Mensuelle"
        TRIMESTRIELLE = 3, "Trimestrielle"
        SEMESTRIELLE = 6, "Semestrielle"
        ANNUELLE = 12, "Annuelle"

    Terme = Echeancier.Terme

    contrat = models.OneToOneField(Contrat, on_delete=models.CASCADE, related_name="conditions")
    # Facturation
    facturer = models.BooleanField(
        "facturer les échéances", default=True,
        help_text="Décoché : le contrat garde ses lignes et ses arrondis, mais aucune échéance n'est préparée.")
    periodicite = models.PositiveSmallIntegerField("périodicité de facturation", choices=Periodicite.choices,
                                                   default=Periodicite.MENSUELLE)
    terme = models.CharField(max_length=6, choices=Echeancier.Terme.choices, default=Echeancier.Terme.ECHOIR)
    facturation_debut = models.DateField(
        "début de la facturation", null=True, blank=True,
        help_text="Premier jour facturé. Vide : début du contrat.")
    prorata = models.BooleanField(
        "prorata de la dernière période", default=True,
        help_text="Une période coupée par la fin du contrat est facturée au prorata des jours.")
    delai_paiement = models.PositiveSmallIntegerField("délai de paiement (jours)", default=30)
    taux_tva = models.CharField("taux de TVA", max_length=8, choices=CHOIX_TVA, default="FR_200")
    finaliser = models.BooleanField(
        "émettre sans relecture", default=False,
        help_text="Coché : l'échéance est créée finalisée dans Pennylane. Sinon, elle arrive en brouillon.")
    # Engagement
    engagement_mois = models.PositiveSmallIntegerField(
        "durée d'engagement (mois)", default=0, help_text="0 : sans engagement.")
    reconduction_tacite = models.BooleanField(
        "reconduction tacite", default=True,
        help_text="À la fin de l'engagement, le contrat repart pour la même durée (12 mois si sans engagement).")
    reconduction_mensuelle = models.BooleanField(
        gettext_lazy("puis sans engagement, reconduit mois par mois"), default=False,
        help_text=gettext_lazy("À la fin de l'engagement, le contrat continue de mois en mois et se résilie avec le "
                               "préavis. Décoché : il repart pour toute la durée d'engagement."))
    preavis_mois = models.PositiveSmallIntegerField(
        "préavis de résiliation (mois)", default=1,
        help_text="Avant l'échéance de l'engagement en cours.")
    renouvellement_le = models.DateField(
        "prochaine échéance (renouvellement)", null=True, blank=True,
        help_text="Dernier jour de l'engagement en cours, à saisir pour décaler le renouvellement. "
                  "Vide : calculée depuis le début du contrat et la durée d'engagement.")
    # Arrondis du temps passé sur les tickets du contrat
    arrondi_minutes = models.PositiveSmallIntegerField(
        "arrondi du temps (min)", null=True, blank=True,
        help_text="Le temps est arrondi à ce pas entamé (5, 10, 15…). Vide : quart d'heure.")
    minimum_distance_minutes = models.PositiveSmallIntegerField(
        "minimum à distance (min)", null=True, blank=True, help_text="Vide : pas de minimum.")
    minimum_sur_place_minutes = models.PositiveSmallIntegerField(
        "minimum sur place (min)", null=True, blank=True,
        help_text="Première heure indivisible : 60. Vide : une heure.")
    # Parc (option « controle_parc »)
    controle_parc = models.BooleanField(
        "contrôler les quantités avec le parc", default=False,
        help_text="L'échéance n'est préparée que si les quantités facturées correspondent au parc remonté.")
    detail_perimetre = models.BooleanField(
        "détail du périmètre sur la facture", default=False,
        help_text="Liste des appareils et utilisateurs couverts dans le texte libre de la facture.")
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "conditions de contrat"
        verbose_name_plural = "conditions de contrat"

    def __str__(self):
        return f"Conditions · {self.contrat}"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.arrondi_minutes is not None and not 1 <= self.arrondi_minutes <= 240:
            raise ValidationError({"arrondi_minutes": "Entre 1 et 240 minutes."})
        if self.reconduction_mensuelle and not self.reconduction_tacite:
            raise ValidationError({"reconduction_mensuelle": _("Cocher aussi la reconduction tacite, sinon le contrat "
                                                               "s'arrête à la fin de l'engagement.")})

    # --- Dates ----------------------------------------------------------------------------------
    @property
    def debut(self):
        return self.facturation_debut or self.contrat.debut

    @property
    def duree_cycle(self):
        """Durée d'un cycle d'engagement, en mois."""
        return self.engagement_mois or (1 if self.reconduction_mensuelle else 12)

    @property
    def duree_reconduction(self):
        """Durée de chaque reconduction après le premier engagement, en mois."""
        return 1 if self.reconduction_mensuelle else self.duree_cycle

    @property
    def fin_premier_engagement(self):
        """Fin du premier engagement, ou date de renouvellement saisie (dernier engagement convenu)."""
        return self.renouvellement_le or ajouter_mois(self.contrat.debut, self.duree_cycle) - timedelta(days=1)

    def engagement_termine(self, jour=None):
        """Contrat passé en reconduction mensuelle : le client n'est plus engagé."""
        return self.reconduction_mensuelle and (jour or timezone.localdate()) > self.fin_premier_engagement

    def _fin_de_cycle(self, n):
        """Dernier jour du premier engagement (n = 0), puis de la n-ième reconduction."""
        if self.renouvellement_le:
            suite = ajouter_mois(self.renouvellement_le + timedelta(days=1), n * self.duree_reconduction)
        else:
            suite = ajouter_mois(self.contrat.debut, self.duree_cycle + n * self.duree_reconduction)
        return suite - timedelta(days=1)

    def echeance_engagement(self, jour=None):
        """Fin de l'engagement ou de la reconduction en cours au jour donné (la fin du contrat si elle vient avant).

        Une date de renouvellement saisie (renouvellement_le) sert de point de départ : les cycles
        suivants en partent, comme quand on prolonge les dates de fin d'un contrat Dolibarr."""
        jour = jour or timezone.localdate()
        n = 0
        while self._fin_de_cycle(n) < jour and self.reconduction_tacite and n < 1200:
            n += 1
        fin = self._fin_de_cycle(n)
        if self.contrat.fin and self.contrat.fin < fin:
            return self.contrat.fin
        return fin

    def periode_en_cours(self, jour=None):
        """(début, fin) de la période de facturation qui contient le jour, que la facturation soit
        active ou non : la ligne d'un contrat Dolibarr se renouvelle à la fin de cette période
        (échéance). None avant le début ou après la fin de la facturation."""
        jour = jour or timezone.localdate()
        if jour < self.contrat.debut:
            return None
        derniere = self.fin_facturation
        # Les périodes partent du début de la facturation, avant comme après (une facturation qui
        # reprend au 01/01 d'un contrat mensuel en cours : la période en cours finit le 31/12).
        n = ((jour.year - self.debut.year) * 12 + jour.month - self.debut.month) // self.periodicite - 1
        for _ in range(4):
            debut = ajouter_mois(self.debut, n * self.periodicite)
            fin = ajouter_mois(self.debut, (n + 1) * self.periodicite) - timedelta(days=1)
            if derniere and debut > derniere:
                return None
            if debut <= jour <= fin:
                return debut, (min(fin, derniere) if derniere else fin)
            n += 1
        return None

    def prochaine_echeance(self, jour=None):
        """Dernier jour de la période en cours : date du prochain renouvellement de la période."""
        periode = self.periode_en_cours(jour)
        return periode[1] if periode else None

    def resiliation(self, jour=None):
        """(dernier jour pour prévenir, fin du contrat qui en résulte).

        En reconduction mensuelle, une résiliation reste toujours possible : c'est la première fin de mois dont le
        préavis n'est pas dépassé, jamais avant la fin du premier engagement."""
        jour = jour or timezone.localdate()
        fin = self.echeance_engagement(jour)
        limite = ajouter_mois(fin + timedelta(days=1), -self.preavis_mois)
        n = 0
        while self.reconduction_mensuelle and not self.contrat.fin and limite < jour and n < 1200:
            fin = self._fin_de_cycle(n)
            limite = ajouter_mois(fin + timedelta(days=1), -self.preavis_mois)
            n += 1
        return limite, fin

    def date_limite_resiliation(self, jour=None):
        return self.resiliation(jour)[0]

    @property
    def fin_facturation(self):
        """Dernier jour facturé : fin du contrat ; sans fin ni reconduction, fin du premier engagement."""
        if self.contrat.fin:
            return self.contrat.fin
        if self.engagement_mois and not self.reconduction_tacite:
            if self.renouvellement_le:
                return self.renouvellement_le
            return ajouter_mois(self.contrat.debut, self.engagement_mois) - timedelta(days=1)
        return None

    def renouveler(self, jour=None):
        """Repousse l'échéance d'un cycle (durée d'engagement, 12 mois sans engagement), comme le
        renouvellement d'un contrat Dolibarr. Une fin de contrat déjà fixée est repoussée d'autant."""
        actuelle = self.echeance_engagement(jour)
        nouvelle = ajouter_mois(actuelle + timedelta(days=1), self.duree_cycle) - timedelta(days=1)
        self.renouvellement_le = nouvelle
        self.save(update_fields=["renouvellement_le", "modifie_le"])
        contrat = self.contrat
        if contrat.fin and contrat.fin < nouvelle:
            contrat.fin = nouvelle
            contrat.save(update_fields=["fin"])
        return nouvelle

    def periodes(self, jusquau=None):
        """Périodes (début, fin, fraction) dues au jour donné. fraction < 1 : période coupée au prorata."""
        if not self.facturer or self.contrat.client.cesu:
            return []
        jusquau = jusquau or timezone.localdate()
        derniere = self.fin_facturation
        resultat, n = [], 0
        while n <= 600:
            debut = ajouter_mois(self.debut, n * self.periodicite)
            if derniere and debut > derniere:
                break
            fin_pleine = ajouter_mois(self.debut, (n + 1) * self.periodicite) - timedelta(days=1)
            fin = min(fin_pleine, derniere) if derniere else fin_pleine
            due = debut <= jusquau if self.terme == Echeancier.Terme.ECHOIR else fin < jusquau
            if not due:
                break
            fraction = Decimal("1")
            if fin < fin_pleine and self.prorata:
                fraction = Decimal((fin - debut).days + 1) / Decimal((fin_pleine - debut).days + 1)
            resultat.append((debut, fin, fraction))
            n += 1
        return resultat

    def periodes_a_facturer(self, jusquau=None):
        """Périodes dues pas encore préparées. Une période où aucune ligne n'est en service (contrat
        suspendu, lignes pas encore ouvertes ou fermées) n'a rien à facturer : elle est sautée."""
        faites = set(self.contrat.factures_psa.filter(genre=Facture.Genre.CONTRAT)
                     .exclude(statut=Facture.Statut.ANNULEE).values_list("periode_debut", flat=True))
        lignes = list(self.lignes.all())
        return [p for p in self.periodes(jusquau) if p[0] not in faites
                and (not lignes or any(l.jours_en_service(p[0], p[1]) for l in lignes))]

    def prochaine_facturation(self, jour=None):
        """Début de la prochaine période à préparer (None si la facturation est arrêtée ou terminée)."""
        if not self.facturer or self.contrat.client.cesu:
            return None
        dues = self.periodes_a_facturer(jour)
        if dues:
            return dues[0][0]
        jour = jour or timezone.localdate()
        derniere = self.fin_facturation
        faites = set(self.contrat.factures_psa.filter(genre=Facture.Genre.CONTRAT)
                     .exclude(statut=Facture.Statut.ANNULEE).values_list("periode_debut", flat=True))
        for n in range(601):
            debut = ajouter_mois(self.debut, n * self.periodicite)
            if derniere and debut > derniere:
                return None
            if debut > jour and debut not in faites:
                return debut
        return None

    def compte_statuts(self, jour=None):
        """Nombre de lignes par statut, comme le compteur « Services » de Dolibarr."""
        compte = {s: 0 for s in LigneContrat.Statut.values}
        for l in self.lignes.all():
            compte[l.statut(jour)] += 1
        return compte

    def lignes_en_service(self, jour=None):
        return [l for l in self.lignes.all() if l.statut(jour) == LigneContrat.Statut.EN_SERVICE]

    @property
    def total_mensuel(self):
        """Total mensuel HT des lignes en service aujourd'hui (sans les lignes suspendues ou fermées)."""
        return sum((l.total_mensuel for l in self.lignes_en_service()), Decimal("0"))

    @property
    def total_periode(self):
        return self.total_mensuel * self.periodicite

    # --- Arrondis -------------------------------------------------------------------------------
    def arrondir(self, minutes, sur_place):
        """Durée décomptée selon les règles du contrat."""
        import math
        if minutes <= 0:
            return 0
        pas = self.arrondi_minutes or 15
        arrondi_ = math.ceil(minutes / pas) * pas
        minimum = (self.minimum_sur_place_minutes if self.minimum_sur_place_minutes is not None else 60) \
            if sur_place else (self.minimum_distance_minutes or 0)
        return max(minimum, arrondi_)

    @property
    def regle_arrondi_lisible(self):
        pas = self.arrondi_minutes or 15
        texte = "au quart d'heure entamé" if pas == 15 else f"par tranche de {pas} min entamée"
        sur_place = self.minimum_sur_place_minutes if self.minimum_sur_place_minutes is not None else 60
        if sur_place:
            texte += f", {sur_place} min minimum sur place"
        if self.minimum_distance_minutes:
            texte += f", {self.minimum_distance_minutes} min minimum à distance"
        return texte


class LigneContrat(models.Model):
    """Ligne d'un contrat récurrent (prestation, licences…), comme un service d'un contrat Dolibarr.

    Prix mensuel HT. La ligne suit les dates du contrat, sauf si elle a ses propres dates : ouverte
    plus tard (`debut`), fermée avant la fin (`fin`). Elle peut être suspendue (SuspensionLigne) :
    les jours suspendus ne sont pas facturés, au prorata de la période."""

    class Statut(models.TextChoices):
        A_VENIR = "a_venir", "Pas encore ouverte"
        EN_SERVICE = "en_service", "En service"
        SUSPENDUE = "suspendue", "Suspendue"
        FERMEE = "fermee", "Fermée"

    class Compteur(models.TextChoices):
        AUCUN = "", "Pas de contrôle"
        APPAREILS = "appareils", "Appareils couverts (tous)"
        ORDINATEURS = "ordinateur", "Ordinateurs couverts"
        MOBILES = "mobile", "Téléphones couverts"
        TABLETTES = "tablette", "Tablettes couvertes"
        SERVEURS = "serveur", "Serveurs couverts"
        RESEAU = "reseau", "Équipements réseau couverts"
        UTILISATEURS = "utilisateurs", "Utilisateurs couverts"
        SERVICES = "services", "Services couverts (quantités)"

    conditions = models.ForeignKey(ConditionsContrat, on_delete=models.CASCADE, related_name="lignes")
    article = models.ForeignKey(
        "catalogue.Article", on_delete=models.SET_NULL, null=True, blank=True, related_name="lignes_contrat",
        verbose_name="article du catalogue",
        help_text="Préremplit le libellé, le prix et l'unité. La ligne garde ses valeurs si l'article change "
                  "ou disparaît.")
    libelle = models.CharField("libellé", max_length=250)
    description = models.TextField(gettext_lazy("précisions"), blank=True,
                                   help_text=gettext_lazy("Texte libre sous la ligne, repris sur la facture."))
    quantite = models.DecimalField("quantité", max_digits=10, decimal_places=2, default=1)
    prix_mensuel = models.DecimalField("prix unitaire mensuel HT", max_digits=12, decimal_places=2)
    remise = models.DecimalField("remise (%)", max_digits=5, decimal_places=2, default=0)
    unite = models.CharField("unité", max_length=30, blank=True)
    compteur = models.CharField(
        "contrôle avec le parc", max_length=12, choices=Compteur.choices, blank=True,
        help_text="La quantité doit correspondre à ce compteur du périmètre du contrat.")
    debut = models.DateField("en service du", null=True, blank=True,
                             help_text="Vide : dès le début de la facturation du contrat.")
    fin = models.DateField("en service jusqu'au", null=True, blank=True,
                           help_text="Dernier jour facturé de la ligne. Vide : jusqu'à la fin du contrat.")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "pk"]
        verbose_name = "ligne de contrat"
        verbose_name_plural = "lignes de contrat"

    def __str__(self):
        return self.libelle

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.debut and self.fin and self.fin < self.debut:
            raise ValidationError({"fin": "La fin vient avant le début."})
        if self.remise is not None and not 0 <= self.remise <= 100:
            raise ValidationError({"remise": "De 0 à 100 %."})

    @property
    def prix_net(self):
        """Prix unitaire mensuel HT après remise."""
        if not self.remise:
            return self.prix_mensuel
        return arrondi(self.prix_mensuel * (1 - self.remise / 100))

    @property
    def total_mensuel(self):
        return arrondi(self.quantite * self.prix_net)

    def suspension_en_cours(self, jour=None):
        jour = jour or timezone.localdate()
        return next((s for s in self.suspensions.all() if s.couvre(jour)), None)

    def statut(self, jour=None):
        jour = jour or timezone.localdate()
        if self.fin and self.fin < jour:
            return self.Statut.FERMEE
        if self.debut and self.debut > jour:
            return self.Statut.A_VENIR
        if self.suspension_en_cours(jour) or self.conditions.contrat.suspension_en_cours(jour):
            return self.Statut.SUSPENDUE
        return self.Statut.EN_SERVICE

    @property
    def statut_du_jour(self):
        return self.statut()

    def jours_en_service(self, debut, fin):
        """Jours facturables de la ligne entre `debut` et `fin` inclus (hors jours suspendus)."""
        d = max(debut, self.debut) if self.debut else debut
        f = min(fin, self.fin) if self.fin else fin
        if f < d:
            return 0
        jours = (f - d).days + 1
        # Pauses de la ligne et du contrat entier : un jour couvert par les deux ne se retire qu'une fois.
        pauses = sorted((max(d, s.du), min(f, s.au) if s.au else f)
                        for s in (*self.suspensions.all(), *self.conditions.contrat.suspensions.all()))
        vu = d - timedelta(days=1)  # dernier jour déjà retiré
        for sd, sf in pauses:
            sd = max(sd, vu + timedelta(days=1))
            if sf >= sd:
                jours -= (sf - sd).days + 1
                vu = sf
        return max(jours, 0)


class Suspension(models.Model):
    """Mise en pause : les jours du `du` au `au` ne sont pas facturés. `au` vide : jusqu'à la reprise."""
    du = models.DateField("suspendue du")
    au = models.DateField("au", null=True, blank=True, help_text="Vide : jusqu'à la reprise.")
    motif = models.CharField(max_length=200, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ["du", "pk"]

    def couvre(self, jour):
        return self.du <= jour and (self.au is None or self.au >= jour)


class SuspensionContrat(Suspension):
    """Contrat entier en pause (impayés, fermeture du client…), à ne pas confondre avec sa clôture (`fin`).

    Pendant la pause, rien n'est facturé et le contrat ne couvre plus les nouveaux tickets. Existe même
    sans l'option « contrats_recurrents »."""
    contrat = models.ForeignKey(Contrat, on_delete=models.CASCADE, related_name="suspensions")

    class Meta(Suspension.Meta):
        verbose_name = gettext_lazy("suspension de contrat")
        verbose_name_plural = gettext_lazy("suspensions de contrats")

    def __str__(self):
        return f"{self.contrat} suspendu du {self.du:%d/%m/%Y}" + (f" au {self.au:%d/%m/%Y}" if self.au else "")

    @classmethod
    def contrats_suspendus(cls, jour=None):
        """Identifiants des contrats en pause au jour donné (à employer dans un filtre pk__in)."""
        jour = jour or timezone.localdate()
        return (cls.objects.filter(du__lte=jour).filter(models.Q(au__isnull=True) | models.Q(au__gte=jour))
                .values("contrat_id"))


class RevisionPrix(models.Model):
    """Changement de prix d'une ligne de contrat, fait en ouvrant le cadenas : l'ancien prix reste connu."""
    ligne = models.ForeignKey(LigneContrat, on_delete=models.CASCADE, related_name="revisions")
    ancien = models.DecimalField(gettext_lazy("ancien prix"), max_digits=12, decimal_places=2)
    nouveau = models.DecimalField(gettext_lazy("nouveau prix"), max_digits=12, decimal_places=2)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                            related_name="+")
    le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-le", "-pk"]
        verbose_name = gettext_lazy("révision de prix")
        verbose_name_plural = gettext_lazy("révisions de prix")

    def __str__(self):
        return f"{self.ligne} : {self.ancien} → {self.nouveau}"


class SuspensionLigne(Suspension):
    """Suspension d'une seule ligne de contrat."""
    ligne = models.ForeignKey(LigneContrat, on_delete=models.CASCADE, related_name="suspensions")

    class Meta(Suspension.Meta):
        verbose_name = "suspension de ligne de contrat"
        verbose_name_plural = "suspensions de lignes de contrat"

    def __str__(self):
        return f"{self.ligne} suspendue du {self.du:%d/%m/%Y}" + (f" au {self.au:%d/%m/%Y}" if self.au else "")


class TempsInclusMois(models.Model):
    """Nombre d'utilisateurs et temps inclus retenus pour un mois d'un contrat (voir facturation/inclus.py).

    Mis à jour par support_automatismes pendant le mois, puis figé : une arrivée ou un départ ne change pas les mois passés."""
    contrat = models.ForeignKey(Contrat, on_delete=models.CASCADE, related_name="temps_inclus_mois")
    mois = models.DateField(gettext_lazy("mois"), help_text=gettext_lazy("Premier jour du mois."))
    utilisateurs = models.PositiveSmallIntegerField(gettext_lazy("utilisateurs"))
    minutes_par_utilisateur = models.PositiveSmallIntegerField(gettext_lazy("minutes par utilisateur"))

    class Meta:
        ordering = ["-mois"]
        constraints = [models.UniqueConstraint(fields=["contrat", "mois"], name="facturation_temps_inclus_unique")]
        verbose_name = gettext_lazy("temps inclus du mois")
        verbose_name_plural = gettext_lazy("temps inclus par mois")

    def __str__(self):
        return f"{self.contrat} · {self.mois:%m/%Y}"

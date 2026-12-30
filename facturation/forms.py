from decimal import Decimal

from django import forms
from django.db import models

from espace.forms import Disposition, controler_quantite
from espace.recherche import rechercher

from .models import ConditionsContrat, Echeancier, Facture, LigneContrat, LigneFacture, RevisionPrix
from django.utils.translation import gettext as _, gettext_lazy


class EcheancierForm(Disposition, forms.ModelForm):
    class Meta:
        model = Echeancier
        fields = ["acompte_pourcentage", "taux_tva", "delai_paiement", "mensuel_debut", "mensuel_fin", "terme",
                  "finaliser_mensualites", "actif"]
    sections = [
        (gettext_lazy("Ponctuel"), [("acompte_pourcentage", "taux_tva", "delai_paiement")]),
        (gettext_lazy("Mensualités"), [("mensuel_debut", "mensuel_fin"), ("terme",), ("finaliser_mensualites",), ("actif",)]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.client.cesu:
            self.fields["actif"].disabled = True

    def clean(self):
        donnees = super().clean()
        pct = donnees.get("acompte_pourcentage")
        if pct is not None and not (0 <= pct <= 100):
            self.add_error("acompte_pourcentage", _("De 0 à 100 %."))
        debut, fin = donnees.get("mensuel_debut"), donnees.get("mensuel_fin")
        if debut and fin and fin < debut:
            self.add_error("mensuel_fin", _("La fin vient avant le début."))
        delai = donnees.get("delai_paiement")
        if delai is not None and delai > 60:
            self.add_error("delai_paiement", _("60 jours au plus entre professionnels (article L441-10 du Code de commerce)."))
        return donnees


class FactureForm(Disposition, forms.ModelForm):
    class Meta:
        model = Facture
        fields = ["date", "objet", "mentions"]
        widgets = {"mentions": forms.Textarea(attrs={"rows": 3})}
    rangs = [("date", "objet"), ("mentions",)]


def precisions():
    """Zone de texte libre sous le libellé d'une ligne ; elle grandit avec le texte (crm.js)."""
    return forms.Textarea(attrs={"class": "champ champ--precisions", "rows": 1, "data-precisions": "",
                                 "placeholder": gettext_lazy("Précisions (facultatif)"),
                                 "aria-label": gettext_lazy("Précisions")})


class LigneFactureForm(Disposition, forms.ModelForm):
    class Meta:
        model = LigneFacture
        fields = ["libelle", "description", "quantite", "prix_unitaire", "unite", "taux_tva"]
        widgets = {"description": precisions()}


LignesFactureFormSet = forms.inlineformset_factory(
    Facture, LigneFacture, form=LigneFactureForm, extra=1, can_delete=True)


class ConditionsContratForm(Disposition, forms.ModelForm):
    class Meta:
        model = ConditionsContrat
        fields = ["facturer", "periodicite", "terme", "facturation_debut", "prorata", "taux_tva", "delai_paiement",
                  "finaliser", "engagement_mois", "reconduction_tacite", "reconduction_mensuelle", "preavis_mois", "renouvellement_le",
                  "arrondi_minutes",
                  "minimum_distance_minutes", "minimum_sur_place_minutes", "controle_parc", "detail_perimetre"]
    sections = [
        ("Facturation", [("periodicite", "terme"), ("facturation_debut", "delai_paiement", "taux_tva"),
                         ("prorata",), ("finaliser",), ("facturer",)]),
        ("Engagement", [("engagement_mois", "preavis_mois"), ("renouvellement_le",), ("reconduction_tacite",),
                        ("reconduction_mensuelle",)]),
        ("Temps passé sur les tickets", [("arrondi_minutes", "minimum_distance_minutes",
                                          "minimum_sur_place_minutes")]),
        ("Parc", [("controle_parc",), ("detail_perimetre",)]),
    ]

    def __init__(self, *args, controle_parc=False, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.contrat.client.cesu:
            self.fields["facturer"].disabled = True
        for champ in self.fields.values():  # affiché hors du <form>, à côté des lignes (facturation/contrat.html)
            champ.widget.attrs["form"] = "conditions"
        if not controle_parc:  # option « controle_parc » absente
            for nom in ("controle_parc", "detail_perimetre"):
                self.fields.pop(nom)
            self.sections = [s for s in self.sections if s[0] != "Parc"]

    def clean(self):
        donnees = super().clean()
        delai = donnees.get("delai_paiement")
        if delai is not None and delai > 60:
            self.add_error("delai_paiement", "60 jours au plus entre professionnels (article L441-10 du Code de commerce).")
        pas = donnees.get("arrondi_minutes")
        if pas is not None and not 1 <= pas <= 240:
            self.add_error("arrondi_minutes", "Entre 1 et 240 minutes.")
        return donnees


class LigneContratForm(Disposition, forms.ModelForm):
    """Ligne de contrat : choisir un article du catalogue suffit, le libellé, le prix mensuel et l'unité
    en sont repris s'ils sont laissés vides (un prix annuel est ramené au mois).

    Le prix d'une ligne enregistrée est verrouillé : il ne change que cadenas ouvert (`prix_libre`), et
    l'ancien prix est gardé (RevisionPrix)."""

    prix_libre = forms.BooleanField(label=gettext_lazy("Modifier le prix"), required=False)

    class Meta:
        model = LigneContrat
        fields = ["article", "libelle", "description", "quantite", "prix_mensuel", "remise", "unite", "debut", "fin", "compteur"]
        widgets = {"description": precisions(),
                   "debut": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "fin": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, utilisateur=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.utilisateur = utilisateur
        from catalogue.models import Article
        actuel = self.instance.article_id if self.instance.pk else None
        qs = Article.objects.filter(models.Q(actif=True) | models.Q(pk=actuel))
        self.fields["article"].queryset = qs
        rechercher(self, "article", "articles", parametres="recurrent=1", placeholder=_("Produit ou service…"))
        for nom, texte in (("article", _("Article du catalogue")), ("libelle", _("Libellé")),
                           ("quantite", _("Quantité")), ("prix_mensuel", _("Prix mensuel HT")),
                           ("remise", _("Remise %")), ("unite", _("Unité")), ("debut", _("En service du")),
                           ("fin", _("En service jusqu'au"))):
            self.fields[nom].widget.attrs["aria-label"] = texte
        for nom in ("quantite", "prix_mensuel", "remise"):
            self.fields[nom].widget.attrs["class"] = "champ champ--nombre"
        self.prix_actuel = self.instance.prix_mensuel if self.instance.pk else None
        if self.prix_verrouille:
            self.fields["prix_mensuel"].widget.attrs["readonly"] = True
        self.fields["prix_libre"].widget.attrs["data-verrou"] = ""
        self.fields["article"].required = False
        self.fields["libelle"].required = False
        self.fields["prix_mensuel"].required = False
        self.fields["remise"].required = False

    @property
    def prix_verrouille(self):
        """Cadenas fermé : ligne enregistrée, sauf si on vient de l'ouvrir (formulaire renvoyé avec une erreur)."""
        return self.instance.pk is not None and not (self.is_bound and self["prix_libre"].value())

    @property
    def quantite_entiere(self):
        valeur = self["article"].value()
        article = self.fields["article"].queryset.filter(pk=valeur).first() if str(valeur or "").isdigit() else None
        return article is not None and not article.quantite_decimale

    def save(self, commit=True):
        ligne = super().save(commit=commit)
        if commit and self.prix_actuel is not None and ligne.prix_mensuel != self.prix_actuel:
            RevisionPrix.objects.create(ligne=ligne, ancien=self.prix_actuel, nouveau=ligne.prix_mensuel,
                                        par=self.utilisateur)
        return ligne

    def clean(self):
        donnees = super().clean()
        controler_quantite(self, donnees)
        if self.prix_actuel is not None and not donnees.get("prix_libre"):
            if donnees.get("prix_mensuel") not in (None, self.prix_actuel):
                self.add_error("prix_mensuel", _("Prix verrouillé : ouvrir le cadenas pour le modifier."))
            else:
                donnees["prix_mensuel"] = self.prix_actuel
        article = donnees.get("article")
        if article is not None:
            if not donnees.get("libelle"):
                donnees["libelle"] = article.libelle[:250]
            if donnees.get("prix_mensuel") is None and article.prix_vente_ht is not None:
                donnees["prix_mensuel"] = article.prix_mensuel_ht
            if not donnees.get("unite"):
                donnees["unite"] = article.get_unite_display()[:30]
        if not self.has_changed() and not self.instance.pk:
            return donnees
        if not donnees.get("libelle"):
            self.add_error("libelle", "Libellé ou article du catalogue requis.")
        if donnees.get("prix_mensuel") is None:
            self.add_error("prix_mensuel", "Prix mensuel requis (l'article n'a pas de prix de vente).")
        if donnees.get("remise") is None:
            donnees["remise"] = Decimal("0")
        debut, fin = donnees.get("debut"), donnees.get("fin")
        if debut and fin and fin < debut:
            self.add_error("fin", "La fin vient avant le début.")
        return donnees


LignesContratFormSet = forms.inlineformset_factory(
    ConditionsContrat, LigneContrat, form=LigneContratForm, extra=1, can_delete=True)

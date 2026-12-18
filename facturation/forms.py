from decimal import Decimal

from django import forms
from django.db import models

from espace.forms import Disposition

from .models import ConditionsContrat, Echeancier, Facture, LigneContrat, LigneFacture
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


class LigneFactureForm(Disposition, forms.ModelForm):
    class Meta:
        model = LigneFacture
        fields = ["libelle", "quantite", "prix_unitaire", "unite", "taux_tva"]


LignesFactureFormSet = forms.inlineformset_factory(
    Facture, LigneFacture, form=LigneFactureForm, extra=1, can_delete=True)


class ConditionsContratForm(Disposition, forms.ModelForm):
    class Meta:
        model = ConditionsContrat
        fields = ["facturer", "periodicite", "terme", "facturation_debut", "prorata", "taux_tva", "delai_paiement",
                  "finaliser", "engagement_mois", "reconduction_tacite", "preavis_mois", "renouvellement_le",
                  "arrondi_minutes",
                  "minimum_distance_minutes", "minimum_sur_place_minutes", "controle_parc", "detail_perimetre"]
    sections = [
        ("Facturation", [("periodicite", "terme"), ("facturation_debut", "delai_paiement", "taux_tva"),
                         ("prorata",), ("finaliser",), ("facturer",)]),
        ("Engagement", [("engagement_mois", "preavis_mois"), ("renouvellement_le",), ("reconduction_tacite",)]),
        ("Temps passé sur les tickets", [("arrondi_minutes", "minimum_distance_minutes",
                                          "minimum_sur_place_minutes")]),
        ("Parc", [("controle_parc",), ("detail_perimetre",)]),
    ]

    def __init__(self, *args, controle_parc=False, **kwargs):
        super().__init__(*args, **kwargs)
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
    en sont repris s'ils sont laissés vides (un prix annuel est ramené au mois)."""

    class Meta:
        model = LigneContrat
        fields = ["article", "libelle", "quantite", "prix_mensuel", "remise", "unite", "debut", "fin", "compteur"]
        widgets = {"debut": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "fin": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from catalogue.models import Article
        actuel = self.instance.article_id if self.instance.pk else None
        qs = Article.objects.filter(models.Q(actif=True) | models.Q(pk=actuel))
        self.fields["article"].queryset = qs.order_by("-recurrent", "libelle")
        self.fields["article"].required = False
        self.fields["libelle"].required = False
        self.fields["prix_mensuel"].required = False
        self.fields["remise"].required = False

    def clean(self):
        donnees = super().clean()
        article = donnees.get("article")
        if article is not None:
            if not donnees.get("libelle"):
                donnees["libelle"] = article.libelle[:250]
            if donnees.get("prix_mensuel") is None and article.prix_vente_ht is not None:
                prix = article.prix_vente_ht
                if article.unite == article.Unite.AN:
                    prix = (prix / 12).quantize(Decimal("0.01"))
                donnees["prix_mensuel"] = prix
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

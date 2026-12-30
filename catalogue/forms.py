"""Fiche article : saisie dans Vigie, marque apprise, contrôle des doublons."""
from django import forms
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext as _, gettext_lazy

from espace.forms import Disposition

from .models import Article, PalierTarif, chercher_doublons


class ArticleForm(Disposition, forms.ModelForm):
    meme_article_non = forms.BooleanField(
        label=gettext_lazy("Ce n'est pas le même article : l'enregistrer quand même"), required=False)

    class Meta:
        model = Article
        fields = ["type", "libelle", "reference", "actif", "marque", "reference_fabricant", "ean", "fournisseur",
                  "prix_achat_ht", "prix_vente_ht", "taux_tva", "unite", "recurrent", "decimales",
                  "mode_tarif", "forfait_plancher", "unites_incluses", "prix_unite_sup", "heures_distance",
                  "longueur_cm", "largeur_cm", "hauteur_cm", "poids_kg", "categorie_carbone", "empreinte_fabricant",
                  "description"]
        widgets = {
            "marque": forms.TextInput(attrs={"list": "marques-connues", "autocomplete": "off",
                                             "placeholder": gettext_lazy("Ubiquiti, Apple, Lenovo…")}),
            "reference_fabricant": forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false",
                                                          "data-doublons": "reference_fabricant",
                                                          "placeholder": "MW123FN/A"}),
            "ean": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off", "data-doublons": "ean"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, achats=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.achats = achats
        if achats:
            # Les fournisseurs se gèrent dans le tableau « Fournisseurs et prix d'achat ».
            del self.fields["fournisseur"]
        for nom in ("longueur_cm", "largeur_cm", "hauteur_cm", "poids_kg", "prix_achat_ht", "prix_vente_ht",
                    "empreinte_fabricant", "forfait_plancher", "unites_incluses", "prix_unite_sup", "heures_distance"):
            self.fields[nom].widget.attrs["class"] = "champ champ--nombre"
        self.fields["prix_achat_ht"].help_text = _("Prix de référence. Chaque changement est gardé dans l'historique.")
        self.fields["decimales"].required = False
        self.fields["poids_kg"].help_text = _("Tel qu'indiqué sur la fiche fabricant, colis compris si possible.")
        self.fields["marque"].help_text = _("Les marques déjà saisies sont proposées ; leur écriture est reprise.")
        self._doublons = []
        if achats:
            reglage = getattr(self.instance, "reglage_stock", None) if self.instance.pk else None
            self.fields["suivi_serie"] = forms.BooleanField(
                label=_("Suivi par numéro de série"), required=False,
                initial=bool(reglage and reglage.suivi_serie),
                help_text=_("Chaque pièce reçue ou livrée porte son numéro (matériel, onduleurs, bornes…)."))

    @property
    def sections(self):
        fabricant = [("marque", "reference_fabricant"), ("ean",) if self.achats else ("ean", "fournisseur")]
        self.fields["mode_tarif"].help_text = _(
            "Le devis calcule le prix de la ligne d'après la quantité. Le client ne voit que le résultat.")
        sections = [
            (_("Article"), [("type", "unite", "decimales"), "libelle", ("reference", "actif")]),
            (_("Fabricant"), fabricant),
            (_("Prix"), [("prix_achat_ht", "prix_vente_ht"), ("taux_tva", "recurrent"), "heures_distance"]),
            (_("Tarif selon la quantité (visible par l'équipe seulement)"),
             ["mode_tarif", ("forfait_plancher", "unites_incluses", "prix_unite_sup")]),
            (_("Dimensions et poids"), [("longueur_cm", "largeur_cm", "hauteur_cm", "poids_kg")]),
            (_("Bilan carbone"), [("categorie_carbone", "empreinte_fabricant")]),
            (_("Description"), ["description"]),
        ]
        if self.achats:
            sections.insert(3, (_("Stock"), ["suivi_serie"]))
        if self._doublons:
            sections.insert(0, (_("Doublon possible"), ["meme_article_non"]))
        return sections

    def clean_decimales(self):
        return self.cleaned_data.get("decimales") or Article.Decimales.AUTO

    def clean_ean(self):
        ean = "".join(c for c in self.cleaned_data.get("ean", "") if c.isdigit())
        if ean and len(ean) not in (8, 12, 13, 14):
            raise forms.ValidationError(_("Un code EAN compte 8, 12, 13 ou 14 chiffres."))
        return ean

    def clean(self):
        d = super().clean()
        if d.get("mode_tarif") == Article.ModeTarif.PLANCHER:
            for nom in ("forfait_plancher", "unites_incluses", "prix_unite_sup"):
                if d.get(nom) is None:
                    self.add_error(nom, _("Nécessaire pour un forfait plancher."))
        trouves = chercher_doublons(d.get("reference_fabricant"), d.get("marque"), d.get("ean"),
                                    exclure=self.instance.pk)
        self._doublons = trouves
        if trouves and not d.get("meme_article_non"):
            liens = format_html_join(", ", '<a href="{}">{} · {}</a>',
                                     ((reverse("produit", args=[a.pk]), a.reference, a.libelle) for a in trouves))
            raise forms.ValidationError(format_html(
                "{} {}", _("Cet article semble déjà exister :"), liens))
        return d


class DoublonsForm(forms.Form):
    """Contrôle en direct pendant la saisie (fetch)."""
    reference_fabricant = forms.CharField(required=False)
    marque = forms.CharField(required=False)
    ean = forms.CharField(required=False)
    exclure = forms.IntegerField(required=False)


class PalierForm(forms.ModelForm):
    class Meta:
        model = PalierTarif
        fields = ["seuil", "prix"]
        widgets = {"seuil": forms.NumberInput(attrs={"class": "champ champ--nombre", "step": "any"}),
                   "prix": forms.NumberInput(attrs={"class": "champ champ--nombre", "step": "any"})}


PaliersFormSet = forms.inlineformset_factory(Article, PalierTarif, form=PalierForm, extra=2, can_delete=True)

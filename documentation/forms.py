from django import forms

from espace.forms import Disposition

from clients.models import Client

from .models import Documentation, ModeleDocumentation, SectionModele
from django.utils.translation import gettext_lazy as _


class ReglagesForm(Disposition, forms.ModelForm):
    class Meta:
        model = Documentation
        fields = ["tlp", "coffre_1password", "image_disque"]
    rangs = ["tlp", ("coffre_1password", "image_disque")]


class GenerationForm(forms.Form):
    finale = forms.BooleanField(label=_("Version finale (sans filigrane)"), required=False)
    garder_vides = forms.BooleanField(label=_("Garder les sections vides"), required=False, initial=True)


class ModeleForm(Disposition, forms.ModelForm):
    categories = forms.MultipleChoiceField(
        label=_("Conseillé pour"), choices=Client.Categorie.choices, required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text=_("Proposé d'office quand on commence la documentation d'un client de ce type."))

    class Meta:
        model = ModeleDocumentation
        fields = ["nom", "pour_qui", "description", "categories", "sensibilite", "niveau", "actif"]
        labels = {"actif": _("Proposer ce modèle pour les nouveaux clients")}
    rangs = ["nom", "pour_qui", "description", "categories", ("sensibilite", "niveau"), "actif"]


class SectionModeleForm(Disposition, forms.ModelForm):
    class Meta:
        model = SectionModele
        fields = ["aide", "contenu"]
        labels = {"contenu": _("Trame")}
        help_texts = {
            "aide": _("Une courte indication, affichée au rédacteur et dans le plan."),
            "contenu": _("Texte de départ en Markdown, inséré par « Insérer la trame ». « ## » fait un titre, "
                         "[[texte]] une zone à compléter.")}
        widgets = {"contenu": forms.Textarea(attrs={"rows": 14})}
    rangs = ["aide", "contenu"]

from django import forms
from django.utils.translation import gettext_lazy as _

from commercial.models import Proposition
from espace.forms import Disposition
from projets.models import Projet

from .models import DocumentProjet, ModeleDocument, SectionModeleDocument


class DocumentForm(Disposition, forms.ModelForm):
    """Création et réglages. Le devis et le projet proposés sont ceux du client, et seulement si la
    personne a accès au module qui les sert."""

    class Meta:
        model = DocumentProjet
        fields = ["titre", "tlp", "auteur", "devis", "projet"]
        help_texts = {"devis": _("Le chapitre des coûts reprend ses lignes. Une nouvelle version du devis est suivie toute seule.")}
    rangs = ["titre", ("tlp", "auteur"), ("devis", "projet")]

    def __init__(self, *args, modules=(), **kwargs):
        super().__init__(*args, **kwargs)
        client = self.instance.client
        self.fields["auteur"].queryset = self.fields["auteur"].queryset.filter(is_staff=True, is_active=True)
        self.fields["devis"].queryset = (Proposition.objects.filter(opportunite__client=client)
                                         .select_related("opportunite"))
        self.fields["devis"].label_from_instance = lambda d: f"{d.numero} · {d.objet or d.opportunite.intitule}"
        self.fields["projet"].queryset = Projet.objects.filter(client=client)
        for champ, module in (("devis", "commercial"), ("projet", "projet")):
            if module not in modules:
                del self.fields[champ]
        liens = tuple(c for c in ("devis", "projet") if c in self.fields)
        self.rangs = ["titre", ("tlp", "auteur"), *([liens] if liens else [])]


class ModeleForm(Disposition, forms.ModelForm):
    class Meta:
        model = ModeleDocument
        fields = ["nom", "pour_qui", "tlp", "actif"]
        labels = {"actif": _("Proposer ce chapitrage pour les nouveaux documents")}
    rangs = ["nom", "pour_qui", "tlp", "actif"]


class SectionModeleForm(Disposition, forms.ModelForm):
    class Meta:
        model = SectionModeleDocument
        fields = ["aide", "contenu"]
        labels = {"contenu": _("Contenu type")}
    rangs = ["aide", "contenu"]

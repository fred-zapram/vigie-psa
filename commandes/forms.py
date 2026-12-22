from datetime import timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from espace.forms import Disposition, controler_quantite, nom_utilisateur
from espace.recherche import rechercher

from .models import BonCommande, LigneBonCommande
from django.utils.translation import gettext as _, gettext_lazy


class BonCommandeForm(Disposition, forms.ModelForm):
    class Meta:
        model = BonCommande
        fields = ["objet", "contact", "responsable", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    rangs = ["objet", ("contact", "responsable"), "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bc = self.instance
        if bc and bc.client_id:
            self.fields["contact"].queryset = bc.client.contacts.all()


class LigneBonCommandeForm(Disposition, forms.ModelForm):
    class Meta:
        model = LigneBonCommande
        fields = ["libelle", "description", "quantite", "quantite_realisee", "prix_unitaire", "remise", "recurrent", "type",
                  "article", "approvisionnement", "fournisseur", "reference_fournisseur",
                  "commande_fournisseur", "commande_le"]
        widgets = {"description": forms.Textarea(attrs={
            "class": "champ champ--precisions", "rows": 1, "data-precisions": "",
            "placeholder": gettext_lazy("Précisions (facultatif)"), "aria-label": gettext_lazy("Précisions")})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["article"].queryset = self.fields["article"].queryset.filter(
            Q(actif=True) | Q(pk=self.instance.article_id))
        rechercher(self, "article", "articles", placeholder=_("Article du catalogue…"))
        self.fields["article"].widget.attrs["aria-label"] = _("Article du catalogue")
        for nom in ("quantite", "quantite_realisee", "prix_unitaire", "remise"):
            self.fields[nom].widget.attrs["class"] = "champ champ--nombre"
        self.fields["quantite_realisee"].widget.attrs["placeholder"] = _("idem")
        for nom, texte in (("fournisseur", _("Fournisseur")), ("reference_fournisseur", _("Référence")),
                           ("commande_fournisseur", _("N° de commande")), ("commande_le", _("Commandé le"))):
            self.fields[nom].widget.attrs["placeholder"] = texte
            self.fields[nom].widget.attrs["aria-label"] = texte

    def clean(self):
        donnees = super().clean()
        article = donnees.get("article")
        controler_quantite(self, donnees, "quantite", "quantite_realisee")
        if article and not donnees.get("fournisseur"):
            donnees["fournisseur"] = article.fournisseur
        if article and not donnees.get("reference_fournisseur"):
            donnees["reference_fournisseur"] = article.reference_fabricant
        if donnees.get("commande_fournisseur") and donnees.get("approvisionnement") == LigneBonCommande.Appro.A_COMMANDER:
            donnees["approvisionnement"] = LigneBonCommande.Appro.COMMANDE
        if (donnees.get("approvisionnement") in (LigneBonCommande.Appro.COMMANDE, LigneBonCommande.Appro.RECU)
                and not donnees.get("commande_le")):
            donnees["commande_le"] = timezone.localdate()
        return donnees


LignesBCFormSet = forms.inlineformset_factory(
    BonCommande, LigneBonCommande, form=LigneBonCommandeForm, extra=1, can_delete=True)


class PropositionRdvForm(Disposition, forms.Form):
    destinataire = forms.EmailField(label=gettext_lazy("envoyer à"))
    message = forms.CharField(widget=forms.Textarea(attrs={"rows": 9}))

    rangs = ["destinataire", "message"]


def prochain_creneau():
    """Demain 9 h, ou lundi si demain tombe un week-end."""
    jour = timezone.localdate() + timedelta(days=1)
    while jour.weekday() >= 5:
        jour += timedelta(days=1)
    return timezone.make_aware(timezone.datetime(jour.year, jour.month, jour.day, 9, 0))


def libelle_intervenant(u):
    """Nom du membre de l'équipe ; ceux qui n'ont pas d'agenda réglé sont signalés."""
    from . import agenda
    nom = nom_utilisateur(u)
    return nom if agenda.agenda_personnel(u) else _("%(nom)s (pas d'agenda : agenda de l'entreprise)") % {"nom": nom}


class PlanifierForm(Disposition, forms.Form):
    intervenant = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(), label=gettext_lazy("intervenant"),
        help_text=gettext_lazy("Le rendez-vous est écrit dans l'agenda de cette personne (Projets › Planning › "
                               "Mon agenda) ; à défaut, dans l'agenda de l'entreprise."))
    debut = forms.DateTimeField(label=gettext_lazy("début"), widget=forms.DateTimeInput(
        attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    duree = forms.IntegerField(label=gettext_lazy("durée (minutes)"), min_value=15, max_value=60 * 12)
    lieu = forms.CharField(max_length=300, required=False)

    rangs = ["intervenant", ("debut", "duree"), "lieu"]

    def __init__(self, *args, **kwargs):
        from projets.forms import equipe
        kwargs.setdefault("initial", {})
        kwargs["initial"].setdefault("debut", timezone.localtime(prochain_creneau()).strftime("%Y-%m-%dT%H:%M"))
        kwargs["initial"].setdefault("duree", settings.RDV_DUREE_MINUTES)
        super().__init__(*args, **kwargs)
        self.fields["intervenant"].queryset = equipe().select_related("agenda_planning")
        self.fields["intervenant"].label_from_instance = libelle_intervenant

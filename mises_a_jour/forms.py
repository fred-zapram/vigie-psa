from datetime import timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from espace.forms import Disposition

from .models import Reglage


def heure_proposee():
    """Ce soir 21 h, ou demain 21 h s'il est déjà plus de 20 h : hors des heures de travail."""
    maintenant = timezone.localtime()
    soir = maintenant.replace(hour=21, minute=0, second=0, microsecond=0)
    return soir if maintenant.hour < 20 else soir + timedelta(days=1)


class ProgrammerForm(forms.Form):
    quand = forms.DateTimeField(
        label=_("Date et heure du déploiement"),
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "step": 300, "class": "champ"}, format="%Y-%m-%dT%H:%M"))

    def clean_quand(self):
        quand = self.cleaned_data["quand"]
        maintenant = timezone.now()
        if quand < maintenant - timedelta(minutes=1):
            raise forms.ValidationError(_("Cette heure est déjà passée : pour déployer tout de suite, utilisez « Déployer maintenant »."))
        if quand > maintenant + timedelta(days=60):
            raise forms.ValidationError(_("Programmez le déploiement dans les 60 jours."))
        return quand


class ReglageForm(Disposition, forms.ModelForm):
    """Webhook et jeton ne sont jamais réaffichés : un champ laissé vide garde la valeur enregistrée."""
    webhook = forms.CharField(
        label=_("Adresse du webhook de redéploiement"), required=False, max_length=1000,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off", "spellcheck": "false"}),
        help_text=_("L'adresse qui relance le déploiement sur votre plateforme (Coolify, Portainer, serveur de "
                    "webhooks…). Rangée chiffrée ; vide : l'adresse enregistrée est gardée."))
    jeton = forms.CharField(
        label=_("Jeton"), required=False, max_length=2000,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
        help_text=_("Envoyé dans l'en-tête ci-dessus (« Bearer » ajouté pour Authorization). Rangé chiffré ; "
                    "vide : le jeton enregistré est gardé."))
    effacer = forms.BooleanField(label=_("Effacer le webhook et le jeton enregistrés"), required=False)

    class Meta:
        model = Reglage
        fields = ["source", "methode", "entete"]
        widgets = {"source": forms.URLInput(attrs={"spellcheck": "false"})}

    rangs = ["webhook", ("methode", "entete"), "jeton", "effacer", "source"]

    def __init__(self, *args, source_par_defaut="", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].help_text = _(
            "Le CHANGELOG.md publié, en texte brut. Vide : %(defaut)s") % {"defaut": source_par_defaut or _("aucun")}
        self.fields["entete"].help_text = _("Authorization pour Coolify, ou l'en-tête attendu par votre serveur de webhooks.")
        if self.instance.webhook_chiffre:
            self.fields["webhook"].widget.attrs["placeholder"] = _("Enregistré : %(hote)s…") % {"hote": self.instance.webhook_hote}
        if self.instance.jeton_chiffre:
            self.fields["jeton"].widget.attrs["placeholder"] = "••••••••"

    def clean_webhook(self):
        valeur = self.cleaned_data["webhook"].strip()
        if valeur:
            forms.URLField(assume_scheme="https").clean(valeur)
        return valeur

    def clean_entete(self):
        valeur = self.cleaned_data["entete"].strip() or "Authorization"
        if not all(c.isalnum() or c == "-" for c in valeur):
            raise forms.ValidationError(_("Lettres, chiffres et tirets seulement."))
        return valeur

    def save(self, commit=True):
        reglage = super().save(commit=False)
        if self.cleaned_data.get("effacer"):
            reglage.webhook = reglage.jeton = ""
        else:
            if self.cleaned_data["webhook"]:
                reglage.webhook = self.cleaned_data["webhook"]
            if self.cleaned_data["jeton"]:
                reglage.jeton = self.cleaned_data["jeton"].strip()
        if commit:
            reglage.save()
        return reglage

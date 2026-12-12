from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

from . import connexion


class FormulaireConnexion(AuthenticationForm):
    """Identifiant (ou adresse mail) + mot de passe, avec blocage après trop d'échecs.

    Un seul message d'erreur, que l'identifiant existe ou non.
    """
    bloque = False

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = _("Identifiant ou adresse mail")

    def clean(self):
        identifiant = self.cleaned_data.get("username") or ""
        if identifiant and connexion.connexion_bloquee(self.request, identifiant):
            self.bloque = True
            connexion.journaliser(self.request, connexion.T.MOT_DE_PASSE, identifiant)
            raise forms.ValidationError(_("Trop d'essais. Réessayez dans 15 minutes."), code="bloque")
        try:
            donnees = super().clean()
        except forms.ValidationError:
            connexion.journaliser(self.request, connexion.T.MOT_DE_PASSE, identifiant)
            raise
        connexion.journaliser(self.request, connexion.T.MOT_DE_PASSE, identifiant, self.get_user(), reussi=True)
        return donnees

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login",
                                        params={"username": self.username_field.verbose_name})


class FormulaireAdresse(forms.Form):
    email = forms.EmailField(label=_("Adresse mail"), max_length=254,
                             widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}))


class FormulaireCode(forms.Form):
    code = forms.CharField(label=_("Code"), max_length=20, strip=True)

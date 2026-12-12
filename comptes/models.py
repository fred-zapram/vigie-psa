"""Comptes locaux : double authentification (TOTP) et journal des connexions.

Avec un fournisseur d'identité (OIDC), le fournisseur gère ces deux sujets ; ces tables servent aux
comptes locaux du PSA (installation sans fournisseur, ou compte de secours).
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class DoubleAuthentification(models.Model):
    """Application d'authentification (TOTP, RFC 6238) d'un compte local, et ses codes de secours."""
    utilisateur = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                       related_name="double_authentification")
    # Secret chiffré par une clé dérivée de DJANGO_SECRET_KEY (comptes.totp) : une copie de la base
    # seule ne permet pas de générer les codes.
    secret_chiffre = models.TextField(_("secret chiffré"))
    active = models.BooleanField(_("active"), default=False)
    activee_le = models.DateTimeField(_("activée le"), null=True, blank=True)
    # Dernier pas de 30 s accepté : un code déjà servi ne repasse pas (rejeu).
    dernier_pas = models.BigIntegerField(_("dernier pas accepté"), default=0)
    # Empreintes des codes de secours restants (à usage unique).
    codes_secours = models.JSONField(_("codes de secours"), default=list, blank=True)

    class Meta:
        verbose_name = _("double authentification")
        verbose_name_plural = _("doubles authentifications")

    def __str__(self):
        return f"{self.utilisateur} ({_('active') if self.active else _('en attente')})"


class EvenementConnexion(models.Model):
    """Journal des connexions locales : sert aussi à limiter les essais (toutes les instances du
    serveur le partagent, contrairement à un cache en mémoire)."""

    class Type(models.TextChoices):
        MOT_DE_PASSE = "mot_de_passe", _("mot de passe")
        LIEN_DEMANDE = "lien_demande", _("lien de connexion demandé")
        LIEN_UTILISE = "lien_utilise", _("lien de connexion utilisé")
        OUBLI_DEMANDE = "oubli_demande", _("mot de passe oublié")
        MOT_DE_PASSE_CHANGE = "mot_de_passe_change", _("mot de passe changé")
        CODE = "code", _("code de double authentification")
        MFA_ACTIVEE = "mfa_activee", _("double authentification activée")
        MFA_DESACTIVEE = "mfa_desactivee", _("double authentification désactivée")

    date = models.DateTimeField(_("date"), auto_now_add=True, db_index=True)
    type = models.CharField(_("type"), max_length=30, choices=Type.choices)
    reussi = models.BooleanField(_("réussi"), default=False)
    identifiant = models.CharField(_("identifiant saisi"), max_length=150, blank=True, db_index=True)
    ip = models.GenericIPAddressField(_("adresse IP"), null=True, blank=True, db_index=True)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        verbose_name = _("événement de connexion")
        verbose_name_plural = _("journal des connexions")
        ordering = ["-date"]

    def __str__(self):
        return f"{self.date:%d/%m/%Y %H:%M} {self.get_type_display()} {self.identifiant}"

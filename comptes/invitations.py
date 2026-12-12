"""Invitation d'un collègue (compte local, sans fournisseur d'identité).

Le lien d'invitation mène à la même page que « mot de passe oublié » (choisir son mot de passe),
mais il vaut plus longtemps (PSA_INVITATION_JOURS, 7 jours par défaut) et seulement tant que le
compte ne s'est jamais connecté. Comme tous les liens du PSA, il meurt dès qu'un mot de passe est
choisi (usage unique).
"""
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.utils.encoding import force_bytes
from django.utils.http import base36_to_int, urlsafe_base64_encode
from django.utils.translation import gettext as _

from . import connexion


class GenerateurInvitation(PasswordResetTokenGenerator):
    key_salt = "comptes.invitations.GenerateurInvitation"

    def check_token(self, user, token):
        if not (user and token) or user.last_login is not None:
            return False
        try:
            horodatage_b36, _ = token.split("-")
            horodatage = base36_to_int(horodatage_b36)
        except ValueError:
            return False
        for secret in [self.secret, *self.secret_fallbacks]:
            if constant_time_compare(self._make_token_with_timestamp(user, horodatage, secret), token):
                break
        else:
            return False
        return (self._num_seconds(self._now()) - horodatage) <= settings.PSA_INVITATION_JOURS * 86400


generateur_invitation = GenerateurInvitation()


class JetonMotDePasse:
    """Pour la page « nouveau mot de passe » : lien de mot de passe oublié OU lien d'invitation."""

    def make_token(self, user):
        return default_token_generator.make_token(user)

    def check_token(self, user, token):
        return default_token_generator.check_token(user, token) or generateur_invitation.check_token(user, token)


jeton_mot_de_passe = JetonMotDePasse()


def en_attente(user):
    """Invitation envoyée, pas encore acceptée (aucune connexion, pas de mot de passe)."""
    return bool(user.is_active and user.last_login is None and not user.has_usable_password()
                and connexion.est_compte_local(user))


def lien(request, user):
    """Lien d'invitation du compte : la personne y choisit son mot de passe."""
    return request.build_absolute_uri(reverse("mot_de_passe_nouveau", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": generateur_invitation.make_token(user)}))


def envoyer(request, user):
    """Envoie (ou renvoie) le mail d'invitation. Lève OSError si le serveur de mail refuse ou n'est pas réglé."""
    if not settings.PSA_MAIL_REGLE:
        raise OSError("Aucun serveur d'envoi déclaré (EMAIL_HOST).")
    connexion.envoyer_mail(request, user, _("Invitation à Vigie PSA"), "invitation", {
        "lien": lien(request, user), "jours": settings.PSA_INVITATION_JOURS, "invite_par": request.user})

"""Connexion par OpenID Connect (Authentik par défaut, ou tout fournisseur OIDC).

Seuls les membres du groupe « PSA - utilisateurs » peuvent entrer. Les membres
de « PSA - administrateurs » reçoivent tous les droits. Les droits sont
recalculés à chaque connexion : retirer quelqu'un du groupe dans Authentik
suffit à lui couper l'accès à la connexion suivante.

Les autres groupes du compte (Sales, IT, Office…) ouvrent les modules de la barre
latérale selon le réglage « Droits d'accès » (application droits).
"""
from django.conf import settings
from django.contrib.auth.models import Group
from mozilla_django_oidc.auth import OIDCAuthenticationBackend


def groupes_de(claims):
    return set(claims.get(settings.OIDC_CLAIM_GROUPES) or [])


class AuthentikBackend(OIDCAuthenticationBackend):
    def authenticate(self, request, **kwargs):
        # Le portail client (SUPPORT_HOTE_PORTAIL) a son propre fournisseur : support.oidc.PortailBackend.
        if getattr(request, "portail", False):
            return None
        return super().authenticate(request, **kwargs)

    def get_userinfo(self, access_token, id_token, payload):
        # Certains fournisseurs (Microsoft Entra ID) ne renvoient les groupes, rôles ou l'adresse que
        # dans le jeton d'identité, déjà vérifié à ce stade : on complète l'userinfo avec ses valeurs.
        infos = super().get_userinfo(access_token, id_token, payload)
        for cle in (settings.OIDC_CLAIM_GROUPES, "email", "name", settings.OIDC_CLAIM_PHOTO):
            if cle not in infos and cle in (payload or {}):
                infos[cle] = payload[cle]
        return infos

    def verify_claims(self, claims):
        if not super().verify_claims(claims):
            return False
        groupes = groupes_de(claims)
        return bool((settings.PSA_GROUPES_UTILISATEURS | settings.PSA_GROUPES_ADMINS) & groupes)

    def get_user(self, user_id):
        # Un compte désactivé dans le PSA (Réglages > Utilisateurs) perd sa session tout de suite,
        # même si le fournisseur l'autorise encore.
        user = super().get_user(user_id)
        return user if user is not None and user.is_active else None

    def filter_users_by_claims(self, claims):
        sub = claims.get("sub")
        if not sub:
            return self.UserModel.objects.none()
        return self.UserModel.objects.filter(username=f"ak-{sub}")

    def create_user(self, claims):
        user = self.UserModel.objects.create_user(username=f"ak-{claims['sub']}")
        return self.appliquer(user, claims)

    def update_user(self, user, claims):
        return self.appliquer(user, claims)

    def appliquer(self, user, claims):
        user.email = claims.get("email", "")
        nom = claims.get("name", "")
        user.first_name, _, user.last_name = nom.partition(" ")
        groupes = groupes_de(claims)
        admin = bool(settings.PSA_GROUPES_ADMINS & groupes)
        user.is_staff = True  # l'écran de travail est l'admin Django
        user.is_superuser = admin
        # Seulement s'il y en a un : chaque appel tire une nouvelle valeur, ce qui change l'empreinte de
        # session et déconnecterait la personne de tous ses autres navigateurs.
        if user.has_usable_password():
            user.set_unusable_password()
        user.save()
        if not admin:
            equipe, _ = Group.objects.get_or_create(name="Équipe CRM")
            user.groups.add(equipe)
        # Les modules ouverts dépendent des groupes Authentik (réglage « Droits d'accès »).
        from droits.synchro import enregistrer_groupes
        enregistrer_groupes(user, groupes)
        # Photo de profil du fournisseur (claim « picture »), sauf si la personne a choisi la sienne.
        if settings.OIDC_CLAIM_PHOTO and settings.OIDC_CLAIM_PHOTO in claims:
            from .photos import depuis_fournisseur
            depuis_fournisseur(user, claims.get(settings.OIDC_CLAIM_PHOTO) or "")
        return user


def url_deconnexion(request):
    """Déconnecte aussi la session Authentik."""
    jeton = request.session.get("oidc_id_token", "")
    retour = request.build_absolute_uri(settings.LOGOUT_REDIRECT_URL)
    return f"{settings.OIDC_OP_LOGOUT_ENDPOINT}?id_token_hint={jeton}&post_logout_redirect_uri={retour}"

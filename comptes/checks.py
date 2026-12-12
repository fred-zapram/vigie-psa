"""Contrôles de configuration de l'installation (python manage.py check [--deploy]).

En production (DJANGO_DEBUG=0), une erreur ici arrête le démarrage : la commande `migrate`
lancée par l'image exécute ces contrôles avant tout. Les avertissements « --deploy » listent
ce qu'une installation réelle doit encore déclarer.
"""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register
from django.utils.translation import gettext as _


@register(Tags.compatibility)
def configuration_obligatoire(app_configs, **kwargs):
    erreurs = []
    if (not settings.DEBUG and not settings.PSA_ESSAI_LOCAL
            and not [h for h in settings.ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1")]):
        erreurs.append(Error(
            _("DJANGO_ALLOWED_HOSTS ne contient aucun nom public : déclarer celui de l'application "
              "(ex. psa.example.com)."),
            hint=_("Pour un simple essai sur ce poste, en HTTP sur http://localhost:8000 : PSA_ESSAI_LOCAL=1."),
            id="psa.E001"))
    adresses = (settings.OIDC_OP_AUTHORIZATION_ENDPOINT, settings.OIDC_OP_TOKEN_ENDPOINT,
                settings.OIDC_OP_USER_ENDPOINT, settings.OIDC_OP_JWKS_ENDPOINT)
    if settings.OIDC_ACTIVE and any(a.startswith("/") for a in adresses):
        erreurs.append(Error(
            _("OIDC_RP_CLIENT_ID est déclaré mais pas l'adresse du fournisseur : OIDC_AUTHENTIK_URL "
            "(Authentik) ou les variables OIDC_OP_*_ENDPOINT (autre fournisseur OpenID Connect)."),
            id="psa.E002"))
    if settings.SUPPORT_OIDC_ACTIVE and not settings.SUPPORT_HOTE_PORTAIL:
        erreurs.append(Error(
            _("SUPPORT_OIDC_RP_CLIENT_ID est déclaré mais pas SUPPORT_HOTE_PORTAIL (nom du portail client)."),
            id="psa.E003"))
    return erreurs


@register(Tags.compatibility, deploy=True)
def configuration_recommandee(app_configs, **kwargs):
    manquantes = [nom for nom, valeur in (
        ("PSA_SOCIETE_NOM", settings.PSA_SOCIETE_NOM != "Mon entreprise"),
        ("EMAIL_HOST", settings.PSA_MAIL_REGLE),
        ("SUPPORT_EMAIL", settings.SUPPORT_EMAIL),
    ) if not valeur]
    avis = []
    if manquantes:
        avis.append(Warning(
            _("Variables d'environnement à déclarer pour une installation réelle : ") + ", ".join(manquantes) + ".",
            hint=_("Voir .env.exemple."), id="psa.W001"))
    if settings.PSA_ESSAI_LOCAL:
        avis.append(Warning(
            _("PSA_ESSAI_LOCAL=1 : installation d'essai en HTTP, cookies sans HTTPS. À retirer avant toute "
              "mise en ligne."), id="psa.W002"))
    return avis

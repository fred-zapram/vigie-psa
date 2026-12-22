"""Clés et mots de passe des connecteurs saisis à l'écran (Réglages › Intégrations).

Chiffrés en base (integrations.chiffrement), jamais réaffichés ni journalisés : l'écran et le journal
disent seulement quand et par qui une clé a été définie, remplacée ou effacée.

Ordre de lecture (Connecteur.secret) : la valeur saisie à l'écran, sinon la variable du serveur
INTEGRATION_<CONNECTEUR>_<SECRET>. Une valeur saisie mais devenue illisible (DJANGO_SECRET_KEY changée)
ne laisse pas la place à la variable : utiliser en silence une ancienne clé tromperait l'administrateur.

`client` sert aux connecteurs dont chaque client a sa propre clé ; sans client, c'est la clé de la société.
"""
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import JournalSynchro, SecretConnecteur

ACTION = "secret"  # JournalSynchro.action
LONGUEUR_MAX = 20000  # une clé JSON de compte de service Google fait environ 2 400 caractères


def _ligne(connecteur, code, client=None):
    return SecretConnecteur.objects.filter(connecteur=connecteur.code, code=code, client=client)


def lire(connecteur, code, client=None):
    """Valeur saisie à l'écran : None si rien n'est saisi, "" si elle ne se déchiffre plus."""
    ligne = _ligne(connecteur, code, client).first()
    return None if ligne is None else ligne.valeur


def saisis(connecteur, client=None):
    """{code du secret: ligne SecretConnecteur} pour l'écran."""
    return {s.code: s for s in SecretConnecteur.objects.filter(connecteur=connecteur.code, client=client)
            .select_related("defini_par")}


def _journal(connecteur, secret, message, par, client):
    libelle = str(secret.libelle) + (f" ({client})" if client else "")
    JournalSynchro.objects.create(integration=connecteur.integration, action=ACTION, libelle=libelle[:150],
                                  origine="manuel", par=par, statut="ok", fin=timezone.now(), message=message)


@transaction.atomic
def enregistrer(connecteur, secret, valeur, par=None, client=None):
    """Chiffre et garde `valeur`. Renvoie True si elle en remplace une autre saisie à l'écran."""
    connecteur.oublier_acces()
    ligne = _ligne(connecteur, secret.code, client).select_for_update().first()
    cree = ligne is None
    if cree:
        ligne = SecretConnecteur(connecteur=connecteur.code, code=secret.code, client=client)
    ligne.valeur, ligne.defini_le, ligne.defini_par = valeur, timezone.now(), par
    ligne.save()
    _journal(connecteur, secret, _("Valeur définie à l'écran.") if cree else _("Valeur remplacée à l'écran."), par, client)
    return not cree


@transaction.atomic
def effacer(connecteur, secret, par=None, client=None):
    """Efface la valeur saisie à l'écran. Renvoie False s'il n'y en avait pas."""
    connecteur.oublier_acces()
    nombre, _detail = _ligne(connecteur, secret.code, client).delete()
    if nombre:
        _journal(connecteur, secret, _("Valeur effacée de l'écran."), par, client)
    return bool(nombre)

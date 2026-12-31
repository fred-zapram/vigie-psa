"""Boîtes d'envoi : lesquelles une personne peut utiliser, et contrôle d'un mot de passe à la saisie.

Une personne envoie depuis :
- ses boîtes personnelles (Mon profil) ;
- les boîtes partagées dont elle fait partie (Réglages › Boîtes d'envoi) ;
- la boîte du serveur (ENVOIS_EMAIL), ouverte à tout le module Commerce tant qu'un administrateur n'a pas
  déclaré la même adresse en boîte partagée : ce sont alors les personnes autorisées de cette boîte.

Toutes passent par le serveur de messagerie de l'installation (EMAIL_HOST) : une personne ne peut pas
faire se connecter le PSA à un serveur de son choix.
"""
import logging
import smtplib
from dataclasses import dataclass, field
from email.utils import parseaddr

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import get_connection
from django.utils.translation import gettext as _

from .models import BoiteEnvoi, Envoi

log = logging.getLogger(__name__)
SERVEUR = "serveur"
ESSAIS_MAX = 5  # mots de passe refusés par personne et par heure


@dataclass(frozen=True)
class Boite:
    cle: str  # valeur du champ « De »
    adresse: str
    nom: str = ""
    utilisateur: str = ""
    mot_de_passe: str = field(default="", repr=False)
    compte_propre: bool = False  # sinon : compte SMTP du serveur
    signature_format: str = "auto"
    signature: str = ""
    illisible: bool = False  # DJANGO_SECRET_KEY changée : à saisir de nouveau


def _depuis(ligne):
    propre = bool(ligne.mot_de_passe_chiffre)
    mot_de_passe = ligne.mot_de_passe
    # Une boîte personnelle n'emprunte jamais le compte du serveur.
    return Boite(cle=str(ligne.pk), adresse=ligne.adresse, nom=ligne.nom,
                 utilisateur=ligne.identifiant or ligne.adresse, mot_de_passe=mot_de_passe,
                 signature_format=ligne.signature_format, signature=ligne.signature,
                 compte_propre=propre or ligne.proprietaire_id is not None,
                 illisible=not mot_de_passe and (propre or ligne.proprietaire_id is not None))


def du_serveur():
    """Boîte réglée sur le serveur, ou None sans adresse."""
    if not settings.ENVOIS_EMAIL:
        return None
    return Boite(cle=SERVEUR, adresse=settings.ENVOIS_EMAIL, nom=settings.ENVOIS_NOM)


def serveur_remplacee():
    return BoiteEnvoi.objects.filter(proprietaire=None, adresse__iexact=settings.ENVOIS_EMAIL).exists()


def disponibles(user):
    """Boîtes d'où cette personne peut écrire, une seule par adresse : les siennes, les partagées, le serveur."""
    lignes = list(BoiteEnvoi.objects.filter(proprietaire=user))
    lignes += BoiteEnvoi.objects.filter(proprietaire=None, personnes=user)
    boites = [_depuis(ligne) for ligne in lignes]
    serveur = du_serveur()
    if serveur is not None and not serveur_remplacee():
        boites.append(serveur)
    uniques = {}
    for b in boites:
        uniques.setdefault(b.adresse.lower(), b)
    return list(uniques.values())


def par_defaut(user, boites):
    """La dernière boîte utilisée par la personne, sinon la première (la sienne si elle en a une)."""
    if not boites:
        return None
    dernier = Envoi.objects.filter(par=user, statut=Envoi.Statut.ENVOYE).first()
    adresse = parseaddr(dernier.expediteur)[1].lower() if dernier else ""
    return next((b for b in boites if b.adresse.lower() == adresse), boites[0])


def verifier(user, utilisateur, mot_de_passe):
    """Ouvre une session SMTP avec ce compte ; lève ValidationError si le serveur le refuse.

    Le nombre d'essais refusés est limité : l'écran ne sert pas à deviner le mot de passe d'un collègue,
    et le serveur de messagerie ne finit pas par bloquer l'adresse du PSA."""
    if not settings.EMAIL_BACKEND.endswith("smtp.EmailBackend"):
        return
    cle = f"envois-essais-{user.pk}"
    if cache.get(cle, 0) >= ESSAIS_MAX:
        raise ValidationError(_("Trop de mots de passe refusés : réessayez dans une heure."))
    connexion = get_connection(username=utilisateur, password=mot_de_passe, timeout=15)
    try:
        connexion.open()
    except smtplib.SMTPAuthenticationError:
        cache.add(cle, 0, 3600)
        cache.incr(cle)
        raise ValidationError(_("Le serveur de messagerie refuse ce compte ou ce mot de passe. Si la double "
                                "authentification est active, il faut un mot de passe d'application."))
    except (OSError, smtplib.SMTPException) as e:
        log.warning("Contrôle d'une boîte d'envoi impossible : %s", e)
        raise ValidationError(_("Serveur de messagerie injoignable : réessayez dans un instant."))
    finally:
        connexion.close()

"""Connexion des comptes locaux : identifiant ou adresse mail, limitation des essais, lien de
connexion par mail, étape de double authentification.

Principes (docs/connexion-locale.md) :
- aucune page ne dit si une adresse ou un identifiant existe (mêmes réponses, mêmes délais) ;
- liens à usage unique et de courte durée, signés par DJANGO_SECRET_KEY, liés à l'état du compte :
  ils meurent dès que le compte se connecte, change de mot de passe ou d'adresse ;
- ouvrir un lien ne fait rien : il faut cliquer sur un bouton (les antivirus de messagerie
  ouvrent les liens à l'avance) ;
- la double authentification s'applique aussi après un lien de connexion ou un nouveau mot de passe.

Les comptes créés par un fournisseur d'identité (identifiant « ak-… ») ne sont jamais concernés :
leur mot de passe et leur double authentification se gèrent chez le fournisseur.
"""
import hashlib
import random
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.backends import ModelBackend
from django.core import signing
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from .models import DoubleAuthentification, EvenementConnexion

T = EvenementConnexion.Type
SEL_LIEN = "comptes.lien-connexion"
CLE_ATTENTE = "comptes_mfa_attente"
ATTENTE_SECONDES = 5 * 60
ESSAIS_CODE = 5
FENETRE = timedelta(minutes=15)
# Demandes de lien (connexion ou mot de passe) par heure : par adresse saisie et par adresse IP.
DEMANDES_PAR_ADRESSE = 3
DEMANDES_PAR_IP = 10


def adresse_ip(request):
    transmise = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = (transmise.split(",")[0].strip() if transmise else "") or request.META.get("REMOTE_ADDR", "")
    return ip or None


def est_compte_local(user):
    """Compte de l'équipe géré par le PSA lui-même (pas par un fournisseur d'identité)."""
    return bool(user and user.is_active and user.is_staff and not user.username.startswith("ak-"))


def comptes_pour_adresse(email):
    User = get_user_model()
    return [u for u in User.objects.filter(email__iexact=(email or "").strip(), is_active=True, is_staff=True)
            if est_compte_local(u)]


class BackendLocal(ModelBackend):
    """Identifiant ou adresse mail (si un seul compte la porte), puis mot de passe."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if request is not None and getattr(request, "portail", False):
            return None  # le portail client a sa propre connexion
        if username and "@" in username:
            User = get_user_model()
            if not User.objects.filter(username=username).exists():
                porteurs = list(User.objects.filter(email__iexact=username.strip(), is_active=True)
                                .exclude(username__startswith="ak-")[:2])
                if len(porteurs) == 1:
                    username = porteurs[0].get_username()
        return super().authenticate(request, username=username, password=password, **kwargs)


# --- Journal et limitation des essais -------------------------------------------------------------

def journaliser(request, type_, identifiant="", user=None, reussi=False):
    EvenementConnexion.objects.create(type=type_, identifiant=(identifiant or "").strip().lower()[:150],
                                      ip=adresse_ip(request), utilisateur=user, reussi=reussi)
    if random.random() < 0.01:  # ménage de temps en temps : 90 jours gardés
        EvenementConnexion.objects.filter(date__lt=timezone.now() - timedelta(days=90)).delete()


def _echecs(types, **filtre):
    return EvenementConnexion.objects.filter(type__in=types, reussi=False, date__gte=timezone.now() - FENETRE,
                                             **filtre).count()


def connexion_bloquee(request, identifiant):
    """Vrai après trop d'échecs récents sur cet identifiant ou depuis cette adresse IP."""
    identifiant = (identifiant or "").strip().lower()[:150]
    types = (T.MOT_DE_PASSE, T.CODE)
    if identifiant and _echecs(types, identifiant=identifiant) >= settings.PSA_CONNEXION_ESSAIS_COMPTE:
        return True
    ip = adresse_ip(request)
    return bool(ip) and _echecs(types, ip=ip) >= settings.PSA_CONNEXION_ESSAIS_IP


def demande_limitee(request, type_, email):
    """Vrai si trop de liens ont été demandés pour cette adresse ou depuis cette IP (1 heure)."""
    depuis = timezone.now() - timedelta(hours=1)
    recents = EvenementConnexion.objects.filter(type=type_, date__gte=depuis)
    if recents.filter(identifiant=(email or "").strip().lower()[:150]).count() >= DEMANDES_PAR_ADRESSE:
        return True
    ip = adresse_ip(request)
    return bool(ip) and recents.filter(ip=ip).count() >= DEMANDES_PAR_IP


def egaliser_duree(debut, minimum=0.35):
    """Même durée de réponse qu'un mail soit parti ou non (pas d'indice sur l'existence du compte)."""
    reste = minimum - (time.monotonic() - debut)
    if reste > 0:
        time.sleep(reste)


# --- Lien de connexion par mail -------------------------------------------------------------------

def _etat_du_compte(user):
    """Change dès que le compte se connecte, change de mot de passe, d'adresse ou est désactivé."""
    brut = f"{user.pk}|{user.password}|{user.last_login}|{user.email}|{user.is_active}"
    return hashlib.sha256(brut.encode()).hexdigest()[:32]


def jeton_lien(user):
    return signing.dumps({"u": user.pk, "h": _etat_du_compte(user)}, salt=SEL_LIEN)


def lire_jeton_lien(jeton):
    """Le compte si le lien est valable (signé, récent, compte inchangé), sinon None."""
    try:
        donnees = signing.loads(jeton, salt=SEL_LIEN, max_age=settings.PSA_LIEN_CONNEXION_MINUTES * 60)
    except (signing.BadSignature, TypeError, ValueError):
        return None
    user = get_user_model().objects.filter(pk=donnees.get("u")).first()
    if not user or not est_compte_local(user) or donnees.get("h") != _etat_du_compte(user):
        return None
    return user


def envoyer_mail(request, user, sujet, gabarit, contexte):
    """Mail texte + HTML (templates/comptes/mails/<gabarit>.txt|.html) dans la langue de la page."""
    from config.theme import contexte as contexte_theme
    contexte = {**contexte_theme(request), "user": user, **contexte}
    texte = render_to_string(f"comptes/mails/{gabarit}.txt", contexte, request=request)
    html = render_to_string(f"comptes/mails/{gabarit}.html", contexte, request=request)
    mail = EmailMultiAlternatives(sujet, texte, settings.DEFAULT_FROM_EMAIL, [user.email])
    mail.attach_alternative(html, "text/html")
    mail.send(fail_silently=False)


# --- Double authentification ----------------------------------------------------------------------

def mfa_active(user):
    """La double authentification active du compte, ou None."""
    return DoubleAuthentification.objects.filter(utilisateur=user, active=True).first()


def terminer_connexion(request, user, suivant, via):
    """Ouvre la session, ou passe d'abord par l'étape du code si le compte a la double authentification.

    Renvoie l'adresse où aller.
    """
    backend = getattr(user, "backend", None) or settings.AUTHENTICATION_BACKENDS[-1]
    if mfa_active(user):
        request.session[CLE_ATTENTE] = {"u": user.pk, "b": backend, "n": suivant, "t": time.time(),
                                        "e": 0, "via": via}
        return "/connexion/verification/"
    login(request, user, backend=backend)
    return suivant


def attente(request):
    """(compte, données) de la connexion qui attend son code, ou (None, None)."""
    donnees = request.session.get(CLE_ATTENTE)
    if not donnees or time.time() - donnees.get("t", 0) > ATTENTE_SECONDES:
        request.session.pop(CLE_ATTENTE, None)
        return None, None
    user = get_user_model().objects.filter(pk=donnees["u"]).first()
    if not user or not est_compte_local(user):
        request.session.pop(CLE_ATTENTE, None)
        return None, None
    return user, donnees

import logging
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import LoginView, PasswordResetConfirmView
from django.db import connection as base
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_encode
from urllib.parse import urlencode
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from config.version import VERSION

from . import connexion, methodes, totp
from .connexion import T
from .invitations import jeton_mot_de_passe
from .forms import FormulaireAdresse, FormulaireCode, FormulaireConnexion
from .models import AppAuthentification, CleAcces, EvenementConnexion

journal = logging.getLogger(__name__)


def sante(request):
    """Contrôle de santé : l'application répond et la base aussi."""
    try:
        with base.cursor() as c:
            c.execute("SELECT 1")
        return JsonResponse({"etat": "ok", "version": VERSION})
    except Exception:  # noqa: BLE001
        return JsonResponse({"etat": _("base injoignable")}, status=503)


def _par_mail_ouvert():
    if not settings.PSA_CONNEXION_PAR_MAIL:
        raise Http404


def _suivant_sur(request, valeur):
    if valeur and url_has_allowed_host_and_scheme(valeur, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return valeur
    return settings.LOGIN_REDIRECT_URL


# --- Connexion par mot de passe -------------------------------------------------------------------

class Connexion(LoginView):
    template_name = "espace/connexion.html"
    authentication_form = FormulaireConnexion
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), "par_mail": settings.PSA_CONNEXION_PAR_MAIL}

    def form_valid(self, form):
        return redirect(connexion.terminer_connexion(self.request, form.get_user(), self.get_success_url(),
                                                     "mot_de_passe"))


# --- Étape du code (double authentification) ------------------------------------------------------

@never_cache
@sensitive_post_parameters("code")
def verification(request):
    user, attente = connexion.attente(request)
    if user is None:
        messages.info(request, _("Session expirée : reconnectez-vous."))
        return redirect("connexion")
    form = FormulaireCode(request.POST or None)
    erreur = ""
    if request.method == "POST" and form.is_valid():
        if connexion.connexion_bloquee(request, user.get_username()):
            request.session.pop(connexion.CLE_ATTENTE, None)
            messages.error(request, _("Trop d'essais. Réessayez dans 15 minutes."))
            return redirect("connexion")
        resultat = methodes.verifier_code(user, form.cleaned_data["code"])
        if resultat:
            connexion.journaliser(request, T.CODE, user.get_username(), user, reussi=True)
            _ouvrir_apres_verification(request, user, attente)
            if resultat[0] == "secours":
                messages.warning(request, _("Code de secours utilisé : il vous en reste %(n)s. Pensez à en "
                                            "générer de nouveaux dans Sécurité du compte.") % {"n": len(resultat[1])})
            return redirect(_suivant_sur(request, attente.get("n")))
        erreur = _echec_code(request, user, attente)
        if erreur is None:
            return redirect("connexion")
    apps, cles = methodes.de(user)
    return render(request, "comptes/verification.html", {"form": form, "erreur": erreur, "apps": apps, "cles": cles})


def _ouvrir_apres_verification(request, user, attente):
    request.session.pop(connexion.CLE_ATTENTE, None)
    login(request, user, backend=attente["b"])
    methodes.marquer_sensible(request)


def _echec_code(request, user, attente):
    """Compte l'essai raté ; renvoie le message à afficher, ou None si la connexion est abandonnée."""
    connexion.journaliser(request, T.CODE, user.get_username(), user)
    attente["e"] = attente.get("e", 0) + 1
    if attente["e"] >= connexion.ESSAIS_CODE:
        request.session.pop(connexion.CLE_ATTENTE, None)
        messages.error(request, _("Trop de codes incorrects : reconnectez-vous."))
        return None
    request.session[connexion.CLE_ATTENTE] = attente
    return _("Code incorrect ou déjà utilisé.")


@never_cache
def verification_cle_options(request):
    user, _attente = connexion.attente(request)
    if user is None or not methodes.de(user)[1]:
        return JsonResponse({"erreur": _("Session expirée : reconnectez-vous.")}, status=400)
    return HttpResponse(methodes.options_connexion(request, user), content_type="application/json")


@never_cache
@require_POST
def verification_cle(request):
    user, attente = connexion.attente(request)
    if user is None:
        return JsonResponse({"erreur": _("Session expirée : reconnectez-vous."), "suivant": reverse("connexion")},
                            status=400)
    if connexion.connexion_bloquee(request, user.get_username()):
        request.session.pop(connexion.CLE_ATTENTE, None)
        return JsonResponse({"erreur": _("Trop d'essais. Réessayez dans 15 minutes."), "suivant": reverse("connexion")},
                            status=429)
    try:
        methodes.verifier_cle(request, user, methodes.lire_json(request))
    except methodes.CleRefusee:
        erreur = _echec_code(request, user, attente)
        return JsonResponse({"erreur": erreur or _("Trop d'essais : reconnectez-vous."),
                             "suivant": "" if erreur else reverse("connexion")}, status=400)
    connexion.journaliser(request, T.CLE, user.get_username(), user, reussi=True)
    _ouvrir_apres_verification(request, user, attente)
    return JsonResponse({"suivant": _suivant_sur(request, attente.get("n"))})


def _envoyer_sans_trahir(request, user, sujet, gabarit, contexte):
    """Une panne du serveur de mail ne doit pas changer la réponse (sinon elle trahirait qu'un compte
    existe) : l'erreur va au journal du serveur."""
    try:
        connexion.envoyer_mail(request, user, sujet, gabarit, contexte)
    except Exception:  # noqa: BLE001
        journal.exception("Envoi du mail « %s » impossible (compte %s).", gabarit, user.pk)


# --- Mot de passe oublié --------------------------------------------------------------------------

@never_cache
def oubli(request):
    _par_mail_ouvert()
    form = FormulaireAdresse(request.POST or None)
    if request.method == "POST" and form.is_valid():
        debut = time.monotonic()
        email = form.cleaned_data["email"]
        if not connexion.demande_limitee(request, T.OUBLI_DEMANDE, email):
            for user in connexion.comptes_pour_adresse(email):
                lien = request.build_absolute_uri(reverse("mot_de_passe_nouveau", kwargs={
                    "uidb64": urlsafe_base64_encode(force_bytes(user.pk)),
                    "token": default_token_generator.make_token(user)}))
                _envoyer_sans_trahir(request, user, _("Choisir un nouveau mot de passe"), "mot_de_passe_oublie", {
                    "lien": lien, "minutes": settings.PASSWORD_RESET_TIMEOUT // 60})
            connexion.journaliser(request, T.OUBLI_DEMANDE, email, reussi=True)
        connexion.egaliser_duree(debut)
        request.session["comptes_adresse"] = email
        return redirect("mot_de_passe_oublie_envoye")
    return render(request, "comptes/mot_de_passe_oublie.html", {"form": form})


def oubli_envoye(request):
    _par_mail_ouvert()
    return render(request, "comptes/mail_envoye.html", {
        "email": request.session.pop("comptes_adresse", ""), "quoi": "mot_de_passe",
        "minutes": settings.PASSWORD_RESET_TIMEOUT // 60})


class NouveauMotDePasse(PasswordResetConfirmView):
    """Lien reçu par mail. La page ne s'ouvre qu'avec un jeton valable ; Django retire le jeton de
    l'adresse avant d'afficher le formulaire (il ne fuit pas par l'en-tête Referer)."""
    template_name = "comptes/mot_de_passe_nouveau.html"
    post_reset_login = False
    token_generator = jeton_mot_de_passe  # lien « mot de passe oublié » ou lien d'invitation

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        return user if connexion.est_compte_local(user) else None

    def form_valid(self, form):
        reponse = super().form_valid(form)
        user = form.user
        connexion.journaliser(self.request, T.MOT_DE_PASSE_CHANGE, user.get_username(), user, reussi=True)
        _prevenir_changement(self.request, user)
        messages.success(self.request, _("Mot de passe enregistré. Connectez-vous avec le nouveau."))
        return reponse

    def get_success_url(self):
        return reverse("connexion")


def _prevenir_changement(request, user):
    """Mail « votre mot de passe a changé » : le vrai titulaire voit un changement qu'il n'a pas fait."""
    if user.email:
        try:
            connexion.envoyer_mail(request, user, _("Votre mot de passe a été changé"), "mot_de_passe_change",
                                   {"quand": timezone.localtime()})
        except OSError:
            pass


# --- Lien de connexion par mail -------------------------------------------------------------------

@never_cache
def lien_demander(request):
    _par_mail_ouvert()
    form = FormulaireAdresse(request.POST or None)
    if request.method == "POST" and form.is_valid():
        debut = time.monotonic()
        email = form.cleaned_data["email"]
        if not connexion.demande_limitee(request, T.LIEN_DEMANDE, email):
            suivant = _suivant_sur(request, request.POST.get("next"))
            for user in connexion.comptes_pour_adresse(email):
                lien = request.build_absolute_uri(
                    reverse("lien_connexion_ouvrir", args=[connexion.jeton_lien(user)]))
                if suivant != settings.LOGIN_REDIRECT_URL:
                    lien += "?" + urlencode({"next": suivant})
                _envoyer_sans_trahir(request, user, _("Votre lien de connexion"), "lien_connexion", {
                    "lien": lien, "minutes": settings.PSA_LIEN_CONNEXION_MINUTES})
            connexion.journaliser(request, T.LIEN_DEMANDE, email, reussi=True)
        connexion.egaliser_duree(debut)
        request.session["comptes_adresse"] = email
        return redirect("lien_connexion_envoye")
    return render(request, "comptes/lien_demander.html", {"form": form, "next": request.GET.get("next", "")})


def lien_envoye(request):
    _par_mail_ouvert()
    return render(request, "comptes/mail_envoye.html", {
        "email": request.session.pop("comptes_adresse", ""), "quoi": "lien",
        "minutes": settings.PSA_LIEN_CONNEXION_MINUTES})


@never_cache
def lien_ouvrir(request, jeton):
    """Ouvrir le lien ne connecte pas : le bouton (POST) le fait. Les antivirus de messagerie qui
    visitent les liens à l'avance ne consomment donc rien."""
    _par_mail_ouvert()
    user = connexion.lire_jeton_lien(jeton)
    if user is None:
        connexion.journaliser(request, T.LIEN_UTILISE, "")
        return render(request, "comptes/lien_ouvrir.html", {"invalide": True}, status=400)
    suivant = _suivant_sur(request, request.GET.get("next"))
    if request.method == "POST":
        connexion.journaliser(request, T.LIEN_UTILISE, user.get_username(), user, reussi=True)
        user.backend = "comptes.connexion.BackendLocal"
        return redirect(connexion.terminer_connexion(request, user, suivant, "lien"))
    return render(request, "comptes/lien_ouvrir.html", {"compte": user, "next": suivant})


# --- Sécurité du compte (préférences) -------------------------------------------------------------

CLE_SECRET_EN_COURS = "comptes_mfa_secret"
CLE_CODES_A_MONTRER = "comptes_mfa_codes"


def _equipe(vue):
    from django.contrib.auth.decorators import user_passes_test
    return user_passes_test(lambda u: u.is_active and u.is_staff)(vue)


@_equipe
@never_cache
@sensitive_post_parameters()
def securite(request):
    user = request.user
    local = connexion.est_compte_local(user)
    apps, cles = methodes.de(user)
    da = connexion.mfa_active(user)
    contexte = {"local": local, "da": da, "apps": apps, "cles": cles,
                "obligatoire": settings.PSA_MFA_OBLIGATOIRE and local and not da,
                "mfa_imposee": settings.PSA_MFA_OBLIGATOIRE,
                "journal": EvenementConnexion.objects.filter(utilisateur=user)[:8]}
    if not local:
        return render(request, "comptes/securite.html", contexte)
    form_mdp = PasswordChangeForm(user, request.POST if request.POST.get("action") == "mot_de_passe" else None)
    if form_mdp.is_bound and form_mdp.is_valid():
        form_mdp.save()
        update_session_auth_hash(request, user)
        connexion.journaliser(request, T.MOT_DE_PASSE_CHANGE, user.get_username(), user, reussi=True)
        _prevenir_changement(request, user)
        messages.success(request, _("Mot de passe changé. Vos autres sessions sont fermées."))
        return redirect("securite")
    contexte["form_mdp"] = form_mdp
    contexte["mot_de_passe_utilisable"] = user.has_usable_password()
    # Première méthode : pas de confirmation (rien à protéger encore) ; ensuite, mode sensible.
    contexte["sensible"] = not da or methodes.sensible_ok(request)
    codes = request.session.pop(CLE_CODES_A_MONTRER, None)
    if codes:
        contexte["codes"] = codes
    secret = request.session.get(CLE_SECRET_EN_COURS) or totp.nouveau_secret()
    request.session[CLE_SECRET_EN_COURS] = secret
    compte = user.email or user.get_username()
    adresse = totp.uri(secret, compte, contexte_societe(request))
    contexte.update({"qr": totp.qr_svg(adresse), "secret": totp.secret_lisible(secret), "otpauth": adresse,
                     "form_code": FormulaireCode(), "ajout_ouvert": not da or request.GET.get("ajout") == "app"})
    return render(request, "comptes/securite.html", contexte)


def contexte_societe(request):
    from config.theme import contexte
    return f"{contexte(request)['societe']} · Vigie PSA"


def _sensible_refuse(request):
    """Vrai (et message) si l'action demande une confirmation récente qui manque."""
    if connexion.mfa_active(request.user) and not methodes.sensible_ok(request):
        messages.error(request, _("Confirmez d'abord votre mot de passe."))
        return True
    return False


def _montrer_codes(request, clairs):
    if clairs:
        request.session[CLE_CODES_A_MONTRER] = clairs
        return reverse("securite") + "#codes-secours"
    return reverse("securite") + "#double-authentification"


@_equipe
@require_POST
@sensitive_post_parameters("password")
def confirmer(request):
    """Mot de passe saisi de nouveau : ouvre le mode sensible pour 15 minutes."""
    user = request.user
    if not connexion.est_compte_local(user):
        raise Http404
    if connexion.connexion_bloquee(request, user.get_username()):
        messages.error(request, _("Trop d'essais. Réessayez dans 15 minutes."))
    elif user.has_usable_password() and user.check_password(request.POST.get("password", "")):
        methodes.marquer_sensible(request)
        connexion.journaliser(request, T.MOT_DE_PASSE, user.get_username(), user, reussi=True)
    else:
        connexion.journaliser(request, T.MOT_DE_PASSE, user.get_username(), user)
        messages.error(request, _("Mot de passe incorrect."))
    return redirect(reverse("securite") + "#double-authentification")


@_equipe
@require_POST
@sensitive_post_parameters("code")
def mfa_activer(request):
    """Ajoute une application d'authentification (la première, ou une de plus)."""
    user = request.user
    secret = request.session.get(CLE_SECRET_EN_COURS)
    if not connexion.est_compte_local(user) or not secret:
        return redirect("securite")
    if _sensible_refuse(request):
        return redirect(reverse("securite") + "#double-authentification")
    form = FormulaireCode(request.POST)
    pas = totp.verifier(secret, request.POST.get("code", "")) if form.is_valid() else None
    if not pas:
        connexion.journaliser(request, T.CODE, user.get_username(), user)
        messages.error(request, _("Code incorrect : vérifiez l'heure du téléphone et saisissez le code affiché "
                                  "maintenant."))
        return redirect(reverse("securite") + "?ajout=app#ajout-app")
    nom = methodes.nom_propre(request.POST.get("nom"), _("Application d'authentification"))
    AppAuthentification.objects.create(utilisateur=user, nom=nom, secret_chiffre=totp.chiffrer(secret), dernier_pas=pas)
    request.session.pop(CLE_SECRET_EN_COURS, None)
    clairs = methodes.apres_ajout(user)
    connexion.journaliser(request, T.MFA_ACTIVEE, user.get_username(), user, reussi=True)
    messages.success(request, _("« %(nom)s » ajoutée.") % {"nom": nom})
    return redirect(_montrer_codes(request, clairs))


@_equipe
@never_cache
def cle_options(request):
    user = request.user
    if not connexion.est_compte_local(user):
        raise Http404
    if connexion.mfa_active(user) and not methodes.sensible_ok(request):
        return JsonResponse({"erreur": _("Confirmez d'abord votre mot de passe.")}, status=403)
    from config.theme import contexte
    return HttpResponse(methodes.options_ajout(request, user, f"{contexte(request)['societe']} · Vigie PSA"),
                        content_type="application/json")


@_equipe
@require_POST
def cle_ajouter(request):
    user = request.user
    if not connexion.est_compte_local(user):
        raise Http404
    if connexion.mfa_active(user) and not methodes.sensible_ok(request):
        return JsonResponse({"erreur": _("Confirmez d'abord votre mot de passe.")}, status=403)
    donnees = methodes.lire_json(request) or {}
    nom = methodes.nom_propre(donnees.get("nom"), _("Clé d'accès"))
    try:
        methodes.ajouter_cle(request, user, donnees.get("reponse"), nom)
    except methodes.CleRefusee as e:
        message = _("Cette clé est déjà enregistrée.") if str(e) == "deja" else \
            _("La clé n'a pas pu être enregistrée. Réessayez.")
        return JsonResponse({"erreur": message}, status=400)
    clairs = methodes.apres_ajout(user)
    connexion.journaliser(request, T.MFA_ACTIVEE, user.get_username(), user, reussi=True)
    messages.success(request, _("« %(nom)s » ajoutée.") % {"nom": nom})
    return JsonResponse({"suivant": _montrer_codes(request, clairs)})


@_equipe
@require_POST
def methode_retirer(request, type_, pk):
    user = request.user
    if not connexion.est_compte_local(user):
        raise Http404
    if _sensible_refuse(request):
        return redirect(reverse("securite") + "#double-authentification")
    modele = {"app": AppAuthentification, "cle": CleAcces}.get(type_)
    methode = modele.objects.filter(utilisateur=user, pk=pk).first() if modele else None
    if methode is None:
        raise Http404
    if settings.PSA_MFA_OBLIGATOIRE and methodes.nombre(user) <= 1:
        messages.error(request, _("Ajoutez d'abord une autre méthode : la double authentification est obligatoire "
                                  "sur cette installation."))
        return redirect(reverse("securite") + "#double-authentification")
    nom = methode.nom
    methode.delete()
    if methodes.apres_retrait(user):
        connexion.journaliser(request, T.MFA_DESACTIVEE, user.get_username(), user, reussi=True)
        messages.success(request, _("« %(nom)s » retirée. La double authentification est désactivée.") % {"nom": nom})
    else:
        messages.success(request, _("« %(nom)s » retirée.") % {"nom": nom})
    return redirect(reverse("securite") + "#double-authentification")


@_equipe
@require_POST
def methode_renommer(request, type_, pk):
    modele = {"app": AppAuthentification, "cle": CleAcces}.get(type_)
    methode = modele.objects.filter(utilisateur=request.user, pk=pk).first() if modele else None
    if methode is None:
        raise Http404
    methode.nom = methodes.nom_propre(request.POST.get("nom"), methode.nom)
    methode.save(update_fields=["nom"])
    return redirect(reverse("securite") + "#double-authentification")


@_equipe
@require_POST
def mfa_codes(request):
    """Nouveaux codes de secours (les anciens ne valent plus rien)."""
    user = request.user
    da = connexion.mfa_active(user)
    if not da or _sensible_refuse(request):
        return redirect(reverse("securite") + "#double-authentification")
    clairs, empreintes = totp.nouveaux_codes_secours()
    da.codes_secours = empreintes
    da.save(update_fields=["codes_secours"])
    request.session[CLE_CODES_A_MONTRER] = clairs
    return redirect(reverse("securite") + "#codes-secours")

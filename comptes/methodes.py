"""Méthodes de double authentification d'un compte local : plusieurs applications d'authentification
(TOTP) et plusieurs clés d'accès (passkeys, clés FIDO2, via WebAuthn), plus les codes de secours.

Règles :
- le compte a la double authentification dès qu'il a au moins une méthode ; les codes de secours
  sont créés avec la première méthode et montrés une seule fois ;
- retirer la dernière méthode coupe la double authentification (refusé si PSA_MFA_OBLIGATOIRE) ;
- ajouter ou retirer une méthode, ou refaire les codes de secours, demande une connexion récente
  ou le mot de passe saisi de nouveau depuis moins de CONFIRMATION_SECONDES (« mode sensible »).

Les clés d'accès servent ici de second facteur, après le mot de passe ou le lien de connexion.
"""
import base64
import json
import time

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import totp
from .models import AppAuthentification, CleAcces, DoubleAuthentification

CONFIRMATION_SECONDES = 15 * 60
CLE_SENSIBLE = "comptes_sensible_le"
CLE_DEFI_AJOUT = "comptes_cle_defi_ajout"
CLE_DEFI_CONNEXION = "comptes_cle_defi_connexion"
DEFI_SECONDES = 5 * 60


# --- Mode sensible ---------------------------------------------------------------------------------

def marquer_sensible(request):
    request.session[CLE_SENSIBLE] = time.time()


def sensible_ok(request):
    return time.time() - request.session.get(CLE_SENSIBLE, 0) < CONFIRMATION_SECONDES


# --- État du compte --------------------------------------------------------------------------------

def de(user):
    """(applications, clés d'accès) du compte."""
    return (list(AppAuthentification.objects.filter(utilisateur=user)),
            list(CleAcces.objects.filter(utilisateur=user)))


def nombre(user):
    return AppAuthentification.objects.filter(utilisateur=user).count() + CleAcces.objects.filter(utilisateur=user).count()


@transaction.atomic
def apres_ajout(user):
    """Après l'ajout d'une méthode. Renvoie les codes de secours en clair s'ils viennent d'être créés
    (première méthode), sinon None."""
    da, _ = DoubleAuthentification.objects.select_for_update().get_or_create(utilisateur=user)
    if da.active:
        return None
    clairs, empreintes = totp.nouveaux_codes_secours()
    da.active, da.activee_le, da.codes_secours = True, timezone.now(), empreintes
    da.save()
    return clairs


def apres_retrait(user):
    """Après le retrait d'une méthode : plus aucune méthode, plus de double authentification."""
    if not nombre(user):
        DoubleAuthentification.objects.filter(utilisateur=user).delete()
        return True
    return False


def tout_retirer(user):
    """Réinitialisation par un administrateur (téléphone perdu)."""
    with transaction.atomic():
        AppAuthentification.objects.filter(utilisateur=user).delete()
        CleAcces.objects.filter(utilisateur=user).delete()
        DoubleAuthentification.objects.filter(utilisateur=user).delete()


def nom_propre(saisie, defaut):
    return " ".join((saisie or "").split())[:80] or defaut


# --- Codes (applications et codes de secours) ------------------------------------------------------

def verifier_code(user, saisie):
    """Code d'une des applications, ou code de secours. Renvoie ("app", app), ("secours", restants)
    ou None. Met à jour le pas accepté (anti-rejeu) ou retire le code de secours utilisé."""
    for app in AppAuthentification.objects.filter(utilisateur=user):
        pas = totp.verifier(totp.dechiffrer(app.secret_chiffre), saisie, app.dernier_pas)
        if pas:
            app.dernier_pas, app.utilisee_le = pas, timezone.now()
            app.save(update_fields=["dernier_pas", "utilisee_le"])
            return "app", app
    da = DoubleAuthentification.objects.filter(utilisateur=user, active=True).first()
    if da:
        restants = totp.utiliser_code_secours(da.codes_secours, saisie)
        if restants is not None:
            da.codes_secours = restants
            da.save(update_fields=["codes_secours"])
            return "secours", restants
    return None


# --- Clés d'accès (WebAuthn) -----------------------------------------------------------------------

def _b64u(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def _octets(texte):
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def rp_id(request):
    """Domaine auquel la clé est liée : l'adresse du PSA (ou PSA_WEBAUTHN_RP_ID)."""
    return settings.PSA_WEBAUTHN_RP_ID or request.get_host().split(":")[0]


def origine(request):
    return f"{'https' if request.is_secure() else 'http'}://{request.get_host()}"


def _descripteurs(user):
    from webauthn.helpers.structs import AuthenticatorTransport, PublicKeyCredentialDescriptor
    connus = {t.value for t in AuthenticatorTransport}
    return [PublicKeyCredentialDescriptor(id=_octets(c.identifiant),
                                          transports=[AuthenticatorTransport(t) for t in c.transports if t in connus])
            for c in CleAcces.objects.filter(utilisateur=user)]


def options_ajout(request, user, nom_societe):
    """Options JSON pour navigator.credentials.create(), défi gardé en session."""
    from webauthn import generate_registration_options, options_to_json
    from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, ResidentKeyRequirement,
                                          UserVerificationRequirement)
    options = generate_registration_options(
        rp_id=rp_id(request), rp_name=nom_societe,
        user_id=f"vigie-psa-{user.pk}".encode(), user_name=user.email or user.get_username(),
        user_display_name=user.get_full_name() or user.get_username(),
        exclude_credentials=_descripteurs(user),
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.PREFERRED))
    request.session[CLE_DEFI_AJOUT] = {"d": _b64u(options.challenge), "t": time.time()}
    return options_to_json(options)


def _defi(request, cle):
    donnees = request.session.pop(cle, None)
    if not donnees or time.time() - donnees.get("t", 0) > DEFI_SECONDES:
        return None
    return _octets(donnees["d"])


class CleRefusee(ValueError):
    pass


def ajouter_cle(request, user, reponse, nom):
    """Vérifie la réponse du navigateur et enregistre la clé. Lève CleRefusee."""
    from webauthn import verify_registration_response
    from webauthn.helpers.exceptions import InvalidRegistrationResponse
    defi = _defi(request, CLE_DEFI_AJOUT)
    if defi is None:
        raise CleRefusee("defi")
    try:
        verifiee = verify_registration_response(credential=reponse, expected_challenge=defi,
                                                expected_rp_id=rp_id(request), expected_origin=origine(request))
    except (InvalidRegistrationResponse, ValueError, KeyError, TypeError) as e:
        raise CleRefusee(str(e)) from e
    identifiant = _b64u(verifiee.credential_id)
    if CleAcces.objects.filter(identifiant=identifiant).exists():
        raise CleRefusee("deja")
    transports = []
    if isinstance(reponse, dict):
        transports = [t for t in (reponse.get("response") or {}).get("transports") or [] if isinstance(t, str)][:6]
    return CleAcces.objects.create(utilisateur=user, nom=nom, identifiant=identifiant,
                                   cle_publique=verifiee.credential_public_key, compteur=verifiee.sign_count,
                                   transports=transports)


def options_connexion(request, user):
    """Options JSON pour navigator.credentials.get(), limitées aux clés du compte."""
    from webauthn import generate_authentication_options, options_to_json
    options = generate_authentication_options(rp_id=rp_id(request), allow_credentials=_descripteurs(user))
    request.session[CLE_DEFI_CONNEXION] = {"d": _b64u(options.challenge), "t": time.time()}
    return options_to_json(options)


def verifier_cle(request, user, reponse):
    """Vérifie la signature d'une clé du compte. Renvoie la clé, ou lève CleRefusee."""
    from webauthn import verify_authentication_response
    from webauthn.helpers.exceptions import InvalidAuthenticationResponse
    defi = _defi(request, CLE_DEFI_CONNEXION)
    if defi is None or not isinstance(reponse, dict):
        raise CleRefusee("defi")
    cle = CleAcces.objects.filter(utilisateur=user, identifiant=str(reponse.get("id") or "")).first()
    if cle is None:
        raise CleRefusee("inconnue")
    try:
        verifiee = verify_authentication_response(
            credential=reponse, expected_challenge=defi, expected_rp_id=rp_id(request),
            expected_origin=origine(request), credential_public_key=bytes(cle.cle_publique),
            credential_current_sign_count=cle.compteur)
    except (InvalidAuthenticationResponse, ValueError, KeyError, TypeError) as e:
        raise CleRefusee(str(e)) from e
    cle.compteur, cle.utilisee_le = verifiee.new_sign_count, timezone.now()
    cle.save(update_fields=["compteur", "utilisee_le"])
    return cle


def lire_json(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return None

"""Synchronisation Mosyle → PSA : remplace la liste des appareils de chaque client relié.

- Compte de la société : une seule lecture de tous les appareils, répartis par étiquette.
- Compte dédié : une lecture par client, identifiants pris dans son coffre 1Password (cles.py).
Un appareil qui n'est plus remonté par Mosyle disparaît de la fiche. Un échec ne vide rien.
"""
import logging
import time
from datetime import datetime, timezone as tz
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from . import cles
from .api import LIBELLES, ClientMosyle, ErreurMosyle, URL_PAR_DEFAUT
from .models import AppareilMosyle, LienMosyle
from django.utils.translation import gettext as _

log = logging.getLogger(__name__)


# --- Conversion d'un appareil Mosyle --------------------------------------------------

def _etiquettes(valeur):
    if isinstance(valeur, list):
        return [str(v).strip() for v in valeur if str(v).strip()]
    return [t.strip() for t in str(valeur or "").replace(";", ",").split(",") if t.strip()]


def _date(valeur):
    if valeur in (None, "", "0", 0):
        return None
    try:
        return datetime.fromtimestamp(int(float(valeur)), tz=tz.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    try:
        d = datetime.fromisoformat(str(valeur).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else timezone.make_aware(d, tz.utc)


def _go(valeur):
    try:
        return Decimal(str(valeur)).quantize(Decimal("0.1"))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _pourcent(valeur):
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        return None
    v = v * 100 if 0 < v <= 1 else v
    return max(0, min(100, round(v)))


def _vrai(valeur):
    return str(valeur).strip().lower() in ("1", "true", "yes", "oui")


def champs_appareil(a):
    return {
        "numero_serie": str(a.get("serial_number") or "")[:50],
        "nom": str(a.get("device_name") or "")[:200],
        "modele": str(a.get("device_model_name") or a.get("model_name") or a.get("device_model") or "")[:200],
        "systeme": str(a.get("os") or "")[:20],
        "version_systeme": str(a.get("osversion") or "")[:30],
        "utilisateur": str(a.get("username") or "")[:200],
        "utilisateur_email": str(a.get("useremail") or "")[:254] if "@" in str(a.get("useremail") or "") else "",
        "numero_inventaire": str(a.get("asset_tag") or "")[:100],
        "etiquettes": ", ".join(_etiquettes(a.get("tags")))[:500],
        "supervise": _vrai(a.get("is_supervised")),
        "inscription": str(a.get("enrollment_type") or "")[:50],
        "disque_libre_go": _go(a.get("available_disk")),
        "disque_total_go": _go(a.get("total_disk")),
        "batterie": _pourcent(a.get("battery")),
        "dernier_contact": _date(a.get("date_last_beat")),
    }


@transaction.atomic
def enregistrer(client, appareils):
    """Remplace les appareils du client par ceux remontés. Renvoie (créés, mis à jour, retirés)."""
    maintenant = timezone.now()
    gardes, crees, maj = [], 0, 0
    for a in appareils:
        udid = str(a.get("deviceudid") or a.get("serial_number") or "").strip()[:100]
        if not udid or udid in gardes:
            continue
        _, cree = AppareilMosyle.objects.update_or_create(
            client=client, udid=udid, defaults={**champs_appareil(a), "vu_le": maintenant})
        crees, maj = crees + cree, maj + (not cree)
        gardes.append(udid)
    retires, _ = AppareilMosyle.objects.filter(client=client).exclude(udid__in=gardes).delete()
    return crees, maj, retires


def _noter(lien, ok, message):
    lien.derniere_synchro, lien.en_erreur, lien.dernier_resultat = timezone.now(), not ok, message[:300]
    lien.save(update_fields=["derniere_synchro", "en_erreur", "dernier_resultat"])


def _pluriel(n):
    return f"{n} appareil{'s' if n > 1 else ''}"


def _ranger(lien, appareils, journal, origine):
    crees, maj, retires = enregistrer(lien.client, appareils)
    journal.cree(crees)
    journal.maj(maj)
    n = crees + maj
    _noter(lien, True, f"{_pluriel(n)} ({origine}).")
    if retires:
        journal.note(f"{lien.client} : {_pluriel(retires)} retiré{'s' if retires > 1 else ''} (plus dans Mosyle).")


def _echec(lien, journal, message):
    _noter(lien, False, message)
    journal.erreur(f"{lien.client} : {message}")


# --- Points d'entrée (appelés par le connecteur) --------------------------------------------

def synchroniser(connecteur, journal, client=None, client_api=None):
    """Synchronise les clients reliés (ou le seul `client`). client_api : réservé aux tests."""
    liens = LienMosyle.objects.select_related("client")
    if client is not None:
        liens = liens.filter(client=client)
    liens = list(liens)
    if not liens:
        journal.note("Aucun client relié à Mosyle (bouton « Relier à Mosyle » de la fiche client).")
        return
    url = connecteur.reglage("url_api") or URL_PAR_DEFAUT
    partages = [l for l in liens if l.mode == LienMosyle.Mode.ETIQUETTE]
    if partages:
        try:
            api = client_api or ClientMosyle(connecteur.identifiants_zapram())
            tous = api.tous_les_appareils()
        except ErreurMosyle as e:
            for l in partages:
                _echec(l, journal, (_("compte Mosyle de la société : %(e)s") % {"e": e}))
        else:
            for l in partages:
                cle = l.etiquette_effective.lower()
                siens = [a for a in tous if cle and cle in (t.lower() for t in _etiquettes(a.get("tags")))]
                _ranger(l, siens, journal, (_("étiquette « %(etiquette_effective)s »") % {"etiquette_effective": l.etiquette_effective}))
    for l in liens:
        if l.mode != LienMosyle.Mode.DEDIE:
            continue
        try:
            appareils = cles.utiliser(l.client, lambda api: api.tous_les_appareils(), url=url, element=l.element_1password)
        except ErreurMosyle as e:
            _echec(l, journal, str(e))
            continue
        _ranger(l, appareils, journal, _("compte dédié"))
    log.info("Synchronisation Mosyle : %s client(s)", len(liens))


DUREE_TESTS = 30  # secondes : le bouton « Tester » doit répondre avant le délai du serveur web


def tester_connexion(connecteur):
    """Message de réussite, ou ErreurMosyle.

    Avec un compte de la société : c'est lui qui est essayé. Sans (cas d'un prestataire MSP : Mosyle n'a
    pas de jeton commun à tous ses clients), les comptes des clients reliés sont essayés un par un."""
    ids = connecteur.identifiants_zapram()
    if ids.jeton_acces or ids.email or ids.mot_de_passe:
        if not ids.complets():
            raise ErreurMosyle(_("Compte Mosyle de la société incomplet, il manque : %(champs)s. Si chaque client a son "
                                 "propre compte Mosyle, videz aussi l'e-mail et les secrets de cet écran.")
                               % {"champs": ", ".join(str(LIBELLES[c]) for c in ids.manquants())})
        ok, message = ClientMosyle(ids).tester()
        if not ok:
            raise ErreurMosyle(message)
        return message
    return _tester_clients(connecteur.reglage("url_api") or URL_PAR_DEFAUT)


def _tester_clients(url):
    coffres = cles.coffres()  # lève une erreur lisible si 1Password n'est pas branché
    liens = list(LienMosyle.objects.filter(mode=LienMosyle.Mode.DEDIE).select_related("client").order_by("client__nom"))
    if not liens:
        return _("Un compte Mosyle par client : 1Password répond (%(n)s coffres visibles), aucun client relié pour "
                 "l'instant. Testez et reliez chacun dans « Clés API des clients ».") % {"n": len(coffres)}
    debut, essais, echecs = time.monotonic(), 0, []
    for l in liens:
        if essais and time.monotonic() - debut > DUREE_TESTS:
            break
        essais += 1
        cle = cles.tester(l.client, url=url, element=l.element_1password, existants=coffres)
        if cle.test != "ok":
            echecs.append(f"{l.client} ({cle.test_message or cle.precision or cle.get_etat_display()})")
    bilan = _("Comptes Mosyle des clients : %(ok)s sur %(essais)s répondent.") % {"ok": essais - len(echecs), "essais": essais}
    if essais < len(liens):
        bilan += " " + _("%(n)s non essayés, faute de temps.") % {"n": len(liens) - essais}
    if echecs:
        raise ErreurMosyle(bilan + " " + _("En échec : %(liste)s") % {"liste": " ; ".join(echecs)})
    return bilan

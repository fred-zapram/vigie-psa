"""Rendez-vous des bons de commande : cal.diy et l'agenda de l'entreprise.

Deux façons de caler une intervention :

1. Le client choisit son créneau sur cal.diy (CALDIY_URL). Le PSA lui envoie un lien de
   réservation pré-rempli (nom, e-mail, numéro du BC). cal.diy vérifie les
   disponibilités dans les agendas connectés, crée l'événement et prévient le PSA par
   un webhook signé (BOOKING_CREATED, BOOKING_RESCHEDULED, BOOKING_CANCELLED).
2. L'équipe fixe la date avec le client (téléphone…) et la saisit dans le PSA : l'événement
   est écrit dans l'agenda de l'entreprise (Nextcloud, Infomaniak, autre CalDAV, Microsoft 365
   ou Google, choisi dans l'assistant d'installation), partagé au compte de service du PSA.
"""
import hashlib
import hmac
import json
from datetime import datetime, timezone as tz
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _
from langues.services import en_langue_documents


def domaine_uid():
    """Domaine des identifiants (UID) des rendez-vous : AGENDA_UID_DOMAINE, sinon celui de l'adresse
    de l'équipe."""
    return (getattr(settings, "AGENDA_UID_DOMAINE", "")
            or urlsplit(settings.SUPPORT_CRM_URL).hostname or "localhost")


# --- 1. Lien de réservation cal.diy ------------------------------------------

def lien_reservation(bc):
    """Adresse de réservation pré-remplie pour ce bon de commande, ou "" si non réglée."""
    base = (settings.CALDIY_URL or "").rstrip("/")
    page = (settings.CALDIY_TYPE_RDV or "").strip("/")
    if not base or not page:
        return ""
    contact = bc.contact
    nom = (f"{contact.prenom} {contact.nom}".strip() if contact else "") or bc.client.nom
    params = {"name": nom, "notes": (_("Bon de commande %(numero)s · %(objet)s") % {"numero": bc.numero, "objet": bc.objet}).strip(" ·"),
              "metadata[bon_commande]": bc.numero}
    if bc.email_rdv:
        params["email"] = bc.email_rdv
    return f"{base}/{page}?{urlencode(params)}"


def secret_webhook():
    """Collé dans Réglages › Intégrations › Cal.diy, sinon variable CALDIY_WEBHOOK_SECRET ; "" si absent."""
    from integrations.base import ErreurConfiguration
    from integrations.registre import connecteur
    try:
        return connecteur("caldiy").secret("webhook")
    except ErreurConfiguration:
        return ""


def signature_valide(corps, signature):
    """cal.diy signe le corps brut en HMAC-SHA256 (en-tête X-Cal-Signature-256, hexadécimal)."""
    secret = secret_webhook()
    if not secret or not signature:
        return False
    attendu = hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature.strip().lower())


def _date(texte):
    if not texte:
        return None
    try:
        d = datetime.fromisoformat(texte.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if timezone.is_aware(d) else timezone.make_aware(d, tz.utc)


def lire_reservation(donnees):
    """Extrait d'un webhook cal.diy ce qui sert au PSA (dict), ou None si inutilisable."""
    evenement = donnees.get("triggerEvent", "")
    p = donnees.get("payload") or {}
    metadata = p.get("metadata") or {}
    reponses = p.get("responses") or {}
    notes = reponses.get("notes") or {}
    if isinstance(notes, dict):
        notes = notes.get("value", "")
    participants = p.get("attendees") or []
    premier = participants[0] if participants else {}
    lieu = p.get("location") or ""
    infos = {
        "evenement": evenement,
        "uid": p.get("uid") or p.get("bookingId") or "",
        "ancien_uid": p.get("rescheduleUid") or p.get("fromReschedule") or "",
        "debut": _date(p.get("startTime")),
        "fin": _date(p.get("endTime")),
        "lieu": lieu if isinstance(lieu, str) else "",
        "numero": str(metadata.get("bon_commande") or "").strip(),
        "notes": str(notes or ""),
        "email": str(premier.get("email") or ""),
        "nom": str(premier.get("name") or ""),
        "metadata": metadata if isinstance(metadata, dict) else {},
        "type": str(p.get("type") or ""),
        "titre": str(p.get("eventTitle") or p.get("type") or "").strip(),
        "reponses": reponses if isinstance(reponses, dict) else {},
        "organisateur": str((p.get("organizer") or {}).get("email") or "").strip(),
    }
    if not infos["uid"] or not evenement:
        return None
    return infos


# --- 2. Écriture dans l'agenda de l'entreprise -------------------------------------
# Le fournisseur (Nextcloud, Infomaniak, autre CalDAV, Microsoft 365, Google) est celui choisi à
# l'étape « Agenda » de l'assistant d'installation (paquet `agendas`). L'agenda des interventions :
# AGENDA_RDV (chemin ou adresse CalDAV, identifiant d'agenda Graph/Google), à défaut NEXTCLOUD_AGENDA
# pour Nextcloud ; AGENDA_RDV_COMPTE = boîte Microsoft 365 / Google qui le porte.

class AgendaIndisponible(Exception):
    pass


def _fournisseur():
    from agendas import fournisseur
    f = fournisseur()
    return f if f and f.configure() else None


def agenda_rdv():
    """Agenda où s'écrivent les interventions, "" s'il n'est pas réglé."""
    f = _fournisseur()
    if not f:
        return ""
    agenda = (settings.AGENDA_RDV or "").strip()
    if not agenda and f.code == "nextcloud":
        agenda = (settings.NEXTCLOUD_AGENDA or "").strip()
    return agenda


def agenda_configure():
    """Vrai si un rendez-vous peut aller dans un agenda : celui de l'entreprise ou celui d'une personne."""
    if agenda_rdv():
        return True
    f = _fournisseur()
    if not f:
        return False
    from projets.models import AgendaPlanning
    return AgendaPlanning.objects.filter(actif=True, fournisseur__in=("", f.code)).exclude(agenda="").exists()


def nom_agenda():
    """Nom du fournisseur pour les messages (« Nextcloud », « Infomaniak Calendar »…)."""
    f = _fournisseur()
    return str(f.nom) if f else _("l'agenda")


class _Reglage:
    """Ce dont un fournisseur a besoin : l'agenda, et la boîte qui le porte (M365, Google)."""
    def __init__(self, agenda, compte=None):
        self.agenda = agenda
        self.identifiant = (settings.AGENDA_RDV_COMPTE if compte is None else compte or "").strip()
        self.utilisateur = type("Boite", (), {"email": self.identifiant, "username": "", "pk": 0})()


def agenda_personnel(utilisateur):
    """Agenda de la personne (Projets › Planning › Mon agenda) chez le fournisseur actuel, ou None."""
    f = _fournisseur()
    reglage = getattr(utilisateur, "agenda_planning", None) if utilisateur else None
    if f and reglage and reglage.pret and reglage.fournisseur in ("", f.code):
        return reglage
    return None


def cible(utilisateur):
    """(agenda, compte, personnel) : où écrire un rendez-vous dont cette personne est l'intervenant.

    Son propre agenda s'il est réglé, sinon l'agenda de l'entreprise (AGENDA_RDV).
    """
    reglage = agenda_personnel(utilisateur)
    if reglage:
        return reglage.agenda, (reglage.identifiant or utilisateur.email or "").strip(), True
    return agenda_rdv(), (settings.AGENDA_RDV_COMPTE or "").strip(), False


def destination(rdv):
    """Phrase courte pour les messages : « l'agenda de Jean Dupont » ou « l'agenda de l'entreprise »."""
    from espace.forms import nom_utilisateur
    reglage = agenda_personnel(rdv.intervenant) if rdv.intervenant_id else None
    if reglage and (not rdv.agenda_cible or rdv.agenda_cible == reglage.agenda):
        return _("l'agenda de %(nom)s") % {"nom": nom_utilisateur(rdv.intervenant)}
    return _("l'agenda de l'entreprise")


def _echapper(texte):
    return (str(texte).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _utc(d):
    return d.astimezone(tz.utc).strftime("%Y%m%dT%H%M%SZ")


def _plier(ligne):
    """Lignes iCalendar de 75 octets au plus (RFC 5545, 3.1)."""
    morceaux, brut = [], ligne.encode()
    while len(brut) > 75:
        coupe = 75 if not morceaux else 74
        while coupe and (brut[coupe] & 0xC0) == 0x80:  # ne pas couper un caractère UTF-8
            coupe -= 1
        morceaux.append(brut[:coupe].decode())
        brut = brut[coupe:]
    morceaux.append(brut.decode())
    return "\r\n ".join(morceaux)


@en_langue_documents
def evenement(rdv):
    """Le rendez-vous sous forme d'événement neutre (rendu ensuite par le fournisseur)."""
    from agendas import Evenement
    bc = rdv.bon_commande
    resume = (_("Intervention %(nom)s · %(numero)s") % {"nom": bc.client.nom, "numero": bc.numero})
    description = [(_("Bon de commande %(numero)s : %(objet)s") % {"numero": bc.numero, "objet": bc.objet}).rstrip(" :")]
    for l in bc.lignes_sur_place:
        description.append((_("- %(libelle)s × %(quantite)s") % {"libelle": l.libelle, "quantite": l.quantite.normalize()}))
    if bc.contact:
        c = bc.contact
        description.append((_("Contact : %(prenom)s %(nom)s %(valeur)s") % {"prenom": c.prenom, "nom": c.nom, "valeur": c.mobile or c.telephone}).strip())
    visio = rdv.visios.first() if rdv.pk else None
    if visio:
        description.append((_("Visio %(get_outil_display)s : %(lien)s") % {"get_outil_display": visio.get_outil_display(), "lien": visio.lien}))
    url = f"{settings.SUPPORT_CRM_URL.rstrip('/')}/commandes/{bc.pk}/"
    description.append(url)
    return Evenement(rdv.uid, resume, "\n".join(description), rdv.debut, rdv.fin, disponible=False,
                     url=url, lieu=rdv.lieu or "")


def ics(rdv):
    from agendas.fournisseurs import ics as rendre
    return rendre(evenement(rdv), timezone.now())


def ecrire(rdv):
    """Crée ou remplace l'événement dans l'agenda de l'intervenant (ou, à défaut, celui de
    l'entreprise). Lève AgendaIndisponible.

    L'agenda choisi à la première écriture est gardé (rdv.agenda_cible, rdv.agenda_compte) pour que
    les réécritures et l'annulation visent le même ; la référence distante (identifiant Graph/Google,
    UID en CalDAV) est gardée dans rdv.agenda_ref.
    """
    from agendas import AgendaIndisponible as Refus
    if rdv.agenda_cible:
        agenda, compte = rdv.agenda_cible, rdv.agenda_compte
    else:
        agenda, compte, _personnel = cible(rdv.intervenant)
    f = _fournisseur()
    if not (f and agenda):
        raise AgendaIndisponible(_("Ni l'intervenant (Projets › Planning › Mon agenda) ni l'entreprise "
                                   "(assistant d'installation, étape « Agenda », et AGENDA_RDV) n'ont d'agenda réglé."))
    try:
        ref = f.ecrire(_Reglage(agenda, compte), evenement(rdv), rdv.agenda_ref, timezone.now())
    except Refus as e:
        raise AgendaIndisponible((_("%(agenda)s a refusé l'événement : %(e)s") % {"agenda": f.nom, "e": e})) from e
    champs = {"agenda_ref": ref or rdv.agenda_ref, "agenda_cible": agenda, "agenda_compte": compte}
    modifies = [k for k, v in champs.items() if getattr(rdv, k) != v]
    for k in modifies:
        setattr(rdv, k, champs[k])
    if modifies and rdv.pk:
        rdv.save(update_fields=modifies)
    return ref


def effacer(rdv):
    if not rdv.agenda_ok:
        return
    from agendas import AgendaIndisponible as Refus
    agenda = rdv.agenda_cible or agenda_rdv()
    f = _fournisseur()
    if not (f and agenda):
        return
    compte = rdv.agenda_compte if rdv.agenda_cible else None
    try:
        f.effacer(_Reglage(agenda, compte), rdv.agenda_ref or rdv.uid)
    except Refus as e:
        raise AgendaIndisponible((_("%(agenda)s a refusé la suppression : %(e)s") % {"agenda": f.nom, "e": e})) from e


def corps_json(request):
    try:
        return json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None

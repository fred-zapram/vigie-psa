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


def signature_valide(corps, signature):
    """cal.diy signe le corps brut en HMAC-SHA256 (en-tête X-Cal-Signature-256, hexadécimal)."""
    secret = settings.CALDIY_WEBHOOK_SECRET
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
        "notes": notes or "",
        "email": premier.get("email", ""),
        "nom": premier.get("name", ""),
        "metadata": metadata if isinstance(metadata, dict) else {},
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
    return bool(agenda_rdv())


def nom_agenda():
    """Nom du fournisseur pour les messages (« Nextcloud », « Infomaniak Calendar »…)."""
    f = _fournisseur()
    return str(f.nom) if f else _("l'agenda")


class _Reglage:
    """Ce dont un fournisseur a besoin : l'agenda, et la boîte qui le porte (M365, Google)."""
    def __init__(self, agenda):
        self.agenda = agenda
        self.identifiant = (settings.AGENDA_RDV_COMPTE or "").strip()
        self.utilisateur = type("Boite", (), {"email": self.identifiant, "username": "", "pk": 0})()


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
    """Crée ou remplace l'événement dans l'agenda de l'entreprise. Lève AgendaIndisponible.

    La référence distante (identifiant Graph/Google, UID en CalDAV) est gardée dans rdv.agenda_ref.
    """
    from agendas import AgendaIndisponible as Refus
    agenda = agenda_rdv()
    if not agenda:
        raise AgendaIndisponible(_("Agenda de l'entreprise non réglé (assistant d'installation, étape « Agenda », "
                                   "et AGENDA_RDV)."))
    f = _fournisseur()
    try:
        ref = f.ecrire(_Reglage(agenda), evenement(rdv), rdv.agenda_ref, timezone.now())
    except Refus as e:
        raise AgendaIndisponible((_("%(agenda)s a refusé l'événement : %(e)s") % {"agenda": f.nom, "e": e})) from e
    if ref and ref != rdv.agenda_ref:
        rdv.agenda_ref = ref
        if rdv.pk:
            rdv.save(update_fields=["agenda_ref"])
    return ref


def effacer(rdv):
    if not rdv.agenda_ok:
        return
    from agendas import AgendaIndisponible as Refus
    agenda = agenda_rdv()
    if not agenda:
        return
    f = _fournisseur()
    try:
        f.effacer(_Reglage(agenda), rdv.agenda_ref or rdv.uid)
    except Refus as e:
        raise AgendaIndisponible((_("%(agenda)s a refusé la suppression : %(e)s") % {"agenda": f.nom, "e": e})) from e


def corps_json(request):
    try:
        return json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None

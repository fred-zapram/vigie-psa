"""Fournisseurs d'agenda : CalDAV (Nextcloud, Infomaniak, autre), Microsoft 365, Google Agenda.

Contrat d'un fournisseur :
- ``configure()`` : les variables nécessaires sont-elles là ?
- ``prepare_seul`` : vrai si le PSA crée lui-même l'agenda « Planning » de la personne ;
  sinon la personne donne l'adresse d'un agenda qu'elle a partagé au compte du PSA.
- ``preparer(reglage, nom)`` : crée l'agenda (et le partage si besoin), renvoie son identifiant ;
- ``ecrire(reglage, evenement, ref)`` : crée ou remplace l'événement, renvoie sa référence distante ;
- ``effacer(reglage, ref)`` : supprime l'événement (sans erreur s'il n'existe plus).
Les erreurs remontent en AgendaIndisponible.
"""
import base64
import json
import time
from datetime import timedelta
from urllib.parse import quote, urljoin
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils.translation import gettext as _, gettext_lazy

from fichiers.api import ErreurServeurFichiers, JetonEnCache, http, http_json

from . import AgendaIndisponible

INFOMANIAK_CALDAV = "https://sync.infomaniak.com"


# --- iCalendar ----------------------------------------------------------------------------------

def ics(ev, maintenant):
    from commandes.agenda import _echapper, _plier, _utc
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PSA//Planning des projets//FR", "CALSCALE:GREGORIAN",
              "BEGIN:VEVENT", f"UID:{ev.uid}", f"DTSTAMP:{_utc(maintenant)}",
              f"SUMMARY:{_echapper(ev.titre)}", f"DESCRIPTION:{_echapper(ev.description)}"]
    if ev.journee:
        lignes += [f"DTSTART;VALUE=DATE:{ev.debut:%Y%m%d}", f"DTEND;VALUE=DATE:{ev.fin + timedelta(days=1):%Y%m%d}"]
    else:
        lignes += [f"DTSTART:{_utc(ev.debut)}", f"DTEND:{_utc(ev.fin)}"]
    lignes += [f"TRANSP:{'TRANSPARENT' if ev.disponible else 'OPAQUE'}", "STATUS:CONFIRMED"]
    if ev.lieu:
        lignes.append(f"LOCATION:{_echapper(ev.lieu)}")
    if ev.url:
        lignes.append(f"URL:{ev.url}")
    lignes += ["END:VEVENT", "END:VCALENDAR"]
    return ("\r\n".join(_plier(l) for l in lignes) + "\r\n").encode()


class CalDAV:
    """Serveur CalDAV générique : le PSA écrit avec un compte de service dans un agenda que la
    personne lui a partagé en écriture (adresse complète de l'agenda, ou chemin depuis
    AGENDA_CALDAV_URL)."""
    code = "caldav"
    nom = gettext_lazy("serveur CalDAV")
    prepare_seul = False
    libelle_identifiant = ""
    aide_agenda = gettext_lazy("Adresse CalDAV de l'agenda que vous avez partagé en écriture au compte du PSA.")

    def __init__(self):
        self.base = (settings.AGENDA_CALDAV_URL or "").rstrip("/")
        self.utilisateur = settings.AGENDA_CALDAV_UTILISATEUR
        self.mot_de_passe = settings.AGENDA_CALDAV_MOT_DE_PASSE

    def configure(self):
        return bool(self.utilisateur and self.mot_de_passe and (self.base or self.code == "caldav"))

    @property
    def compte_service(self):
        return self.utilisateur

    def url_agenda(self, agenda):
        agenda = (agenda or "").strip()
        if agenda.startswith(("https://", "http://")):
            return agenda.rstrip("/") + "/"
        return urljoin(self.base + "/", agenda.strip("/")) + "/"

    def _appel(self, methode, url, corps=None, type_contenu=None):
        jeton = base64.b64encode(f"{self.utilisateur}:{self.mot_de_passe}".encode()).decode()
        tetes = {"Authorization": f"Basic {jeton}"}
        if type_contenu:
            tetes["Content-Type"] = type_contenu
        try:
            return http(methode, url, corps=corps, entetes=tetes, timeout=15)
        except ErreurServeurFichiers as e:
            raise AgendaIndisponible(str(e)) from e

    def preparer(self, reglage, nom):
        if not reglage.agenda:
            raise AgendaIndisponible(_("Indiquer l'adresse de l'agenda partagé au compte du PSA."))
        return reglage.agenda

    def ecrire(self, reglage, ev, ref, maintenant):
        self._appel("PUT", self.url_agenda(reglage.agenda) + quote(ev.uid) + ".ics", ics(ev, maintenant),
                    "text/calendar; charset=utf-8")
        return ev.uid

    def effacer(self, reglage, ref):
        try:
            self._appel("DELETE", self.url_agenda(reglage.agenda) + quote(ref) + ".ics")
        except AgendaIndisponible as e:
            if "réponse 404" not in str(e):
                raise


class Infomaniak(CalDAV):
    code = "infomaniak"
    nom = "Infomaniak Calendar"
    aide_agenda = gettext_lazy("Adresse CalDAV de l'agenda partagé en écriture au compte du PSA "
                               "(Infomaniak Calendar › agenda › Partager, puis « Synchroniser » pour l'adresse).")

    def __init__(self):
        super().__init__()
        self.base = (settings.AGENDA_CALDAV_URL or INFOMANIAK_CALDAV).rstrip("/")


class Nextcloud(CalDAV):
    """Nextcloud : le compte de service du PSA crée l'agenda « Planning » et le partage en lecture."""
    code = "nextcloud"
    nom = "Nextcloud"
    prepare_seul = True
    libelle_identifiant = gettext_lazy("Identifiant Nextcloud")
    aide_agenda = gettext_lazy("Rempli par le PSA. Ou le nom d'un de vos agendas déjà partagé en écriture au "
                               "compte du PSA (ex. « planning_shared_by_vous »).")

    def __init__(self):
        self.utilisateur = settings.NEXTCLOUD_UTILISATEUR
        self.mot_de_passe = settings.NEXTCLOUD_MOT_DE_PASSE
        racine = (settings.NEXTCLOUD_URL or "").rstrip("/")
        self.base = f"{racine}/remote.php/dav/calendars/{quote(self.utilisateur)}" if racine else ""

    def configure(self):
        return bool(self.base and self.utilisateur and self.mot_de_passe)

    def preparer(self, reglage, nom):
        ident = reglage.identifiant.strip()
        if not ident:
            raise AgendaIndisponible(_("Indiquer l'identifiant Nextcloud de la personne."))
        from django.utils.text import slugify
        u = reglage.utilisateur
        agenda = reglage.agenda or f"psa-planning-{slugify(u.username)[:40] or u.pk}"
        corps = ('<?xml version="1.0" encoding="utf-8"?>'
                 '<c:mkcalendar xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                 f'<d:set><d:prop><d:displayname>{escape(nom)}</d:displayname>'
                 '<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>'
                 '</d:prop></d:set></c:mkcalendar>').encode()
        try:
            self._appel("MKCALENDAR", self.url_agenda(agenda), corps, "application/xml; charset=utf-8")
        except AgendaIndisponible as e:
            if "réponse 405" not in str(e):  # 405 : l'agenda existe déjà
                raise AgendaIndisponible(_("Nextcloud a refusé la création de l'agenda : %(e)s") % {"e": e}) from e
        partage = ('<?xml version="1.0" encoding="utf-8"?>'
                   '<o:share xmlns:d="DAV:" xmlns:o="http://owncloud.org/ns"><o:set>'
                   f'<d:href>principal:principals/users/{escape(ident)}</d:href>'
                   f'<o:summary>{escape(nom)}</o:summary></o:set></o:share>').encode()
        try:
            self._appel("POST", self.url_agenda(agenda), partage, "application/xml; charset=utf-8")
        except AgendaIndisponible as e:
            raise AgendaIndisponible(_("Agenda créé, mais Nextcloud a refusé de le partager à « %(ident)s » : %(e)s")
                                     % {"ident": ident, "e": e}) from e
        return agenda


# --- Microsoft 365 (Graph) ----------------------------------------------------------------------

GRAPH = "https://graph.microsoft.com/v1.0"


class Microsoft365:
    """Application Entra ID (permission d'application Calendars.ReadWrite, consentement administrateur) :
    le PSA crée l'agenda « Planning » dans la boîte de la personne et y écrit."""
    code = "microsoft365"
    nom = "Microsoft 365"
    prepare_seul = True
    libelle_identifiant = gettext_lazy("Adresse Microsoft 365")
    aide_agenda = gettext_lazy("Rempli par le PSA : identifiant de l'agenda « Planning » dans votre boîte.")
    compte_service = ""

    def __init__(self):
        self.locataire = settings.AGENDA_M365_LOCATAIRE
        self.client_id = settings.AGENDA_M365_CLIENT_ID
        self.secret = settings.AGENDA_M365_SECRET
        self.jeton = JetonEnCache(self._renouveler)

    def configure(self):
        return bool(self.locataire and self.client_id and self.secret)

    def _renouveler(self):
        r = http_json("POST", f"https://login.microsoftonline.com/{quote(self.locataire)}/oauth2/v2.0/token",
                      timeout=15, formulaire={"grant_type": "client_credentials", "client_id": self.client_id,
                                              "client_secret": self.secret,
                                              "scope": "https://graph.microsoft.com/.default"})
        return r["access_token"], r.get("expires_in")

    def _appel(self, methode, chemin, corps=None):
        try:
            return http_json(methode, GRAPH + chemin, jeton=self.jeton(), json_corps=corps, timeout=20)
        except ErreurServeurFichiers as e:
            raise AgendaIndisponible(str(e)) from e

    @staticmethod
    def _boite(reglage):
        boite = (reglage.identifiant or reglage.utilisateur.email or "").strip()
        if not boite:
            raise AgendaIndisponible(_("Indiquer l'adresse Microsoft 365 de la personne."))
        return quote(boite)

    def preparer(self, reglage, nom):
        boite = self._boite(reglage)
        if reglage.agenda:
            return reglage.agenda
        return self._appel("POST", f"/users/{boite}/calendars", {"name": nom})["id"]

    @staticmethod
    def corps(ev):
        if ev.journee:
            debut = {"dateTime": f"{ev.debut:%Y-%m-%d}T00:00:00", "timeZone": "UTC"}
            fin = {"dateTime": f"{ev.fin + timedelta(days=1):%Y-%m-%d}T00:00:00", "timeZone": "UTC"}
        else:
            from datetime import timezone as tz
            debut = {"dateTime": ev.debut.astimezone(tz.utc).strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}
            fin = {"dateTime": ev.fin.astimezone(tz.utc).strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}
        corps = {"subject": ev.titre, "body": {"contentType": "text", "content": ev.description},
                 "start": debut, "end": fin, "isAllDay": ev.journee, "showAs": "free" if ev.disponible else "busy",
                 "isReminderOn": False, "transactionId": ev.uid[:250]}
        if ev.lieu:
            corps["location"] = {"displayName": ev.lieu}
        return corps

    def ecrire(self, reglage, ev, ref, maintenant):
        boite = self._boite(reglage)
        corps = self.corps(ev)
        if ref:
            try:
                self._appel("PATCH", f"/users/{boite}/events/{quote(ref)}", {k: v for k, v in corps.items()
                                                                              if k != "transactionId"})
                return ref
            except AgendaIndisponible as e:
                if "réponse 404" not in str(e):
                    raise
        return self._appel("POST", f"/users/{boite}/calendars/{quote(reglage.agenda)}/events", corps)["id"]

    def effacer(self, reglage, ref):
        try:
            self._appel("DELETE", f"/users/{self._boite(reglage)}/events/{quote(ref)}")
        except AgendaIndisponible as e:
            if "réponse 404" not in str(e):
                raise


# --- Google Agenda ------------------------------------------------------------------------------

GOOGLE = "https://www.googleapis.com/calendar/v3"


class Google:
    """Compte de service Google Cloud avec délégation à l'échelle du domaine (portée
    https://www.googleapis.com/auth/calendar) : le PSA agit au nom de la personne, crée son agenda
    « Planning » et y écrit."""
    code = "google"
    nom = "Google Agenda"
    prepare_seul = True
    libelle_identifiant = gettext_lazy("Adresse Google Workspace")
    aide_agenda = gettext_lazy("Rempli par le PSA : identifiant de l'agenda « Planning » de votre compte.")
    compte_service = ""

    def __init__(self):
        self.cle_json = settings.AGENDA_GOOGLE_CLE_JSON
        self._jetons = {}

    def configure(self):
        return bool(self.cle_json)

    def _jeton(self, adresse):
        jeton, fin = self._jetons.get(adresse, (None, 0))
        if jeton and time.monotonic() < fin:
            return jeton
        import jwt  # PyJWT, déjà là pour la connexion OpenID Connect
        try:
            cle = json.loads(self.cle_json)
        except ValueError as e:
            raise AgendaIndisponible(_("AGENDA_GOOGLE_CLE_JSON n'est pas une clé JSON de compte de service.")) from e
        maintenant = int(time.time())
        url = cle.get("token_uri") or "https://oauth2.googleapis.com/token"
        assertion = jwt.encode({"iss": cle["client_email"], "sub": adresse,
                                "scope": "https://www.googleapis.com/auth/calendar", "aud": url,
                                "iat": maintenant, "exp": maintenant + 3600}, cle["private_key"], algorithm="RS256")
        try:
            r = http_json("POST", url, timeout=15, formulaire={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
        except ErreurServeurFichiers as e:
            raise AgendaIndisponible(str(e)) from e
        self._jetons[adresse] = (r["access_token"], time.monotonic() + int(r.get("expires_in") or 3600) - 60)
        return r["access_token"]

    @staticmethod
    def _adresse(reglage):
        adresse = (reglage.identifiant or reglage.utilisateur.email or "").strip()
        if not adresse:
            raise AgendaIndisponible(_("Indiquer l'adresse Google Workspace de la personne."))
        return adresse

    def _appel(self, reglage, methode, chemin, corps=None):
        try:
            return http_json(methode, GOOGLE + chemin, jeton=self._jeton(self._adresse(reglage)), json_corps=corps,
                             timeout=20)
        except ErreurServeurFichiers as e:
            raise AgendaIndisponible(str(e)) from e

    def preparer(self, reglage, nom):
        if reglage.agenda:
            return reglage.agenda
        return self._appel(reglage, "POST", "/calendars", {"summary": nom, "timeZone": settings.TIME_ZONE})["id"]

    @staticmethod
    def corps(ev):
        if ev.journee:
            debut, fin = {"date": f"{ev.debut:%Y-%m-%d}"}, {"date": f"{ev.fin + timedelta(days=1):%Y-%m-%d}"}
        else:
            debut, fin = {"dateTime": ev.debut.isoformat()}, {"dateTime": ev.fin.isoformat()}
        description = f"{ev.description}\n{ev.url}".strip() if ev.url and ev.url not in ev.description else ev.description
        corps = {"summary": ev.titre, "description": description, "start": debut, "end": fin,
                 "transparency": "transparent" if ev.disponible else "opaque", "iCalUID": ev.uid,
                 "reminders": {"useDefault": False}}
        if ev.lieu:
            corps["location"] = ev.lieu
        return corps

    def ecrire(self, reglage, ev, ref, maintenant):
        agenda = quote(reglage.agenda)
        if ref:
            try:
                self._appel(reglage, "PUT", f"/calendars/{agenda}/events/{quote(ref)}", self.corps(ev))
                return ref
            except AgendaIndisponible as e:
                if "réponse 404" not in str(e) and "réponse 410" not in str(e):
                    raise
        return self._appel(reglage, "POST", f"/calendars/{agenda}/events", self.corps(ev))["id"]

    def effacer(self, reglage, ref):
        try:
            self._appel(reglage, "DELETE", f"/calendars/{quote(reglage.agenda)}/events/{quote(ref)}")
        except AgendaIndisponible as e:
            if "réponse 404" not in str(e) and "réponse 410" not in str(e):
                raise


FOURNISSEURS = {c.code: c for c in (Nextcloud, Infomaniak, CalDAV, Microsoft365, Google)}

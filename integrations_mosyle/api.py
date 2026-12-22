"""Client de l'API Mosyle (MDM Apple) : Mosyle Business v1, et Mosyle Manager v2 (écoles).

Fonctionnement de l'API :
- un jeton d'accès (accessToken) est créé dans la console Mosyle (Organization > API Integration) ;
- depuis le 8 février 2024, chaque appel exige aussi un JWT : POST /login avec l'e-mail et le
  mot de passe d'un administrateur Mosyle, le JWT revient dans l'en-tête « Authorization » de la
  réponse et vaut 24 h ;
- toutes les opérations sont des POST JSON ; la liste des appareils est paginée par système
  (mac, ios, tvos, visionos).

Les deux produits n'ont pas la même forme d'appel pour la liste des appareils :
- Business : POST /devices, {"operation": "list", "options": {...}}, jeton en en-tête ;
- Manager : POST /listdevices, {"accessToken": ..., "options": {...}}, jeton dans le corps.
Une colonne inconnue dans « specific_columns » fait échouer tout l'appel (UNKNOWN_COLUMNS) : le client
la retire et recommence.

Le JWT revenant dans un en-tête de réponse, ce client a son propre transport (Connecteur.requete
ne rend que le corps). Rien n'est écrit sur le disque ni dans les journaux : les identifiants viennent
des secrets du connecteur (secrets du serveur) ou du coffre 1Password du client, et ne servent qu'en mémoire.
"""
import json
import re
import time
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from integrations.base import ErreurConnecteur
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

URL_PAR_DEFAUT = "https://businessapi.mosyle.com/v1"
SYSTEMES = ("mac", "ios", "tvos", "visionos")
TAILLE_PAGE = 200
PAGES_MAX = 100  # garde-fou : 20 000 appareils par système
DUREE_JWT = 23 * 3600  # renouvelé un peu avant les 24 h annoncées

# Colonnes demandées : seulement ce que le PSA affiche (pas de localisation ni de code de déverrouillage).
COLONNES = [
    "deviceudid", "serial_number", "device_name", "device_model", "device_model_name", "model_name", "os", "osversion",
    "device_type", "asset_tag", "userid", "username", "useremail", "tags", "date_last_beat",
    "is_supervised", "available_disk", "total_disk", "battery",
]


LIBELLES = {
    "jeton": gettext_lazy("jeton d'accès"),
    "email": gettext_lazy("e-mail de l'administrateur"),
    "mot_de_passe": gettext_lazy("mot de passe de l'administrateur"),
}


class ErreurMosyle(ErreurConnecteur):
    pass


@dataclass(frozen=True)
class Identifiants:
    jeton_acces: str = field(repr=False)
    email: str
    mot_de_passe: str = field(repr=False)
    url: str = URL_PAR_DEFAUT

    def complets(self):
        return not self.manquants()

    def manquants(self):
        """Codes des champs vides (voir LIBELLES)."""
        return [code for code, valeur in (("jeton", self.jeton_acces), ("email", self.email),
                                          ("mot_de_passe", self.mot_de_passe)) if not valeur]


class ClientMosyle:
    def __init__(self, identifiants, delai=20):
        if not identifiants.complets():
            raise ErreurMosyle(_("Identifiants Mosyle incomplets, il manque : %(champs)s.") % {
                "champs": ", ".join(str(LIBELLES[c]) for c in identifiants.manquants())})
        if not identifiants.jeton_acces.isascii() or re.search(r"\s", identifiants.jeton_acces):
            raise ErreurMosyle(_("Jeton d'accès Mosyle mal recopié : il contient un espace, un retour à la ligne "
                                 "ou un caractère accentué."))
        self.ids = identifiants
        self.racine = (identifiants.url or URL_PAR_DEFAUT).rstrip("/")
        self.manager = (urlsplit(self.racine).hostname or "").startswith("managerapi.")
        self.colonnes = list(COLONNES)
        self.delai = delai
        self._jwt = ""
        self._jwt_expire = 0.0

    # --- Transport --------------------------------------------------------------------
    def _post(self, chemin, corps, jwt=None):
        entetes = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Zapram-PSA",
                   "accessToken": self.ids.jeton_acces}
        if jwt:
            entetes["Authorization"] = jwt if jwt.lower().startswith("bearer ") else f"Bearer {jwt}"
        if self.manager:
            corps = {"accessToken": self.ids.jeton_acces, **corps}
        donnees = json.dumps(corps).encode()
        req = Request(f"{self.racine}/{chemin.lstrip('/')}", data=donnees, headers=entetes, method="POST")
        try:
            with urlopen(req, timeout=self.delai) as r:  # noqa: S310 (URL fixée par les réglages)
                brut = r.read()
                return (json.loads(brut) if brut else None), r.headers
        except HTTPError as e:
            detail = self._detail(e)
            if e.code in (401, 403) and jwt:
                raise ErreurMosyle((_("Connexion acceptée, mais Mosyle a refusé la lecture (%(code)s) : droits du rôle de "
                                      "l'administrateur à vérifier.") % {"code": e.code}) + detail) from e
            if e.code in (401, 403):
                raise ErreurMosyle((_("Mosyle a refusé les identifiants (%(code)s) : le jeton et l'administrateur doivent "
                                      "venir du même compte Mosyle. Après cinq refus, Mosyle bloque l'accès une dizaine "
                                      "de minutes.") % {"code": e.code}) + detail) from e
            if e.code == 429:
                raise ErreurMosyle(_("Mosyle limite le nombre d'appels : réessayer dans quelques minutes.")) from e
            raise ErreurMosyle((_("Mosyle a répondu %(code)s.") % {"code": e.code}) + detail) from e
        except (URLError, TimeoutError, OSError) as e:
            raise ErreurMosyle(_("API Mosyle injoignable.")) from e
        except ValueError as e:
            raise ErreurMosyle(_("Réponse de Mosyle illisible.")) from e

    def _detail(self, erreur):
        """Ce que Mosyle dit du refus, court et sans aucun identifiant."""
        try:
            brut = erreur.read(4000).decode(errors="replace")
        except Exception:  # noqa: BLE001 : le code HTTP suffit
            return ""
        try:
            texte = _message_erreur(json.loads(brut))
        except ValueError:
            texte = re.sub(r"<[^>]+>", " ", brut)
        for secret in (self.ids.jeton_acces, self.ids.mot_de_passe, self.ids.email):
            texte = texte.replace(secret, "•••")
        texte = re.sub(r"\s+", " ", texte).strip()[:160]
        return " " + (_("Réponse de Mosyle : %(texte)s") % {"texte": texte}) if texte else ""

    def connexion(self):
        """Obtient le JWT (en-tête Authorization de la réponse à /login)."""
        if self._jwt and time.monotonic() < self._jwt_expire:
            return self._jwt
        reponse, entetes = self._post("login", {"email": self.ids.email, "password": self.ids.mot_de_passe})
        jwt = (entetes.get("Authorization") or "").strip()
        if not jwt:
            raise ErreurMosyle(_message_erreur(reponse) or _("Connexion Mosyle refusée (pas de jeton en retour) : vérifiez que "
                                                             "l'administrateur se connecte par mot de passe seul, sans "
                                                             "code à usage unique ni SSO."))
        self._jwt, self._jwt_expire = jwt, time.monotonic() + DUREE_JWT
        return jwt

    def operation(self, chemin, corps):
        reponse, _ = self._post(chemin, corps, jwt=self.connexion())
        return reponse

    # --- Opérations -------------------------------------------------------------------
    def _lister(self, options):
        if self.manager:
            return self.operation("listdevices", {"options": options})
        return self.operation("devices", {"operation": "list", "options": options})

    def _page(self, systeme, page):
        """Une page d'appareils, sans les colonnes que ce compte Mosyle ne connaît pas."""
        options = {"os": systeme, "page": page, "page_size": TAILLE_PAGE}
        reponse = self._lister({**options, "specific_columns": self.colonnes})
        bloc, statut = _bloc(reponse)
        if statut == "UNKNOWN_COLUMNS":
            inconnues = bloc.get("unknown_columns") or []
            restantes = [c for c in self.colonnes if c not in inconnues]
            if restantes and len(restantes) < len(self.colonnes):
                self.colonnes = restantes
                reponse = self._lister({**options, "specific_columns": restantes})
        return reponse

    def appareils(self, systeme):
        """Tous les appareils d'un système (mac, ios, tvos, visionos), page après page."""
        tous = []
        for page in range(1, PAGES_MAX + 1):
            reponse = self._page(systeme, page)
            bloc, statut = _bloc(reponse)
            if _erreur_element(reponse):
                raise ErreurMosyle(_erreur_element(reponse))
            if statut in ("DEVICES_NOTFOUND", "NO_DEVICES"):
                break
            if statut not in ("", "OK"):
                raise ErreurMosyle(_message_erreur(reponse) or (_("Mosyle : %(statut)s.") % {"statut": statut}))
            lot = bloc.get("devices") or []
            tous.extend(lot)
            total = _entier(bloc.get("rows"))
            taille = _entier(bloc.get("page_size")) or TAILLE_PAGE
            if not lot or len(lot) < taille or (total is not None and page * taille >= total):
                break
        return tous

    def tous_les_appareils(self):
        return [dict(a, os=a.get("os") or systeme) for systeme in SYSTEMES for a in self.appareils(systeme)]

    def tester(self):
        """Connexion + première page des Mac : (ok, message) pour le bouton « Tester »."""
        try:
            self.connexion()
            n = len(self.appareils("mac"))
        except ErreurMosyle as e:
            return False, str(e)
        return True, (ngettext("Connexion Mosyle réussie (%(n)s Mac visible).", "Connexion Mosyle réussie (%(n)s Mac visibles).", n) % {"n": n})


def _bloc(reponse):
    """(bloc de données, statut) que la réponse soit {"response": {...}} ou {"response": [{...}]}."""
    if not isinstance(reponse, dict):
        return {}, ""
    bloc = reponse.get("response")
    if isinstance(bloc, list):
        bloc = bloc[0] if bloc else {}
    if not isinstance(bloc, dict):
        bloc = {}
    statut = str(bloc.get("status") or "").upper()
    if not statut and str(reponse.get("status") or "OK").upper() != "OK":
        statut = str(reponse.get("status")).upper()
    return bloc, statut


def _erreur_element(reponse):
    """Mosyle peut répondre status « OK » avec des éléments en erreur (ex. INVALID_DATA)."""
    if not isinstance(reponse, dict):
        return ""
    for e in reponse.get("elements") or []:
        if isinstance(e, dict) and str(e.get("status", "")).upper() not in ("", "OK"):
            return (_("Mosyle : %(valeur)s.") % {"valeur": e.get('info') or e.get('status')})
    return ""


def _message_erreur(reponse):
    if not isinstance(reponse, dict):
        return ""
    if _erreur_element(reponse):
        return _erreur_element(reponse)
    bloc, _ = _bloc(reponse)
    return str(bloc.get("info") or reponse.get("message") or reponse.get("error") or "")


def _entier(v):
    try:
        return int(str(v).strip().strip("'\""))
    except (TypeError, ValueError):
        return None

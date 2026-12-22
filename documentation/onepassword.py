"""Lecture des secrets clients dans 1Password, par un serveur 1Password Connect.

Le serveur Connect tourne sur le Proxmox (réseau interne). Son jeton d'accès,
en lecture seule et limité aux coffres des clients (« <code> - <nom> »), est donné par la variable
ONEPASSWORD_CONNECT_JETON (variable d'environnement secrète).
Les valeurs ne sont jamais enregistrées par le CRM : lues à la demande, puis oubliées.

Si le connecteur « 1Password » est actif avec « Lire les secrets par le compte de service »,
les mêmes fonctions passent par le compte de service (integrations_onepassword.lecture) :
il voit tout de suite les coffres qu'il crée, sans nouveau jeton Connect.
"""
import json
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils.translation import gettext as _


class ErreurConnect(Exception):
    pass


@dataclass
class Element:
    id: str
    cle: str
    categorie: str
    url: str
    coffre_id: str


@dataclass(frozen=True)
class ChampElement:
    """Un champ d'un élément. `id` ne change jamais (« username », « credential »…) ; `libelle` est le
    nom affiché, traduit ou choisi par la personne. La valeur ne sort pas dans un journal (repr)."""
    id: str
    libelle: str
    masque: bool
    valeur: str = field(repr=False)


def _compte_de_service():
    """(module de lecture, jeton) si le compte de service remplace Connect, sinon None."""
    try:
        from integrations.registre import actif as connecteur_actif
        c = connecteur_actif("onepassword")
        if c is None or not c.reglage("lecture_secrets") or not c.secret_present("jeton"):
            return None
        from integrations_onepassword import lecture
        return lecture, c.secret("jeton")
    except ImportError:
        return None
    except Exception:  # noqa: BLE001 : base indisponible (migrations, tests sans base…)
        return None


def actif():
    if _compte_de_service():
        return True
    return bool(settings.ONEPASSWORD_CONNECT_URL and settings.ONEPASSWORD_CONNECT_JETON)


def _api(chemin):
    req = Request(settings.ONEPASSWORD_CONNECT_URL.rstrip("/") + chemin,
                  headers={"Authorization": f"Bearer {settings.ONEPASSWORD_CONNECT_JETON}",
                           "Accept": "application/json"})
    try:
        with urlopen(req, timeout=10) as r:  # noqa: S310 (URL fixée par les réglages)
            return json.loads(r.read() or b"null")
    except HTTPError as e:
        if e.code in (401, 403):
            raise ErreurConnect(_("Jeton 1Password Connect refusé.")) from e
        raise ErreurConnect((_("1Password Connect a répondu %(code)s.") % {"code": e.code})) from e
    except (URLError, TimeoutError, OSError) as e:
        raise ErreurConnect(_("Serveur 1Password Connect injoignable.")) from e


def coffre_id(nom):
    """L'identifiant du coffre nommé `nom`. Pour un nom « <code> - <nom du client> », un coffre
    qui commence par « <code> - » convient aussi : renommer le client ne casse pas le lien."""
    cs = _compte_de_service()
    if cs:
        return cs[0].coffre_id(cs[1], nom)
    filtre = quote(f'name eq "{nom}"')
    coffres = _api(f"/v1/vaults?filter={filtre}") or []
    if not coffres and " - " in nom:
        prefixe = nom.split(" - ", 1)[0] + " - "
        coffres = [c for c in (_api("/v1/vaults") or []) if str(c.get("name", "")).startswith(prefixe)]
    if not coffres:
        raise ErreurConnect((_("Coffre 1Password « %(nom)s » introuvable ou non autorisé pour ce jeton.") % {"nom": nom}))
    return coffres[0]["id"]


def elements(nom_coffre):
    """Les éléments du coffre (titre = clé citée dans la documentation), sans leurs valeurs."""
    cs = _compte_de_service()
    if cs:
        return cs[0].elements(cs[1], nom_coffre)
    vid = coffre_id(nom_coffre)
    return [Element(id=e["id"], cle=e.get("title", ""), categorie=e.get("category", ""),
                    url=((e.get("urls") or [{}])[0] or {}).get("href", ""), coffre_id=vid)
            for e in (_api(f"/v1/vaults/{vid}/items") or [])]


def valeur(coffre_id_, element_id):
    """La valeur secrète d'un élément : champ mot de passe, sinon premier champ masqué."""
    cs = _compte_de_service()
    if cs:
        return cs[0].valeur(cs[1], coffre_id_, element_id)
    champs = (_api(f"/v1/vaults/{coffre_id_}/items/{element_id}") or {}).get("fields") or []
    for test in (lambda c: c.get("purpose") == "PASSWORD", lambda c: c.get("type") == "CONCEALED"):
        for c in champs:
            if test(c) and c.get("value") is not None:
                return str(c["value"])
    return ""


def champs(nom_coffre, titre):
    """Les champs d'un élément nommé {libellé ou rôle: valeur}, pour les identifiants d'API
    d'un client (ex. élément « Mosyle API »). Lus à la demande, jamais enregistrés."""
    cs = _compte_de_service()
    if cs:
        return cs[0].champs(cs[1], nom_coffre, titre)
    filtre = quote(f'title eq "{titre}"')
    vid = coffre_id(nom_coffre)
    trouves = _api(f"/v1/vaults/{vid}/items?filter={filtre}") or []
    if not trouves:
        raise ErreurConnect((_("Élément « %(titre)s » introuvable dans le coffre « %(nom_coffre)s ».") % {"titre": titre, "nom_coffre": nom_coffre}))
    resultat = {}
    for c in (_api(f"/v1/vaults/{vid}/items/{trouves[0]['id']}") or {}).get("fields") or []:
        if c.get("value") is None:
            continue
        for cle in (c.get("label"), (c.get("purpose") or "").lower(), c.get("id")):
            if cle:
                resultat.setdefault(str(cle).strip().lower(), str(c["value"]))
    return resultat


# --- Parcours de plusieurs coffres (ex. la clé Mosyle de chaque client) ------------------------
# Les identifiants sont passés d'un appel à l'autre : la liste des coffres n'est lue qu'une fois.

def coffres():
    """[(id, nom)] des coffres visibles."""
    cs = _compte_de_service()
    if cs:
        return cs[0].coffres(cs[1])
    return [(c["id"], c.get("name", "")) for c in (_api("/v1/vaults") or [])]


def titres(coffre_id_):
    """[(id, titre)] des éléments d'un coffre."""
    cs = _compte_de_service()
    if cs:
        return cs[0].titres(cs[1], coffre_id_)
    return [(e["id"], e.get("title", "")) for e in (_api(f"/v1/vaults/{coffre_id_}/items") or [])]


def champs_element(coffre_id_, element_id):
    """Les champs remplis d'un élément (ChampElement), dans l'ordre de 1Password."""
    cs = _compte_de_service()
    if cs:
        return cs[0].champs_element(cs[1], coffre_id_, element_id)
    return [ChampElement(id=str(c.get("id") or ""), libelle=str(c.get("label") or ""),
                         masque=c.get("type") == "CONCEALED" or c.get("purpose") == "PASSWORD", valeur=str(c["value"]))
            for c in ((_api(f"/v1/vaults/{coffre_id_}/items/{element_id}") or {}).get("fields") or [])
            if c.get("value") not in (None, "")]

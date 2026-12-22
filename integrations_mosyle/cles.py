"""Clé d'API Mosyle de chaque client, lue dans son coffre 1Password.

Un prestataire (MSP) n'a pas de jeton commun : chaque client a son compte Mosyle, avec son jeton et son
administrateur. Où les ranger :

    coffre « <code client> - <nom> »  ›  élément « API - Mosyle - <nom> »

Le nom du client est dans le titre pour s'y retrouver dans une recherche 1Password sur tous les coffres.

Mosyle demande trois valeurs. Le modèle « Identifiant API » de 1Password n'a pas de champ pour le mot de
passe et ne laisse pas renommer ses champs. La lecture ne dépend donc pas des noms seuls :

1. un champ au nom parlant est pris tel quel (« accessToken », « jeton », « mot de passe »…) ;
2. sinon, le champ standard « credential », reconnu par son identifiant interne (le même dans toutes les
   langues), est le jeton ;
3. le dernier champ masqué, s'il n'en reste qu'un, est la valeur encore manquante ;
4. l'e-mail est le nom d'utilisateur s'il ressemble à une adresse, sinon le seul champ qui en contient une.

En cas de doute (deux champs masqués aux noms inconnus), rien n'est deviné : la clé est « incomplète ».
Aucune valeur n'est enregistrée ; CleMosyle ne garde que l'état.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from django.utils import timezone
from django.utils.translation import gettext as _

from documentation import onepassword
from documentation.models import nom_coffre
from integrations.models import LienExterne

from .api import URL_PAR_DEFAUT, ClientMosyle, ErreurMosyle, Identifiants
from .models import CleMosyle

TITRE = "API - Mosyle"  # suivi du nom du client ; accepté seul aussi
ANCIEN_TITRE = "Mosyle API"  # d'avant la nomenclature : encore reconnu

NOMS_JETON = {"accesstoken", "token", "apitoken", "jeton", "jetondacces", "jetonapi", "jetonmosyle", "cleapi", "apikey"}
NOMS_MOT_DE_PASSE = {"password", "motdepasse", "mdp", "motdepasseadmin", "motdepasseadministrateur", "adminpassword"}
NOMS_EMAIL = {"username", "nomdutilisateur", "utilisateur", "email", "mail", "adresseemail", "identifiant",
              "administrateur", "emailadministrateur", "emaildeladministrateur"}
JETON_STANDARD = "credential"
ADRESSES = {"businessapi.mosyle.com": "/v1", "managerapi.mosyle.com": "/v2"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class Lecture:
    etat: str
    coffre: str = ""
    element: str = ""
    manquants: list = field(default_factory=list)
    precision: str = ""
    identifiants: Identifiants | None = field(default=None, repr=False)


def _nu(texte):
    """« Mot de passe » et « mot_de_passe » → motdepasse."""
    t = unicodedata.normalize("NFD", str(texte)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", t)


def identifiants(champs, url_defaut=URL_PAR_DEFAUT):
    """Identifiants Mosyle tirés des champs d'un élément 1Password (règles en tête de module)."""
    def nomme(c, noms):
        return _nu(c.libelle) in noms or _nu(c.id) in noms

    champs = [c for c in champs if c.valeur.strip()]
    jeton = next((c for c in champs if nomme(c, NOMS_JETON)), None)
    mdp = next((c for c in champs if c is not jeton and nomme(c, NOMS_MOT_DE_PASSE)), None)
    reste = [c for c in champs if c.masque and c is not jeton and c is not mdp]
    if jeton is None:
        jeton = next((c for c in reste if c.id == JETON_STANDARD), None) or (reste[0] if len(reste) == 1 else None)
        reste = [c for c in reste if c is not jeton]
    if mdp is None and len(reste) == 1:
        mdp = reste[0]

    ouverts = [c for c in champs if not c.masque and EMAIL.match(c.valeur.strip())]
    email = next((c for c in ouverts if nomme(c, NOMS_EMAIL)), None) or (ouverts[0] if len(ouverts) == 1 else None)

    url = url_defaut
    for c in champs:
        if c.masque:
            continue
        texte = c.valeur.strip()
        hote = (urlsplit(texte if "//" in texte else f"//{texte}").hostname or "").lower()
        if hote in ADRESSES:  # jamais une autre adresse : le jeton y serait envoyé
            url = f"https://{hote}{ADRESSES[hote]}"
            break
    return Identifiants(jeton_acces=jeton.valeur.strip() if jeton else "", email=email.valeur.strip() if email else "",
                        mot_de_passe=mdp.valeur.strip() if mdp else "", url=url)


# --- Trouver le coffre et l'élément ----------------------------------------------------------

def coffres():
    """[(id, nom)] des coffres visibles, ou ErreurMosyle."""
    if not onepassword.actif():
        raise ErreurMosyle(_("1Password n'est pas branché au PSA : les clés Mosyle des clients sont illisibles. Activez "
                             "l'intégration 1Password avec « Lire les secrets par le compte de service »."))
    try:
        return onepassword.coffres()
    except onepassword.ErreurConnect as e:
        raise ErreurMosyle(str(e)) from e


def nom_du_coffre(client):
    documentation = getattr(client, "documentation", None)
    return documentation.coffre if documentation else nom_coffre(client)


def titre_attendu(client):
    """« API - Mosyle - Menuiserie Duval », avec le nom tel qu'il est dans le nom du coffre."""
    nom = nom_coffre(client)
    if client.code_client:
        nom = nom.removeprefix(client.code_client).removeprefix(" - ")
    return f"{TITRE} - {nom}" if nom else TITRE


def _coffre(client, existants):
    """(id, nom) : coffre rattaché par le connecteur 1Password, sinon nom exact, sinon code client en préfixe."""
    par_id = dict(existants)
    lien = LienExterne.objects.filter(integration="onepassword", genre="coffre", client=client).first()
    if lien and lien.id_externe in par_id:
        return lien.id_externe, par_id[lien.id_externe]
    nom = nom_du_coffre(client)
    for vid, titre in existants:
        if titre == nom:
            return vid, titre
    if client.code_client:
        for vid, titre in existants:
            if titre == client.code_client or str(titre).startswith(f"{client.code_client} - "):
                return vid, titre
    return None


def _candidats(titres, element, attendu):
    """Éléments qui peuvent porter la clé : le titre choisi, sinon la nomenclature, sinon un titre proche."""
    choisi = (element or "").strip()
    if choisi and choisi not in (attendu, TITRE, ANCIEN_TITRE):
        return [t for t in titres if t[1] == choisi]
    for voulu in (attendu, TITRE, ANCIEN_TITRE):
        exacts = [t for t in titres if _nu(t[1]) == _nu(voulu)]
        if exacts:
            return exacts
    return [t for t in titres if {"mosyle", "api"} <= set(re.findall(r"[a-z0-9]+", str(t[1]).lower()))]


def lire(client, element="", url=URL_PAR_DEFAUT, existants=None):
    """Cherche la clé d'un client. Une panne de 1Password donne l'état « illisible », jamais une exception."""
    Etat = CleMosyle.Etat
    attendu = nom_du_coffre(client)
    titre = (element or "").strip() or titre_attendu(client)
    try:
        trouve = _coffre(client, coffres() if existants is None else existants)
        if trouve is None:
            return Lecture(Etat.SANS_COFFRE, attendu, titre)
        vid, nom = trouve
        candidats = _candidats(onepassword.titres(vid), element, titre_attendu(client))
        if not candidats:
            return Lecture(Etat.ABSENTE, nom, titre)
        if len(candidats) > 1:
            return Lecture(Etat.INCOMPLETE, nom, titre, precision=_("Plusieurs éléments possibles : %(titres)s. Gardez-en un seul.")
                           % {"titres": ", ".join(f"« {t} »" for _id, t in candidats)})
        eid, titre = candidats[0]
        ids = identifiants(onepassword.champs_element(vid, eid), url)
    except (onepassword.ErreurConnect, ErreurMosyle) as e:
        return Lecture(Etat.ILLISIBLE, attendu, titre, precision=str(e))
    if ids.complets():
        return Lecture(Etat.PRETE, nom, titre, identifiants=ids)
    return Lecture(Etat.INCOMPLETE, nom, titre, manquants=ids.manquants())


# --- État gardé en base ----------------------------------------------------------------------

def _garder(client, lecture, **test):
    valeurs = {"etat": lecture.etat, "coffre": lecture.coffre[:200], "element": lecture.element[:200],
               "manquants": lecture.manquants, "precision": lecture.precision[:300], "lue_le": timezone.now(), **test}
    if lecture.etat not in (CleMosyle.Etat.PRETE, CleMosyle.Etat.ILLISIBLE):
        valeurs.update(test="", test_message="", teste_le=None)  # l'ancien test ne vaut plus rien
    return CleMosyle.objects.update_or_create(client=client, defaults=valeurs)[0]


def relire(client, element="", existants=None):
    """Relit la clé dans 1Password sans appeler Mosyle."""
    return _garder(client, lire(client, element, existants=existants))


def _message(lecture):
    if lecture.precision:
        return lecture.precision
    if lecture.etat == CleMosyle.Etat.SANS_COFFRE:
        return _("Coffre 1Password « %(nom)s » introuvable ou non autorisé pour ce jeton.") % {"nom": lecture.coffre}
    if lecture.etat == CleMosyle.Etat.ABSENTE:
        return _("Élément « %(titre)s » introuvable dans le coffre « %(nom_coffre)s ».") % {
            "titre": lecture.element, "nom_coffre": lecture.coffre}
    from .api import LIBELLES
    return _("Clé Mosyle incomplète dans 1Password, il manque : %(champs)s.") % {
        "champs": ", ".join(str(LIBELLES[c]) for c in lecture.manquants)}


def utiliser(client, action, url=URL_PAR_DEFAUT, element="", existants=None):
    """Lit la clé, exécute action(ClientMosyle) et garde le résultat. Lève ErreurMosyle en cas d'échec."""
    lecture = lire(client, element, url, existants)
    if lecture.identifiants is None:
        _garder(client, lecture)
        raise ErreurMosyle(_message(lecture))
    try:
        resultat = action(ClientMosyle(lecture.identifiants))
    except ErreurMosyle as e:
        _garder(client, lecture, test="erreur", test_message=str(e)[:500], teste_le=timezone.now())
        raise
    _garder(client, lecture, test="ok", test_message="", teste_le=timezone.now())
    return resultat


def tester(client, url=URL_PAR_DEFAUT, element="", existants=None):
    """Essaie la clé auprès de Mosyle et rend l'état gardé (CleMosyle)."""
    def essayer(api):
        ok, message = api.tester()
        if not ok:
            raise ErreurMosyle(message)
        return message
    try:
        message = utiliser(client, essayer, url, element, existants)
    except ErreurMosyle:
        return CleMosyle.objects.get(client=client)
    CleMosyle.objects.filter(client=client).update(test_message=message[:500])
    return CleMosyle.objects.get(client=client)


# --- Tous les clients ------------------------------------------------------------------------

def clients_suivis():
    """Les clients (hors prospects et anciens), plus ceux déjà reliés à Mosyle."""
    from django.db.models import Q

    from clients.models import Client
    return (Client.objects.filter(Q(statut=Client.Statut.CLIENT) | Q(lien_mosyle__isnull=False))
            .select_related("lien_mosyle", "cle_mosyle", "documentation").order_by("nom"))


def relire_tout(journal):
    """Relit la clé de chaque client dans 1Password (synchro « Clés des clients »). Mosyle n'est pas appelé."""
    existants = coffres()
    pannes = 0
    for client in clients_suivis():
        lien = getattr(client, "lien_mosyle", None)
        cle = relire(client, lien.element_1password if lien else "", existants)
        if cle.etat != CleMosyle.Etat.ILLISIBLE:
            pannes = 0
            journal.maj()
            continue
        pannes += 1
        journal.erreur(f"{client} : {cle.precision}")
        if pannes == 3:  # quota atteint ou 1Password en panne : inutile d'insister
            raise ErreurMosyle(_("Lecture arrêtée après trois échecs de suite : %(message)s") % {"message": cle.precision})

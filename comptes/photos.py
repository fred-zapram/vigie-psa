"""Photos de profil des comptes de l'équipe : envoi par la personne, ou reprise du fournisseur d'identité.

Toute image est relue par Pillow puis réencodée en petit carré WebP : on ne sert jamais le fichier
reçu tel quel (pas de SVG, pas de données cachées, poids maîtrisé). Une photo du fournisseur qui
n'est qu'un dessin d'initiales (SVG généré par Authentik) est ignorée : le PSA dessine les siennes.
"""
import base64
import binascii
import hashlib
import io
import logging
import urllib.error
import urllib.parse
import urllib.request
import warnings

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

journal = logging.getLogger(__name__)

COTE = 256  # pixels
POIDS_MAX = 5 * 1024 * 1024  # octets lus au plus (envoi ou téléchargement)
PIXELS_MAX = 40_000_000  # au-delà : image refusée (bombe de décompression)
TYPES_ACCEPTES = ("image/png", "image/jpeg", "image/webp", "image/gif")
CACHE_SECONDES = 60


class PhotoRefusee(ValueError):
    """Fichier illisible, trop lourd ou d'un format refusé."""


def normaliser(donnees):
    """Octets d'une image quelconque → (octets WebP carrés de COTE pixels, type MIME)."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not donnees or len(donnees) > POIDS_MAX:
        raise PhotoRefusee("taille")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(donnees)) as image:
                if image.format not in ("PNG", "JPEG", "WEBP", "GIF", "MPO"):
                    raise PhotoRefusee("format")
                if image.width * image.height > PIXELS_MAX:
                    raise PhotoRefusee("taille")
                image.seek(0)
                image = ImageOps.exif_transpose(image)
                image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
                image = ImageOps.fit(image, (COTE, COTE), method=Image.Resampling.LANCZOS)
                sortie = io.BytesIO()
                image.save(sortie, "WEBP", quality=85, method=4)
    except PhotoRefusee:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as e:
        raise PhotoRefusee("format") from e
    return sortie.getvalue(), "image/webp"


# --- Lecture d'une photo annoncée par le fournisseur d'identité ----------------------------------

def _depuis_data(adresse):
    """« data:image/png;base64,… » → octets, ou None (SVG d'initiales, type inconnu)."""
    entete, _, contenu = adresse.partition(",")
    type_mime = entete[5:].split(";")[0].strip().lower()
    if type_mime not in TYPES_ACCEPTES or ";base64" not in entete:
        return None
    try:
        return base64.b64decode(contenu, validate=False)[:POIDS_MAX + 1]
    except (binascii.Error, ValueError):
        return None


def _absolue(adresse):
    """Adresse relative (« /media/… » chez Authentik) → adresse complète chez le fournisseur."""
    if adresse.startswith("/") and not adresse.startswith("//"):
        racine = settings.OIDC_OP_AUTHORIZATION_ENDPOINT
        decoupe = urllib.parse.urlsplit(racine)
        if decoupe.scheme and decoupe.netloc:
            return f"{decoupe.scheme}://{decoupe.netloc}{adresse}"
    return adresse


def _telecharger(adresse):
    if urllib.parse.urlsplit(adresse).scheme != "https":
        return None
    requete = urllib.request.Request(adresse, headers={"Accept": "image/*", "User-Agent": "Vigie-PSA"})
    try:
        with urllib.request.urlopen(requete, timeout=8) as reponse:
            if reponse.headers.get_content_type() not in TYPES_ACCEPTES:
                return None
            return reponse.read(POIDS_MAX + 1)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        journal.info("Photo du fournisseur illisible (%s) : %s", adresse[:120], e)
        return None


def origine(adresse):
    """Ce qu'on retient de l'adresse du fournisseur pour savoir si elle a changé (500 caractères au plus)."""
    if adresse.startswith("data:"):
        return "data:" + hashlib.sha256(adresse.encode()).hexdigest()
    return adresse[:500]


def lire(adresse):
    """Adresse annoncée par le fournisseur (https ou data:) → octets d'image, ou None."""
    adresse = (adresse or "").strip()
    if not adresse:
        return None
    if adresse.startswith("data:"):
        return _depuis_data(adresse)
    return _telecharger(_absolue(adresse))


# --- Enregistrement ----------------------------------------------------------------------------

def profil_de(user):
    from .models import Profil
    return Profil.objects.get_or_create(utilisateur=user)[0]


def _poser(profil, octets, type_mime, source):
    profil.photo, profil.photo_type, profil.photo_source = octets, type_mime, source
    profil.photo_le = timezone.now()
    profil.save()
    cache.delete(_cle(profil.utilisateur_id))


def enregistrer_perso(user, donnees):
    """Photo envoyée par la personne : elle ne suit plus celle du fournisseur."""
    octets, type_mime = normaliser(donnees)
    profil = profil_de(user)
    profil.suivre_idp = False
    _poser(profil, octets, type_mime, profil.Source.PERSO)


def retirer(user):
    """Plus de photo (les initiales reviennent) ; la photo du fournisseur n'est plus reprise."""
    profil = profil_de(user)
    profil.suivre_idp = False
    profil.photo_idp_origine = ""
    _poser(profil, None, "", profil.Source.AUCUNE)


def suivre_fournisseur(user, adresse=None):
    """La personne demande à reprendre la photo du fournisseur. Renvoie True si une photo a été posée."""
    profil = profil_de(user)
    profil.suivre_idp = True
    profil.photo_idp_origine = ""  # forcer une nouvelle lecture
    profil.save(update_fields=["suivre_idp", "photo_idp_origine"])
    if adresse is None:
        adresse = adresse_chez_authentik(user)
    if adresse is None:
        return False
    return depuis_fournisseur(user, adresse)


def depuis_fournisseur(user, adresse):
    """Photo annoncée par le fournisseur (connexion ou synchronisation).

    Ne touche à rien si la personne a choisi sa propre photo (ou n'en veut pas). Ne lève jamais :
    une photo illisible ne doit pas empêcher la connexion. Renvoie True si la photo a changé.
    """
    try:
        profil = profil_de(user)
        if not profil.suivre_idp:
            return False
        adresse = (adresse or "").strip()
        cle = origine(adresse) if adresse else ""
        if cle and cle == profil.photo_idp_origine and profil.photo_source == profil.Source.IDP:
            return False
        donnees = lire(adresse)
        profil.photo_idp_origine = cle
        if donnees is None:
            # Pas de vraie photo chez le fournisseur (initiales, rien) : on retire celle qu'il avait donnée.
            if profil.photo_source == profil.Source.IDP:
                _poser(profil, None, "", profil.Source.AUCUNE)
                return True
            profil.save(update_fields=["photo_idp_origine"])
            return False
        octets, type_mime = normaliser(donnees)
        _poser(profil, octets, type_mime, profil.Source.IDP)
        return True
    except PhotoRefusee:
        journal.info("Photo du fournisseur refusée pour %s", user.pk)
    except Exception:  # noqa: BLE001 — la connexion passe avant la photo
        journal.exception("Photo du fournisseur : échec pour %s", user.pk)
    return False


def adresse_chez_authentik(user):
    """Avatar du compte lu par l'API d'Authentik (jeton du PSA), ou None si l'API n'est pas réglée."""
    from support import authentik
    if not (authentik.configure() and user.username.startswith("ak-") and user.email):
        return None
    try:
        compte = authentik._compte(user.email)
    except authentik.ErreurAuthentik as e:
        journal.info("Avatar Authentik illisible pour %s : %s", user.pk, e)
        return None
    return (compte or {}).get("avatar") or ""


# --- Affichage ---------------------------------------------------------------------------------

def _cle(pk):
    return f"comptes:photo:{pk}"


def version(user):
    """Horodatage de la photo (sert de « ?v= » dans l'adresse), ou 0 s'il n'y en a pas.

    Mis en cache une minute : les listes (tickets, planning) affichent beaucoup de personnes.
    """
    if not getattr(user, "pk", None):
        return 0

    def lire_version():
        from .models import Profil
        le = Profil.objects.filter(utilisateur_id=user.pk, photo__isnull=False).values_list("photo_le", flat=True).first()
        return int(le.timestamp()) if le else 0

    return cache.get_or_set(_cle(user.pk), lire_version, CACHE_SECONDES)

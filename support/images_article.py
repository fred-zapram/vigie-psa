"""Images des articles de la base de connaissances.

Une page exportée d'un autre outil porte souvent ses images en elle-même (src="data:image/png;base64,…").
Elles sont sorties du HTML, relues et réencodées par Pillow (jamais servies telles que reçues : pas de SVG,
pas de position GPS), puis rangées en base : elles suivent la sauvegarde et les droits de l'article.

L'adresse d'une image est la même côté équipe et sur le portail : le HTML enregistré convient aux deux.
"""
import base64
import binascii
import io
import re
import urllib.parse
import uuid
import warnings
from datetime import timedelta

from django.utils import timezone

POIDS_MAX = 10 * 1024 * 1024  # octets, par image
PIXELS_MAX = 40_000_000  # au-delà : image refusée (bombe de décompression)
COTE_MAX = 2400  # pixels : une capture d'écran Retina reste nette, sans peser des mégaoctets
FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp", "GIF": "image/gif"}
EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
ORPHELINE = timedelta(days=7)  # image envoyée mais jamais enregistrée dans un article

RACINE = "/support/aide/images/"
_ADRESSE = re.compile(re.escape(RACINE) + r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/")
# À n'utiliser que sur du HTML nettoyé : nh3 échappe « < » dans le texte et « > » dans les attributs.
_IMG = re.compile(r"<img\b[^>]*>")
_SRC = re.compile(r'\ssrc="([^"]*)"')


class ImageRefusee(ValueError):
    """Fichier illisible, trop lourd ou d'un format refusé."""


def adresse_interne(src):
    return bool(_ADRESSE.fullmatch(src))


def preparer(donnees):
    """Octets reçus → ImageArticle prête à enregistrer (pas encore en base)."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    from .models import ImageArticle

    if not donnees or len(donnees) > POIDS_MAX:
        raise ImageRefusee("taille")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(donnees)) as image:
                format_ = "JPEG" if image.format == "MPO" else image.format
                if format_ not in FORMATS:
                    raise ImageRefusee("format")
                if image.width * image.height > PIXELS_MAX:
                    raise ImageRefusee("taille")
                if getattr(image, "is_animated", False) and format_ in ("GIF", "WEBP"):
                    # Réencoder abîmerait l'animation : la signature vient d'être vérifiée, on garde le fichier.
                    image.verify()
                    octets, taille = donnees, image.size
                else:
                    image = ImageOps.exif_transpose(image)
                    if max(image.size) > COTE_MAX:
                        if image.mode == "P":
                            image = image.convert("RGBA")
                        image.thumbnail((COTE_MAX, COTE_MAX), Image.Resampling.LANCZOS)
                    if format_ == "JPEG" and image.mode not in ("RGB", "L"):
                        image = image.convert("RGB")
                    for cle in ("exif", "xmp", "XML:com.adobe.xmp", "comment"):
                        image.info.pop(cle, None)
                    sortie = io.BytesIO()
                    options = {"quality": 88} if format_ in ("JPEG", "WEBP") else {}
                    image.save(sortie, format_, **options)
                    octets, taille = sortie.getvalue(), image.size
    except ImageRefusee:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as e:
        raise ImageRefusee("format") from e
    return ImageArticle(contenu=octets, type_mime=FORMATS[format_], largeur=taille[0], hauteur=taille[1])


def _decoder(src):
    entete, _, corps = src.partition(",")
    try:
        return base64.b64decode(urllib.parse.unquote(corps))
    except (binascii.Error, ValueError) as e:
        raise ImageRefusee("format") from e


def extraire(propre):
    """HTML nettoyé → (HTML dont les images data: ont une adresse, images à enregistrer, nombre de refusées)."""
    images, vues, refusees = [], {}, 0

    def remplacer(m):
        nonlocal refusees
        src = _SRC.search(m[0])
        if not src or not src[1].lower().startswith("data:"):
            return m[0]
        if src[1] not in vues:
            try:
                image = preparer(_decoder(src[1]))
                images.append(image)
                vues[src[1]] = image.adresse
            except ImageRefusee:
                vues[src[1]] = None
        if vues[src[1]] is None:
            refusees += 1
            return ""
        return f'{m[0][:src.start(1)]}{vues[src[1]]}{m[0][src.end(1):]}'

    return _IMG.sub(remplacer, propre), images, refusees


def nombre(fragment):
    return len(_IMG.findall(fragment))


def references(fragment):
    """Identifiants des images de la base citées par le HTML."""
    return {uuid.UUID(m) for balise in _IMG.findall(fragment or "") for m in _ADRESSE.findall(balise)}


def relier(article):
    """Rattache à l'article les images que son contenu cite, et efface celles que plus aucun article n'utilise."""
    from .models import ImageArticle

    citees = references(article.contenu) if article.format == article.Format.HTML else set()
    article.images.set(ImageArticle.objects.filter(pk__in=citees).only("pk"))
    ImageArticle.objects.filter(articles=None, cree_le__lt=timezone.now() - ORPHELINE).only("pk").delete()


def integrer(fragment):
    """Remet les images dans le HTML (data:) : le PDF se fabrique sans aller les chercher sur le réseau."""
    from .models import ImageArticle

    adresses = {i.adresse: f"data:{i.type_mime};base64,{base64.b64encode(bytes(i.contenu)).decode()}"
                for i in ImageArticle.objects.filter(pk__in=references(fragment))}
    return _IMG.sub(lambda m: _ADRESSE.sub(lambda a: adresses.get(a[0], a[0]), m[0]), fragment)


def reponse(image):
    """L'image, affichable dans la page seulement. L'appelant a vérifié les droits."""
    from django.http import HttpResponse

    r = HttpResponse(bytes(image.contenu), content_type=image.type_mime)
    r["Cache-Control"] = "private, max-age=86400"  # le contenu d'une adresse ne change jamais
    r["X-Content-Type-Options"] = "nosniff"
    r["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return r

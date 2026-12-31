"""Signature des mails envoyés au client, réglée boîte par boîte (envois.models.BoiteEnvoi).

- Automatique : nom de la personne, société, adresse.
- Éditeur : composée à l'écran, sans code (gras, couleur, lien, image).
- HTML : code collé (Outlook, générateur…).
Avec une signature automatique, le mail reste en texte simple ; sinon il part en deux versions, texte et HTML.

« {nom} » est remplacé par le nom de la personne qui écrit : une boîte partagée signe pour chacun.
Ce HTML est nettoyé à l'enregistrement et à l'usage : mise en forme, liens et images seulement. Les images
contenues dans le code (data:) partent en pièces intégrées, car beaucoup de messageries n'affichent pas les data:.
"""
import base64
import binascii
import html
import re
from email.mime.image import MIMEImage
from email.utils import make_msgid

import nh3
from django.conf import settings
from django.utils.html import escape, linebreaks, urlize

from config.theme import societe_nom
from support.contenu_html import ATTRIBUTS, BALISES, PROPRIETES, SCHEMAS, SUPPRIMEES, _filtre, _inliner, en_texte

NOM = "{nom}"
POLICE = "font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.5"
_DISPOSITION = {"width", "height", "align", "valign", "bgcolor"}  # mise en page des mails : tableaux et attributs
_ATTRIBUTS = {**ATTRIBUTS,
              "table": {"cellpadding", "cellspacing", "border"} | _DISPOSITION,
              "tr": _DISPOSITION, "td": ATTRIBUTS["td"] | _DISPOSITION | {"nowrap"},
              "th": ATTRIBUTS["th"] | _DISPOSITION | {"nowrap"},
              "p": {"align"}, "div": {"align"}, "img": ATTRIBUTS["img"] | {"border", "align"},
              "font": {"color", "face", "size"}}
_IMAGE = re.compile(r"data:image/(png|jpe?g|gif|webp);base64,([A-Za-z0-9+/=\s]+)", re.I)
_SRC = re.compile(r'src="(data:[^"]*)"')


def _attribut(balise, attribut, valeur):
    if valeur.strip().lower().startswith("data:"):
        return valeur if (balise, attribut) == ("img", "src") and _IMAGE.fullmatch(valeur.strip()) else None
    return _filtre(balise, attribut, valeur)


def nettoyer(source):
    """HTML sûr, prêt pour un mail, à partir du code collé ou de l'éditeur."""
    source = (source or "").strip()
    if source and not re.search(r"<[a-z]", source, re.I):  # éditeur sans JavaScript : du texte
        source = "<br>".join(source.splitlines())
    propre = nh3.clean(
        _inliner(source), tags=BALISES | {"font", "center"}, clean_content_tags=SUPPRIMEES,
        attributes=_ATTRIBUTS, url_schemes=SCHEMAS | {"data"}, filter_style_properties=PROPRIETES,
        attribute_filter=_attribut, strip_comments=True, link_rel=None)
    # Image sans adresse utilisable (cid:, fichier de l'ordinateur) : elle s'afficherait cassée chez le client.
    propre = re.sub(r"<img(?![^>]*\ssrc=)[^>]*>", "", propre)
    return re.sub(r"\n{3,}", "\n\n", propre).strip()


def vide(propre):
    return not en_texte(propre) and "<img" not in propre


def images_perdues(source, propre):
    return len(re.findall(r"<img\b", source or "", re.I)) > len(re.findall(r"<img\b", propre or ""))


def _nom(user):
    return user.get_full_name().strip() if user is not None else ""


def automatique(user, adresse=""):
    return "\n".join(x for x in (_nom(user), societe_nom(), adresse or settings.ENVOIS_EMAIL) if x)


def rendre(user, boite=None):
    """(texte, HTML) de la signature de cette boîte pour cette personne. HTML vide : le mail part en texte."""
    if boite is not None and boite.signature_format != "auto":
        code = nettoyer(boite.signature)
        if not vide(code):
            code = code.replace(NOM, escape(_nom(user)))
            return re.sub(r"\n{2,}", "\n", en_texte(code)), f'<div style="{POLICE}">{code}</div>'
    return automatique(user, boite.adresse if boite else ""), ""


def deja_signe(corps, user):
    """Vrai si les dernières lignes portent déjà le nom de la personne (brouillon signé à l'avance)."""
    nom = ((user.last_name.strip() or _nom(user)) if user is not None else "").casefold()
    fin = [ligne for ligne in (corps or "").splitlines() if ligne.strip()][-6:]
    return bool(nom) and any(re.search(rf"(?<!\w){re.escape(nom)}(?!\w)", ligne.casefold()) for ligne in fin)


def signer(corps, texte):
    """Texte du mail suivi de sa signature : collée à la formule de politesse, sinon après une ligne vide."""
    corps = corps.rstrip()
    return f"{corps}{chr(10) if corps.endswith(',') else chr(10) * 2}{texte}"


def version_html(corps, code, domaine):
    """(HTML du mail, [images intégrées]) : le texte écrit, puis la signature."""
    images = []

    def integrer(m):
        image = _IMAGE.fullmatch(html.unescape(m[1]).strip())
        try:
            octets = base64.b64decode(image[2], validate=False)
        except (binascii.Error, TypeError):
            return 'src=""'
        genre = image[1].lower().replace("jpg", "jpeg")
        cid = make_msgid(domain=domaine)
        piece = MIMEImage(octets, _subtype=genre)
        piece.add_header("Content-ID", cid)
        piece.add_header("Content-Disposition", "inline", filename=f"signature-{len(images) + 1}.{genre}")
        images.append(piece)
        return f'src="cid:{cid[1:-1]}"'

    code = _SRC.sub(integrer, code)
    message = linebreaks(urlize(corps.rstrip(), autoescape=True))
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>'
            f'<div style="{POLICE}">{message}</div>'
            f"{code}</body></html>"), images

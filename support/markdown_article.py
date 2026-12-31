"""Articles écrits (ou importés) en Markdown : la source est gardée, son HTML est fabriqué puis nettoyé.

python-markdown demande une ligne vide avant une liste et quatre espaces par niveau. Les fichiers .md courants
(GitHub, Obsidian, réponses d'une IA) s'en passent : `_normaliser` les remet dans cette forme avant la conversion.
"""
import re

import markdown

from . import images_article

_DATA = re.compile(r"data:image/[\w.+-]+(?:;[\w.=-]+)*;base64,[A-Za-z0-9+/=]+", re.I)
_PUCE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(\S.*)$")
_FILET = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_CODE = re.compile(r"^(\s*)(```+|~~~+)")


def _normaliser(source):
    lignes, marques, code, precedente = [], [], None, ""  # marques : retrait de chaque liste ouverte
    for ligne in source.replace("\r\n", "\n").expandtabs(4).split("\n"):
        cloture = _CODE.match(ligne)
        if code:
            fin = cloture and cloture[2].startswith(code[0]) and not ligne[cloture.end():].strip()
            if marques:  # dans une liste, seul un bloc en retrait est reconnu
                if not fin:
                    corps = ligne[code[1]:] if not ligne[:code[1]].strip() else ligne.lstrip()
                    lignes.append(" " * (4 * len(marques) + 4) + corps if corps.strip() else "")
            else:
                lignes.append(ligne)
            if fin:
                code, precedente = None, ""
                lignes.append("")
            continue
        retrait = len(ligne) - len(ligne.lstrip())
        if not ligne.strip():
            lignes.append("")
            precedente = ""
            continue
        puce = None if _FILET.match(ligne) else _PUCE.match(ligne)
        if marques and not puce and retrait == 0 and (not precedente or ligne.startswith("#") or cloture
                                                      or _FILET.match(ligne)):
            marques = []
            lignes.append("")
        if puce and (marques or retrait < 4):
            while marques and retrait < marques[-1] + 2:
                marques.pop()
            if not marques and precedente and not _PUCE.match(precedente):
                lignes.append("")
            lignes.append(" " * (4 * len(marques)) + puce[2].replace(")", ".") + " " + puce[3])
            marques.append(retrait)
        elif marques:
            if not precedente:
                while len(marques) > 1 and retrait < marques[-1] + 2:
                    marques.pop()
            if cloture:
                lignes.append("")
            else:
                lignes.append(" " * (4 * len(marques)) + ligne.strip())
        else:
            lignes.append(ligne)
        if cloture:
            code = (cloture[2], retrait)
        precedente = ligne
    return "\n".join(lignes)


def en_html(source):
    """HTML brut (pas encore nettoyé) d'un texte Markdown."""
    return markdown.markdown(_normaliser(source or ""), extensions=["tables", "fenced_code", "sane_lists", "nl2br"])


def extraire(source):
    """Markdown → (Markdown dont les images data: ont une adresse, images à enregistrer).

    Une image refusée perd son adresse : elle disparaît au nettoyage, qui la compte comme perdue."""
    images, vues = [], {}

    def remplacer(m):
        if m[0] not in vues:
            try:
                image = images_article.preparer(images_article.decoder(m[0]))
                images.append(image)
                vues[m[0]] = image.adresse
            except images_article.ImageRefusee:
                vues[m[0]] = ""
        return vues[m[0]]

    return _DATA.sub(remplacer, source or ""), images

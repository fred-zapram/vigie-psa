"""HTML déjà mis en forme collé dans un article de la base de connaissances.

Cas d'usage : une page exportée d'un autre outil (Freshservice, Confluence…) ou générée par une IA avec la
charte graphique de la maison. Le HTML vient d'un collaborateur, mais il est relu par les clients sur le
portail : il est donc nettoyé sur le serveur, à l'enregistrement ET à l'affichage.

1. Les feuilles de style (<style>) sont d'abord recopiées dans les attributs style de chaque balise
   (css_inline) : une page générée avec sa charte garde son apparence, sans qu'aucune règle CSS ne puisse
   déborder sur l'application. Aucune feuille distante n'est chargée.
2. Puis liste blanche (nh3) : balises de mise en forme seulement, aucun script, formulaire, cadre, SVG ni
   attribut on*. Liens en http(s) seulement ; images en http(s), déjà rangées dans la base
   (images_article.py) ou portées par la page (data:, formats photo seulement, jamais de SVG). Propriétés CSS limitées à la mise en forme : ni
   position, ni url(), ni z-index, rien qui sorte du cadre de l'article.
"""
import html
import re

import nh3

from . import images_article, markdown_article

BALISES = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "div", "span", "section", "article", "header",
    "footer", "aside", "main", "strong", "b", "em", "i", "u", "s", "del", "ins", "sub", "sup", "mark", "small",
    "abbr", "cite", "q", "code", "pre", "kbd", "samp", "var", "blockquote", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col", "a", "img", "figure",
    "figcaption", "details", "summary",
}
# Retirées avec leur contenu (le texte d'un script ou d'un titre de page n'a rien à faire dans l'article).
SUPPRIMEES = {"script", "style", "head", "title", "noscript", "template", "iframe", "object", "embed", "svg",
              "math", "select", "textarea", "button", "canvas", "audio", "video"}
ATTRIBUTS = {
    "*": {"style", "title", "lang", "dir"},
    "a": {"href"},
    "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan", "align", "valign"},
    "th": {"colspan", "rowspan", "align", "valign", "scope"},
    "col": {"span", "width"},
    "colgroup": {"span"},
    "ol": {"start", "type", "reversed"},
    "ul": {"type"},
    "li": {"value"},
    "details": {"open"},
    "abbr": set(), "q": {"cite"}, "blockquote": {"cite"},
}
SCHEMAS = {"http", "https", "mailto", "tel", "data"}  # data: réservé aux images par _filtre
_IMAGE_DATA = re.compile(r"data:image/(png|jpe?g|gif|webp)(;[\w.=-]+)*;base64,", re.I)
_IMAGE_WEB = re.compile(r"(https?:)?//", re.I)
_ESPACES = re.compile(r"[\x00-\x20]+")
PROPRIETES = {
    "color", "background-color", "opacity",
    "font", "font-family", "font-size", "font-style", "font-weight", "font-variant", "line-height",
    "letter-spacing", "word-spacing", "text-align", "text-decoration", "text-decoration-color",
    "text-decoration-line", "text-decoration-style", "text-indent", "text-transform", "text-shadow",
    "white-space", "word-break", "overflow-wrap", "vertical-align", "direction",
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "border", "border-top", "border-right", "border-bottom", "border-left", "border-color", "border-style",
    "border-width", "border-radius", "border-top-left-radius", "border-top-right-radius",
    "border-bottom-left-radius", "border-bottom-right-radius", "border-collapse", "border-spacing",
    "border-top-color", "border-right-color", "border-bottom-color", "border-left-color",
    "border-top-width", "border-right-width", "border-bottom-width", "border-left-width",
    "border-top-style", "border-right-style", "border-bottom-style", "border-left-style",
    "width", "min-width", "max-width", "height", "min-height", "max-height", "box-sizing", "box-shadow",
    "display", "flex", "flex-direction", "flex-wrap", "flex-grow", "flex-shrink", "flex-basis",
    "justify-content", "align-items", "align-self", "align-content", "gap", "row-gap", "column-gap",
    "grid-template-columns", "grid-template-rows", "grid-column", "grid-row", "float", "clear",
    "list-style-type", "list-style-position", "table-layout", "caption-side", "empty-cell", "overflow",
    "overflow-x", "overflow-y", "object-fit",
}
_INTERDIT_STYLE = re.compile(r"url\s*\(|expression\s*\(|@import|\\", re.I)


def _filtre(balise, attribut, valeur):
    """Adresses des images et des liens, puis déclarations CSS qui chargent quelque chose (url(), @import…)."""
    if attribut in ("src", "href", "cite"):
        adresse = _ESPACES.sub("", valeur)  # les navigateurs lisent « da\nta: » comme « data: »
        if attribut == "src":
            # Une adresse relative ou locale (images/x.png) ne mène nulle part une fois la page importée.
            permise = _IMAGE_DATA.match(adresse) or _IMAGE_WEB.match(adresse) or images_article.adresse_interne(adresse)
            return (adresse if _IMAGE_DATA.match(adresse) else valeur) if permise else None
        return None if adresse.lower().startswith("data:") else valeur
    if attribut != "style":
        return valeur
    garde = [d.strip() for d in valeur.split(";") if d.strip() and not _INTERDIT_STYLE.search(d)]
    return "; ".join(garde) or None


def _inliner(source):
    """Recopie les <style> de la page dans les attributs style. Ne charge jamais rien sur le réseau."""
    if "<style" not in source.lower():
        return source
    import css_inline

    # Créé hors du try : une option refusée par une nouvelle version de css_inline doit se voir, pas faire perdre
    # leur mise en forme aux articles en silence. link_tags="remove" : aucune feuille liée n'est chargée.
    inliner = css_inline.CSSInliner(style_tags="inline", link_tags="remove", keep_uninlined_css="none",
                                    resolve_css_variables=True, keep_classes=False, keep_ids=False)
    try:
        return inliner.inline(source)
    except Exception:  # CSS invalide : on garde la page sans sa feuille de style plutôt que de refuser
        return source


def nettoyer(source):
    """HTML sûr à afficher (et à stocker) à partir de n'importe quel HTML collé ou importé."""
    source = (source or "").strip()
    if not source:
        return ""
    propre = nh3.clean(
        _inliner(source), tags=BALISES, clean_content_tags=SUPPRIMEES, attributes=ATTRIBUTS, url_schemes=SCHEMAS,
        filter_style_properties=PROPRIETES, attribute_filter=_filtre, strip_comments=True,
        link_rel="noopener noreferrer nofollow",
        set_tag_attribute_values={"a": {"target": "_blank"}, "img": {"loading": "lazy"}},
    )
    propre = re.sub(r"<img\b(?![^>]*\ssrc=)[^>]*>", "", propre)  # image sans adresse : cadre cassé à l'écran
    return re.sub(r"\n{3,}", "\n\n", propre).strip()


_HORS_PAGE = re.compile(r"<!--.*?-->|<(script|style|noscript|template)\b.*?</\1\s*>", re.I | re.S)


def images_perdues(source, propre):
    """Nombre d'images de la page que le nettoyage n'a pas pu garder (fichier resté sur l'ordinateur, SVG…)."""
    avant = len(re.findall(r"<img\b", _HORS_PAGE.sub("", source or ""), re.I))
    return max(0, avant - images_article.nombre(propre))


def preparer(source):
    """HTML collé → (HTML à enregistrer, images à enregistrer avec lui, nombre d'images perdues)."""
    propre = nettoyer(source)
    perdues = images_perdues(source, propre)
    propre, images, refusees = images_article.extraire(propre)
    return propre, images, perdues + refusees


def preparer_markdown(source):
    """Markdown saisi → (Markdown à enregistrer, son HTML nettoyé, images à enregistrer, nombre d'images perdues,
    vrai si le nettoyage a retiré quelque chose)."""
    source, images = markdown_article.extraire(source)
    brut = markdown_article.en_html(source)
    propre = nettoyer(brut)
    return source, propre, images, images_perdues(brut, propre), a_perdu(brut, propre)


def _sans_style(fragment):
    return re.sub(r'\s(style|loading|target|rel)="[^"]*"', "", fragment)


# Reprise dans les attributs style (feuille) ou inutile dans l'article (titre d'onglet) : rien n'est perdu.
_ENTETE_PAGE = re.compile(r"<!--.*?-->|<(style|title)\b.*?</\1\s*>", re.I | re.S)


def a_perdu(source, propre):
    """Vrai si le nettoyage a retiré autre chose que des espaces ou la mise en page (pour prévenir l'auteur)."""
    page = _ENTETE_PAGE.sub("", source or "")
    avant = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", page)))
    apres = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", propre or "")))
    return len(apres) < len(avant) - 2 or bool(re.search(r"<\s*(script|iframe|form|object|embed)\b|\son\w+\s*=",
                                                         source or "", re.I))


_BLOCS = re.compile(r"</(p|div|h[1-6]|li|tr|blockquote|pre|section|article|header|footer|table|ul|ol|dt|dd|"
                    r"figure|details|summary)\s*>|<br\s*/?>|<hr\s*/?>", re.I)


def en_texte(fragment):
    """Texte brut lisible (réponse de ticket, mail) : un paragraphe par bloc, puces pour les listes."""
    t = re.sub(r"\s+", " ", fragment or "")  # les retours à la ligne du code source ne comptent pas
    t = re.sub(r"<li[^>]*>", "\n- ", t, flags=re.I)
    t = re.sub(r"</t[dh]\s*>", "\t", t, flags=re.I)
    t = _BLOCS.sub("\n\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = "\n".join(" ".join(l.split()) if not l.startswith("- ") else "- " + " ".join(l[2:].split())
                  for l in t.replace("\r", "").split("\n"))
    t = re.sub(r"^(- [^\n]*)\n+(?=- )", r"\1\n", t, flags=re.M)  # pas de ligne vide entre deux puces
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def en_markdown(fragment):
    from markdownify import markdownify

    md = markdownify(_sans_style(fragment or ""), heading_style="ATX", bullets="-", strip=["span"])
    return re.sub(r"\n{3,}", "\n\n", md).strip()

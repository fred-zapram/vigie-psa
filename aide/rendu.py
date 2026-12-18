"""Lecture et mise en page des articles du centre d'aide : les fichiers Markdown de docs/.

Source unique : le même fichier se lit sur le dépôt et dans le PSA. Les liens entre articles
(`../identite.md#ancre`) deviennent des liens du centre d'aide ; un lien vers un fichier hors de
docs/ (README, code) part vers le dépôt public (PSA_SOURCE_URL).
"""
import posixpath
import re
import unicodedata
from dataclasses import dataclass
from html import unescape

import markdown
from django.conf import settings
from django.urls import reverse
from django.utils.html import strip_tags
from markdown.treeprocessors import Treeprocessor

from .sommaire import AUTRES, RUBRIQUES

RACINE = settings.BASE_DIR / "docs"
CHEMIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*(/[A-Za-z0-9][A-Za-z0-9_-]*)*$")
_cache = {}


@dataclass(frozen=True)
class Article:
    chemin: str      # sans « .md », ex. « installation/docker-compose »
    titre: str
    resume: str
    html: str
    plan: tuple      # ((ancre, titre), …) des titres de niveau 2
    texte: str       # texte brut, pour la recherche
    fichier: str = ""  # chemin dans le dépôt, si l'article n'est pas dans docs/ (CHANGELOG.md)

    @property
    def url(self):
        if self.fichier:
            return reverse("aide_journal")
        return reverse("aide_guide", args=[self.chemin])

    @property
    def source(self):
        return f"{settings.PSA_SOURCE_URL.rstrip('/')}/blob/main/{self.fichier or f'docs/{self.chemin}.md'}"


def sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def _ancre(valeur, separateur):
    return re.sub(r"[^a-z0-9]+", separateur, sans_accents(valeur)).strip(separateur)


class _Liens(Treeprocessor):
    def __init__(self, md, dossier):
        super().__init__(md)
        self.dossier = dossier

    def run(self, root):
        for a in root.iter("a"):
            cible = a.get("href") or ""
            if re.match(r"^[a-z][a-z0-9+.-]*:", cible, re.I):
                a.set("rel", "noopener noreferrer")
                a.set("target", "_blank")
                continue
            if cible.startswith(("#", "/")) or not cible:
                continue
            fichier, _, ancre = cible.partition("#")
            absolu = posixpath.normpath(posixpath.join(self.dossier, fichier))
            suffixe = f"#{ancre}" if ancre else ""
            if absolu.startswith("../docs/"):  # depuis la racine du dépôt (journal des versions)
                absolu = absolu[len("../docs/"):]
            if absolu == "../CHANGELOG.md":
                a.set("href", reverse("aide_journal") + suffixe)
                continue
            if absolu.endswith(".md") and not absolu.startswith(".."):
                a.set("href", reverse("aide_guide", args=[absolu[:-3]]) + suffixe)
            else:
                depot = posixpath.normpath(posixpath.join("docs", self.dossier, fichier))
                a.set("href", f"{settings.PSA_SOURCE_URL.rstrip('/')}/blob/main/{depot}{suffixe}")
                a.set("rel", "noopener noreferrer")
                a.set("target", "_blank")
        for img in root.iter("img"):
            src = img.get("src") or ""
            if not re.match(r"^([a-z][a-z0-9+.-]*:|/)", src, re.I):
                depot = posixpath.normpath(posixpath.join("docs", self.dossier, src))
                img.set("src", f"{settings.PSA_SOURCE_URL.rstrip('/')}/raw/main/{depot}")
            img.set("loading", "lazy")
        for table in root.iter("table"):
            table.set("class", "table")


_CLOTURE = re.compile(r"^(?P<retrait>[ ]+)```[\w-]*[ ]*\n(?P<corps>.*?)^(?P=retrait)```[ ]*$", re.S | re.M)


def _blocs_en_retrait(source):
    """Un bloc de code clôturé (```) placé dans une liste devient un bloc en retrait, que python-markdown
    sait garder dans son élément de liste. Le dépôt, lui, affiche le fichier tel qu'il est écrit."""
    def remplacer(m):
        lignes = m.group("corps").split("\n")
        return "\n" + "\n".join(("    " + ligne) if ligne.strip() else "" for ligne in lignes).rstrip("\n")
    return _CLOTURE.sub(remplacer, source)


def _fichier(chemin):
    if not CHEMIN.match(chemin or ""):
        return None
    fichier = RACINE / f"{chemin}.md"
    return fichier if fichier.is_file() else None


def article(chemin):
    """L'article de ce chemin, ou None. Relu seulement quand le fichier change."""
    fichier = _fichier(chemin)
    if fichier is None:
        return None
    date = fichier.stat().st_mtime_ns
    connu = _cache.get(chemin)
    if connu and connu[0] == date:
        return connu[1]
    resultat = _convertir(chemin, fichier.read_text(encoding="utf-8"), posixpath.dirname(chemin))
    _cache[chemin] = (date, resultat)
    return resultat


def _convertir(chemin, source, dossier, depot=""):
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists", "attr_list"],
                           extension_configs={"toc": {"slugify": _ancre, "toc_depth": "2-3"}})
    md.treeprocessors.register(_Liens(md, dossier), "liens_aide", 5)
    html = md.convert(_blocs_en_retrait(source))
    titre = chemin.rsplit("/", 1)[-1]
    trouve = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    if trouve:
        titre = unescape(strip_tags(trouve.group(1))).strip()
        html = html.replace(trouve.group(0), "", 1)
    premier = re.search(r"<p>(.*?)</p>", html, re.S)
    resume = unescape(strip_tags(premier.group(1))).strip() if premier else ""
    resume = re.sub(r"\s+", " ", resume)
    plan = tuple((t["id"], unescape(t["name"])) for t in md.toc_tokens)
    texte = re.sub(r"\s+", " ", unescape(strip_tags(html)))
    return Article(chemin, titre, resume, html, plan, texte, depot)


JOURNAL = settings.BASE_DIR / "CHANGELOG.md"
_NON_PUBLIE_VIDE = re.compile(r"^## \[Non publié\][ \t]*\n\s*(?=^## )", re.M)


def journal():
    """Le journal des versions (CHANGELOG.md à la racine du dépôt), ou None s'il manque.

    Une section « Non publié » vide n'est pas affichée. Les liens vers docs/ deviennent des liens
    du centre d'aide, les autres fichiers du dépôt partent vers PSA_SOURCE_URL."""
    if not JOURNAL.is_file():
        return None
    date = JOURNAL.stat().st_mtime_ns
    connu = _cache.get(":journal")
    if connu and connu[0] == date:
        return connu[1]
    source = _NON_PUBLIE_VIDE.sub("", JOURNAL.read_text(encoding="utf-8"))
    resultat = _convertir("journal", source, "..", depot="CHANGELOG.md")
    _cache[":journal"] = (date, resultat)
    return resultat


def chemins():
    """Tous les articles présents dans docs/ (sous-dossiers compris)."""
    trouves = []
    for fichier in sorted(RACINE.rglob("*.md")):
        relatif = fichier.relative_to(RACINE).as_posix()[:-3]
        if CHEMIN.match(relatif) and relatif != "README":  # docs/README.md : le sommaire du dépôt
            trouves.append(relatif)
    return trouves


def rubriques():
    """[(code, titre, description, [Article, …]), …] : le sommaire, complété des fichiers non rangés."""
    presents = chemins()
    ranges = set()
    resultat = []
    for code, titre, description, liste in RUBRIQUES:
        liste = [c for c in liste if c in presents]
        if code == "integrations":
            liste += [c for c in presents if c.startswith("integrations/") and c not in liste]
        ranges.update(liste)
        if liste:
            resultat.append((code, titre, description, [article(c) for c in liste]))
    reste = [c for c in presents if c not in ranges]
    if reste:
        resultat.append((AUTRES[0], AUTRES[1], AUTRES[2], [article(c) for c in reste]))
    return resultat


def voisins(chemin):
    """(rubrique, précédent, suivant) de cet article dans le sommaire."""
    for code, titre, _description, articles in rubriques():
        liste = [a.chemin for a in articles]
        if chemin in liste:
            i = liste.index(chemin)
            return (code, titre), (articles[i - 1] if i else None), (articles[i + 1] if i + 1 < len(liste) else None)
    return None, None, None


def chercher(question, limite=30):
    """Articles qui contiennent tous les mots, les titres d'abord, avec un extrait."""
    mots = [m for m in sans_accents(question).split() if len(m) > 1]
    if not mots:
        return []
    trouves = []
    for chemin in chemins():
        a = article(chemin)
        titre, texte = sans_accents(a.titre), sans_accents(a.texte)
        if not all(m in titre or m in texte for m in mots):
            continue
        poids = sum(3 for m in mots if m in titre) + sum(min(texte.count(m), 5) for m in mots)
        position = min((texte.find(m) for m in mots if m in texte), default=0)
        debut = max(0, position - 70)
        extrait = ("… " if debut else "") + a.texte[debut:debut + 220].strip() + " …"
        trouves.append((poids, a, extrait))
    trouves.sort(key=lambda t: (-t[0], t[1].titre))
    return [(a, extrait) for _poids, a, extrait in trouves[:limite]]


def url_article(chemin, ancre=""):
    """Adresse d'un article s'il existe, sinon ''. Pour les bulles d'aide et les écrans d'intégration."""
    if _fichier(chemin) is None:
        return ""
    return reverse("aide_guide", args=[chemin]) + (f"#{ancre}" if ancre else "")

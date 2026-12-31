"""Export des articles de la base de connaissances : PDF mis en page sur le serveur et Markdown.

- Un article : PDF (WeasyPrint, comme le devis et le ticket) ou fichier .md.
- Toute la base (ou le résultat d'une recherche) : un seul PDF avec sommaire, ou une archive .zip
  d'un fichier .md par article (pour une sauvegarde, un autre outil ou une IA).

Le PDF ne va jamais chercher une image sur le réseau (pas de requête du serveur vers une adresse choisie
dans un article) : seules les polices et le logo locaux sont lus.
"""
import io
import re
import zipfile
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.utils.translation import gettext as _

from config.theme import chemin_local, societe_nom, theme_actif

from . import images_article
from .contenu_html import en_markdown, nettoyer
from .gabarit_article import logo_du_client, niveau_du_recueil
from .models import Article

STATIQUE = (Path(settings.BASE_DIR) / "static" / "zapram").resolve()


def lecteur_pdf():
    """Lecteur de ressources du PDF : polices et statiques de l'application, logo du thème, images data:.

    Tout le reste (http, https, fichiers ailleurs sur le serveur) est refusé : un article ne peut ni faire
    appeler une adresse du réseau interne par le serveur, ni glisser un fichier local dans le PDF.
    """
    from weasyprint import URLFetcher

    autorises = [STATIQUE.as_uri() + "/"]
    logo = chemin_local("logo")
    if logo:
        autorises.append(Path(logo).resolve().as_uri())

    class Lecteur(URLFetcher):
        def fetch(self, url, headers=None):
            if url.startswith("data:") or any(url.startswith(a) for a in autorises):
                return super().fetch(url, headers)
            raise ValueError(f"Ressource ignorée dans le PDF : {url[:80]}")

    return Lecteur(allowed_protocols={"file", "data"}, timeout=5)


def _visibilite(a):
    if a.visibilite == Article.Visibilite.CERTAINS:
        noms = [c.nom for c in a.clients.all()]
        return _("Réservé à : %(clients)s") % {"clients": ", ".join(noms) or "—"}
    return a.get_visibilite_display()


def _fiche(a, interne=True):
    return {
        "a": a, "tlp": a.tlp, "titre": a.titre, "rubrique": str(a.rubrique) if a.rubrique_id else "",
        "resume": a.resume, "html": mark_safe(images_article.integrer(a.contenu_html())), "mots_cles": a.mots_cles,
        "statut": a.get_statut_display(), "visibilite": _visibilite(a) if interne else "",
        "modifie_le": date_format(timezone.localtime(a.modifie_le), "DATE_FORMAT"), "ancre": f"article-{a.pk}",
    }


def _contexte(articles, interne=True, titre=""):
    fiches = [_fiche(a, interne) for a in articles]
    titre = titre or (fiches[0]["titre"] if len(fiches) == 1 else _("Base de connaissances"))
    return {
        "fiches": fiches, "recueil": len(fiches) > 1, "interne": interne,
        "titre": titre, "titre_pied": re.sub(r'["\\\n<>]', " ", titre)[:90],
        "societe": societe_nom(), "exporte_le": date_format(timezone.localtime(), "DATE_FORMAT"),
        "couleurs": theme_actif()["couleurs"], "tlp": niveau_du_recueil(articles),
        "logo_client": logo_du_client(articles[0].visibilite, articles[0].clients.all()) if len(articles) == 1 else None,
        "logo": Path(chemin_local("logo")).resolve().as_uri() if chemin_local("logo") else "",
    }


def pdf_articles(articles, interne=True, titre=""):
    """Octets d'un PDF : un article, ou un recueil avec sommaire."""
    from weasyprint import HTML  # import tardif : bibliothèques système (Pango) chargées au besoin

    html = render_to_string("support/article_pdf.html", _contexte(articles, interne, titre))
    return HTML(string=html, base_url=STATIQUE.as_uri() + "/", url_fetcher=lecteur_pdf()).write_pdf()


def markdown_article(a, interne=True, dossier_images="images/"):
    """L'article en Markdown : en-tête YAML (titre, rubrique, visibilité…) puis le contenu.

    Ses images sont citées comme des fichiers de `dossier_images`, que l'archive .zip contient."""
    def yaml(v):
        return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'

    entete = [("titre", a.titre)]
    if a.rubrique_id:
        entete.append(("rubrique", str(a.rubrique)))
    if a.resume:
        entete.append(("resume", a.resume))
    if a.mots_cles:
        entete.append(("mots_cles", a.mots_cles))
    if interne:
        entete += [("statut", a.statut), ("visibilite", a.visibilite)]
        if a.visibilite == Article.Visibilite.CERTAINS:
            entete.append(("clients", ", ".join(c.nom for c in a.clients.all())))
    entete.append(("mis_a_jour", timezone.localtime(a.modifie_le).date().isoformat()))
    if a.format == Article.Format.HTML:
        corps = en_markdown(nettoyer(a.contenu))
    else:
        corps = re.sub(r"\n{3,}", "\n\n", a.contenu.replace("\r\n", "\n")).strip()
    if a.format != Article.Format.TEXTE:
        for image in a.images.defer("contenu"):
            corps = corps.replace(image.adresse, dossier_images + image.nom_fichier)
    lignes = ["---"] + [f"{cle}: {yaml(val)}" for cle, val in entete] + ["---", "", f"# {a.titre}", ""]
    if a.resume:
        lignes += [f"> {a.resume}", ""]
    return "\n".join(lignes) + "\n" + corps + "\n"


def nom_fichier(a, extension):
    return f"{slugify(a.titre)[:60].strip('-') or 'article'}.{extension}"


def _ajouter_images(z, a, deja):
    for image in a.images.exclude(pk__in=deja):
        deja.add(image.pk)
        z.writestr(f"images/{image.nom_fichier}", bytes(image.contenu), zipfile.ZIP_STORED)  # déjà compressée


def zip_article(a):
    """Un article qui a des images : le fichier .md et son dossier images/."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nom_fichier(a, "md"), markdown_article(a))
        _ajouter_images(z, a, set())
    return tampon.getvalue()


def zip_markdown(articles):
    """Archive .zip : un fichier .md par article, rangé dans le dossier de sa rubrique, et les images."""
    tampon = io.BytesIO()
    vus, images = set(), set()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for a in articles:
            dossier = slugify(str(a.rubrique))[:40] if a.rubrique_id else "sans-rubrique"
            chemin, n = f"{dossier}/{nom_fichier(a, 'md')}", 2
            while chemin in vus:
                chemin, n = f"{dossier}/{nom_fichier(a, '')[:-1]}-{n}.md", n + 1
            vus.add(chemin)
            z.writestr(chemin, markdown_article(a, dossier_images="../images/"))
            _ajouter_images(z, a, images)
    return tampon.getvalue()


def nom_recueil(extension):
    return f"base-de-connaissances-{timezone.localdate().isoformat()}.{extension}"

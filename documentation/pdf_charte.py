"""PDF de la documentation à la charte de la société (logo, couleurs), sans aucun secret.

Mis en page par WeasyPrint, comme le devis : il ne demande ni 1Password Connect ni XeLaTeX. À la place
d'un secret, le document dit où il est gardé. Le PDF avec les secrets reste celui de compilation.py.
"""
import re
from pathlib import Path

from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.translation import gettext as _

from config.theme import chemin_local, societe_nom, theme_actif
from langues.services import en_langue_documents
from support.export_aide import STATIQUE, lecteur_pdf

from . import rendu


def _secret(_cle):
    return format_html('<span class="secret">{}</span>', _("gardé dans 1Password"))


def _arbre(doc, garder_vides):
    parties = []
    for s in doc.sections.all():
        if not s.contenu.strip() and not garder_vides:
            continue
        if not parties or parties[-1]["nom"] != s.partie:
            parties.append({"nom": s.partie, "chapitres": []})
        chapitres = parties[-1]["chapitres"]
        if not chapitres or chapitres[-1]["nom"] != s.chapitre:
            chapitres.append({"nom": s.chapitre, "ancre": f"chapitre-{s.pk}", "sections": []})
        chapitres[-1]["sections"].append({"titre": s.titre, "ancre": f"section-{s.pk}",
                                          "html": rendu.html(s.contenu, _secret)})
    return parties


@en_langue_documents
def source(doc, finale=False, garder_vides=False):
    """Le HTML du document. Une version non finale se termine par la liste de ce qui reste à compléter."""
    incompletes, vides = doc.a_completer()
    logo = chemin_local("logo")
    societe = societe_nom()
    return render_to_string("documentation/pdf.html", {
        "doc": doc, "client": doc.client, "parties": _arbre(doc, garder_vides), "finale": finale,
        "incompletes": [] if finale else incompletes, "vides": [] if finale else vides,
        "societe": societe, "pied": re.sub(r'["\\\n<>]', " ", f"{societe} · {doc.client.nom} · {doc.get_tlp_display()}")[:120],
        "genere_le": date_format(timezone.localtime(), "DATE_FORMAT"), "couleurs": theme_actif()["couleurs"],
        "logo": Path(logo).resolve().as_uri() if logo else ""})


def pdf(doc, finale=False, garder_vides=False):
    from weasyprint import HTML  # import tardif : bibliothèques système (Pango) chargées au besoin

    return HTML(string=source(doc, finale=finale, garder_vides=garder_vides), base_url=STATIQUE.as_uri() + "/",
                url_fetcher=lecteur_pdf()).write_pdf()

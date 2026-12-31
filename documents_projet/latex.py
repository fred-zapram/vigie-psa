"""Document de projet en PDF : la classe et l'identité de l'instance, comme la proposition commerciale."""
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from annexes import latex
from config.theme import dossier_latex, preambule_latex
from documentation.rendu import tex_echappe
from langues.services import en_langue_documents

from . import rendu
from .models import DocumentProjet, ExportDocument, chemin_export


def _images(doc):
    """{identifiant: image} : seulement celles que le texte cite."""
    citees = {i for t in doc.textes() for i in rendu.images_citees(t)}
    return {i.pk: i for i in doc.images.filter(pk__in=citees)}


@en_langue_documents
def tex(doc, finale=False, images=None):
    images = _images(doc) if images is None else images
    auteur = tex_echappe(doc.auteur.get_full_name()) if doc.auteur and doc.auteur.get_full_name() else latex.AUTEUR
    L = [
        f"%% Document généré par Vigie PSA le {timezone.localtime():%d/%m/%Y à %H:%M}",
        *preambule_latex(),
        f"\\documentclass[{doc.tlp}{',final' if finale else ''}]{{zapram}}",
        r"\usepackage{caption}",
        r"\begin{document}",
        "",
        f"\\fancytitlepage{{{auteur}}}{{{tex_echappe(doc.titre)}}}{{{tex_echappe(doc.client.nom)}}}",
        # Présentation de la société : seulement si le thème en a une, l'identité neutre n'a que des zones vides.
        *([r"\customintro"] if dossier_latex() else []),
    ]
    if doc.resume.strip():
        L += ["", r"\newpage\null\vfil",
              r"{\centering\bfseries\color{MainCompanyColor}\huge " + tex_echappe(_("Résumé")) + r"\par}\bigskip",
              "", rendu.tex(doc.resume, doc, images), "", r"\par\vfil\null"]
    L += ["", f"\\renewcommand{{\\contentsname}}{{{tex_echappe(_('Sommaire'))}}}", r"\tableofcontents"]
    chapitre = None
    for s in doc.sections.all():
        if finale and not s.contenu.strip():
            continue  # une section laissée vide ne paraît pas dans la version finale
        if s.chapitre != chapitre:
            L += ["", f"\\chapter{{{tex_echappe(s.chapitre)}}}"]
            chapitre = s.chapitre
        if s.titre:
            L += ["", f"\\section{{{tex_echappe(s.titre)}}}"]
        texte = rendu.tex(s.contenu, doc, images) or r"\acompleter{" + tex_echappe(_("Section à rédiger")) + "}"
        L += ["", texte if s.titre else latex.remonter(texte)]
    return "\n".join(L + ["", r"\end{document}", ""])


def pdf(doc, finale=False):
    images = _images(doc)
    return latex.compiler(tex(doc, finale, images), [(i.fichier, bytes(i.contenu)) for i in images.values()],
                          nom="document")


def nom_pdf(doc, suffixe=""):
    """« Titre - v2.pdf » : sans les caractères refusés par un disque Windows ou un serveur de fichiers."""
    titre = "".join(" " if c in '\\/:*?"<>|' or ord(c) < 32 else c for c in doc.titre)
    return " ".join(f"{titre}{suffixe}".split()).strip(". ") + ".pdf"


def deposer(doc, utilisateur=None):
    """Compile la version finale et la range dans le dossier du client, sous un nouveau numéro."""
    octets = pdf(doc, finale=True)
    with transaction.atomic():
        DocumentProjet.objects.select_for_update().get(pk=doc.pk)  # un numéro de version à la fois
        dernier = ExportDocument.objects.filter(document=doc).first()
        version = (dernier.version if dernier else 0) + 1
        export = ExportDocument(document=doc, version=version, avec_couts=doc.cite_couts, tlp=doc.tlp,
                                cree_par=utilisateur)
        # Directement par le stockage : FieldFile.save remplacerait les espaces du nom.
        chemin = chemin_export(export, nom_pdf(doc, f" - v{version}"))
        export.fichier.name = export.fichier.storage.save(chemin, ContentFile(octets))
        export.save()
    return export

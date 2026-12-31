"""Texte d'un document : le Markdown réduit de la documentation, plus deux marques seules sur leur ligne.

- {{couts}} : les lignes du devis relié, en tableaux ;
- {{image:12|Légende}} : une image du document.

Une référence {{secret:…}} n'est jamais résolue ici : elle devient une zone à compléter.
"""
import re
import textwrap

from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from documentation import rendu as base

COUTS = "{{couts}}"
RE_COUTS = re.compile(r"\{\{\s*couts\s*\}\}")
RE_IMAGE = re.compile(r"\{\{image:(\d+)(?:\|([^{}\n]*))?\}\}")


def _sans_secret(md):
    return base.RE_SECRET.sub(lambda m: "[[" + _("secret à retirer : %(cle)s") % {"cle": m.group(1).replace("]", "")} + "]]", md)


def morceaux(md):
    """[(genre, valeur)] : « texte », « couts » ou « image » (identifiant, légende), dans l'ordre."""
    sortie, texte, code = [], [], False
    def vider():
        if any(x.strip() for x in texte):
            sortie.append(("texte", _sans_secret("\n".join(texte))))
        texte.clear()
    for ligne in (md or "").replace("\r", "").split("\n"):
        if ligne.startswith("```"):
            code = not code
        m = None if code else RE_IMAGE.fullmatch(ligne.strip())
        if m:
            vider()
            sortie.append(("image", (int(m.group(1)), (m.group(2) or "").strip())))
        elif not code and RE_COUTS.fullmatch(ligne.strip()):
            vider()
            sortie.append(("couts", None))
        else:
            texte.append(ligne)
    vider()
    return sortie


def cite_couts(md):
    return any(genre == "couts" for genre, _v in morceaux(md))


def images_citees(md):
    return [v[0] for genre, v in morceaux(md) if genre == "image"]


def manques(md, devis, images):
    """Ce qui empêche une version finale : zones à compléter, coûts sans devis, image retirée."""
    liste = []
    for genre, v in morceaux(md):
        if genre == "texte":
            liste += base.manques(v)
        elif genre == "couts" and not devis:
            liste.append(_("devis à relier pour afficher les coûts"))
        elif genre == "image" and v[0] not in images:
            liste.append(_("image retirée"))
    return list(dict.fromkeys(liste))


def _alerte(texte):
    return format_html('<p><mark class="a-completer">{}</mark></p>', texte)


def html(md, doc, montants=True):
    """Aperçu à l'écran. `montants` : la personne a accès aux devis."""
    from langues.nombres import montant
    images = {i.pk: i for i in doc.images.defer("contenu")}
    sortie = []
    for genre, v in morceaux(md):
        if genre == "texte":
            sortie.append(base.html(v))
        elif genre == "image":
            image = images.get(v[0])
            sortie.append(format_html('<figure><img src="{}" alt="{}" loading="lazy"><figcaption>{}</figcaption></figure>',
                                      reverse("document_image", args=[doc.pk, image.pk]), v[1] or image.nom, v[1])
                          if image else _alerte(_("Image retirée")))
        elif not doc.devis_id:
            sortie.append(_alerte(_("Reliez un devis dans les réglages pour afficher les coûts")))
        elif not montants:
            sortie.append(format_html('<p class="discret">{}</p>', _("Coûts du devis : réservés au module Commerce.")))
        else:
            for titre, lignes in ((_("Mise en place"), [x for x in doc.devis.lignes.all() if not x.recurrent]),
                                  (_("Abonnements, par mois"), [x for x in doc.devis.lignes.all() if x.recurrent])):
                if lignes:
                    corps = mark_safe("".join(  # noqa: S308 (chaque ligne passe par format_html)
                        format_html('<tr><td>{}</td><td class="nombre">{}</td></tr>', x.libelle, montant(x.total, 2))
                        for x in lignes))
                    sortie.append(format_html(
                        '<h3>{}</h3><div class="tableau-cadre"><table class="tableau"><tbody>{}<tr><th>{}</th>'
                        '<th class="nombre">{}</th></tr></tbody></table></div>',
                        titre, corps, _("Total"), montant(sum(x.total for x in lignes), 2)))
    return mark_safe("".join(sortie))  # noqa: S308 (tout le texte est échappé ci-dessus)


def html_modele(md):
    """Aperçu d'un texte d'exemple : aucun document derrière, donc ni montants ni images."""
    return mark_safe("".join(  # noqa: S308 (base.html échappe le texte)
        base.html(v) if genre == "texte" else _alerte(_("Coûts du devis") if genre == "couts" else _("Image retirée"))
        for genre, v in morceaux(md)))


def _secables(md):
    """Une zone à compléter est un cadre LaTeX qui ne passe pas à la ligne : une longue devient plusieurs."""
    def couper(m):
        return " ".join(f"[[{x}]]" for x in textwrap.wrap(m.group()[2:-2], 30))
    return base.RE_A_COMPLETER.sub(couper, md)


def tex(md, doc, images):
    """LaTeX d'un texte. `images` : {identifiant: ImageDocument}."""
    from annexes import latex
    sortie = []
    for genre, v in morceaux(md):
        if genre == "texte":
            sortie.append(base.tex(_secables(v)))
        elif genre == "image":
            image = images.get(v[0])
            sortie.append("\n".join(latex.figure(image.fichier, v[1])) if image
                          else r"\acompleter{" + base.tex_echappe(_("Image retirée")) + "}")
        elif doc.devis_id:
            sortie.append("\n".join(latex.couts(doc.devis)))
        else:
            sortie.append(r"\acompleter{" + base.tex_echappe(_("Coûts : aucun devis relié")) + "}")
    return "\n\n".join(sortie)

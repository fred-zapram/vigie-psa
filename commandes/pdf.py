"""PDF du bon de commande, à la charte, sur la même feuille de style que le devis.

Destiné au client : ni notes internes, ni fournisseurs, ni suivi d'approvisionnement.
"""
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from commercial.pdf import STATIQUE, totaux
from config.theme import chemin_local, theme_actif
from langues.services import en_langue_documents


@en_langue_documents
def html_bon(bc):
    lignes = list(bc.lignes.all())
    logo = chemin_local("logo")
    cesu = bool(bc.proposition and bc.proposition.cesu)
    return render_to_string("commandes/bon_pdf.html", {
        "bc": bc, "client": bc.client, "site": bc.client.sites.first(), "contact": bc.contact,
        "lignes": lignes, "remises": any(l.remise for l in lignes), "cesu": cesu,
        "t": totaux(bc, cesu=cesu), "date": bc.confirme_le or timezone.localdate(bc.cree_le),
        "emetteur": settings.DEVIS_EMETTEUR, "salarie": settings.DEVIS_CESU_SALARIE if cesu else "",
        "couleurs": theme_actif()["couleurs"], "logo": Path(logo).as_uri() if logo else ""})


def pdf_bon(bc):
    from weasyprint import HTML  # import tardif : bibliothèques système (Pango) chargées au besoin

    return HTML(string=html_bon(bc), base_url=STATIQUE.as_uri() + "/").write_pdf()

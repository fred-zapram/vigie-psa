"""Dépôt automatique du PDF sans les secrets dans le dossier du client, sur le serveur de fichiers."""
import logging
from datetime import timedelta

from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.translation import gettext as _

import fichiers
from langues.services import en_langue_documents

from . import pdf_charte
from .models import Documentation

log = logging.getLogger(__name__)

# On attend la fin de la saisie : un seul PDF pour une série de sections enregistrées.
CALME = timedelta(minutes=3)


@en_langue_documents
def chemin(doc):
    """Nom distinct de la copie client chiffrée, rangée dans le même dossier."""
    nom = _("%(valeur)s - Documentation permanente - sans les secrets") % {"valeur": doc.client.code_client}
    return f"{doc.client.dossier_nextcloud.rstrip('/')}/Documentation permanente/{nom}.pdf"


def a_deposer():
    """[(documentation, date de sa dernière modification)] : PDF absent ou dépassé, saisie terminée."""
    limite, liste = timezone.now() - CALME, []
    for doc in Documentation.objects.select_related("client").prefetch_related("sections"):
        modifiee = doc.derniere_modification()
        if modifiee == doc.pdf_depose_pour or modifiee > limite or not doc.client.dossier_nextcloud:
            continue
        if doc.pdf_depose_pour or any(s.contenu.strip() for s in doc.sections.all()):
            liste.append((doc, modifiee))
    return liste


def deposer_les_pdf():
    """Dépose les PDF en retard et renvoie leur nombre. Une panne du serveur de fichiers remonte (OSError)."""
    if not fichiers.distant():
        return 0
    stockage, nombre = fichiers.stockage(), 0
    for doc, modifiee in a_deposer():
        try:
            octets = pdf_charte.pdf(doc)
        except Exception:  # noqa: BLE001 : un document illisible ne bloque pas les autres
            log.exception("PDF de la documentation %s : mise en page impossible", doc.pk)
            continue
        stockage.remplacer(chemin(doc), ContentFile(octets))
        # update() : ne touche pas modifie_le, sinon le PDF serait aussitôt dépassé.
        Documentation.objects.filter(pk=doc.pk).update(pdf_depose_pour=modifiee)
        nombre += 1
    return nombre

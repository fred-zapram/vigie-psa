"""Logo d'un client : fichier d'origine dans son dossier, sur le serveur de fichiers, comme ses autres documents.

La base garde seulement une copie réduite, pour l'affichage : la liste des clients reste rapide et complète même
quand le serveur de fichiers ne répond pas. Le fichier d'origine y attend son dépôt, puis en est effacé.
"""
from django.core.files.base import ContentFile

import fichiers

from .models import LogoClient

EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def chemin(logo):
    """<dossier du client>/Logo.png : les dossiers portent le code du client, jamais son nom."""
    return f"{logo.client.dossier_nextcloud.rstrip('/')}/Logo.{EXTENSIONS[logo.type_mime]}"


def deposer_les_logos():
    """Range les logos en attente et renvoie leur nombre. Une panne du serveur de fichiers remonte (OSError).

    Un client dont le dossier n'est pas encore créé (suspect, prospect) attend son passage au statut Client."""
    if not fichiers.distant():
        return 0
    stockage, nombre = fichiers.stockage(), 0
    attente = LogoClient.objects.filter(a_deposer=True, client__dossier_a_creer=False).exclude(
        client__dossier_nextcloud="").select_related("client").defer("contenu")
    for logo in attente[:50]:
        cible = chemin(logo)
        stockage.remplacer(cible, ContentFile(bytes(logo.original)))
        if logo.fichier and logo.fichier != cible:
            stockage.delete(logo.fichier)  # l'ancien logo, dans un autre format
        # Filtre sur la date : un logo remplacé pendant l'envoi reste à déposer.
        LogoClient.objects.filter(pk=logo.pk, modifie_le=logo.modifie_le).update(
            a_deposer=False, original=b"", fichier=cible)
        nombre += 1
    return nombre

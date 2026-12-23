"""Dépose sur le serveur de fichiers le PDF sans les secrets des documentations modifiées (tâche planifiée)."""
from django.core.management.base import BaseCommand, CommandError

import fichiers
from documentation.depot import deposer_les_pdf


class Command(BaseCommand):
    help = "Dépose dans le dossier de chaque client le PDF à jour de sa documentation, sans les secrets."

    def handle(self, *args, **options):
        try:
            nombre = deposer_les_pdf()
        except OSError as e:
            raise CommandError(f"{fichiers.nom_serveur()} : {e}. Nouvel essai au prochain passage.") from e
        if nombre:
            self.stdout.write(f"{nombre} PDF de documentation déposé(s).")

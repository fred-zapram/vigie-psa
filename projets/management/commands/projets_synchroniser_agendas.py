"""Rattrape la synchronisation des agendas de planning (serveur d'agenda injoignable un moment, etc.)."""
from django.core.management.base import BaseCommand

from projets.agenda import AgendaIndisponible, actif, synchroniser
from projets.models import AgendaPlanning


class Command(BaseCommand):
    help = "Écrit dans l'agenda de l'entreprise (choisi à l'installation) de chaque membre de l'équipe ses tâches et projets planifiés."

    def handle(self, *args, **options):
        if not actif():
            self.stdout.write("Aucun agenda d'entreprise connecté : rien à synchroniser.")
            return
        for reglage in AgendaPlanning.objects.filter(actif=True).exclude(agenda="").select_related("utilisateur"):
            try:
                ecrits, effaces = synchroniser(reglage)
            except AgendaIndisponible as e:
                self.stderr.write(f"{reglage.utilisateur} : {e}")
            else:
                self.stdout.write(f"{reglage.utilisateur} : {ecrits} écrit(s), {effaces} effacé(s)")

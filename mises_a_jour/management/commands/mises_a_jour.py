"""Tâche planifiée des mises à jour (chaque minute dans psa_planificateur, ou cron / Coolify).

1. confirme les déploiements lancés (nouvelle version en ligne, ou « à vérifier » au bout d'une heure) ;
2. appelle le webhook de redéploiement pour un déploiement programmé dont l'heure est passée ;
3. une fois par jour, relit le journal des versions publiées (pastille du menu Réglages).
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from mises_a_jour import services
from mises_a_jour.models import Reglage


class Command(BaseCommand):
    help = "Lance les déploiements programmés et recherche chaque jour les nouvelles versions publiées."

    def handle(self, *args, **options):
        services.a_jour_depuis_lancement()
        if services.lancer_les_echus():
            self.stdout.write("Webhook de redéploiement appelé.")
        reglage = Reglage.obtenir()
        if not reglage.verifie_le or timezone.now() - reglage.verifie_le > services.VERIFICATION_AUTO:
            try:
                nouvelles = services.rechercher()
            except services.ErreurMiseAJour as e:
                self.stderr.write(str(e))
            else:
                if nouvelles:
                    self.stdout.write(f"Version {nouvelles[0]['version']} disponible.")

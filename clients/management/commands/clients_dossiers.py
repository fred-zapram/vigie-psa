"""Crée sur le serveur de fichiers le dossier des clients qui n'en ont pas encore, avec ses sous-dossiers
(réglage CLIENTS_SOUS_DOSSIERS ; tâche planifiée).

Seulement au statut Client, comme le coffre 1Password : un suspect, un prospect ou un ancien client
importé reste « à créer », et son dossier suit s'il passe au statut Client. Y range aussi les logos,
les devis, les bons de commande et les factures en attente (envois/depot.py).

    python manage.py clients_dossiers               # clients au statut Client (chaque minute dans psa_planificateur)
    python manage.py clients_dossiers --existants   # y ajoute tous les clients déjà enregistrés,
                                                    # et complète les sous-dossiers de ceux qui ont un dossier

Hors de la requête web : une panne du serveur de fichiers n'empêche ni ne ralentit la création d'un
client, le dossier est retenté au passage suivant.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

import fichiers
from clients.logos import deposer_les_logos
from clients.models import Client

PAR_PASSAGE = 50  # un gros import ne doit pas retarder les autres tâches


class Command(BaseCommand):
    help = "Crée le dossier des clients (statut Client) sur le serveur de fichiers."

    def add_arguments(self, parser):
        parser.add_argument("--existants", action="store_true",
                            help="Créer aussi le dossier et les sous-dossiers des clients déjà enregistrés, au statut Client.")

    def handle(self, *args, existants=False, **options):
        if not fichiers.distant():
            if existants:
                raise CommandError("Aucun serveur de fichiers n'est configuré.")
            return
        if existants:
            Client.objects.update(dossier_a_creer=True)
        attente = Client.objects.filter(dossier_a_creer=True, statut=Client.Statut.CLIENT)
        stockage, crees = fichiers.stockage(), 0
        for pk, dossier in list(attente.order_by("-pk").values_list("pk", "dossier_nextcloud")[:PAR_PASSAGE]):
            try:
                if dossier:
                    stockage.preparer_dossier(dossier, settings.CLIENTS_SOUS_DOSSIERS)
            except OSError as e:  # serveur injoignable ou accès refusé : inutile d'insister
                raise CommandError(f"{fichiers.nom_serveur()} : {e}. Nouvel essai au prochain passage.") from e
            Client.objects.filter(pk=pk).update(dossier_a_creer=False)
            crees += 1
        from envois.depot import deposer_les_documents  # import tardif : envois dépend de clients
        try:
            logos = deposer_les_logos()
            documents = deposer_les_documents(existants)
        except OSError as e:
            raise CommandError(f"{fichiers.nom_serveur()} : {e}. Nouvel essai au prochain passage.") from e
        if logos:
            self.stdout.write(f"{logos} logo(s) rangé(s) dans le dossier de leur client.")
        if documents:
            self.stdout.write(f"{documents} devis, bon(s) de commande ou facture(s) rangé(s).")
        if crees:
            self.stdout.write(f"{crees} dossier(s) de client prêt(s), {attente.count()} en attente.")

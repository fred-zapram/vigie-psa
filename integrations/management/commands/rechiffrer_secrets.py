"""Réécrit les secrets gardés en base avec DJANGO_SECRET_KEY et le chiffrement du moment.

À lancer après un changement de DJANGO_SECRET_KEY (l'ancienne étant dans DJANGO_SECRET_KEY_FALLBACKS),
ou une fois pour passer à AES-256 les valeurs écrites jusqu'à la 2.6.0. N'affiche jamais une valeur.
"""
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from integrations.chiffrement import chiffrer, dechiffrer

# (modèle, champs chiffrés). SecretConnecteur et BoiteEnvoi donnent en plus leur `contexte`.
CHAMPS = (
    ("integrations.SecretConnecteur", ("chiffree",)),
    ("integrations_unifi.CleUniFi", ("chiffree",)),
    ("comptes.AppAuthentification", ("secret_chiffre",)),
    ("envois.BoiteEnvoi", ("mot_de_passe_chiffre",)),
    ("mises_a_jour.Reglage", ("webhook_chiffre", "jeton_chiffre")),
)


class Command(BaseCommand):
    help = "Réécrit les secrets de la base avec la clé et le chiffrement du moment (AES-256-GCM)."

    def handle(self, *args, **options):
        reecrits, illisibles = 0, []
        for nom, champs in CHAMPS:
            modele = apps.get_model(nom)
            for pk in list(modele.objects.values_list("pk", flat=True)):
                with transaction.atomic():
                    objet = modele.objects.select_for_update().filter(pk=pk).first()
                    if objet is None:
                        continue
                    contexte, maj = getattr(objet, "contexte", ""), {}
                    for champ in champs:
                        chiffre = getattr(objet, champ)
                        if not chiffre:
                            continue
                        valeur = dechiffrer(chiffre, contexte)
                        if valeur:
                            maj[champ] = chiffrer(valeur, contexte)
                        else:
                            illisibles.append(f"{modele._meta.verbose_name} n° {pk}")
                    if maj:
                        modele.objects.filter(pk=pk).update(**maj)
                        reecrits += len(maj)
        self.stdout.write(f"{reecrits} secret(s) réécrit(s).")
        if illisibles:
            raise CommandError("Illisibles, laissés tels quels (à saisir de nouveau) : " + ", ".join(illisibles))

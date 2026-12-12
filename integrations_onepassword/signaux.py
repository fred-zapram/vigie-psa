"""Création du coffre à l'arrivée d'un client : à sa création, ou quand il passe au statut voulu.

Le coffre est créé après la validation de la transaction. Une panne de 1Password n'empêche
jamais d'enregistrer le client : le coffre reste « en attente » et la synchronisation « Coffres »
(toutes les 15 minutes) ou le bouton de la fiche client le reprend.
"""
import logging

from django.db import transaction

log = logging.getLogger("integrations")


def retenir_statut(sender, instance, **kwargs):
    instance._statut_1password = instance.__dict__.get("statut")


def apres_enregistrement(sender, instance, created, raw=False, **kwargs):
    if raw:  # chargement de données (loaddata)
        return
    avant = getattr(instance, "_statut_1password", None)
    instance._statut_1password = instance.statut
    if not created and avant == instance.statut:
        return
    pk = instance.pk
    transaction.on_commit(lambda: creer_si_besoin(pk))


def creer_si_besoin(pk):
    from clients.models import Client
    from integrations.registre import actif

    from . import coffres, sdk
    try:
        connecteur = actif(coffres.CODE)
        if connecteur is None:
            return
        client = Client.objects.filter(pk=pk).first()
        if client is None or not coffres.concerne(connecteur, client) or coffres.a_un_coffre(client):
            return
        if not connecteur.secret_present("jeton"):
            coffres.mettre_en_attente(client, "jeton absent")
            return
        coffres.creer(connecteur, client)
    except sdk.Erreur1Password as e:
        log.warning("Coffre 1Password du client %s en attente : %s", pk, e)
    except Exception:  # noqa: BLE001 : rien ne doit bloquer l'enregistrement d'un client
        log.exception("Coffre 1Password du client %s : échec inattendu", pk)

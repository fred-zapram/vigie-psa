"""Rattachement d'un site Datto RMM à un client, et ce qui en découle : tickets et parc.

Dans l'ordre : le code client (CUAAMM-XXXX) ou l'ancien numéro du client écrit dans le nom ou la
description du site, puis un nom de site identique à celui d'un seul client. Un choix fait à la main
l'emporte toujours.
"""
import re

from django.db import transaction
from django.utils.translation import gettext as _

from clients.models import Client
from importation.champs import normaliser
from support import services
from support.models import Ticket

# Le code peut être collé à un « _ » (ACME_CU2701-0042) ou écrit avec une espace ou un « _ » au lieu du tiret.
MOTIF_CODE_CLIENT = re.compile(r"(?<![A-Z0-9])CU(\d{4})[\s_\-\u2010-\u2015]?(\d{4,})(?!\d)", re.IGNORECASE)
FORMES_JURIDIQUES = {"sarl", "sas", "sasu", "eurl", "eirl", "ei", "sa", "sci", "scp", "scop", "snc", "selarl",
                     "selas", "gie"}


def client_par_code(*textes):
    """Client dont le code (CUAAMM-XXXX) ou l'ancien numéro figure dans l'un des textes."""
    for texte in textes:
        for mois, numero in MOTIF_CODE_CLIENT.findall(texte or ""):
            client = Client.objects.filter(code_client__iexact=f"CU{mois}-{numero}").first()
            if client:
                return client
    return _client_par_ancien_numero(textes)


def _client_par_ancien_numero(textes):
    """Client repris d'un autre outil (Dolibarr…) : son ancien numéro est souvent celui écrit dans Datto."""
    textes = [f" {normaliser(t)} " for t in textes if t]
    if not textes:
        return None
    trouves = {}
    for pk, reference in Client.objects.exclude(reference_externe="").values_list("pk", "reference_externe"):
        ref = normaliser(reference)
        # Un numéro sans lettre se confondrait avec un code postal ou un téléphone.
        if len(ref) < 5 or not re.search(r"[a-z]", ref) or not re.search(r"\d", ref):
            continue
        if any(f" {ref} " in t for t in textes):
            trouves[pk] = ref
    return Client.objects.get(pk=next(iter(trouves))) if len(trouves) == 1 else None


def _nom_comparable(nom):
    """« S.A.R.L. Menuiserie Duval » et « MENUISERIE DUVAL » : même client."""
    mots = re.sub(r"\bs a (r l|s)\b", lambda m: "sarl" if m[1] == "r l" else "sas", normaliser(nom)).split()
    while len(mots) > 1 and mots[0] in FORMES_JURIDIQUES:
        mots.pop(0)
    while len(mots) > 1 and mots[-1] in FORMES_JURIDIQUES:
        mots.pop()
    return " ".join(mots)


def client_par_nom(nom):
    """Client qui porte exactement ce nom, s'il est seul à le porter (homonymes : personne ne tranche)."""
    cherche = _nom_comparable(nom)
    if not cherche:
        return None
    trouves = [pk for pk, n in Client.objects.exclude(
        statut__in=(Client.Statut.SUSPECT, Client.Statut.ANCIEN, Client.Statut.ARCHIVE))
               .values_list("pk", "nom") if _nom_comparable(n) == cherche]
    return Client.objects.get(pk=trouves[0]) if len(trouves) == 1 else None


def rattacher_tout_seul(lien, connecteur, journal=None):
    """Pose le client du site s'il se reconnaît (sans enregistrer). Vrai si le client a changé."""
    donnees = lien.donnees or {}
    if donnees.get("manuel"):
        return False
    trouve, moyen = None, ""
    if connecteur.reglage("associer_par_code"):
        trouve, moyen = client_par_code(lien.libelle, donnees.get("description")), "son code client"
    # Le nom ne sert qu'à un site encore sans client : il ne remplace jamais un rattachement existant.
    if trouve is None and lien.client_id is None and connecteur.reglage("associer_par_nom"):
        trouve, moyen = client_par_nom(lien.libelle), "son nom"
    if trouve is None or trouve.pk == lien.client_id:
        return False
    lien.client = trouve
    if journal is not None:
        journal.note(f"Site « {lien.libelle} » rattaché à {trouve.code_client} par {moyen}.")
    return True


@transaction.atomic
def reprendre_tickets(lien, ancien=None):
    """Donne le client du site aux tickets d'alerte déjà ouverts sans client.

    `ancien` : client précédent du site ; ses tickets d'alerte auxquels personne n'a touché suivent aussi.
    Renvoie le nombre de tickets repris.
    """
    if lien.client is None:
        return 0
    ouverts = (Ticket.objects.filter(alertes_datto__site=lien).exclude(statut__in=Ticket.STATUTS_TERMINES).distinct())
    tickets = list(ouverts.filter(client__isnull=True))
    if ancien and ancien.pk != lien.client_id:
        tickets += list(ouverts.filter(client=ancien, statut=Ticket.Statut.NOUVEAU, saisies_temps__isnull=True))
    for ticket in tickets:
        ticket.client = lien.client
        ticket.site = lien.client.sites.first()
        ticket.calculer_sla()  # le type de client peut changer la politique SLA
        ticket.save()
        services.evenement(ticket, _("Client %(client)s repris du site Datto RMM « %(site)s ».") % {
            "client": lien.client.nom, "site": lien.libelle})
    return len(tickets)

"""Trames de départ de la documentation : le squelette Markdown proposé dans une section vide.

Une trame est rattachée à la clé d'une section ; les modèles de départ (modeles_depart.py) la
recopient, puis elle se modifie dans « Documentation › Modèles ».
"""
import re

TRAMES = {
    "reseau": (
        "## Accès Internet\n\n| Élément | Valeur |\n|---|---|\n| Opérateur | [[opérateur]] |\n"
        "| Box / routeur | [[modèle]] |\n| IP publique | [[fixe ou dynamique]] |\n| Admin box | {{secret:box_admin}} |\n\n"
        "## Plan d'adressage\n\n| VLAN | Réseau | Usage |\n|---|---|---|\n| 1 | [[192.168.1.0/24]] | Bureautique |\n\n"
        "## Wi-Fi\n\n- SSID : [[nom]]\n- Clé : {{secret:wifi_bureau}}"),
    "serveurs": (
        "## [[Nom du serveur]]\n\n| Élément | Valeur |\n|---|---|\n| Modèle | [[modèle]] |\n| Adresse IP | [[ip]] |\n"
        "| Rôle | [[rôle]] |\n| Compte admin | {{secret:serveur_admin}} |\n\nSauvegarde : [[où, quand, rétention]]"),
    "imprimantes": "| Imprimante | Emplacement | IP | Pilote |\n|---|---|---|---|\n| [[modèle]] | [[pièce]] | [[ip]] | [[pilote]] |",
    "comptes": "| Compte | Usage | Secret |\n|---|---|---|\n| [[compte]] | [[usage]] | {{secret:nom_de_la_cle}} |",
    "apns": (
        "Le compte Apple (géré) ci-dessous est utilisé pour l'obtention des certificats APNs du MDM.\n\n"
        "| Élément | Valeur |\n|---|---|\n| Identifiant | [[apns@domaine-du-client.fr]] |\n"
        "| Mot de passe | {{secret:appleid_apns_pwd}} |"),
    "contacts": (
        "| Rôle | Nom | Téléphone | Contrat ou n° de client |\n|---|---|---|---|\n"
        "| Opérateur Internet | [[nom]] | [[téléphone]] | [[n° de client]] |\n"
        "| Éditeur métier | [[nom]] | [[téléphone]] | [[n° de contrat]] |"),
    "internet": (
        "| Élément | Valeur |\n|---|---|\n| Opérateur | [[opérateur]] |\n| Box / routeur | [[modèle]] |\n"
        "| Admin box | {{secret:box_admin}} |\n| Réseau Wi-Fi | [[nom]] |\n| Clé Wi-Fi | {{secret:wifi_bureau}} |"),
    "sauvegardes": (
        "| Données | Destination | Fréquence | Conservation |\n|---|---|---|---|\n"
        "| [[quoi]] | [[où]] | [[fréquence]] | [[durée]] |\n\nDernier test de restauration : [[date et résultat]]"),
    "decisions": "| Date | Décision | Raison |\n|---|---|---|\n| [[date]] | [[choix]] | [[raison]] |",
    "depannage": "## [[Symptôme]]\n\nCause : [[cause]]\n\nSolution : [[solution]]",
    "reste": "| Action | Priorité | Responsable |\n|---|---|---|\n| [[action]] | [[priorité]] | [[qui]] |",
    "fiche": (
        "| Élément | Valeur |\n|---|---|\n| Hébergement | [[serveur]] |\n| Adresse | [[adresse]] |\n"
        "| Version | [[version]] |\n| Compte admin | {{secret:service_admin}} |"),
    "gia": (
        "## Arrivée d'un salarié\n\n1. Créer le compte [[annuaire]]\n2. Attribuer la licence\n3. Ajouter aux groupes\n\n"
        "## Départ d'un salarié\n\n1. Bloquer la connexion\n2. Transférer la boîte mail\n3. Retirer la licence"),
    "pra": (
        "## Scénarios\n\n| Incident | Impact | Reprise |\n|---|---|---|\n"
        "| Panne du poste principal | [[impact]] | [[procédure]] |\n"
        "| Rançongiciel | [[impact]] | Restauration depuis [[sauvegarde hors ligne]] |\n\n"
        "## Contacts d'urgence\n\n- [[nom, téléphone]]"),
}


def trame(cle):
    """La trame d'une section, y compris dans un chapitre ajouté (site2-reseau, service1-fiche…)."""
    return TRAMES.get(re.sub(r"^[a-z]+\d+-", "", cle), "")

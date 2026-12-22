"""Nomenclature des éléments des coffres clients (option B, « Domaine - Objet - Rôle »).

Un seul endroit à changer si la convention évolue : la page « Nomenclature » du connecteur,
la note « Lisez-moi » posée dans chaque nouveau coffre et les titres des mots de passe générés
par le PSA en découlent.

Le titre d'un élément est aussi la clé citée dans la Documentation permanente :
{{secret:Réseau - Wi-Fi Bureau}}. Le coffre porte déjà le nom du client : seules les
clés d'API le répètent (« API - Mosyle - Menuiserie Duval »), car on les cherche d'un client à l'autre.
"""
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

SEPARATEUR = " - "


@dataclass(frozen=True)
class Domaine:
    nom: str          # premier mot du titre, jamais traduit (c'est une clé dans 1Password)
    contenu: str      # ce qu'on y range
    categorie: str    # catégorie 1Password (valeur de onepassword.ItemCategory)
    libelle_categorie: str
    exemple: str

    @property
    def etiquette(self):
        return "psa/" + self.nom.lower().replace("é", "e").replace(" ", "-")


DOMAINES = (
    Domaine("Poste", _("PC, Mac, tablettes : admin local, BitLocker, FileVault, BIOS"),
            "Login", _("Connexion"), "Poste - MAC-COMPTA - FileVault"),
    Domaine("Serveur", _("Serveurs, NAS, hyperviseurs, iDRAC ou iLO"),
            "Server", _("Serveur"), "Serveur - NAS-01 - Admin"),
    Domaine("Réseau", _("Box, pare-feu, switchs, bornes, Wi-Fi, VPN"),
            "Router", _("Routeur sans fil (Wi-Fi), Connexion (le reste)"), "Réseau - Wi-Fi Invités"),
    Domaine("M365", _("Microsoft 365, Entra ID, Intune, Exchange"),
            "Login", _("Connexion"), "M365 - Admin global"),
    Domaine("Google", _("Google Workspace"), "Login", _("Connexion"), "Google - Super admin"),
    Domaine("Apple", _("Apple Business Manager, comptes Apple gérés, certificat APNs"),
            "Login", _("Connexion"), "Apple - ABM - Administrateur"),
    Domaine("Cloud", _("Nom de domaine, hébergeur, sauvegarde en ligne, logiciels en ligne"),
            "Login", _("Connexion"), "Cloud - OVH - Domaine"),
    Domaine("Logiciel", _("Licences, logiciels métier installés sur place"),
            "SoftwareLicense", _("Licence logicielle"), "Logiciel - Sage - Licence"),
    Domaine("API", _("Clés lues par les connecteurs du PSA (Mosyle, Datto…)"),
            "ApiCredentials", _("Identifiant API"), "API - Mosyle - Menuiserie Duval"),
    Domaine("Vigie PSA", _("Éléments gérés par le PSA : mots de passe de l'image disque et de la copie PDF"),
            "Password", _("Mot de passe"), "Vigie PSA - DMG CU2611-0004-IDs"),
)
DOMAINE_PSA = "Vigie PSA"
ANCIEN_DOMAINE_PSA = "Zapram"  # nom d'avant la 2.0 : encore reconnu, plus jamais écrit
PAR_NOM = {d.nom: d for d in DOMAINES}
ROLES = (_("Admin"), _("Admin local"), _("Utilisateur"), _("Récupération"), _("Licence"))


# Champs d'un élément du domaine API. Le modèle « Identifiant API » de 1Password ne laisse pas renommer ses
# champs : on garde les siens et on ajoute seulement ce qui manque (lecture : integrations_mosyle/cles.py).
CHAMPS_API = (
    (_("Nom d'utilisateur (username)"), _("E-mail du compte réservé à l'API"), _("champ du modèle, à garder tel quel")),
    (_("Identifiant masqué (credential)"), _("Jeton ou clé d'API"), _("champ du modèle, à garder tel quel")),
    (_("« mot de passe »"), _("Mot de passe du compte, si le logiciel le demande (Mosyle)"),
     _("à ajouter : Ajouter un champ › Mot de passe")),
    (_("Nom d'hôte (hostname)"), _("Adresse de l'API, seulement si elle n'est pas celle par défaut"), _("facultatif")),
)


def titre(domaine, objet, role=""):
    return SEPARATEUR.join(p.strip() for p in (domaine, objet, role) if p and p.strip())


def domaine_de(titre_element):
    """Le domaine d'un titre « Domaine - … », ou None (ancien nom, à renommer au fil de l'eau)."""
    premier = str(titre_element).split(SEPARATEUR, 1)[0].strip()
    if premier == ANCIEN_DOMAINE_PSA:
        premier = DOMAINE_PSA
    return PAR_NOM.get(premier)


# Mots de passe gérés par le PSA (domaine Vigie PSA), avec les anciens noms encore reconnus
# (« Zapram - … » d'avant la 2.0, puis dmg_/pdf_).
def mot_de_passe_image(volume):
    return titre(DOMAINE_PSA, f"DMG {volume}")


def mot_de_passe_copie_pdf(volume):
    return titre(DOMAINE_PSA, f"PDF {volume}")


def noms_image(volume):
    return [mot_de_passe_image(volume), titre(ANCIEN_DOMAINE_PSA, f"DMG {volume}"), f"dmg_{volume}"]


def noms_copie_pdf(volume):
    """Ordre de recherche du mot de passe de la copie client : PDF, puis celui de l'image."""
    return [mot_de_passe_copie_pdf(volume), titre(ANCIEN_DOMAINE_PSA, f"PDF {volume}"), f"pdf_{volume}",
            *noms_image(volume)]


TITRE_LISEZ_MOI = titre(DOMAINE_PSA, "Lisez-moi")


def texte_lisez_moi(code_client):
    lignes = [
        f"Coffre du client {code_client}, créé par le PSA.",
        "",
        "Titre de chaque élément : « Domaine - Objet - Rôle » (rôle omis s'il n'y en a qu'un).",
        "L'objet est le nom de l'appareil ou du service tel qu'il figure dans le parc.",
        "Le titre est la clé citée dans la Documentation permanente : {{secret:<titre>}}.",
        "",
        "Domaines (étiquette psa/<domaine>) :",
    ]
    lignes += [f"- {d.nom} : {d.contenu} (ex. {d.exemple})" for d in DOMAINES]
    lignes += ["", "Rôles conseillés : " + ", ".join(str(r) for r in ROLES) + "."]
    return "\n".join(str(l) for l in lignes)

"""Chapitrages types de départ et chapitres prêts à l'emploi.

La migration 0002 en fait des lignes modifiables (« Modèles de document »). Titres et indications passent
dans la langue de l'installation (langues/donnees_depart.py) ; les textes d'exemple restent en français,
comme les trames de la documentation. {client} et {societe} sont remplacés à la création du document.

plan : [(clé, chapitre, section, ce qu'on y met, texte d'exemple)]. Section vide : le texte se range
directement sous le chapitre.
"""
from django.utils.translation import gettext_noop as _

from .rendu import COUTS

SITUATION = (
    "**{client}** est [[activité, effectif, lieu]].\n\nLe parc informatique :\n\n- [[nombre]] PC\n- [[nombre]] Mac\n"
    "- [[nombre]] iPhone et iPad\n\nServices en place :\n\n- [[messagerie et annuaire]]\n- [[partage de fichiers]]\n"
    "- [[prestataires actuels]]")
BESOINS = (
    "{client} a sollicité {societe} afin de :\n\n- [[simplifier la gestion des postes]]\n"
    "- [[mieux protéger les données]]\n- [[accueillir plus vite les nouveaux collaborateurs]]")
IDENTITES = "[[Annuaire retenu, connexion unique, double authentification, arrivées et départs.]]"
SAUVEGARDES = (
    "| Données | Destination | Fréquence | Conservation |\n|---|---|---|---|\n"
    "| [[quoi]] | [[où]] | [[fréquence]] | [[durée]] |\n\nUn test de restauration est prévu [[quand]].")
ETAPES = (
    "1. [[Récupération des accès et des licences]]\n2. [[Configuration des services]]\n"
    "3. [[Essai sur quelques appareils]]\n4. [[Déploiement]]\n5. [[Remise de la documentation]]")
CALENDRIER = "| Étape | Période | Présence du client |\n|---|---|---|\n| [[étape]] | [[dates]] | [[oui ou non]] |"
CHANGEMENT = (
    "Les nouveaux outils changent des habitudes de travail. {societe} accompagne les utilisateurs : "
    "[[message d'annonce, prise en main, référent interne]].")
SUPPORT = (
    "Après la mise en œuvre, {societe} propose au choix :\n\n- un support à la demande, [[tarif]]\n"
    "- un contrat de support, [[contenu et tarif]]")
RISQUES = (
    "| Risque | Conséquence | Réponse prévue |\n|---|---|---|\n| [[risque]] | [[conséquence]] | [[parade ou retour arrière]] |")
SCHEMA = "[[Insérer ici le schéma d'ensemble (bouton « Image »).]]"

MODELES = [
    {"nom": _("Étude de modernisation du SI"), "pour_qui": _("Projet large : serveurs, réseau, identités"), "plan": [
        ("enjeux", _("Synthèse de l'offre"), _("Compréhension des enjeux"), _("Ce que le client veut obtenir, en quelques points"),
         "Les enjeux de {client} :\n\n- [[enjeu]]\n- [[enjeu]]"),
        ("methode", _("Synthèse de l'offre"), _("Méthode"), _("Comment le projet sera conduit"), "[[Façon de travailler, étapes, interlocuteurs.]]"),
        ("serveurs", _("État des lieux"), _("Serveurs"), _("Rôles, âge, versions, risques"),
         "| Serveur | Rôle | Système | Constat |\n|---|---|---|---|\n| [[nom]] | [[rôle]] | [[version]] | [[constat]] |"),
        ("reseau", _("État des lieux"), _("Réseau"), _("Accès Internet, pare-feu, Wi-Fi"), "[[Accès Internet, pare-feu, commutateurs, Wi-Fi.]]"),
        ("postes", _("État des lieux"), _("Postes de travail"), _("Nombre, système, gestion actuelle"), "[[Nombre de postes, systèmes, gestion actuelle.]]"),
        ("cadre", _("État des lieux"), _("Cadre technique"), _("Contraintes, contrats en cours, logiciels métier"), "[[Contraintes, contrats en cours, logiciels métier.]]"),
        ("ensemble", _("Proposition"), _("Vue d'ensemble"), _("La cible en un schéma et quelques phrases"), "[[La solution en quelques phrases.]]\n\n" + SCHEMA),
        ("identites", _("Proposition"), _("Gestion des identités"), _("Annuaire, connexion unique, arrivées et départs"), IDENTITES),
        ("fichiers", _("Proposition"), _("Partage de fichiers"), _("Cloud ou stockage interne, droits d'accès"), "[[Solution retenue, droits d'accès, migration des données.]]"),
        ("sauvegardes", _("Proposition"), _("Sauvegardes"), _("Quoi, où, combien de temps"), SAUVEGARDES),
        ("services", _("Proposition"), _("Services d'infrastructure"), _("DNS, DHCP, VPN, Wi-Fi"), "[[DNS, DHCP, VPN, authentification du Wi-Fi.]]"),
        ("terminaux", _("Évolutions futures"), _("Gestion des terminaux"), _("Ce qui pourra venir ensuite"), "[[Gestion moderne des postes et des mobiles.]]"),
        ("logiciels", _("Évolutions futures"), _("Logiciels et sécurité"), _("Déploiement, mises à jour, protection"), "[[Déploiement des logiciels, mises à jour, protection des postes.]]"),
        ("etapes", _("Mise en œuvre"), _("Étapes"), _("Ordre des travaux"), ETAPES),
        ("calendrier", _("Mise en œuvre"), _("Calendrier"), _("Périodes et présence attendue du client"), CALENDRIER),
        ("couts", _("Résumé des coûts"), "", _("Repris du devis relié au document"), COUTS),
        ("support", _("Support"), "", _("Facultatif : laisser vide pour ne pas en parler"), SUPPORT)]},
    {"nom": _("Gestion moderne de parc"), "pour_qui": _("Mise en place d'un MDM, Apple ou mixte"), "plan": [
        ("situation", _("État des lieux"), _("Situation actuelle"), _("Activité, parc, services, prestataires"), SITUATION),
        ("besoins", _("État des lieux"), _("Besoins exprimés"), _("Ce que le client a demandé"), BESOINS),
        ("securite", _("État des lieux"), _("Questions de sécurité"), _("Risques de la situation actuelle"),
         "Sans gestion centralisée, {client} ne peut ni vérifier la configuration des appareils, ni les verrouiller ou "
         "les effacer à distance en cas de perte.\n\n[[Autres points relevés.]]"),
        ("principe", _("Proposition"), _("Principe de fonctionnement"), _("La solution en quelques phrases"), "[[La solution en quelques phrases.]]"),
        ("ensemble", _("Proposition"), _("Schéma d'ensemble"), _("Annuaire, MDM, appareils, applications"), SCHEMA),
        ("identites", _("Proposition"), _("Gestion des identités"), _("Annuaire, connexion unique, arrivées et départs"), IDENTITES),
        ("mdm", _("Proposition"), _("Gestion de flotte (MDM)"), _("Outil retenu, inscription, règles appliquées"),
         "Outil retenu : [[MDM]].\n\n- inscription automatique des appareils neufs\n- [[règles de sécurité appliquées]]\n- verrouillage et effacement à distance"),
        ("applications", _("Proposition"), _("Applications"), _("Catalogue, installation, mises à jour"), "[[Applications installées d'office, catalogue en libre-service, mises à jour.]]"),
        ("terminaux", _("Proposition"), _("Terminaux"), _("Modèles, achat, appareils personnels"), "[[Modèles conseillés, filière d'achat, appareils personnels.]]"),
        ("sauvegardes", _("Sauvegardes"), "", _("Facultatif : quoi, où, combien de temps"), SAUVEGARDES),
        ("etapes", _("Mise en œuvre"), _("Installation"), _("Ordre des travaux"), ETAPES),
        ("experience", _("Mise en œuvre"), _("Expérience des utilisateurs"), _("Ce que voit la personne qui reçoit son appareil"), "[[Premier démarrage, connexion, applications disponibles.]]"),
        ("changement", _("Mise en œuvre"), _("Gestion du changement"), _("Annonce, prise en main, référent"), CHANGEMENT),
        ("couts", _("Résumé des coûts"), "", _("Repris du devis relié au document"), COUTS),
        ("support", _("Support"), "", _("À la demande ou au contrat"), SUPPORT)]},
    {"nom": _("Proposition courte"), "pour_qui": _("Particulier ou TPE, trois ou quatre pages"), "plan": [
        ("besoins", _("Votre besoin"), "", _("La demande, avec les mots du client"), "[[La demande en quelques phrases.]]"),
        ("principe", _("Notre proposition"), "", _("Ce qui sera fait, sans jargon"), "[[Ce que nous proposons.]]"),
        ("etapes", _("Déroulement"), "", _("Étapes et dates"), "1. [[étape]]\n2. [[étape]]"),
        ("couts", _("Coûts"), "", _("Repris du devis relié au document"), COUTS)]},
    {"nom": _("Migration"), "pour_qui": _("Changer de messagerie, de serveur ou de stockage"), "plan": [
        ("situation", _("Existant et périmètre"), "", _("Ce qui migre, ce qui reste"),
         "| Élément | Volume | Migre |\n|---|---|---|\n| [[boîtes, dossiers, applications]] | [[volume]] | [[oui ou non]] |"),
        ("principe", _("Cible"), "", _("La situation après la migration"), "[[Solution retenue et raisons du choix.]]"),
        ("preparation", _("Plan de migration"), _("Préparation"), _("Accès, inventaire, copie de sécurité"), "- [[accès d'administration]]\n- [[inventaire]]\n- [[sauvegarde complète avant migration]]"),
        ("pilote", _("Plan de migration"), _("Pilote"), _("Quelques utilisateurs d'abord"), "[[Utilisateurs pilotes, durée, critères de réussite.]]"),
        ("bascule", _("Plan de migration"), _("Bascule"), _("Date, coupure prévue, vérifications"), "Date prévue : [[date]]. Coupure attendue : [[durée]].\n\n1. [[étape]]\n2. [[vérifications]]"),
        ("risques", _("Risques et retour arrière"), "", _("Ce qui peut mal tourner et comment revenir"), RISQUES),
        ("changement", _("Communication aux utilisateurs"), "", _("Qui prévient, quand, avec quel message"), CHANGEMENT),
        ("couts", _("Résumé des coûts"), "", _("Repris du devis relié au document"), COUTS),
        ("support", _("Support"), "", _("Facultatif : laisser vide pour ne pas en parler"), SUPPORT)]},
    {"nom": _("Audit du SI"), "pour_qui": _("État des lieux remis seul"), "tlp": "amberstrict", "plan": [
        ("methode", _("Périmètre et méthode"), "", _("Ce qui a été examiné, quand, comment"), "Audit réalisé [[dates]], sur [[sites, équipements, services]].\n\nMéthode : [[entretiens, relevés, outils]]."),
        ("postes", _("Constats"), _("Postes de travail"), _("Âge, systèmes, mises à jour"), "[[Constats sur les postes.]]"),
        ("reseau", _("Constats"), _("Réseau"), _("Accès Internet, pare-feu, Wi-Fi"), "[[Constats sur le réseau.]]"),
        ("identites", _("Constats"), _("Identités et accès"), _("Comptes, droits, double authentification"), "[[Constats sur les comptes et les droits.]]"),
        ("sauvegardes", _("Constats"), _("Sauvegardes"), _("Quoi, où, restauration testée ou non"), "[[Constats sur les sauvegardes.]]"),
        ("securite", _("Constats"), _("Sécurité"), _("Protection, incidents, données sensibles"), "[[Constats sur la sécurité.]]"),
        ("risques", _("Risques par priorité"), "", _("Du plus urgent au moins urgent"),
         "| Priorité | Risque | Conséquence |\n|---|---|---|\n| [[haute]] | [[risque]] | [[conséquence]] |"),
        ("recommandations", _("Recommandations"), "", _("Une action par constat important"), "1. [[recommandation]]\n2. [[recommandation]]"),
        ("calendrier", _("Feuille de route"), "", _("Tout de suite, dans l'année, plus tard"),
         "| Échéance | Action | Effort |\n|---|---|---|\n| [[sous un mois]] | [[action]] | [[effort]] |")]},
    {"nom": _("Dossier de réalisation"), "pour_qui": _("Après la signature : trace du projet et recette"), "plan": [
        ("perimetre", _("Rappel du périmètre"), "", _("Ce qui était prévu"), "Travaux commandés par {client} : [[périmètre]]."),
        ("installe", _("Ce qui a été installé"), "", _("Matériel, services, réglages"),
         "| Élément | Détail | Date |\n|---|---|---|\n| [[élément]] | [[détail]] | [[date]] |"),
        ("ecarts", _("Écarts avec la proposition"), "", _("Ce qui a changé et pourquoi"), "[[Écarts, ou « aucun ».]]"),
        ("recette", _("Recette"), "", _("Contrôles faits avec le client"),
         "| Contrôle | Résultat | Date |\n|---|---|---|\n| [[contrôle]] | [[conforme ou non]] | [[date]] |"),
        ("reserves", _("Réserves et suites"), "", _("Ce qui reste à faire, par qui"), "[[Réserves, ou « aucune ».]]"),
        ("support", _("Passage au support"), "", _("Qui appeler, à partir de quand"), "À partir du [[date]], les demandes passent par [[adresse ou portail]].")]},
]

# code: (nom dans la liste, titre du chapitre, [(clé, section, ce qu'on y met, texte d'exemple)])
CHAPITRES = {
    "couts": (_("Résumé des coûts"), _("Résumé des coûts"), [("couts", "", _("Repris du devis relié au document"), COUTS)]),
    "support": (_("Support"), _("Support"), [("support", "", _("À la demande ou au contrat"), SUPPORT)]),
    "sauvegardes": (_("Sauvegardes"), _("Sauvegardes"), [("sauvegardes", "", _("Quoi, où, combien de temps"), SAUVEGARDES)]),
    "risques": (_("Risques et retour arrière"), _("Risques et retour arrière"), [
        ("risques", "", _("Ce qui peut mal tourner et comment revenir"), RISQUES)]),
    "calendrier": (_("Calendrier"), _("Calendrier"), [("calendrier", "", _("Périodes et présence attendue du client"), CALENDRIER)]),
    "changement": (_("Gestion du changement"), _("Gestion du changement"), [
        ("changement", "", _("Annonce, prise en main, référent"), CHANGEMENT)]),
    "evolutions": (_("Évolutions futures"), _("Évolutions futures"), [
        ("evolutions", "", _("Ce qui pourra venir ensuite"), "[[Évolutions possibles, sans engagement.]]")]),
    "etat": (_("État des lieux"), _("État des lieux"), [
        ("situation", _("Situation actuelle"), _("Activité, parc, services, prestataires"), SITUATION),
        ("besoins", _("Besoins exprimés"), _("Ce que le client a demandé"), BESOINS)]),
}

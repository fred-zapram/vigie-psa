# Premiers pas après l'installation

Le logiciel est installé et vous êtes connecté avec un compte administrateur. Voici l'ordre conseillé
pour le rendre utilisable par l'équipe. Rien n'est obligatoire : ce qui n'est pas branché reste
simplement éteint.

## 1. Suivre l'assistant d'installation

Il s'ouvre tout seul à la première connexion d'un administrateur, et reste accessible dans
*Réglages › Installation*. Sept étapes, chacune avec ses bulles d'aide « i » :

| Étape | Ce que vous y faites | Guide |
| --- | --- | --- |
| Société | langue, nom affiché, devise | [Société et charte](../reglages/societe-et-charte.md) |
| Charte graphique | couleurs et logos | [Société et charte](../reglages/societe-et-charte.md) |
| Identité | qui authentifie l'équipe | [Fournisseur d'identité](../identite.md), [comptes locaux](../connexion-locale.md) |
| Proxy | ce qui reçoit le HTTPS | [Proxy HTTPS](../reglages/proxy.md) |
| Agenda et rendez-vous | agenda de l'entreprise, réservation par les clients | [Agenda et rendez-vous](../reglages/agenda-et-rendez-vous.md) |
| Fichiers | où ranger les dossiers des clients | [Serveur de fichiers](../reglages/fichiers.md) |
| Options | modules facultatifs | [Options](../reglages/options.md) |

L'assistant enregistre vos **choix**. Les adresses, identifiants et mots de passe des services, eux, se
déclarent sur le serveur : l'assistant vous donne la liste exacte des variables pour chaque choix.
Voir [Assistant d'installation](../installation/assistant.md).

## 2. Brancher l'envoi des e-mails

Sans serveur d'envoi, le logiciel fonctionne mais n'envoie rien (invitations, réponses aux tickets,
devis). C'est le premier service à brancher : [E-mails](../reglages/mail.md).

## 3. Inviter l'équipe

*Réglages › Utilisateurs › Inviter*. Avec un fournisseur d'identité, les comptes viennent de ses
groupes. Sans, chaque personne reçoit un lien pour choisir son mot de passe (ou vous copiez ce lien
si aucun serveur d'envoi n'est réglé), puis ajoute sa double authentification.

Ensuite, *Réglages › Droits d'accès* : ouvrez chaque module (Commerce, Support, Documentation,
Projets, Produits et services) aux bonnes personnes.

## 4. Régler le métier

- *Produits et services* : votre catalogue, et la grille des déplacements.
- *Commerce* : les étapes du pipeline.
- *Support* : les politiques de délais (SLA) et les réponses types.
- *Réglages › Importation* : reprendre vos clients, contacts et articles depuis un fichier CSV.

## 5. Activer les intégrations utiles

*Réglages › Intégrations* liste les connecteurs, rangés par thème. Chacun a sa fiche pas à pas dans
ce centre d'aide : [Intégrations](../integrations/README.md). N'activez que ceux dont vous vous servez.

## 6. Avant d'y mettre de vraies données

- Vérifier la protection des secrets : `sudo psa-secrets etat` ([Secrets](../secrets.md)).
- Mettre en place **et essayer** la sauvegarde et la restauration ([Exploitation](../exploitation.md)).
- Créer un compte de secours et ranger ses identifiants dans le coffre de l'entreprise.

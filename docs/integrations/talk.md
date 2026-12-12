# Nextcloud Talk : visio depuis un ticket

Un bouton « Lancer une visio » sur les tickets et les rendez-vous crée une salle Talk sur votre
Nextcloud et envoie le lien au client, qui rejoint depuis son navigateur, sans compte.

## Avant de commencer

- Le compte de service Nextcloud du logiciel est déjà réglé (`NEXTCLOUD_URL`,
  `NEXTCLOUD_UTILISATEUR`, `NEXTCLOUD_MOT_DE_PASSE`) : voir
  [Agenda et rendez-vous](../reglages/agenda-et-rendez-vous.md) ou
  [Serveur de fichiers](../reglages/fichiers.md).
- L'application **Talk** est installée sur ce Nextcloud et ouverte à ce compte.

## Mise en place pas à pas

1. *Réglages › Intégrations › Nextcloud Talk*. Il n'y a rien à saisir.
2. **Tester la connexion** : « Talk est disponible pour le compte … ».
3. Activez.

## Au quotidien

- Sur un ticket : « Lancer une visio ». Le lien part au client dans une réponse du ticket si la case
  « Envoyer le lien au client » est cochée.
- Sur un rendez-vous de bon de commande : « Ajouter une visio ».
- Chaque visio est une salle **publique** : toute personne qui a le lien peut entrer. Ne le donnez
  qu'au client concerné.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Compte de service Nextcloud » manquant | les variables `NEXTCLOUD_*` ne sont pas déclarées sur le serveur |
| Refus au test | Talk n'est pas installé, ou pas ouvert au compte de service |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Nextcloud Talk*. Catégorie : Visioconférence. Éditeur : Nextcloud. Site : <https://nextcloud.com/talk/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Proposer cet outil en premier quand plusieurs outils de visio sont activés | case à cocher | décochée |  |
| Envoyer le lien au client (case cochée par défaut) | case à cocher | cochée |  |

En gras : obligatoire avant d'activer.

Aucun secret à poser sur le serveur.

<!-- fiche:fin -->

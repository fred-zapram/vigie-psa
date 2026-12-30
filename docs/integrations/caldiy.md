# Cal.diy : créer le prospect à la réservation

Quand quelqu'un prend rendez-vous sur votre page Cal.diy, le logiciel cherche s'il est déjà client. S'il
ne l'est pas, il crée le **prospect** avec son contact. Dans les deux cas, le rendez-vous s'ajoute aux
relances de la fiche.

## Mise en place pas à pas

1. *Réglages › Intégrations › Cal.diy* : copiez l'**adresse à coller** du panneau « Webhook à déclarer
   dans Cal.diy ».
2. Dans Cal.diy : *Paramètres › Développeur › Webhooks › Nouveau*. Collez l'adresse, cochez les
   événements « réservation créée », « reprogrammée » et « annulée », et saisissez un secret tiré au
   hasard. Rangez-le dans le coffre de l'entreprise. Si ce webhook existe déjà pour les bons de commande,
   gardez-le : c'est le même, et il ne faut pas en créer un second.
3. De retour dans le logiciel, panneau « Clés et secrets » : collez le même secret. Rien à faire si la
   variable `CALDIY_WEBHOOK_SECRET` est déjà posée sur le serveur.
4. Facultatif : **Types de rendez-vous concernés**. Par exemple `decouverte, rdv-commercial` (la fin de
   l'adresse de chaque type). Vide : tous les types.
5. Activez l'interrupteur.
6. Dans Cal.diy, ouvrez le webhook et lancez son **test**. Le journal du connecteur affiche « Test du
   webhook reçu ».

Conseil : ajoutez à vos types de rendez-vous une question « Entreprise » et une question « Téléphone ».
Leurs réponses remplissent la fiche du prospect.

## Comment le client est retrouvé

| Ordre | Repère | Ce qui se passe |
| --- | --- | --- |
| 1 | L'e-mail est celui d'un contact ou d'un client | le rendez-vous s'ajoute à sa fiche |
| 2 | Le domaine de l'adresse est celui d'un seul client (hors gmail.com, orange.fr…) | le rendez-vous s'ajoute à sa fiche ; la personne devient un de ses contacts si l'inscription libre au portail est ouverte pour ce domaine, ou s'il s'agit encore d'un prospect |
| 3 | Le nom de l'entreprise, ou le nom et le prénom d'un particulier, est celui d'un seul client | le rendez-vous s'ajoute à sa fiche, avec la mention « à vérifier » ; aucun contact n'est ajouté |
| 4 | Rien ne correspond | un prospect est créé, avec son code client et son contact |

L'adresse saisie dans Cal.diy n'est pas vérifiée. C'est pourquoi un simple nom ne suffit jamais à ajouter
un contact à un client : un contact connu peut ouvrir un compte sur le portail.

Le prospect porte le nom de l'entreprise s'il est donné, sinon le domaine de l'adresse. Avec une
messagerie grand public et sans entreprise, il est créé comme particulier, « NOM Prénom ». L'historique de
la fiche garde les coordonnées et le message saisis.

## Ce qui ne crée pas de prospect

- un créneau de support pris depuis un ticket : il reste dans le ticket ;
- un rendez-vous pris pour un bon de commande : il reste dans le bon de commande ;
- un rendez-vous commercial pris depuis le portail par un client connecté ;
- une réservation faite avec une adresse de votre propre domaine ;
- une demande qui attend votre confirmation : le prospect est créé quand vous la confirmez.

Un rendez-vous déplacé ou annulé dans Cal.diy est mis à jour dans les relances. Le prospect, lui, reste.

## Vérifier

Prenez un rendez-vous d'essai avec une adresse personnelle. Le prospect apparaît dans *Clients*, le
rendez-vous dans *Relances*, et le journal du connecteur dit « Prospect … créé ».

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Le test de Cal.diy répond 403 | le secret n'est pas le même des deux côtés |
| « Rien reçu » alors qu'une réservation est faite | webhook absent, désactivé, ou Cal.diy ne joint pas l'adresse du logiciel |
| Une réservation est ignorée | le journal donne la raison : type non concerné, adresse de l'équipe |
| Aucun prospect et rien au journal | le connecteur est éteint, ou le rendez-vous est allé à un bon de commande |
| Deux fiches pour la même personne | elle a réservé avec une autre adresse, ou plusieurs clients portent son nom |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Cal.diy*. Catégorie : Prise de rendez-vous. Éditeur : Cal.diy. Site : <https://github.com/calcom/cal.diy>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Types de rendez-vous concernés | texte |  | Fin de l'adresse de chaque type, séparées par des virgules (ex. decouverte, rdv-commercial). Vide : tous. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Secret du webhook | `CALDIY_WEBHOOK_SECRET` | oui | Le même que dans Cal.diy, Paramètres › Développeur › Webhooks. |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

<!-- fiche:fin -->

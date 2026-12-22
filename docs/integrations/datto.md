# Datto RMM : parc supervisé et alertes en tickets

Les postes et serveurs supervisés de chaque client apparaissent sur sa fiche, et les alertes de
supervision ouvrent des tickets dans le support.

## Avant de commencer

Un compte Datto RMM administrateur. Repérez votre plateforme : c'est le début de l'adresse de
connexion (par exemple `merlot.rmm.datto.com`).

## Mise en place pas à pas

1. Dans Datto RMM : *Setup › Global Settings › Access Control*, activez l'accès à l'API.
2. *Setup › Users* : choisissez un utilisateur dédié (droits en lecture, plus « résoudre les alertes »
   si vous cocherez cette option), puis **Generate API Keys**. Le secret ne s'affiche qu'une fois.
   Générer de nouvelles clés annule les anciennes.
3. *Réglages › Intégrations › Datto RMM*, panneau « Clés et secrets » : collez la clé (API Key) et la clé
   secrète (API Secret Key), puis enregistrez. Gardez-en une copie dans le coffre de l'entreprise.

4. Même écran, « Réglages » : choisissez la plateforme et les règles de création des
   tickets. Enregistrez.
5. **Tester la connexion** : « Connecté au compte Datto RMM … ».
6. Activez, puis lancez **Sites et appareils**.
7. Écran *Sites et clients* : un site est déjà rattaché si son nom ou sa description contient le
   **code client** ou l'**ancien numéro** du client (repris de Dolibarr…), ou s'il porte exactement le
   **nom** d'un seul client. Rattachez les autres à la main : le parc et les tickets d'alerte déjà
   ouverts sans client suivent aussitôt.

## Régler les tickets

| Vous voulez | Réglage |
| --- | --- |
| ne pas être noyé | « Priorité minimale pour un ticket » : les alertes moins graves restent sur la fiche client |
| traiter aussi les sites inconnus | « Tickets aussi pour les sites sans client » : le ticket arrive « à qualifier » |
| fermer seul ce qui se répare seul | « Résoudre le ticket quand l'alerte disparaît » (seulement si personne n'y a touché) |
| fermer l'alerte depuis le ticket | « Résoudre l'alerte dans Datto quand le ticket est résolu » |

## Vérifier

La fiche d'un client rattaché montre ses appareils, l'état de l'antivirus et des correctifs. Écran
*Alertes* : les alertes ouvertes et le ticket créé pour chacune.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | mauvaise plateforme, ou clés régénérées depuis |
| Pas de ticket pour une alerte | priorité sous le seuil, ou site sans client |
| Un site se rattache au mauvais client | code client d'un autre client dans sa description : le rattachement fait à la main l'emporte |
| Un site reste « À rattacher » | ni code, ni ancien numéro, ni nom identique (ou deux clients du même nom). La liste est aussi dans le journal de « Sites et appareils » |
| Un site « détaché à la main » ne se rattache plus tout seul | bouton **Remettre en automatique** |
| Un même site Datto regroupe plusieurs clients | un site ne va qu'à un client : créez un site par client dans Datto et déplacez-y les appareils |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Datto RMM*. Catégorie : Supervision. Éditeur : Kaseya (Datto). Site : <https://www.datto.com/products/rmm/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Plateforme** | liste | Merlot (Europe, Irlande) | Le début de l'adresse de connexion à Datto RMM, ex. merlot.rmm.datto.com. |
| Créer des tickets depuis les alertes | case à cocher | cochée |  |
| Priorité minimale pour un ticket | liste | Moyenne | Les alertes moins graves restent visibles sur la fiche client sans ouvrir de ticket. |
| Tickets aussi pour les sites sans client | case à cocher | décochée | Le ticket arrive alors « à qualifier », sans client. |
| Résoudre le ticket quand l'alerte disparaît | case à cocher | cochée | Seulement si personne n'a encore touché au ticket (statut Nouveau). |
| Résoudre l'alerte dans Datto quand le ticket est résolu | case à cocher | décochée |  |
| Rattacher les sites par code client | case à cocher | cochée | Un site dont le nom ou la description contient CUAAMM-XXXX est rattaché à ce client, sauf s'il a été rattaché à la main. L'ancien numéro du client (repris de Dolibarr…) marche aussi. |
| Rattacher les sites par nom | case à cocher | cochée | Un site encore sans client qui porte exactement le nom d'un seul client lui est rattaché (majuscules, accents et SARL, SAS… ignorés). |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Clé d'API (API Key) | `INTEGRATION_DATTO_CLE` | oui |  |
| Clé secrète d'API (API Secret Key) | `INTEGRATION_DATTO_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Alertes vers tickets | dans les deux sens | toutes les 5 minutes | Alertes ouvertes, tickets créés, alertes disparues. |
| Sites et appareils | vers le PSA | toutes les heures | Sites Datto, appareils, état de l'antivirus et des correctifs. |

<!-- fiche:fin -->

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
3. Sur le serveur :

    ```sh
    sudo psa-secrets ajouter INTEGRATION_DATTO_CLE
    sudo psa-secrets ajouter INTEGRATION_DATTO_SECRET
    sudo systemctl restart vigie-psa
    ```

4. *Réglages › Intégrations › Datto RMM* : choisissez la plateforme et les règles de création des
   tickets. Enregistrez.
5. **Tester la connexion** : « Connecté au compte Datto RMM … ».
6. Activez, puis lancez **Sites et appareils**.
7. Écran *Sites et clients* : les sites dont le nom ou la description contient un **code client**
   sont déjà rattachés. Rattachez les autres à la main.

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
| Rattacher les sites par code client | case à cocher | cochée | Un site dont le nom ou la description contient CUAAMM-XXXX est rattaché à ce client, sauf s'il a été rattaché à la main. |

En gras : obligatoire avant d'activer.

### Secrets du serveur

| Secret | Variable | Obligatoire | Précision |
| --- | --- | --- | --- |
| Clé d'API (API Key) | `INTEGRATION_DATTO_CLE` | oui |  |
| Clé secrète d'API (API Secret Key) | `INTEGRATION_DATTO_SECRET` | oui |  |

Un secret ne se saisit jamais à l'écran : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Alertes vers tickets | dans les deux sens | toutes les 5 minutes | Alertes ouvertes, tickets créés, alertes disparues. |
| Sites et appareils | vers le PSA | toutes les heures | Sites Datto, appareils, état de l'antivirus et des correctifs. |

<!-- fiche:fin -->

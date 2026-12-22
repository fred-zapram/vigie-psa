# TD SYNNEX : catalogue, prix et commandes

Catalogue et prix d'achat StreamOne Ion en direct, commandes et leur suivi, clients finaux rattachés
aux fiches clients.

## Avant de commencer

Un compte revendeur TD SYNNEX avec accès au portail **StreamOne Ion**.

## Mise en place pas à pas

1. Dans StreamOne Ion : *Paramètres › API*. Notez le numéro de compte (`accountId`) et générez un
   **jeton de rafraîchissement**.
2. *Réglages › Intégrations › TD SYNNEX*, panneau « Clés et secrets » :
   collez le jeton de rafraîchissement, puis enregistrez.
3. *Réglages › Intégrations › TD SYNNEX* : numéro de compte et coefficient de revente (1,25 pour une
   marge de 25 %). Enregistrez.
4. **Tester la connexion** : « Connecté au compte StreamOne Ion … ».
5. Activez, lancez **Clients finaux**, puis **Commandes et suivi**.
6. Écran *Clients finaux* : rattachez chaque client final Ion à sa fiche.

## Au quotidien

- *Catalogue* : produits et prix lus en direct ; le prix de vente conseillé applique votre coefficient.
- Les commandes d'un client final rattaché apparaissent sur la fiche du client.
- Le logiciel ne passe aucune commande : il lit.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | jeton de rafraîchissement révoqué ou expiré : en générer un nouveau |
| Commandes sans client | client final pas encore rattaché dans *Clients finaux* |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › TD SYNNEX*. Catégorie : Grossistes. Éditeur : TD SYNNEX (StreamOne Ion). Site : <https://www.tdsynnex.com/ion/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Numéro de compte StreamOne Ion** | texte |  | accountId, visible dans le portail StreamOne Ion. |
| **Adresse de l'API** | adresse | `https://ion.tdsynnex.com` |  |
| Coefficient de revente | nombre | `1.25` | Prix de vente conseillé = prix d'achat × coefficient (1,25 = marge de 25 %). |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton de rafraîchissement StreamOne Ion | `INTEGRATION_TDSYNNEX_JETON` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Commandes et suivi | vers le PSA | toutes les heures | Recopie les commandes du compte et met à jour leur statut. |
| Clients finaux | vers le PSA | chaque jour | Liste les clients finaux du compte Ion, à rattacher aux clients du PSA. |

<!-- fiche:fin -->

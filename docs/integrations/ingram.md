# Ingram Micro : catalogue, prix et commandes

Recherche dans le catalogue Ingram Micro avec prix d'achat et stock en direct, et suivi des commandes
sur la fiche des clients.

## Avant de commencer

- Un compte revendeur Ingram Micro et son numéro de compte.
- Un accès à <https://developer.ingrammicro.com>.

## Mise en place pas à pas

1. Sur developer.ingrammicro.com : créez une application « Vigie PSA » abonnée à l'API **Reseller v6**.
   Elle donne un *Client ID* et un *Client Secret*, d'abord pour le bac à sable ; ceux de la production
   arrivent après validation par Ingram.
2. *Réglages › Intégrations › Ingram Micro*, panneau « Clés et secrets » : collez l'identifiant (Client ID) et
   le secret (Client Secret), puis enregistrez.

3. *Réglages › Intégrations › Ingram Micro* : numéro de compte revendeur, pays, environnement
   (« Bac à sable » pour commencer). Enregistrez.
4. **Tester la connexion** : le message donne le nombre de produits trouvés pour une recherche
   d'essai.
5. Activez, puis lancez **Commandes et suivi**.
6. Quand Ingram a validé l'application : remplacez les deux secrets par ceux de la production et
   passez l'environnement sur « Production ».

## Au quotidien

- *Catalogue* : recherche par mot-clé ou référence ; prix d'achat, prix public et stock sont lus en
  direct, rien n'est recopié.
- Pour qu'une commande se rattache seule à un client, écrivez son **code client** dans la référence
  de commande chez Ingram. Sinon, rattachez le « client final » une fois depuis la page d'une commande.
- La fiche client montre ses dernières commandes, leur statut et le lien de suivi des colis.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | secrets du bac à sable utilisés avec l'environnement « Production », ou l'inverse |
| Aucune commande | numéro de compte ou pays erronés |
| Commandes anciennes absentes | la synchronisation lit les plus récentes : augmentez « Pages de commandes lues » |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Ingram Micro*. Catégorie : Grossistes. Éditeur : Ingram Micro (Xvantage). Site : <https://developer.ingrammicro.com/reseller>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Numéro de compte revendeur** | texte |  | Numéro client Ingram Micro (en-tête IM-CustomerNumber), ex. 20-222222. |
| Pays du compte | texte | `FR` | Code pays à deux lettres (en-tête IM-CountryCode). |
| Environnement | liste | Production |  |
| Nom de l'application | texte | `Zapram-PSA` | Envoyé à Ingram Micro dans l'en-tête IM-SenderID. |
| Pages de commandes lues à chaque synchro | nombre | `3` | 100 commandes par page, les plus récentes d'abord. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Identifiant de l'application (Client ID) | `INTEGRATION_INGRAM_CLIENT_ID` | oui |  |
| Secret de l'application (Client Secret) | `INTEGRATION_INGRAM_CLIENT_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Commandes et suivi | vers le PSA | toutes les heures | Commandes récentes, statut, lignes et numéros de suivi des colis. |

<!-- fiche:fin -->

# Pax8 : catalogue cloud et abonnements

Catalogue et prix d'achat Pax8 en direct (Microsoft 365, sécurité, sauvegarde), et abonnements de
chaque client sur sa fiche. Lecture seule : le logiciel ne passe aucune commande.

## Avant de commencer

Un compte partenaire Pax8 avec le droit de créer des identifiants d'API.

## Mise en place pas à pas

1. Dans Pax8 : *Integrations › Pax8 API* (ou *Paramètres › Developer*), créez des identifiants d'API.
   Notez le *Client ID* et copiez le *Client Secret* dans le coffre.
2. *Réglages › Intégrations › Pax8*, panneau « Clés et secrets » :
   collez le Client Secret, puis enregistrez.
3. *Réglages › Intégrations › Pax8* : collez le Client ID. Enregistrez.
4. **Tester la connexion** : « Connecté à Pax8 » et le nombre de sociétés.
5. Activez, lancez **Sociétés**, puis **Abonnements**.
6. Écran *Sociétés* : rattachez chaque société Pax8 à son client.

## Au quotidien

- *Catalogue* : prix lus en direct. Quand Pax8 ne donne pas de prix public conseillé, le prix de vente
  proposé est le prix d'achat multiplié par votre coefficient.
- *Abonnements* et fiche client : produit, quantité, coût, échéance.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | Client ID et Client Secret ne vont pas ensemble |
| Abonnements absents d'une fiche | société Pax8 pas rattachée au client |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Pax8*. Catégorie : Grossistes. Éditeur : Pax8. Site : <https://www.pax8.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Client ID** | texte |  |  |
| **Adresse de l'API** | adresse | `https://api.pax8.com/v1` |  |
| Coefficient de revente | nombre | `1.2` | Sert seulement quand Pax8 ne donne pas de prix public conseillé : vente = achat × coefficient. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Client Secret | `INTEGRATION_PAX8_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Sociétés | vers le PSA | chaque jour | Sociétés (clients finaux) du compte Pax8, à rattacher aux clients du PSA. |
| Abonnements | vers le PSA | toutes les 6 heures | Abonnements de chaque société : produit, quantité, coût, échéance. |

<!-- fiche:fin -->

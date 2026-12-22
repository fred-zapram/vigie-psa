# Slack : prévenir l'équipe

Le logiciel prévient un canal Slack des nouveaux tickets, des pannes générales et des escalades au
niveau 2. Sens unique : rien n'est lu dans Slack. Les messages donnent la référence, le sujet et le
client du ticket, jamais le texte de la demande.

## Mise en place pas à pas

1. Sur <https://api.slack.com/apps> : *Create New App › From scratch*, dans votre espace Slack.
2. *OAuth & Permissions › Bot Token Scopes* : ajoutez `chat:write`.
3. *Install to Workspace*. Copiez le **jeton de bot** (`xoxb-…`) dans le coffre.
4. Dans Slack, ouvrez le canal voulu et invitez l'application : `/invite @nom-de-l-application`.
5. *Réglages › Intégrations › Slack*, panneau « Clés et secrets » :
   collez le jeton de bot, puis enregistrez.
6. *Réglages › Intégrations › Slack* : le canal (son nom `#support`, ou son identifiant visible dans
   « Afficher les détails du canal »), et les cases de ce qui doit être annoncé. Enregistrez.
7. **Tester la connexion** : « Connecté à l'espace Slack … », puis activez.

## Vérifier

Créez un ticket d'essai par le portail ou par mail : le message arrive dans le canal.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Test réussi mais aucun message | l'application n'a pas été invitée dans le canal |
| Refus de Slack | jeton révoqué, ou droit `chat:write` absent |
| Erreur réseau | le serveur n'a pas de sortie HTTPS vers `slack.com` |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Slack*. Catégorie : Messagerie d'équipe. Éditeur : Slack. Site : <https://slack.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Canal** | texte |  | Identifiant du canal (ex. C0123ABCD, dans « Afficher les détails du canal ») ou son nom (#support). |
| Nouveaux tickets arrivés par mail ou par le portail | case à cocher | cochée |  |
| Pannes générales et tickets urgents, quel que soit leur canal | case à cocher | cochée |  |
| Escalades au niveau 2 | case à cocher | cochée |  |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton de bot (xoxb-…) | `INTEGRATION_SLACK_JETON` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

<!-- fiche:fin -->

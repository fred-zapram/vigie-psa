# Zoom : visio depuis un ticket

Un bouton « Lancer une visio » sur les tickets et les rendez-vous crée une réunion Zoom et envoie le
lien au client.

## Avant de commencer

Un compte Zoom avec le droit de créer des applications sur <https://marketplace.zoom.us>.

## Mise en place pas à pas

1. Sur marketplace.zoom.us : *Develop › Build App › Server-to-Server OAuth*. Nommez l'application
   « Vigie PSA ».
2. Onglet *Scopes* : ajoutez `meeting:write:meeting:admin` (créer des réunions).
3. Activez l'application. Notez l'*Account ID* et le *Client ID* ; copiez le *Client Secret* dans le
   coffre.
4. *Réglages › Intégrations › Zoom*, panneau « Clés et secrets » :
   collez le Client Secret, puis enregistrez.
5. *Réglages › Intégrations › Zoom* : Account ID, Client ID, et l'adresse e-mail du compte Zoom qui
   organise les réunions. Enregistrez.
6. **Tester la connexion** : « l'application peut créer des réunions ».
7. Activez.

## Au quotidien

Comme pour [Nextcloud Talk](talk.md). Si les deux outils sont activés, la case « Proposer cet outil
en premier » choisit celui qui est présélectionné.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « n'a pas le droit de créer des réunions » | le scope `meeting:write:meeting:admin` manque, ou l'application n'est pas activée |
| Réunions créées sur le mauvais compte | « Compte Zoom qui organise les réunions » : mettez l'adresse voulue plutôt que `me` |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Zoom*. Catégorie : Visioconférence. Éditeur : Zoom. Site : <https://zoom.us>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Account ID** | texte |  |  |
| **Client ID** | texte |  |  |
| Compte Zoom qui organise les réunions | texte | `me` | Adresse mail du compte Zoom organisateur. « me » ne convient que si l'application appartient à ce compte. |
| Durée prévue d'une visio de ticket (minutes) | nombre | `30` |  |
| Proposer cet outil en premier quand plusieurs outils de visio sont activés | case à cocher | décochée |  |
| Envoyer le lien au client (case cochée par défaut) | case à cocher | cochée |  |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Client Secret | `INTEGRATION_ZOOM_CLIENT_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

<!-- fiche:fin -->

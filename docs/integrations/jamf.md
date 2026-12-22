# Jamf Pro : Mac, iPhone et iPad des clients

Les appareils gérés par Jamf Pro apparaissent sur la fiche de chaque client : modèle, système,
utilisateur, dernier inventaire. Un **site Jamf par client**. Lecture seule.

## Mise en place pas à pas

1. Dans Jamf Pro : *Réglages › Système › Rôles et clients API*. Créez un **rôle** en lecture seule
   avec les privilèges *Read Computers*, *Read Mobile Devices* et *Read Sites*.
2. Créez un **client API** avec ce rôle, activez-le, puis générez son secret. Notez l'ID du client.
3. *Réglages › Intégrations › Jamf Pro*, panneau « Clés et secrets » :
   collez le secret du client API, puis enregistrez.
4. *Réglages › Intégrations › Jamf Pro* : adresse de Jamf Pro (par exemple
   `https://votre-societe.jamfcloud.com`) et ID du client API. Enregistrez.
5. **Tester la connexion** : « Connecté à Jamf Pro » avec sa version et le nombre de sites.
6. Activez, puis lancez **Sites et appareils**.
7. Écran *Sites et clients* : un site dont le nom contient un **code client** est déjà rattaché.
   Rattachez les autres à la main.

## Au quotidien

Synchronisation toutes les six heures. Les appareils sans site ne sont rattachés à aucun client.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | client API désactivé, ou secret régénéré depuis |
| Sites visibles mais sans appareils | il manque *Read Computers* ou *Read Mobile Devices* au rôle |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Jamf Pro*. Catégorie : Gestion des appareils (MDM). Éditeur : Jamf. Site : <https://www.jamf.com/products/jamf-pro/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Adresse de Jamf Pro** | adresse |  | Ex. https://votre-societe.jamfcloud.com |
| **ID du client API** | texte |  |  |
| Rattacher les sites par code client | case à cocher | cochée |  |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Secret du client API | `INTEGRATION_JAMF_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Sites et appareils | vers le PSA | toutes les 6 heures | Sites Jamf, Mac et appareils mobiles, toutes les 6 heures. |

<!-- fiche:fin -->

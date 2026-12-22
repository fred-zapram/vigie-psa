# Microsoft Intune : appareils gérés des clients

Postes Windows et Mac, iPhone et Android gérés par Intune chez chaque client, sur sa fiche : modèle,
utilisateur, conformité, chiffrement, dernière synchronisation. Lecture seule.

## Le principe

**Une seule** application, créée dans votre propre Entra ID, que l'administrateur de chaque client
approuve pour son locataire Microsoft 365.

## Mise en place pas à pas

1. Portail Entra de votre société › *Inscriptions d'applications › Nouvelle inscription*. Nom
   « Vigie PSA - Intune », comptes « de n'importe quel annuaire organisationnel » (multilocataire).
2. *Autorisations d'API › Microsoft Graph › Autorisations d'application* :
   `DeviceManagementManagedDevices.Read.All`. Rien d'autre.
3. *Certificats et secrets › Nouveau secret client*. Copiez sa valeur dans le coffre et notez son
   échéance.
4. *Réglages › Intégrations › Microsoft Intune*, panneau « Clés et secrets » :
   collez la valeur du secret client, puis enregistrez.
5. *Réglages › Intégrations › Microsoft Intune* : collez l'« ID d'application (client) ».
   Enregistrez et activez.
6. Écran *Locataires*, pour chaque client : ajoutez l'ID de son locataire, puis envoyez le **lien de
   consentement** affiché à son administrateur. Il l'ouvre, se connecte et accepte.
7. **Tester la connexion**, puis lancez **Appareils des clients**.

## Au quotidien

Synchronisation toutes les six heures. Le secret client expire : renouvelez-le avant l'échéance, sinon
toutes les lectures s'arrêtent le même jour.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus pour un seul client | son administrateur n'a pas encore approuvé le lien de consentement |
| Refus pour tous | secret client expiré |
| Aucun appareil | le client n'a pas de licence Intune, ou aucun appareil inscrit |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Microsoft Intune*. Catégorie : Gestion des appareils (MDM). Éditeur : Microsoft. Site : <https://learn.microsoft.com/mem/intune/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **ID d'application (client)** | texte |  | Inscriptions d'applications › votre application › Vue d'ensemble. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Secret client de l'application | `INTEGRATION_INTUNE_SECRET` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Appareils des clients | vers le PSA | toutes les 6 heures | Appareils gérés de chaque locataire rattaché à un client, toutes les 6 heures. |

<!-- fiche:fin -->

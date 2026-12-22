# Annuaires clients : contacts toujours à jour

Les contacts de chaque client sont tenus à jour depuis **son** annuaire. Un départ dans l'annuaire
marque le contact « parti » et coupe son accès au portail. Une source par client, choisie sur sa
fiche.

## Quelle source pour quel client

| L'annuaire du client | Source à choisir | Qui fait le travail |
| --- | --- | --- |
| Microsoft 365 (Entra ID) | Microsoft 365 | le logiciel lit l'annuaire toutes les heures |
| Google Workspace | Google Workspace | le logiciel lit l'annuaire toutes les heures |
| Okta, JumpCloud, Authentik, ou tout fournisseur qui sait pousser en SCIM 2.0 | SCIM | l'annuaire pousse ses changements |
| Active Directory sur site | Active Directory | un script planifié sur un contrôleur de domaine pousse en SCIM |

Si l'Active Directory est déjà synchronisé vers Entra ID, préférez Microsoft 365.

## Microsoft 365 : à faire une fois

1. Portail Entra de votre société › *Inscriptions d'applications › Nouvelle inscription*. Comptes
   « de n'importe quel annuaire organisationnel » (multi-locataire). URI de redirection de type Web :
   l'« Adresse de retour du consentement » affichée dans les réglages du connecteur.
2. *Autorisations d'API › Microsoft Graph › Autorisations d'application* : `User.Read.All` et
   `GroupMember.Read.All`. Rien d'autre.
3. *Certificats et secrets › Nouveau secret client*. Notez son échéance.
4. *Réglages › Intégrations › Annuaires clients*, panneau « Clés et secrets » :
   collez la valeur du secret client, puis enregistrez.
5. *Réglages › Intégrations › Annuaires clients* : collez l'« ID d'application (client) ».

Puis, pour chaque client : fiche client › *Infrastructure › Annuaire › Microsoft 365*, saisissez son domaine ou l'ID de
son locataire, et envoyez le **lien de consentement** à son administrateur.

## Google Workspace : à faire une fois

1. Console Google Cloud de votre société : créez un projet, activez l'**Admin SDK API**, créez un
   compte de service et téléchargez sa clé JSON.
2. *Réglages › Intégrations › Annuaires clients*, panneau « Clés et secrets » : collez tout le contenu du
   fichier JSON, enregistrez, puis supprimez le fichier.

Puis, pour chaque client : son administrateur autorise l'ID client du compte de service dans sa
console d'administration (*Sécurité › Contrôle des accès aux API › Délégation à l'échelle du
domaine*), avec les deux portées en lecture seule affichées sur la fiche du client.

## SCIM : rien à faire sur le serveur

Sur la fiche du client : *Infrastructure › Annuaire › SCIM › Générer le jeton*. L'écran affiche l'adresse SCIM et un
jeton, **une seule fois** : rangez-le dans le coffre du client. Le logiciel n'en garde qu'une
empreinte. Saisissez l'adresse et le jeton dans le provisionnement SCIM de l'annuaire du client.

L'adresse SCIM doit rester joignable depuis Internet, sans passer par votre fournisseur d'identité.

## Active Directory sur site

Même jeton que pour SCIM. La fiche du client propose un **script PowerShell** (lecture seule sur
l'annuaire, HTTPS sortant) à planifier toutes les heures sur un contrôleur de domaine, par exemple
comme composant de votre outil de supervision, avec le jeton en variable sécurisée. Faites d'abord un
essai à blanc : le script le propose.

## Les règles appliquées

- L'annuaire fait foi pour le nom, le prénom, l'e-mail, la fonction et les téléphones. Une valeur
  vide dans l'annuaire n'efface jamais une valeur du logiciel.
- La correspondance se fait par l'identifiant fixe de l'annuaire, puis par l'e-mail.
- Un départ (compte désactivé, supprimé, ou sorti du groupe) marque le contact « parti », sans le
  supprimer, et coupe son accès au portail.
- Une liste vide est refusée par précaution : personne n'est marqué parti.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Microsoft 365 : refus pour un client | son administrateur n'a pas approuvé le lien de consentement |
| Microsoft 365 : refus pour tous | secret client expiré |
| Google : refus | délégation à l'échelle du domaine absente, ou portées différentes de celles de la fiche |
| SCIM : rien n'arrive | adresse injoignable depuis Internet, ou jeton recopié de travers |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Annuaires clients*. Catégorie : Annuaires. Éditeur : Microsoft, Google, SCIM 2.0.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| ID de votre application Entra | texte |  | « ID d'application (client) » de l'application multi-locataire. Vide : Entra ID indisponible. |
| Adresse de retour du consentement Entra | adresse | selon l'installation | Déclarée dans l'application Entra (Authentification › URI de redirection, type Web). |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Secret client de l'application Entra | `INTEGRATION_ANNUAIRES_ENTRA_SECRET` | non | Certificats et secrets › Nouveau secret client. Noter l'échéance pour le renouveler. |
| Clé JSON du compte de service Google | `INTEGRATION_ANNUAIRES_GOOGLE_CLE` | non | Le fichier JSON complet, sur une ligne ou encodé en base64. |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Annuaires Entra ID et Google Workspace | vers le PSA | toutes les heures | Relit chaque heure les annuaires Microsoft 365 et Google Workspace des clients reliés. SCIM et Active Directory poussent leurs changements eux-mêmes. |

<!-- fiche:fin -->

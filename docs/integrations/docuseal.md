# Sign (Docuseal) : signature électronique des devis

Un devis s'envoie en signature depuis le logiciel. Quand le client signe, le devis passe « accepté »,
l'affaire est gagnée, et le PDF signé est rangé dans le dossier du client avec sa piste d'audit.

## Avant de commencer

- Une instance Docuseal (la vôtre, ou le service en ligne) et un compte administrateur.
- L'adresse publique de Vigie PSA doit être joignable par Docuseal : il y télécharge le PDF du devis.

## Mise en place pas à pas

1. Dans Docuseal : avatar › *Réglages › API*, copiez la clé.
2. *Réglages › Intégrations › Sign*, panneau « Clés et secrets » : collez-la dans « Jeton d'API ».
3. Tirez un secret pour le webhook, par exemple `openssl rand -base64 32`, gardez-le dans le coffre,
   puis collez-le dans « Secret du webhook » et enregistrez.
4. Dans Docuseal : *Réglages › Webhooks*, nouvelle adresse
   `https://psa.example.com/integrations/docuseal/webhook/`. Cochez les événements `form.viewed`,
   `form.completed`, `form.declined`, `submission.completed`, `submission.expired` et
   `submission.archived`. « Ajouter un secret » : nom de l'en-tête affiché dans les réglages du
   connecteur, valeur du secret de l'étape 3.
5. *Réglages › Intégrations › Sign* : adresse de Sign, adresse publique du PSA, adresse de réponse
   des e-mails. Enregistrez.
6. **Tester la connexion**, puis activez.

Le webhook est facultatif : sans lui, une lecture toutes les cinq minutes met les devis à jour.

## Vérifier

Envoyez-vous un devis d'essai en signature et signez-le. En quelques secondes (webhook) ou cinq minutes
(sans), le devis passe « accepté » et son PDF signé apparaît dans le dossier du client. L'écran
*Signatures* du connecteur liste les demandes en cours.

## Au quotidien

- Le client qui répond à l'invitation à signer écrit à l'adresse de réponse réglée.
- Un devis envoyé directement depuis Docuseal est aussi repris par le logiciel.
- Un devis accepté crée son bon de commande en brouillon.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Docuseal ne peut pas importer le PDF | « Adresse publique du PSA » fausse, ou logiciel injoignable depuis Docuseal |
| Les événements sont refusés | secret du webhook différent des deux côtés, ou nom d'en-tête différent |
| Le PDF signé n'est pas rangé | serveur de fichiers en panne : la synchronisation « Suivi des signatures » le redépose au passage suivant |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Sign*. Catégorie : Signature électronique. Éditeur : Docuseal. Site : <https://www.docuseal.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Adresse de Sign** | adresse | selon l'installation |  |
| **Adresse publique du PSA** | adresse | selon l'installation | Sign y télécharge le PDF du devis au moment de l'import (adresse temporaire, valable 2 h). |
| En-tête du secret du webhook | texte | `X-Zapram-Secret` |  |
| Adresse de réponse des e-mails | e-mail | selon l'installation | Le client qui répond à l'invitation à signer écrit à cette adresse. |
| Copie cachée du devis signé | e-mail |  | Facultatif : adresse qui reçoit aussi le PDF signé par e-mail. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton d'API | `INTEGRATION_DOCUSEAL_JETON` | oui | Clé de Réglages › API dans Sign. |
| Secret du webhook | `INTEGRATION_DOCUSEAL_WEBHOOK` | non | Valeur de l'en-tête envoyée par Sign avec chaque événement. Sans lui, les événements sont refusés et seule la synchro de 5 minutes met les devis à jour. |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Suivi des signatures | vers le PSA | toutes les 5 minutes | Repère les devis importés dans Sign, lit l'état des demandes en cours et dépose les PDF signés. Rattrape un webhook manqué. |

<!-- fiche:fin -->

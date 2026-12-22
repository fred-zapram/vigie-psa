# Mosyle : appareils Apple des clients

Les Mac, iPhone, iPad et Apple TV gérés dans Mosyle apparaissent sur la fiche de chaque client :
modèle, numéro de série, système, utilisateur, dernier contact. Un appareil sans contact depuis
30 jours est signalé « Silencieux ». Lecture seule.

## Deux façons de relier un client

| Cas | Comment |
| --- | --- |
| Vous gérez les appareils de vos clients dans **votre** compte Mosyle | les appareils portent dans Mosyle une étiquette au **code client** |
| Le client a **son propre** compte Mosyle | ses identifiants d'API sont dans son coffre 1Password, élément « API - Mosyle - Nom du client » |

Un prestataire (MSP) est dans le second cas : Mosyle n'a pas de jeton commun à tous ses clients, chaque
compte client a le sien. Les deux cas peuvent se mélanger, client par client.

## Mise en place pas à pas (compte de votre société)

### 1. Un administrateur réservé à Vigie PSA

L'API de Mosyle ne se contente pas d'un jeton : à chaque connexion, elle demande aussi l'e-mail et le
mot de passe d'un administrateur. N'y mettez pas votre compte personnel.

1. Dans Mosyle Business : *Organization › Users & Groups › Administrators*, ajoutez un administrateur
   « Vigie PSA », avec une adresse que vous relevez et un mot de passe long et unique.
2. Dans ses réglages avancés, choisissez **Limit User Permission** et créez un rôle « Vigie PSA »
   avec les droits **View**, plus ceux de **API Integration**.
3. Connectez-vous une fois avec ce compte pour vérifier qu'il s'ouvre avec le mot de passe seul : la
   connexion de l'API n'a pas de champ pour un code à usage unique, et un compte limité au SSO ne
   convient pas.

### 2. Le jeton d'accès

1. *Organization › Integrations › Activate New Integration › Mosyle API Integration*, puis **Add new token**.
   Accès **Public** : Vigie PSA n'a pas besoin d'une adresse IP fixe autorisée.
2. Copiez le jeton tout de suite dans votre coffre : Mosyle ne le montre qu'une fois.

### 3. Les deux secrets sur le serveur

```sh
sudo psa-secrets ajouter INTEGRATION_MOSYLE_JETON           # le jeton d'accès
sudo psa-secrets ajouter INTEGRATION_MOSYLE_MOT_DE_PASSE    # le mot de passe de l'administrateur
sudo systemctl restart vigie-psa
```

Avec Coolify ou Kubernetes : déclarez les deux variables comme secrets de l'application, puis
redéployez ([Poser un secret](README.md#poser-un-secret)).

### 4. Les réglages à l'écran

1. *Réglages › Intégrations › Mosyle* : les deux secrets sont marqués « Présent ». Saisissez l'e-mail
   de l'administrateur, laissez l'adresse de l'API telle quelle, enregistrez.
2. **Tester la connexion** : la réponse attendue est « Connexion Mosyle réussie », avec le nombre de
   Mac visibles.
3. Activez l'interrupteur.

### 5. Relier chaque client

1. Dans Mosyle, posez sur les appareils du client une étiquette (*tag*) égale à son **code client**
   (`CUAAMM-XXXX`, affiché sur sa fiche).
2. Dans Vigie PSA, sur la fiche du client, onglet *Infrastructure* : **Relier à Mosyle**, « Compte Mosyle de la société ». Une
   autre étiquette que le code client peut y être saisie.
3. **Synchroniser** : les appareils apparaissent dans le panneau « Appareils Apple » et dans le parc
   du client.

## Mise en place pas à pas (un compte Mosyle par client)

Cet usage demande la lecture des secrets [1Password](onepassword.md). Dans *Réglages › Intégrations ›
Mosyle*, laissez vides l'e-mail et les deux secrets du serveur : ils ne servent qu'au compte de votre société.

### 1. Dans le compte Mosyle du client

Entrez dans le compte **de ce client**, puis suivez les étapes 1 et 2 ci-dessus : un administrateur
« Vigie PSA » réservé à l'API, et un jeton. Le jeton et l'administrateur doivent appartenir au même compte :
le jeton d'un client avec votre administrateur de prestataire a toutes les chances d'être refusé.

### 2. Dans son coffre 1Password

Le coffre s'appelle `<code client> - <nom>`. Le titre de l'élément reprend le nom du client, pour le retrouver
par la recherche de 1Password quand tous les clients ont une clé Mosyle.
Créez un élément **Identifiant API** (*API Credential*) :

| Champ | À mettre |
| --- | --- |
| Titre | `API - Mosyle - Nom du client`, par exemple `API - Mosyle - Menuiserie Duval` |
| Nom d'utilisateur (*username*) | l'e-mail de l'administrateur « Vigie PSA » |
| Identifiant masqué (*credential*) | le jeton d'accès (*accessToken*) |
| Mot de passe : **Ajouter un champ › Mot de passe** | le mot de passe de cet administrateur |
| Nom d'hôte (*hostname*), facultatif | `managerapi.mosyle.com` pour une école |

1Password ne laisse pas renommer les champs du modèle : c'est sans importance. Vigie PSA reconnaît le champ
standard par son identifiant interne, le même dans toutes les langues. Un élément **Connexion** avec un champ
masqué `accessToken` ajouté convient aussi, comme les titres « API - Mosyle » et « Mosyle API ». Si deux champs masqués
ont des noms inconnus, rien n'est deviné : la clé est signalée « Incomplète ».

### 3. Vérifier et relier

1. *Réglages › Intégrations › Mosyle*, bloc **Clés API des clients**, **Voir tous les clients**.
2. **Relire les coffres** : chaque client affiche l'état de sa clé.
3. **Tester** : Vigie PSA se connecte au compte Mosyle de ce client.
4. **Relier** : ses appareils arrivent sur sa fiche, puis se relisent toutes les six heures.

| État | Ce que cela veut dire |
| --- | --- |
| Jamais vérifiée | les coffres n'ont pas encore été relus |
| Coffre introuvable | pas de coffre à son code client, ou coffre fermé au compte qui lit 1Password |
| Pas de clé | le coffre n'a pas d'élément « API - Mosyle - Nom du client » |
| Incomplète | le champ manquant est nommé |
| Prête, à tester | les trois valeurs sont là, Mosyle n'a pas encore été appelé |
| Connexion réussie | Mosyle a accepté la clé |
| Échec du test | la réponse de Mosyle est affichée |

Aucune valeur n'est enregistrée dans Vigie PSA : seul l'état l'est. Les coffres sont relus chaque jour.

## Au quotidien

Synchronisation toutes les six heures, ou bouton « Synchroniser » du panneau pour ce client seul.

Mosyle peut imposer de changer les mots de passe d'administrateur à intervalle régulier (*Admin
Authentication Policy*, tous les 3 mois par exemple). Le mot de passe du compte « Vigie PSA » expire alors
aussi et la synchronisation s'arrête : créez un ticket dans *Support › Récurrents*, une à deux semaines avant
l'échéance, pour changer le mot de passe dans Mosyle, dans votre coffre et sur le serveur.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Mosyle a refusé les identifiants » | jeton et administrateur de deux comptes Mosyle différents, jeton recopié incomplet ou supprimé, mot de passe changé ou expiré, compte créé à l'instant (réessayez quelques minutes plus tard), double authentification ou SSO imposé à l'administrateur dédié |
| Refus répétés | après cinq échecs, Mosyle bloque l'accès une dizaine de minutes : attendez avant de réessayer |
| « Compte Mosyle de la société incomplet » | l'e-mail ou un secret du serveur est rempli sans les autres : complétez, ou videz tout si chaque client a son compte |
| « Connexion acceptée, mais Mosyle a refusé la lecture » | le rôle de l'administrateur n'a pas le droit de voir les appareils |
| « Jeton d'accès Mosyle mal recopié » | espace, retour à la ligne ou caractère accentué dans le jeton |
| « Mosyle a répondu 404 » | adresse de l'API modifiée : `https://businessapi.mosyle.com/v1` pour Business |
| Connexion réussie, mais 0 Mac visible | le rôle de l'administrateur ne lui montre pas les appareils |
| Aucun appareil pour un client | étiquette absente ou différente du code client dans Mosyle |
| Mosyle Manager (écoles) | changez l'adresse de l'API : `https://managerapi.mosyle.com/v2` |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Mosyle*. Catégorie : Appareils Apple. Éditeur : Mosyle. Site : <https://mosyle.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Adresse de l'API | adresse | `https://businessapi.mosyle.com/v1` | Mosyle Business. Pour Mosyle Manager (écoles) : https://managerapi.mosyle.com/v2. |
| E-mail de l'administrateur Mosyle | e-mail |  | Compte de votre société. Laisser vide si chaque client a son propre compte Mosyle. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton d'accès (accessToken) | `INTEGRATION_MOSYLE_JETON` | non | Organization › API Integration de la console Mosyle. |
| Mot de passe de l'administrateur Mosyle | `INTEGRATION_MOSYLE_MOT_DE_PASSE` | non |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Appareils des clients | vers le PSA | toutes les 6 heures | Remplace la liste des appareils de chaque client relié, toutes les 6 heures. |
| Clés des clients | vers le PSA | chaque jour | Vérifie dans 1Password que la clé Mosyle de chaque client est présente et complète, sans appeler Mosyle ni enregistrer de valeur. |

<!-- fiche:fin -->

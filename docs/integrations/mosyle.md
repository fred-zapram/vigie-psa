# Mosyle : appareils Apple des clients

Les Mac, iPhone, iPad et Apple TV gérés dans Mosyle apparaissent sur la fiche de chaque client :
modèle, numéro de série, système, utilisateur, dernier contact. Un appareil sans contact depuis
30 jours est signalé « Silencieux ». Lecture seule.

## Deux façons de relier un client

| Cas | Comment |
| --- | --- |
| Vous gérez les appareils de vos clients dans **votre** compte Mosyle | les appareils portent dans Mosyle une étiquette au **code client** |
| Le client a **son propre** compte Mosyle | ses identifiants d'API sont dans son coffre 1Password, élément « Mosyle API » |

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
2. Dans Vigie PSA, sur la fiche du client : **Relier à Mosyle**, « Compte Mosyle de la société ». Une
   autre étiquette que le code client peut y être saisie.
3. **Synchroniser** : les appareils apparaissent dans le panneau « Appareils Apple » et dans le parc
   du client.

## Compte Mosyle propre à un client

Dans le coffre 1Password du client, créez l'élément « Mosyle API » avec les champs `accessToken`,
`username` et `password`. Sur sa fiche : **Relier à Mosyle**, « Compte dédié au client ». Les
identifiants sont lus à chaque synchronisation et jamais enregistrés. Ce mode demande la lecture des
secrets 1Password ([1Password](onepassword.md)).

## Au quotidien

Synchronisation toutes les six heures, ou bouton « Synchroniser » du panneau pour ce client seul.

Mosyle peut imposer de changer les mots de passe d'administrateur à intervalle régulier (*Admin
Authentication Policy*, tous les 3 mois par exemple). Le mot de passe du compte « Vigie PSA » expire alors
aussi et la synchronisation s'arrête : créez un ticket dans *Support › Récurrents*, une à deux semaines avant
l'échéance, pour changer le mot de passe dans Mosyle, dans votre coffre et sur le serveur.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Mosyle a refusé les identifiants » | jeton recopié incomplet ou supprimé, mot de passe changé ou expiré, compte créé à l'instant (réessayez quelques minutes plus tard), double authentification ou SSO imposé à l'administrateur dédié |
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

### Secrets du serveur

| Secret | Variable | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton d'accès (accessToken) | `INTEGRATION_MOSYLE_JETON` | non | Organization › API Integration de la console Mosyle. |
| Mot de passe de l'administrateur Mosyle | `INTEGRATION_MOSYLE_MOT_DE_PASSE` | non |  |

Un secret ne se saisit jamais à l'écran : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Appareils des clients | vers le PSA | toutes les 6 heures | Remplace la liste des appareils de chaque client relié, toutes les 6 heures. |

<!-- fiche:fin -->

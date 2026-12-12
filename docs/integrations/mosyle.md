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

1. Dans Mosyle Business : *Organisation › API Integration*, activez l'API et créez un jeton d'accès.
2. Créez un administrateur Mosyle dédié « Vigie PSA », en lecture seule, **sans** double
   authentification : l'API exige son e-mail et son mot de passe.
3. Sur le serveur :

    ```sh
    sudo psa-secrets ajouter INTEGRATION_MOSYLE_JETON
    sudo psa-secrets ajouter INTEGRATION_MOSYLE_MOT_DE_PASSE
    sudo systemctl restart vigie-psa
    ```

4. *Réglages › Intégrations › Mosyle* : e-mail de l'administrateur. Enregistrez, testez, activez.
5. Sur la fiche de chaque client : **Relier à Mosyle**, « Compte Mosyle de la société ».

## Compte Mosyle propre à un client

Dans le coffre 1Password du client, créez l'élément « Mosyle API » avec les champs `accessToken`,
`username` et `password`. Sur sa fiche : **Relier à Mosyle**, « Compte dédié au client ». Les
identifiants sont lus à chaque synchronisation et jamais enregistrés. Ce mode demande la lecture des
secrets 1Password ([1Password](onepassword.md)).

## Au quotidien

Synchronisation toutes les six heures, ou bouton « Synchroniser » du panneau pour ce client seul.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | double authentification active sur l'administrateur dédié, ou API non activée |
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
| Jeton d'accès (accessToken) | `INTEGRATION_MOSYLE_JETON` | non | Organisation › API Integration de la console Mosyle. |
| Mot de passe de l'administrateur Mosyle | `INTEGRATION_MOSYLE_MOT_DE_PASSE` | non |  |

Un secret ne se saisit jamais à l'écran : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Appareils des clients | vers le PSA | toutes les 6 heures | Remplace la liste des appareils de chaque client relié, toutes les 6 heures. |

<!-- fiche:fin -->

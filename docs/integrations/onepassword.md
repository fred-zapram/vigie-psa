# 1Password : un coffre par client

À l'arrivée d'un client, le logiciel crée son coffre 1Password, y donne l'accès à vos techniciens, y
pose une note « Lisez-moi » et applique une nomenclature commune. Il peut aussi lire les secrets cités
dans la documentation des clients.

Sans ce connecteur, la documentation fonctionne : elle garde les références des secrets, sans lire
leurs valeurs.

## À savoir avant de commencer

Les droits d'un **compte de service** 1Password sont fixés à sa création. Pour en changer, il faut en
créer un autre. Un compte de service ne peut ni modifier ni supprimer un coffre qu'il n'a pas créé.

## Mise en place pas à pas

1. **Groupe des techniciens.** Dans 1Password : *Groupes › Nouveau groupe*, ajoutez-y les comptes.
   Relevez son identifiant : la fin de l'adresse de la page du groupe, ou `op group get "<nom>"`.
2. **Compte de service.** *Developer › Service accounts › New service account*. Cochez **Can create
   vaults**. Donnez-lui la **lecture** des coffres clients qui existent déjà, pour les retrouver sans
   doublon. Copiez le jeton (`ops_…`), affiché une seule fois, dans le coffre de l'entreprise.
3. *Réglages › Intégrations › 1Password*, panneau « Clés et secrets » :
   collez le jeton, puis enregistrez.
4. *Réglages › Intégrations › 1Password* :

    | Réglage | Conseil |
    | --- | --- |
    | Identifiant du groupe des techniciens | celui de l'étape 1 |
    | Droits du groupe | « Voir, créer et modifier (sans supprimer) » |
    | Les administrateurs voient les nouveaux coffres | coché |
    | Note « Lisez-moi » et mots de passe générés | coché |
    | Créer dès le statut Prospect | décoché : un coffre par vrai client |
    | Pas de coffre automatique pour les particuliers | à cocher si vous suivez beaucoup de particuliers |
    | Créer aussi les coffres des clients déjà présents | décoché au début |
    | Lire les secrets par le compte de service | à cocher une fois le test réussi |

5. **Tester la connexion** : « Connecté : N coffre(s) visibles par le compte de service ».
6. Activez.

## Reprendre des clients qui ont déjà un coffre

Vérifiez d'abord que le test compte bien les coffres existants. Cochez ensuite « Créer aussi les
coffres des clients déjà présents » et lancez la synchronisation **Coffres** : chaque coffre existant
est retrouvé par son nom ou par le code client en préfixe, et rattaché sans doublon. Seuls les
clients sans coffre en reçoivent un.

## Vérifier

La fiche d'un client montre le panneau « Coffre 1Password » avec le nom du coffre. Dans 1Password : le
coffre existe, le groupe y a accès, la note et les mots de passe générés sont là.

> Un client créé pour l'essai consomme un numéro de code client. Préférez vérifier sur un vrai client.

## Au quotidien

- **Panne de 1Password** à la création : le client est enregistré quand même, son coffre passe « en
  attente » et la synchronisation (toutes les quinze minutes) ou le bouton **Créer le coffre** le
  reprend.
- **Particuliers** : avec « Pas de coffre automatique pour les particuliers », le bouton **Créer le coffre** de la fiche
  crée le leur à la demande. Les coffres déjà créés ne changent pas ; ceux déjà « en attente » sont encore créés.
- **Client renommé** : le coffre garde son nom ; il est retrouvé par le code client.
- **Nomenclature** : page *Nomenclature* du connecteur, à suivre par toute l'équipe. Le titre d'un
  élément est la clé citée dans la documentation du client.
- Le logiciel ne supprime jamais de coffre.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Refus » à la création d'un coffre | compte de service créé sans « Can create vaults » : en créer un autre |
| Doublons de coffres | les coffres existants n'étaient pas lisibles par le compte de service au moment de la reprise |
| Le groupe n'a pas accès | identifiant du groupe erroné |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › 1Password*. Catégorie : Secrets. Éditeur : 1Password (AgileBits). Site : <https://1password.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Identifiant du groupe des techniciens | texte |  | Groupe 1Password qui reçoit l'accès à chaque nouveau coffre. Vide : personne d'autre que le compte de service (et les administrateurs si la case est cochée). |
| Droits du groupe sur les nouveaux coffres | liste | Voir, créer et modifier (sans supprimer) |  |
| Les administrateurs 1Password voient les nouveaux coffres | case à cocher | cochée |  |
| Poser la note « Lisez-moi » et générer les mots de passe de l'image disque et de la copie PDF | case à cocher | cochée |  |
| Créer le coffre dès le statut Prospect (sinon : au statut Client) | case à cocher | décochée |  |
| Pas de coffre automatique pour les particuliers | case à cocher | décochée | Le coffre d'un particulier se crée alors à la demande, par le bouton « Créer le coffre » de sa fiche. |
| Créer aussi les coffres des clients déjà présents dans le PSA | case à cocher | décochée | La synchronisation retrouve d'abord les coffres existants par leur nom : aucun doublon si le compte de service peut les lire. |
| Lire les secrets par le compte de service (à la place de Connect) | case à cocher | décochée |  |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton du compte de service | `INTEGRATION_ONEPASSWORD_JETON` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Coffres | vers le logiciel | toutes les 15 minutes | Crée les coffres restés en attente, retrouve ceux qui existent déjà. |

<!-- fiche:fin -->

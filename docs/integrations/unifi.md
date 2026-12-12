# UniFi : réseau des clients

Les sites et équipements réseau des clients (passerelles, commutateurs, bornes Wi-Fi) avec leur état
en ligne, sur la fiche de chaque client. Lecture seule, par l'API Site Manager d'Ubiquiti.

## À savoir avant de commencer

Une clé d'API UniFi ne voit que l'organisation où elle a été créée, ou les « sites indépendants » du
compte. Si vos consoles sont réparties sur plusieurs organisations, il faut **une clé par
organisation**.

## Mise en place pas à pas

1. Sur <https://unifi.ui.com>, avec le compte UI propriétaire des consoles : *Paramètres › Clés API ›
   Créer une clé API*. Copiez-la dans le coffre.
2. *Réglages › Intégrations › UniFi*, bloc **Clés API UniFi** : ajoutez la clé, avec un nom qui dit
   quelle organisation elle couvre. Répétez pour chaque organisation.
3. **Tester la connexion** : le message compte les consoles et les sites visibles.
4. Activez, puis lancez **Sites et équipements**.
5. Écran *Sites UniFi* : un site ou une console dont le nom contient un **code client** est déjà
   rattaché. Rattachez les autres à la main.

Les clés saisies dans ce bloc sont chiffrées en base. Vous pouvez aussi en poser sur le serveur dans
le secret `INTEGRATION_UNIFI_CLE` (plusieurs clés séparées par des espaces) : elles s'ajoutent.

## Au quotidien

Synchronisation toutes les quinze minutes. La fiche client montre ses sites, le nombre d'équipements
et ceux qui sont hors ligne.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Des consoles manquent | elles appartiennent à une autre organisation : ajoutez sa clé |
| Refus au test | clé supprimée sur unifi.ui.com |
| Un site reste sans client | pas de code client dans son nom : rattachez-le dans *Sites UniFi* |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › UniFi*. Catégorie : Réseau. Éditeur : Ubiquiti. Site : <https://unifi.ui.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Adresse de l'API** | adresse | `https://api.ui.com` | API Site Manager d'Ubiquiti. Ne changer que pour un essai. |

En gras : obligatoire avant d'activer.

### Secrets du serveur

| Secret | Variable | Obligatoire | Précision |
| --- | --- | --- | --- |
| Clé d'API | `INTEGRATION_UNIFI_CLE` | non | Facultatif : les clés se saisissent dans « Clés API UniFi ». Ici, une ou plusieurs clés séparées par des espaces, des virgules ou des retours à la ligne, ajoutées à celles de l'écran. |

Un secret ne se saisit jamais à l'écran : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Sites et équipements | vers le PSA | toutes les 15 minutes | Relit les sites, leurs compteurs et l'état des équipements. |

<!-- fiche:fin -->

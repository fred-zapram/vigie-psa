# RustDesk : prise en main à distance

Un bouton « Prendre la main » sur les tickets ouvre RustDesk sur le poste du demandeur, note la prise
en main dans le ticket et lance le chrono. Avec votre propre serveur RustDesk.

## Le principe

Le logiciel ne parle à aucun poste : il ouvre RustDesk **sur votre ordinateur** avec un lien
`rustdesk://`. Aucun mot de passe n'est enregistré ; le client vous donne son code à usage unique.

## Avant de commencer

- Votre serveur RustDesk (hbbs et hbbr) en service.
- RustDesk installé sur le poste de chaque technicien et réglé sur ce serveur.

## Mise en place pas à pas

1. *Réglages › Intégrations › RustDesk*. « Serveur d'ID » : le nom de votre serveur, sans `https://`
   (celui saisi dans RustDesk › *Réglages › Réseau › Serveur d'ID*).
2. « Clé publique du serveur » : le contenu du fichier `id_ed25519.pub` du serveur. Elle n'est pas
   secrète : vos clients la saisissent aussi.
3. « Lien de téléchargement pour les clients » : la page où ils téléchargent RustDesk, ou votre
   client déjà réglé sur votre serveur.
4. Enregistrez, puis **Tester la connexion** : le serveur doit répondre sur les ports 21116 et 21117.
5. Activez.

## Au quotidien

- Sur un ticket, le panneau « Prise en main » propose les postes connus du demandeur. Saisissez son
  ID s'il n'est pas encore connu : il est gardé pour la fois suivante.
- Si la case est cochée, le formulaire « Signaler un incident » du portail demande l'ID RustDesk et
  montre au client le serveur et la clé à saisir.
- Écran *Postes* : tous les postes connus, par client. Un ID donné sans connexion au portail crée un
  poste « à vérifier ».

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Le bouton n'ouvre rien | RustDesk n'est pas installé sur votre poste |
| RustDesk s'ouvre mais ne se connecte pas | votre RustDesk n'est pas réglé sur le même serveur que celui du client |
| Test en échec | ports 21116 ou 21117 fermés entre le logiciel et le serveur RustDesk |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › RustDesk*. Catégorie : Prise en main à distance. Éditeur : RustDesk (Purslane Ltd). Site : <https://rustdesk.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Serveur d'ID** | texte |  | Nom ou adresse du serveur hbbs, sans https://, ex. rustdesk.example.com. |
| Clé publique du serveur | texte |  | Contenu de id_ed25519.pub. Elle n'est pas secrète : les clients la saisissent pour se connecter à votre serveur, le portail la leur montre. |
| Lien de téléchargement pour les clients | adresse | `https://rustdesk.com/fr/` | Page où vos clients téléchargent RustDesk (ou votre client déjà réglé sur votre serveur). |
| Demander l'ID dans « Signaler un incident » du portail | case à cocher | cochée |  |
| Lancer le chrono à la prise en main (case cochée par défaut) | case à cocher | cochée |  |
| Format du lien | texte | `rustdesk://connection/new/{id}` | {id} est remplacé par l'ID du poste. À ne changer que si votre version du logiciel attend un autre format. |

En gras : obligatoire avant d'activer.

Aucun secret à poser sur le serveur.

<!-- fiche:fin -->

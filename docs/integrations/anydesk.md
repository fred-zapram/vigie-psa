# AnyDesk : prise en main à distance

Un bouton « Prendre la main » sur les tickets ouvre AnyDesk sur le bon ID ou alias, note la prise en
main dans le ticket et lance le chrono.

## Le principe

Le logiciel ouvre AnyDesk **sur votre ordinateur** avec un lien `anydesk:<ID>`. Les alias (`nom@ad`)
sont acceptés. Aucun mot de passe n'est enregistré.

## Mise en place pas à pas

1. Installez AnyDesk sur le poste de chaque technicien.
2. *Réglages › Intégrations › AnyDesk* : indiquez le lien de téléchargement à donner aux clients (ou
   celui de votre client AnyDesk personnalisé).
3. Choisissez si le portail demande l'ID dans « Signaler un incident », et si le chrono démarre à la
   prise en main. Enregistrez.
4. Activez. Il n'y a rien à tester : le logiciel ne joint aucun serveur.

## Au quotidien

Comme pour [RustDesk](rustdesk.md) : panneau « Prise en main » du ticket, postes connus par client,
écran *Postes*.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Le bouton n'ouvre rien | AnyDesk n'est pas installé sur votre poste |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › AnyDesk*. Catégorie : Prise en main à distance. Éditeur : AnyDesk Software. Site : <https://anydesk.com/fr>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Lien de téléchargement pour les clients | adresse | `https://anydesk.com/fr/downloads` | Ou le lien de votre client AnyDesk personnalisé. |
| Demander l'ID dans « Signaler un incident » du portail | case à cocher | cochée |  |
| Lancer le chrono à la prise en main (case cochée par défaut) | case à cocher | cochée |  |
| Format du lien | texte | `anydesk:{id}` | {id} est remplacé par l'ID du poste. À ne changer que si votre version du logiciel attend un autre format. |

En gras : obligatoire avant d'activer.

Aucun secret à poser sur le serveur.

<!-- fiche:fin -->

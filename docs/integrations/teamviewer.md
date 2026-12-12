# TeamViewer : prise en main à distance

Un bouton « Prendre la main » sur les tickets ouvre TeamViewer sur le bon ID, note la prise en main
dans le ticket et lance le chrono.

## Le principe

Le logiciel ouvre TeamViewer **sur votre ordinateur** avec un lien
`teamviewer10://control?device=<ID>`. Aucun mot de passe n'est enregistré. Vos clients utilisent
TeamViewer QuickSupport, ou le module personnalisé de votre licence.

## Mise en place pas à pas

1. Installez TeamViewer sur le poste de chaque technicien.
2. *Réglages › Intégrations › TeamViewer* : indiquez le lien de téléchargement à donner aux clients.
3. Choisissez si le portail demande l'ID dans « Signaler un incident », et si le chrono démarre à la
   prise en main. Enregistrez.
4. Activez. Il n'y a rien à tester : le logiciel ne joint aucun serveur.

## Au quotidien

Comme pour [RustDesk](rustdesk.md) : panneau « Prise en main » du ticket, postes connus par client,
écran *Postes*. Un seul panneau s'affiche, quel que soit le nombre d'outils de prise en main activés.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Le bouton n'ouvre rien | TeamViewer n'est pas installé sur votre poste |
| Votre version attend un autre lien | changez « Format du lien » ; `{id}` est remplacé par l'ID du poste |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › TeamViewer*. Catégorie : Prise en main à distance. Éditeur : TeamViewer. Site : <https://www.teamviewer.com/fr/>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Lien de téléchargement pour les clients | adresse | `https://www.teamviewer.com/fr/telecharger/` | Ex. la page de TeamViewer QuickSupport, ou le lien de votre module personnalisé. |
| Demander l'ID dans « Signaler un incident » du portail | case à cocher | cochée |  |
| Lancer le chrono à la prise en main (case cochée par défaut) | case à cocher | cochée |  |
| Format du lien | texte | `teamviewer10://control?device={id}` | {id} est remplacé par l'ID du poste. À ne changer que si votre version du logiciel attend un autre format. |

En gras : obligatoire avant d'activer.

Aucun secret à poser sur le serveur.

<!-- fiche:fin -->

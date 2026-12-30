# Documentation de Vigie PSA

Ces guides sont la **base de connaissances** du logiciel. Ils se lisent ici, sur le dépôt, et dans
Vigie PSA lui-même : menu **Centre d'aide** (avec une recherche). C'est la même source : un guide
corrigé ici est corrigé dans le logiciel à la version suivante.

Dans le logiciel, les bulles « i » de l'assistant d'installation et le bouton « Guide pas à pas » de
chaque intégration ouvrent directement le bon guide.

## Démarrer

- [Essayer Vigie PSA en dix minutes](demarrage/essai-rapide.md) : sur votre poste, sans rien brancher.
- [Choisir sa méthode d'installation](installation/README.md)
- [Installer avec Docker Compose](installation/docker-compose.md) (recommandé)
- [Installer avec Coolify](installation/coolify.md)
- [Installer sur une VM sans conteneur](installation/vm-sans-conteneur.md)
- [Installer sur Kubernetes](installation/kubernetes.md)
- [Premiers pas après l'installation](demarrage/premiers-pas.md)

## Assistant d'installation et services

- [L'assistant d'installation](installation/assistant.md)
- [Société et charte graphique](reglages/societe-et-charte.md)
- [Fournisseur d'identité](identite.md) et [comptes locaux, sans fournisseur](connexion-locale.md)
- [Proxy HTTPS](reglages/proxy.md)
- [E-mails : envoyer et relever](reglages/mail.md)
- [Agenda de l'entreprise et prise de rendez-vous](reglages/agenda-et-rendez-vous.md)
- [Serveur de fichiers](reglages/fichiers.md)
- [Options : modules facultatifs](reglages/options.md)

## Intégrations

[Comment marchent les intégrations](integrations/README.md), puis une fiche pas à pas par connecteur :

| Thème | Fiches |
| --- | --- |
| Commerce | [Pennylane](integrations/pennylane.md), [Sign (Docuseal)](integrations/docuseal.md), [Cal.diy](integrations/caldiy.md) |
| Produits et services | [Ingram Micro](integrations/ingram.md), [TD SYNNEX](integrations/tdsynnex.md), [Pax8](integrations/pax8.md) |
| Parc des clients | [Datto RMM](integrations/datto.md), [Mosyle](integrations/mosyle.md), [Jamf Pro](integrations/jamf.md), [Microsoft Intune](integrations/intune.md), [UniFi](integrations/unifi.md), [Infomaniak](integrations/infomaniak.md) |
| Support | [RustDesk](integrations/rustdesk.md), [TeamViewer](integrations/teamviewer.md), [AnyDesk](integrations/anydesk.md), [Nextcloud Talk](integrations/talk.md), [Zoom](integrations/zoom.md), [Slack](integrations/slack.md) |
| Contacts | [Annuaires clients](integrations/annuaires.md) |
| Secrets | [1Password](integrations/onepassword.md) |
| Fichiers | [Serveurs de fichiers](integrations/fichiers.md) |

## Régler et exploiter

- [Configuration : toutes les variables](configuration.md)
- [Secrets : chiffrés sur le disque](secrets.md)
- [Exploitation : sauvegardes, mises à jour, surveillance](exploitation.md)
- [Mises à jour depuis l'écran : rechercher, lire, programmer](mises-a-jour.md)
- [Langues](langues.md)

## Fonctionnement

- [Fonctionnalités, écran par écran](fonctionnalites.md)
- [Contrats récurrents](contrats-recurrents.md)
- [Reprise d'un Dolibarr](reprise-dolibarr.md)
- [Développement](developpement.md)

## Écrire ou corriger un guide

Un guide est un fichier Markdown de ce dossier. Son premier titre `#` est son titre dans le centre
d'aide, son premier paragraphe son résumé. Pour l'ajouter au sommaire du logiciel, citez-le dans
`aide/sommaire.py` ; pour celui du dépôt, dans ce fichier. Dans une fiche d'intégration, le bloc
« Fiche technique » est écrit par `python manage.py aide_fiches` d'après le connecteur : ne le modifiez
pas à la main.

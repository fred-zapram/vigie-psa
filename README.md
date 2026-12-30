# Vigie PSA

**🇫🇷 [Français](#-français)** · **🇺🇸 [English (US)](#-english-us)**

[![Contrôles / Checks](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[AGPL-3.0-or-later](LICENSE) · Django 5.2 LTS · PostgreSQL · Docker

## 🇫🇷 Français

**Le logiciel de gestion libre des prestataires informatiques** : relation client, ventes,
support, parc, documentation et projets dans une seule application, autour d'un seul fichier
clients. Pensé pour les TPE et PME de services informatiques (infogérance, MSP, intégrateurs).
Interface en français et en anglais (britannique ou américain), au choix de chaque utilisateur.

### Aperçu

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/tableau-de-bord.png"><img src="docs/images/fr/tableau-de-bord.png" alt="Tableau de bord"></a><br><b>Tableau de bord</b><br><sub>Pipeline, prévisions, relances du jour et nouvelles pistes.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/pipeline.png"><img src="docs/images/fr/pipeline.png" alt="Pipeline commercial"></a><br><b>Pipeline commercial</b><br><sub>Les pistes à trier et les affaires par étape, à glisser-déposer, avec leur prochaine relance.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/pipeline-tableau.png"><img src="docs/images/fr/pipeline-tableau.png" alt="Pipeline en tableau"></a><br><b>Pipeline en tableau</b><br><sub>Étape, commercial et date de clôture se changent dans la ligne.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/pipeline-prevision.png"><img src="docs/images/fr/pipeline-prevision.png" alt="Prévision des ventes"></a><br><b>Prévision des ventes</b><br><sub>Les affaires par mois de clôture, montant pondéré et montant total.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/client.png"><img src="docs/images/fr/client.png" alt="Fiche client"></a><br><b>Fiche client</b><br><sub>Ce qui est à surveiller, les tickets, l'historique et les contacts clés d'un client.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/devis.png"><img src="docs/images/fr/devis.png" alt="Devis"></a><br><b>Devis</b><br><sub>Ponctuel et récurrent séparés, versions, annexes, PDF, envoi et signature.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/client-commercial.png"><img src="docs/images/fr/client-commercial.png" alt="Ventes et contrats d'un client"></a><br><b>Ventes et contrats d'un client</b><br><sub>Contrats, affaires, relances, fiche administrative et sites.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/client-infrastructure.png"><img src="docs/images/fr/client-infrastructure.png" alt="Infrastructure d'un client"></a><br><b>Infrastructure d'un client</b><br><sub>Appareils supervisés ou non, documentation technique, secrets 1Password.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/tickets.png"><img src="docs/images/fr/tickets.png" alt="Tickets de support"></a><br><b>Tickets de support</b><br><sub>Mail, portail et téléphone dans une seule file, avec priorités et échéances.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/ticket.png"><img src="docs/images/fr/ticket.png" alt="Un ticket"></a><br><b>Un ticket</b><br><sub>Échanges avec le client, notes internes, chrono, échéances SLA, escalade.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/portail.png"><img src="docs/images/fr/portail.png" alt="Portail client"></a><br><b>Portail client</b><br><sub>Vos clients signalent un incident et suivent leurs demandes, à vos couleurs.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/integrations.png"><img src="docs/images/fr/integrations.png" alt="Intégrations"></a><br><b>Intégrations</b><br><sub>Une vingtaine de connecteurs : MDM, RMM, réseau, distributeurs, facturation, visio.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/fr/tableau-de-bord-sombre.png"><img src="docs/images/fr/tableau-de-bord-sombre.png" alt="Mode sombre"></a><br><b>Mode sombre</b><br><sub>Chaque écran existe en clair et en sombre, au choix ou selon le système.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/fr/ticket-sombre.png"><img src="docs/images/fr/ticket-sombre.png" alt="Un ticket en mode sombre"></a><br><b>Un ticket en mode sombre</b><br><sub>Les mêmes contrastes lisibles (WCAG AA) dans les deux modes.</sub></td>
  </tr>
</table>

Captures prises avec le thème par défaut et des données fictives. Sa palette reprend la charte
Zapram (Bleu Klein, Bleu nuit, Bleu ciel), avec des contrastes WCAG AA en mode clair et sombre. Les couleurs, le logo et
l'identité des PDF se règlent par un thème ([docs/configuration.md](docs/configuration.md)).

### Ce que fait Vigie PSA

| Module | En bref |
| --- | --- |
| **Relation client** | Clients professionnels et particuliers, sites, contacts, contrats, historique, annuaire des entreprises (SIREN), synchronisation des annuaires clients (Entra ID, Google Workspace, SCIM, Active Directory) |
| **Commerce** | Pistes, pipeline à glisser-déposer, devis versionnés avec annexes et proposition commerciale en PDF, signature électronique (Docuseal), bons de commande et rendez-vous, facturation préparée par le PSA et émise par Pennylane |
| **Support** | Tickets par mail, portail client et téléphone, SLA en heures ouvrées, forfaits d'heures prépayés, chrono, base de connaissances, problèmes (ITIL), prise en main à distance, portail client cloisonné |
| **Parc et contrats** | Appareils remontés des MDM et RMM (Mosyle, Jamf, Intune, Datto, UniFi…), périmètre des contrats d'infogérance |
| **Documentation** | Documentation permanente par client, secrets lus à la demande dans 1Password (jamais stockés), PDF LaTeX |
| **Projets** | Projets issus des bons de commande, tâches en tableau, modèles, temps passé |

Une vingtaine de connecteurs se branchent depuis *Réglages › Intégrations*. Le détail des écrans
et des règles métier est dans [docs/fonctionnalites.md](docs/fonctionnalites.md).

### Installer

**Juste pour voir ?** [Essayer Vigie PSA en dix minutes](docs/demarrage/essai-rapide.md) : sur votre
poste, avec Docker, sans nom de domaine ni aucun service à brancher.

**Pour de bon**, choisissez votre méthode :

| Votre cas | Guide |
| --- | --- |
| Un serveur ou une VM Linux, la voie recommandée | [Docker Compose](docs/installation/docker-compose.md) |
| Vous utilisez déjà Coolify | [Coolify](docs/installation/coolify.md) |
| Pas de conteneurs sur la machine | [VM Ubuntu sans conteneur](docs/installation/vm-sans-conteneur.md) |
| Un cluster existant | [Kubernetes](docs/installation/kubernetes.md) |

#### Les étapes avec Docker Compose

Sur une VM Ubuntu Server 24.04 avec Docker, dont le nom (par exemple `psa.example.com`) pointe déjà
vers elle. Comptez 30 minutes. Chaque étape est détaillée dans le
[guide Docker Compose](docs/installation/docker-compose.md).

**1. Récupérer le logiciel.** La dernière version publiée, jamais la branche de développement.

```sh
git clone https://github.com/fred-zapram/vigie-psa.git /opt/vigie-psa
cd /opt/vigie-psa
git checkout "$(git tag --sort=-v:refname | head -n 1)"    # dernière version publiée
```

**2. Écrire les réglages.** Le fichier `.env` décrit votre installation. Il ne contient **aucun mot
de passe**. Pour démarrer, trois lignes suffisent ; le reste se règle plus tard.

```sh
cp .env.exemple .env && chmod 600 .env && nano .env
```

| Variable | Ce que vous y mettez |
| --- | --- |
| `PSA_SOCIETE_NOM` | le nom de votre société |
| `DJANGO_ALLOWED_HOSTS` | le nom public de l'application, par exemple `psa.example.com` |
| `PSA_DOMAINE` | le même nom : Caddy, fourni, obtient son certificat HTTPS tout seul |

Tout ce qui est facultatif peut rester vide : fournisseur d'identité, e-mails, serveur de fichiers,
agenda, 1Password. Le logiciel fonctionne sans, et chaque service se branche ensuite quand vous en avez
besoin.

**3. Créer les secrets.** Ils sont chiffrés sur le disque et jamais affichés.

```sh
sudo install -m 755 outils/psa-secrets /usr/local/sbin/
sudo psa-secrets generer DJANGO_SECRET_KEY       # clé de signature des sessions
sudo psa-secrets generer POSTGRES_PASSWORD 32    # mot de passe de la base de données
```

**4. Démarrer.** Le service déchiffre les secrets en mémoire puis lance le logiciel, à chaque
démarrage de la machine.

```sh
sudo cp systemd/vigie-psa-compose.service /etc/systemd/system/vigie-psa.service
sudo systemctl enable --now vigie-psa
curl -fsS https://psa.example.com/sante/         # doit répondre {"etat": "ok"}
```

**5. Créer votre compte administrateur.**

```sh
docker compose exec psa python manage.py createsuperuser
```

**6. Se connecter et suivre l'assistant.** Ouvrez `https://psa.example.com`. À la première
connexion, ajoutez votre double authentification, puis laissez-vous guider par l'**assistant
d'installation** : sept étapes, toutes facultatives, avec une bulle d'aide « i » sur chaque choix.

**7. Avant d'y mettre de vraies données** : [sauvegardes](docs/exploitation.md), puis
[premiers pas](docs/demarrage/premiers-pas.md) (e-mails, équipe, droits, intégrations).

### Documentation

Toute la documentation est dans [docs/](docs/README.md). Elle se lit aussi **dans le logiciel**, menu
*Centre d'aide*, avec une recherche : c'est la même source.

- [Démarrer](docs/README.md#démarrer) : essai rapide, méthodes d'installation, premiers pas
- [Assistant d'installation et services](docs/README.md#assistant-dinstallation-et-services) :
  identité, proxy, e-mails, agenda, serveur de fichiers, options
- [Intégrations](docs/integrations/README.md) : une fiche pas à pas par connecteur
- [Référence des réglages](docs/configuration.md) · [Secrets](docs/secrets.md) ·
  [Exploitation](docs/exploitation.md)
- [Fonctionnalités et règles métier](docs/fonctionnalites.md)
- [Développer et contribuer](docs/developpement.md) · [CONTRIBUTING.md](CONTRIBUTING.md) ·
  [écrire un connecteur](integrations/README.md)

### Sécurité

Connexion unique par OpenID Connect (double authentification chez le fournisseur), droits par
module selon les groupes, portail client cloisonné, secrets chiffrés sur le disque et déchiffrés
en mémoire ([docs/secrets.md](docs/secrets.md)), 1Password pour la documentation des clients,
services durcis, image construite et analysée à chaque modification.
Signaler une faille : [SECURITY.md](SECURITY.md).

### Qui est derrière, et prestations

Vigie PSA est conçu et développé par Fred Beurrier, société [Zapram](https://www.zapram.fr), avec l'aide de
Claude Code. Il est né d'un besoin réel : gérer une activité de services informatiques avec un
seul outil.

Le logiciel est libre et gratuit, sans version payante ni fonction bridée. L'entraide passe par les
tickets GitHub, sans engagement de délai.

Zapram propose des prestations sur devis : installation et mise en service, reprise de vos données,
personnalisation, connecteurs sur mesure, hébergement et maintenance, formation, et plus largement
l'infogérance de votre système d'information. Contact : [www.zapram.fr](https://www.zapram.fr).

### Licence

Vigie PSA est un logiciel libre distribué sous la licence
[GNU Affero General Public License, version 3 ou ultérieure](LICENSE). Si vous proposez une version
modifiée à des utilisateurs à travers un réseau, vous devez leur donner accès à son code source.
Condition supplémentaire (article 7 b) : la mention « Développé par Zapram » et son logo restent
affichés dans l'interface ; couleurs, nom et logo de votre société sont libres. Détails et composants
tiers : voir [NOTICE](NOTICE).

[↑ Haut de page](#vigie-psa)

---

## 🇺🇸 English (US)

**Free and open-source business software for IT service providers**: CRM, sales, support,
assets, documentation and projects in one application, built around a single client database.
Designed for small and mid-sized IT service companies (managed services, MSPs, integrators).
The interface is available in French and English (UK or US), chosen by each user.

### Screenshots

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/tableau-de-bord.png"><img src="docs/images/en/tableau-de-bord.png" alt="Dashboard"></a><br><b>Dashboard</b><br><sub>Pipeline, forecast, today's follow-ups and new leads.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/pipeline.png"><img src="docs/images/en/pipeline.png" alt="Sales pipeline"></a><br><b>Sales pipeline</b><br><sub>Leads to handle and deals by stage, drag and drop, each with its next follow-up.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/pipeline-tableau.png"><img src="docs/images/en/pipeline-tableau.png" alt="Pipeline as a table"></a><br><b>Pipeline as a table</b><br><sub>Stage, salesperson and close date are edited right in the row.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/pipeline-prevision.png"><img src="docs/images/en/pipeline-prevision.png" alt="Sales forecast"></a><br><b>Sales forecast</b><br><sub>Deals by expected close month, weighted and total amounts.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/client.png"><img src="docs/images/en/client.png" alt="Client record"></a><br><b>Client record</b><br><sub>What needs attention, tickets, history and key contacts for a client.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/devis.png"><img src="docs/images/en/devis.png" alt="Quotes"></a><br><b>Quotes</b><br><sub>One-time and recurring lines kept apart, versions, appendices, PDF, sending and e-signature.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/client-commercial.png"><img src="docs/images/en/client-commercial.png" alt="Client sales and contracts"></a><br><b>Client sales and contracts</b><br><sub>Contracts, deals, follow-ups, company details and sites.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/client-infrastructure.png"><img src="docs/images/en/client-infrastructure.png" alt="Client infrastructure"></a><br><b>Client infrastructure</b><br><sub>Monitored and unmonitored devices, technical documentation, 1Password secrets.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/tickets.png"><img src="docs/images/en/tickets.png" alt="Support tickets"></a><br><b>Support tickets</b><br><sub>Email, portal and phone in a single queue, with priorities and due dates.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/ticket.png"><img src="docs/images/en/ticket.png" alt="A ticket"></a><br><b>A ticket</b><br><sub>Client conversation, internal notes, timer, SLA deadlines, escalation.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/portail.png"><img src="docs/images/en/portail.png" alt="Client portal"></a><br><b>Client portal</b><br><sub>Your clients report issues and track their requests, in your brand colors.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/integrations.png"><img src="docs/images/en/integrations.png" alt="Integrations"></a><br><b>Integrations</b><br><sub>About twenty connectors: MDM, RMM, networking, distributors, billing, video calls.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/en/tableau-de-bord-sombre.png"><img src="docs/images/en/tableau-de-bord-sombre.png" alt="Dark mode"></a><br><b>Dark mode</b><br><sub>Every screen comes in light and dark, by choice or following the system.</sub></td>
    <td width="50%" valign="top"><a href="docs/images/en/ticket-sombre.png"><img src="docs/images/en/ticket-sombre.png" alt="A ticket in dark mode"></a><br><b>A ticket in dark mode</b><br><sub>The same readable contrast (WCAG AA) in both modes.</sub></td>
  </tr>
</table>

Screenshots taken with the default theme and sample data. Its palette follows the Zapram
brand colors (Klein blue, night blue, sky blue), with WCAG AA contrast in both light and dark mode. Colors, logo and PDF
branding are set through a theme ([docs/configuration.md](docs/configuration.md), in French).

### What Vigie PSA does

| Module | In short |
| --- | --- |
| **Client relations** | Business and individual clients, sites, contacts, contracts, history, French company registry lookup (SIREN), client directory sync (Entra ID, Google Workspace, SCIM, Active Directory) |
| **Sales** | Leads, drag-and-drop pipeline, versioned quotes with appendices and a PDF proposal, e-signature (Docuseal), sales orders and appointments, invoices prepared in the PSA and issued by Pennylane |
| **Support** | Tickets by email, client portal and phone, SLAs in business hours, prepaid hour blocks, timer, knowledge base, problems (ITIL), remote control, isolated client portal |
| **Assets and contracts** | Devices pulled from MDM and RMM tools (Mosyle, Jamf, Intune, Datto, UniFi…), managed services contract scope |
| **Documentation** | Living documentation for each client, secrets read on demand from 1Password (never stored), LaTeX PDFs |
| **Projects** | Projects created from sales orders, task boards, templates, time tracking |

About twenty connectors are switched on from *Settings › Integrations*. Screens and business rules
are described in [docs/fonctionnalites.md](docs/fonctionnalites.md) (in French).

### Install

**Just looking?** [Try Vigie PSA in ten minutes](docs/demarrage/essai-rapide.md) (guide in French): on
your own machine, with Docker, no domain name and nothing to connect.

**For real**, pick your method:

| Your setup | Guide (in French) |
| --- | --- |
| A Linux server or VM, the recommended path | [Docker Compose](docs/installation/docker-compose.md) |
| You already use Coolify | [Coolify](docs/installation/coolify.md) |
| No containers on the machine | [Ubuntu VM without containers](docs/installation/vm-sans-conteneur.md) |
| An existing cluster | [Kubernetes](docs/installation/kubernetes.md) |

#### The steps with Docker Compose

On an Ubuntu Server 24.04 VM with Docker, whose name (for example `psa.example.com`) already points
to it. Allow 30 minutes.

**1. Get the software.** The latest released version, never the development branch.

```sh
git clone https://github.com/fred-zapram/vigie-psa.git /opt/vigie-psa
cd /opt/vigie-psa
git checkout "$(git tag --sort=-v:refname | head -n 1)"    # latest released version
```

**2. Write the settings.** The `.env` file describes your installation. It holds **no password**.
Three lines are enough to start: `PSA_SOCIETE_NOM` (your company name), `DJANGO_ALLOWED_HOSTS` and
`PSA_DOMAINE` (the public name; the bundled Caddy gets its HTTPS certificate by itself). Everything
optional can stay empty: identity provider, email, file server, calendar, 1Password. To show the
interface in American English by default, set `PSA_LANGUE=en-us`.

```sh
cp .env.exemple .env && chmod 600 .env && nano .env
```

**3. Create the secrets.** Encrypted on disk, never displayed.

```sh
sudo install -m 755 outils/psa-secrets /usr/local/sbin/
sudo psa-secrets generer DJANGO_SECRET_KEY       # session signing key
sudo psa-secrets generer POSTGRES_PASSWORD 32    # database password
```

**4. Start.**

```sh
sudo cp systemd/vigie-psa-compose.service /etc/systemd/system/vigie-psa.service
sudo systemctl enable --now vigie-psa
curl -fsS https://psa.example.com/sante/         # must answer {"etat": "ok"}
```

**5. Create your administrator account.**

```sh
docker compose exec psa python manage.py createsuperuser
```

**6. Sign in and follow the setup assistant.** Open `https://psa.example.com`, add your two-factor
authentication, then follow the **setup assistant**: seven optional steps, each choice with an "i"
help bubble.

**7. Before entering real data**: [backups](docs/exploitation.md), then
[first steps](docs/demarrage/premiers-pas.md).

### Documentation (in French)

All documentation lives in [docs/](docs/README.md). It can also be read **inside the software**, under
*Help centre*, with a search: it is the same source.

- [Getting started](docs/README.md#démarrer): quick trial, installation methods, first steps
- [Setup assistant and services](docs/README.md#assistant-dinstallation-et-services): identity,
  proxy, email, calendar, file server, options
- [Integrations](docs/integrations/README.md): one step-by-step guide per connector
- [Settings reference](docs/configuration.md) · [Secrets](docs/secrets.md) ·
  [Operations](docs/exploitation.md)
- [Features and business rules](docs/fonctionnalites.md)
- [Development and contributing](docs/developpement.md) · [CONTRIBUTING.md](CONTRIBUTING.md) ·
  [writing a connector](integrations/README.md)

### Security

Single sign-on with OpenID Connect (two-factor authentication at the identity provider),
per-module permissions based on groups, isolated client portal, secrets encrypted on disk and
decrypted in memory ([docs/secrets.md](docs/secrets.md)), 1Password for client documentation,
hardened services, container image built and scanned on every change.
To report a vulnerability: [SECURITY.md](SECURITY.md).

### Who's behind it, and services

Vigie PSA is designed and developed by Fred Beurrier, of [Zapram](https://www.zapram.fr), with
help from Claude Code. It grew out of a real need: running an IT services business with a single
tool.

The software is free and open source, with no paid edition and no locked features. Community help
happens through GitHub issues, with no guaranteed response time.

Zapram offers paid services on quote: installation and setup, data migration, customization,
custom connectors, hosting and maintenance, training, and more broadly managed IT for your
business. Contact: [www.zapram.fr](https://www.zapram.fr).

### License

Vigie PSA is free software distributed under the
[GNU Affero General Public License, version 3 or later](LICENSE). If you make a modified version
available to users over a network, you must give them access to its source code.
Additional term (section 7 b): the “Développé par Zapram” (“Developed by Zapram”) attribution and its
logo must stay visible in the interface; your own company's colours, name and logo are yours to set.
Details and third-party components: see [NOTICE](NOTICE).

[↑ Back to top](#vigie-psa)

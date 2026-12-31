# Journal des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et les numéros de
version suivent le [versionnage sémantique](https://semver.org/lang/fr/).

## [Non publié]

## [2.14.0] - 2026-12-31

Version mineure, compatible avec la 2.13.0. Migrations appliquées au démarrage : `documents_projet` 0001 et 0002, `envois`
0004. Une variable facultative nouvelle (`CLIENTS_SOUS_DOSSIERS`), aucune dépendance ni tâche planifiée nouvelle.
Clients qui ont déjà leur dossier : lancer une fois `python manage.py clients_dossiers --existants`, qui ajoute les
dossiers manquants et dépose les documents antérieurs.

### Ajouté

- Documents de projet : études, propositions, audits et dossiers de réalisation s'écrivent dans la fiche client, avec
  l'éditeur de la documentation permanente (Markdown réduit, aperçu, plan modifiable, images). Le document se relie à un
  devis et à un projet, et s'affiche aussi sur leurs écrans. Six chapitrages au choix, modifiables, ou une page blanche.
- Documents de projet : le chapitre des coûts reprend les lignes du devis relié. Le PDF final se range dans le dossier du
  client, sous `Projets/` (ou `Projets/<n° du devis>/`), avec un numéro de version ; un dépôt ne remplace jamais le
  précédent. Un brouillon en filigrane se télécharge à tout moment.
- Réglages : chapitre *Modèles de rédaction*, avec les plans types des documents de projet et ceux de la documentation
  permanente. Chaque contenu type s'écrit dans un éditeur avec aperçu, la liste des sections du modèle à côté.
- Dossier du client sur le serveur de fichiers : créé avec ses sous-dossiers `Administratif`, `Charte graphique`,
  `Contrats`, `Fichiers transmis par le client` et `Projets`. Liste modifiable par la variable facultative
  `CLIENTS_SOUS_DOSSIERS`.
- Dossier du client : les devis envoyés ou acceptés, les bons de commande confirmés et les factures et avoirs de
  Pennylane y sont déposés en PDF, dans `Devis`, `Bons de commande` et `Factures`, par la tâche `clients_dossiers` déjà
  en place.
- Bon de commande : PDF à la charte, bouton *PDF* de sa fiche.

### Modifié

- Logo du client : son fichier est rangé dans le sous-dossier `Charte graphique` du dossier du client, et plus à la
  racine. Les logos déjà déposés y sont déplacés au premier passage de la tâche `clients_dossiers`.
- Documentation permanente : un contenu type vidé dans un modèle reste vide ; celui livré avec le logiciel ne revient plus
  à sa place.
- Un bouton désactivé apparaît grisé partout dans le logiciel.

## [2.13.0] - 2026-12-31

Version mineure, compatible avec la 2.12.0. Migrations appliquées au démarrage : `clients` 0020 et `support` 0018.
Aucune variable, dépendance ni tâche planifiée nouvelle.

### Ajouté

- Base de connaissances : gabarit commun à tous les articles, le même sur le portail, dans l'aperçu et dans le PDF.
  Logo de la société, titre, résumé, date et niveau TLP s'ajoutent au contenu, quel que soit son format. Sur le portail,
  *Télécharger en PDF* passe en haut de l'article.
- Logo du client : champ *Logo* de sa fiche (PNG, JPEG ou WebP). Il remplace les initiales dans la liste des clients, la
  recherche et l'en-tête de la fiche, et s'affiche à côté de celui de la société sur les articles d'aide réservés à ce
  seul client. Le fichier d'origine est rangé dans le dossier du client (Nextcloud, kDrive…) par la tâche
  `clients_dossiers` déjà en place ; la base garde une copie réduite pour l'affichage.
- Base de connaissances : niveau TLP déduit de la visibilité (tous les clients : `TLP:GREEN` ; certains clients :
  `TLP:AMBER` ; interne : `TLP:AMBER+STRICT`), sans rien à saisir.
- Base de connaissances : format *Markdown*, import d'un fichier `.md` (l'en-tête d'un article exporté remplit titre,
  résumé et mots-clés) et trois modèles de départ : tutoriel pas à pas, dépannage, question-réponse.

### Corrigé

- Export PDF de la base de connaissances : le nom de la société est celui choisi à l'installation, et plus seulement la
  variable `PSA_SOCIETE_NOM`.

## [2.12.0] - 2026-12-31

Version mineure, compatible avec la 2.11.1. Migrations appliquées au démarrage : `support` 0017 et `envois` 0003.
Aucune variable ni dépendance nouvelle. Les pages HTML déjà importées dans la base de connaissances sans leurs images
sont à réimporter.

### Ajouté

- Base de connaissances : *Insérer une image* dans un article, par choix de fichier, collage d'une capture d'écran ou
  glisser-déposer. Dans l'aperçu, cliquer un passage choisit l'endroit, cliquer une image permet de la décrire ou de la
  retirer. Les images suivent les droits de l'article sur le portail.
- Boîtes d'envoi : chaque boîte, partagée ou personnelle, a sa signature. *Automatique* (nom, société, adresse),
  *Composée dans l'éditeur* (gras, couleur, taille, lien, image, sans code), ou *Code HTML collé*, avec aperçu. `{nom}` y
  devient le nom de la personne qui écrit. À l'écriture d'un devis, d'une facture ou d'une relance, la signature de la
  boîte choisie s'affiche sous le message et se décoche.

### Modifié

- Base de connaissances : l'export Markdown d'un article qui contient des images est une archive `.zip` (le fichier
  `.md` et son dossier `images/`).
- Réglages : une seule entrée dans la barre latérale, qui ouvre une page rangée en quatre chapitres (Équipe et accès,
  Tickets et e-mails, Connexions et données, Logiciel). Les adresses des écrans ne changent pas ; sur téléphone,
  *Catégories de tickets*, *Boîtes d'envoi* et *Installation* deviennent accessibles depuis le menu,
  qui défile désormais au lieu de déborder en haut de l'écran.
- Administration (`/admin/`) : l'accueil devient une page rangée (Support, Ventes et stock, Journaux, Toutes les données)
  et chaque liste, fiche, filtre et suppression s'affiche dans le cadre du logiciel, aux couleurs de la charte, en clair,
  en sombre et sur téléphone. Rien n'est retiré ; les adresses ne changent pas.

### Corrigé

- Base de connaissances : les images contenues dans une page HTML importée ou collée ne sont plus retirées. Elles
  paraissent à l'écran, sur le portail et dans les PDF. Une image impossible à reprendre est signalée.
- Base de connaissances : importer une page avec une feuille de style n'annonce plus à tort des éléments retirés.
- Connexion par fournisseur d'identité (OpenID) : se connecter dans un navigateur ne déconnecte plus la même personne de
  ses autres navigateurs, côté équipe comme sur le portail client.

## [2.11.1] - 2026-12-30

Version corrective, compatible avec la 2.11.0. Migration appliquée au démarrage : `clients` 0019. Les fiches au statut
*Ancien client*, jusqu'ici rangées dans *Archivés*, passent au statut *Archivé* : rien ne change de place. Aucune variable
ni dépendance nouvelle.

### Ajouté

- Clients : statut *Archivé*, distinct d'*Ancien client*. Un ancien client reste dans *Tous les clients*, avec son
  onglet, et se choisit dans les listes et les recherches ; un client archivé n'est plus que dans l'onglet *Archivés*.
  Gagner une affaire fait toujours passer la fiche au statut *Client*.

### Modifié

- Importation : « Ancien client » donne un ancien client visible ; « Archivé », « Inactif », « Perdu » et « Fermé »
  donnent un client archivé, comme les tiers clos de Dolibarr.

### Corrigé

- Relances : *Écrire* reprend le destinataire, l'objet et le texte du mail déjà préparé dans le résultat de la relance,
  au lieu d'un message vide.
- Guides d'installation : les commandes prennent la dernière version publiée, au lieu de la 2.4.0. Le script de mise à
  jour par webhook ne s'arrête plus quand le dépôt est sur une étiquette de version.
- Mises à jour : un déploiement resté *À vérifier* passe à *Installé* dès que la version visée, ou une plus récente, est
  en ligne.

## [2.11.0] - 2026-12-30

Version mineure, compatible avec la 2.10.0. Migrations appliquées au démarrage : `commercial` 0012, `comptes` 0007 et
`envois` 0002. Aucune variable ni dépendance nouvelle.

### Ajouté

- Pipeline : les pistes à traiter ont leur colonne, à gauche des étapes et hors des montants. En glisser une vers une
  étape (ou *Convertir en affaire*) ouvre l'affaire à cette étape.
- Pipeline : quatre vues, *Colonnes*, *Tableau* (étape, commercial et date de clôture modifiables dans la ligne),
  *Prévision* (par mois de clôture, montant pondéré et total, glisser pour changer de mois) et *Priorités* (relances en
  retard, dates dépassées, devis expirés, affaires sans relance ou à la même étape depuis plus de 30 jours). Recherche et
  filtre par commercial communs ; la dernière vue est retenue pour chaque utilisateur.
- Relances : une relance de type *Mail* s'écrit et s'envoie depuis Vigie PSA (bouton *Écrire*). Le contact, l'objet et le
  texte sont proposés, avec le devis en attente s'il y en a un. Une fois le mail parti, la relance est cochée et l'envoi
  s'ajoute à l'historique du client.
- Boîtes d'envoi : champ *De* pour les relances, les devis et les factures. Chacun ajoute sa propre boîte dans *Mon
  profil* ; un administrateur ajoute les boîtes partagées et choisit qui s'en sert dans *Réglages › Boîtes d'envoi*. Mots
  de passe chiffrés en base et essayés à la saisie. La boîte réglée sur le serveur reste ouverte au module Commerce tant
  qu'un administrateur n'en a pas choisi les personnes.

### Corrigé

- Pipeline et tâches de projet : une carte lâchée hors d'une colonne revient à sa place au lieu de paraître déplacée.
- Une piste convertie deux fois de suite (double clic) n'ouvre plus deux affaires.

## [2.10.0] - 2026-12-30

Version mineure, compatible avec la 2.9.0. Migrations appliquées au démarrage : `catalogue` 0006, `clients` 0015 à 0018,
`commercial` 0010 et 0011, `comptes` 0006, `facturation` 0006 à 0008 et `support` 0016. Dépendances mises à jour, dont
`css-inline` 1.0.2 : reconstruire l'image. Variables nouvelles, toutes facultatives et éteintes par défaut :
`DEVIS_CESU_SALARIE`, `DEVIS_CESU_TAUX_…`, `FACTURATION_ARTICLE_TRANCHE_PARTICULIER`,
`FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER` et `FACTURATION_MINIMUM_DISTANCE_MIN`.

### Ajouté

- Tickets : un ticket sans assigné s'assigne directement depuis la liste ou sa fiche (*Assigner*, *Me l'assigner*).
- Clients : case *Employeur CESU (hors facturation)* pour un particulier. Aucune facture ne se prépare ni ne part à
  Pennylane pour lui (devis, mensualités, contrats, tickets) ; devis, support, portail et e-mails restent ouverts.
  Migrations `clients` 0015 et `support` 0016.
- Devis d'un client employeur CESU : heures, taux horaire net sans TVA, mention « À déclarer par vos soins au CESU » et
  estimation indicative des cotisations. Variables facultatives `DEVIS_CESU_SALARIE` (nom à déclarer) et
  `DEVIS_CESU_TAUX_…` (taux de l'année). Migration `commercial` 0010.
- Forfait d'heures *Assistance à distance seulement* : décompté par tranche de 30 min entamée, sans toucher au temps sur
  place. Il se facture, avec TVA, même à un client employeur CESU. Migrations `clients` 0016 et `facturation` 0006.
- Devis CESU : bouton *Déplacement* au prix de la grille, compté à part des heures et sans cotisations. Migration
  `commercial` 0011.
- Articles : *heures d'assistance à distance* d'un forfait, reprises dans le contrat du client. Commande
  `articles_particuliers --tarif …` (`--remise` facultative) pour créer l'heure CESU et les forfaits de 2 h et 5 h. Migration `catalogue` 0006.
- Contrats de maintenance : temps d'assistance à distance inclus par utilisateur et par mois, mis en commun et sans
  report. Le dépassement du mois et le temps sur place rejoignent *Tickets à facturer*, au taux du contrat, avec le
  décompte sur la facture. Sans ce réglage, tout le temps reste inclus comme avant. Migrations `clients` 0017 et `facturation` 0007.
- Contrats récurrents : *puis sans engagement, reconduit mois par mois*. Après l'engagement (12 mois par exemple), le
  contrat continue de mois en mois au lieu de repartir pour la même durée. Migration `facturation` 0008.
- Facturation des tickets : option `FACTURATION_ARTICLE_TRANCHE_PARTICULIER`, éteinte par défaut, pour compter le temps à
  distance d'un particulier sans contrat par tranche de 30 min.
- Clients : la liste se trie *par nom* ou *par code client*. Le choix est retenu pour chaque utilisateur. Migration
  `comptes` 0006.
- Déplacements : prix séparés pour les particuliers (distance aller, TTC) et les entreprises (distance aller-retour, HT)
  dans la même grille, et durée minimale sur place par zone pour les particuliers (hors CESU). La grille se modifie
  d'un coup dans *Déplacements › Modifier la grille*. À la mise à jour, les particuliers gardent les prix en place.
  Migration `clients` 0018.
- Facturation des tickets : option `FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER`, éteinte par défaut, pour donner aux
  particuliers leur propre prix de l'heure sur place, facturé au centime près en TTC. `articles_particuliers
  --sur-place-ttc …` crée l'article.
- Facturation des tickets : option `FACTURATION_MINIMUM_DISTANCE_MIN`, éteinte par défaut, pour facturer un minimum par
  ticket à distance aux entreprises sans contrat (60 : première heure due, puis au quart d'heure entamé).
- Intégration *Cal.diy* : un rendez-vous pris sur la page de réservation retrouve le client (e-mail, domaine, nom) ou
  crée le prospect et son contact, et s'ajoute aux relances. Éteinte par défaut ; même webhook que les bons de commande.

### Modifié

- Tickets : une fois le ticket assigné, l'assigné se change par *Modifier*. Le changement laisse une trace dans le fil
  et l'ancien assigné reste intervenant.
- Base de connaissances : passage à `css-inline` 1.0.2. Les pages HTML collées gardent leur mise en forme, toujours sans
  charger de feuille de style distante.

### Corrigé

- Clients : l'ordre alphabétique de la liste ne tient plus compte des majuscules ni des accents (« Électricité » à E).

## [2.9.0] - 2026-12-29

Version mineure, compatible avec la 2.8.0. Aucune migration, aucune variable ni dépendance nouvelle.

### Ajouté

- 1Password : réglage « Pas de coffre automatique pour les particuliers », décoché au départ. Leur coffre se crée alors
  à la demande, depuis leur fiche.

### Modifié

- Le dossier d'un client est créé sur le serveur de fichiers à son passage au statut Client, comme son coffre
  1Password, et non plus dès la création de la fiche. Importer d'anciens clients ne crée plus de dossiers.

## [2.8.0] - 2026-12-23

Version mineure, compatible avec la 2.7.1. Migrations appliquées au démarrage : `clients` 0014 et `documentation` 0007.
Aucune variable ni dépendance nouvelle. La 2.7.2 n'a pas été publiée : son correctif est ici.

**Avant la mise à jour**, si un serveur de fichiers est branché : le PDF sans les secrets des documentations déjà
rédigées y sera déposé tout seul. Pour l'éviter, ajouter `documentation_deposer` à `PSA_TACHES_DESACTIVEES`.

### Ajouté

- Le dossier d'un nouveau client est créé sur le serveur de fichiers dans la minute, sans attendre un premier fichier.
  Clients déjà enregistrés : `python manage.py clients_dossiers --existants`.
- Documentation client : le PDF sans les secrets est déposé dans le dossier du client quelques minutes après chaque
  modification, et remplace le précédent.

### Corrigé

- Menu latéral : il garde son défilement d'un écran à l'autre. Un clic sur une entrée du bas (*Livraisons*, par
  exemple) ne le ramène plus en haut.

## [2.7.1] - 2026-12-22

Correctif de la 2.7.0. Aucune migration, aucune variable ni dépendance nouvelle.

### Corrigé

- Parc : la fiche d'un appareil remonté par un outil (Mosyle, Jamf Pro, Datto RMM, Intune) s'ouvre de nouveau au lieu
  d'afficher une erreur 500.

## [2.7.0] - 2026-12-22

Version mineure, compatible avec la 2.6.0. Migrations appliquées au démarrage : `catalogue` 0005, `commandes` 0006,
`commercial` 0009, `comptes` 0005, `documentation` 0006, `facturation` 0005, `integrations` 0002 et
`integrations_mosyle` 0004. Aucune dépendance nouvelle. Une variable facultative : `DJANGO_SECRET_KEY_FALLBACKS`.

**Avant la mise à jour**, garder une copie de `DJANGO_SECRET_KEY` à part de la sauvegarde de la base : sans elle, les
clés saisies à l'écran sont à ressaisir. Un retour à la 2.6.0 ne saurait pas lire les secrets enregistrés depuis,
double authentification comprise : ne lancer `rechiffrer_secrets` qu'une fois la version adoptée.

### Ajouté

- Contrats : état « Suspendu » (motif et date d'effet), distinct de la clôture, avec son onglet dans la liste. Les
  jours suspendus ne sont pas facturés et le contrat ne couvre plus les nouveaux tickets, jusqu'à la reprise.
- Contrats : le prix d'une ligne enregistrée est verrouillé. Ouvrir le cadenas permet de le réviser ; l'ancien
  prix, la date et l'auteur restent affichés.
- Recherche pendant la frappe pour choisir un client, un contact, une affaire, un produit ou un service.
- Articles : quantités à virgule autorisées ou non (par défaut : non pour un produit, oui pour un service),
  contrôlées sur les devis, commandes, achats, livraisons et contrats.
- Texte libre sous chaque ligne de devis, de commande, de contrat et de facture, repris d'un document à l'autre,
  sur le PDF du devis et dans Pennylane.
- Affaire gagnée : la fiche propose le contrat, la commande et le projet selon les lignes du devis. Le contrat créé
  de là reprend les lignes mensuelles.
- Fiche client : onglets *Commercial* (contrats, affaires, relances, fiche administrative, sites) et
  *Infrastructure* (parc filtrable supervisé / non supervisé, outils reliés, documentation, secrets 1Password).
- Fiche client, bouton *Organiser* : chacun déplace les blocs d'un onglet (glisser, ou boutons au clavier et sur
  téléphone). La disposition est propre au compte, vaut pour tous les clients et suit la personne d'un appareil à l'autre.
- Fiche client, *Vue d'ensemble* : bloc *À surveiller* (relance en retard, contrat à renouveler sous 60 jours,
  appareils hors contrat ou silencieux, documentation à compléter).
- Documentation client : onglet *À compléter*, qui liste chaque information manquante et chaque section vide.
- Documentation client : *PDF sans les secrets*, au logo et aux couleurs de la société, sans 1Password Connect ni
  XeLaTeX.
- Modèles de documentation : données (courantes ou sensibles) et niveau du lecteur, pour affiner le modèle conseillé.
- Réglages › Intégrations : les clés et mots de passe des connecteurs se collent à l'écran, dans un champ
  masqué. Ils sont chiffrés, jamais réaffichés, et servent tout de suite, sans redémarrage. Remplacement,
  effacement et historique (qui, quand). Les variables du serveur restent lues quand rien n'est saisi à l'écran.
- Commande `rechiffrer_secrets` : réécrit les secrets de la base après un changement de `DJANGO_SECRET_KEY`.
- Mosyle : *Clés API des clients* liste tous les clients avec l'état de leur clé (absente, incomplète, prête,
  acceptée ou refusée par Mosyle), lue dans leur coffre 1Password. On teste et on relie chaque client depuis
  cette page. Aucune valeur n'est affichée ni enregistrée.
- 1Password : la page *Nomenclature* dit quoi mettre dans quel champ d'une clé d'API.
- Datto RMM : un site se rattache aussi tout seul par l'ancien numéro du client (repris de Dolibarr…) et, réglage
  « Rattacher les sites par nom », quand il porte exactement le nom d'un seul client. Le journal de « Sites et
  appareils » liste les sites restés sans client ; « Remettre en automatique » annule un choix fait à la main.

### Modifié

- Refuser un devis demande un motif, et si l'affaire est perdue ou continue avec une autre version. Classer une
  affaire perdue redemande toujours le motif.
- Un seul projet par devis : « Créer le projet » ouvre celui qui existe déjà.
- Cliquer dans une quantité, un prix ou une remise sélectionne la valeur, prête à être remplacée.
- Les pages occupent la largeur des grands écrans ; les lignes de devis et de contrat s'empilent sur téléphone.
- La vue d'ensemble de la fiche client ne garde que le support, l'historique, les contacts clés et la note privée.
- Page d'un devis : signature, facturation, envois et annexes prennent la même largeur que les lignes.
- Un connecteur choisit l'onglet de son panneau avec `volet_client` (`infrastructure` par défaut, ou `commercial`).
- Les secrets gardés en base passent d'AES-128 à AES-256-GCM. Les anciens restent lisibles ;
  `rechiffrer_secrets` les convertit. Après un retour à la 2.6.0, les secrets enregistrés avec la nouvelle version
  ne se liraient plus.

### Corrigé

- Nouvelle affaire : la liste des contacts montrait ceux de tous les clients. Seuls ceux du client choisi sont
  proposés, et le contact d'un autre client est refusé.
- Devis : un article récurrent vendu à l'année était repris au prix annuel comme s'il était mensuel. Il est
  maintenant ramené au mois.
- Le logo importé dans *Réglages › Installation* figure aussi sur les PDF LaTeX (documentation, proposition
  commerciale). La page de présentation, remplie de zones à compléter, n'y est plus ajoutée sans thème maison.
- Mosyle, un compte par client (MSP) : le test de connexion échouait toujours sans compte de la société ; il
  essaie maintenant le compte de chaque client relié.
- Mosyle : une clé rangée avec le modèle « Identifiant API » de 1Password n'était pas lue, car ses champs ne se
  renomment pas. Elle est reconnue sans rien renommer. Le titre conseillé est « API - Mosyle - Nom du client » (« Mosyle API »
  reste accepté).
- Mosyle : un refus affiche la réponse de Mosyle et distingue connexion refusée et droits insuffisants.
- Datto RMM, rattachement des appareils aux clients : « Enregistrer » sans client choisi bloquait pour toujours le
  rattachement automatique du site ; un code client collé à un « _ » n'était pas reconnu ; rattacher un site ne
  mettait à jour ni le parc et les contrats du client, ni les tickets d'alerte déjà ouverts sans client ; une alerte
  pouvait rejoindre le ticket d'un autre client dont l'appareil porte le même nom.
- Parc : deux appareils d'un même outil portant le même nom ne sont plus fusionnés en un seul.
- Réglages › Mises à jour : un déploiement lancé sans résultat (image pas encore publiée, script arrêté
  sur la machine) ne bloque plus « Déployer maintenant » pendant une heure. Au bout de 10 minutes, un
  nouveau clic le passe « À vérifier » et relance le déploiement.

## [2.6.0] - 2026-12-21

Version mineure, compatible avec la 2.5.0. Une migration appliquée au démarrage (`support` 0015). Aucune
variable ni tâche planifiée nouvelle.

### Ajouté

- Tickets récurrents (*Support › Récurrents*) : un ticket s'ouvre tout seul tous les N jours, semaines, mois ou
  ans, et prévient la personne assignée. Si le précédent est encore ouvert, il n'est pas doublé.

### Modifié

- Dépendances mises à jour : dj-database-url 3.2.0, pikepdf 10.18.5, pypdf 7.4.1, webauthn 3.1.0.

### Corrigé

- Réglages › Mises à jour : ouvrir l'adresse de « Rechercher des mises à jour » (retour de connexion,
  rechargement, lien) donnait une page blanche ; elle ramène maintenant à l'écran des mises à jour. La
  recherche et l'appel du webhook ont une échéance globale de 20 secondes (DNS compris) et une panne
  imprévue s'affiche en message au lieu de casser la page.

## [2.5.0] - 2026-12-21

Version mineure, compatible avec la 2.4.2 : aucune dépendance ni variable nouvelle. Deux migrations
appliquées au démarrage (`documentation` 0004 et 0005). Les documentations existantes gardent leur plan et leurs
textes ; elles sont rattachées au modèle « Complète ».

### Ajouté

- Documentation des clients : onglet « Plan » pour ajouter, renommer, déplacer et supprimer les parties,
  chapitres, sections et titres, client par client. Six chapitres prêts à l'emploi (site, service hébergé,
  application métier, fiche d'alerte, téléphonie, migration).
- Six modèles de documentation (Complète, Essentielle, Particulier, SI hébergé, Infogérance par fiches,
  Cartographie et sécurité), modifiables, avec indications et trames. On peut en créer d'autres, y compris à
  partir du plan d'un client.
- Corbeille : une section rédigée retirée du plan garde son texte et se remet en place.

### Modifié

- Ouvrir la documentation d'un nouveau client propose de choisir un modèle au lieu de créer le plan unique.
- « Ajouter un site » devient un chapitre prêt à l'emploi de l'onglet « Plan ».
- Fiche d'aide Mosyle : pas à pas complet (administrateur dédié aux droits limités, jeton, secrets,
  réglages, étiquettes des appareils) et dépannage.

### Corrigé

- Mosyle Business : la liste des appareils était demandée à la mauvaise adresse de l'API (celle de
  Mosyle Manager) et avec une colonne inconnue de Mosyle. Les deux produits ont maintenant chacun leur
  forme d'appel, et une colonne refusée par Mosyle ne bloque plus la synchronisation.

## [2.4.2] - 2026-12-21

Version corrective, compatible avec la 2.4.1. Aucune migration.

### Corrigé

- Reprise Dolibarr des contrats : la fréquence de facturation de Contrat Plus arrive sous forme de
  clé (4 mensuelle, 5 trimestrielle, 6 semestrielle, 7 ou 07 annuelle), qui n'était pas reconnue.
  Quand elle est connue, elle donne la périodicité et la durée à laquelle s'applique le prix d'une
  ligne : une ligne annuelle dont les dates couvrent deux ans n'est plus divisée par 24.
- L'engagement repris se déduit des dates d'activation et de fin d'engagement des lignes : la durée
  d'engagement de Contrat Plus est elle aussi une clé (1 pour 12 mois).

## [2.4.1] - 2026-12-21

Version corrective, compatible avec la 2.4.0. Aucune migration. Pour relier les contrats déjà repris
à leurs articles : relancer la reprise (`dolibarr_reprendre --exporter`, puis `--dossier … --appliquer`).

### Corrigé

- Contrats repris de Dolibarr : chaque ligne du contrat devient une ligne des conditions du contrat,
  reliée à son article du catalogue (produit Dolibarr), avec sa quantité, sa remise et son prix
  ramené au mois (un forfait annuel de 348 € donne 29 €/mois). Avec Contrat Plus, la fréquence de
  facturation donne la périodicité, la prochaine facture le début de la facturation dans le PSA, et
  la durée et la date de fin d'engagement des lignes l'engagement du contrat (reconduction tacite).
  Sans Contrat Plus, la périodicité suit la période des lignes.
  Les conditions créées ne facturent pas tant que Dolibarr facture. Relancer `dolibarr_reprendre`
  complète les contrats déjà repris.
- Contrats repris : la date initiale du contrat Dolibarr devient son début, et le contrat reste sans
  fin tant qu'une ligne court (la « fin prévue » des lignes n'est que celle de la période en cours).
- Liste des contrats : chaque contrat affiche ses lignes en service (article × quantité) et ouvre
  sa fiche, avec un lien « Modifier ».
- Échéances des contrats : la liste affiche le début, la périodicité (mensuelle, trimestrielle,
  annuelle) et la prochaine échéance de chaque contrat, c'est-à-dire la fin de la période en cours ;
  nouvel onglet « Échéance sous 30 jours ». La fiche du contrat indique la période en cours.
- Modifier un contrat ne remplace plus sa date de début par la date du jour.

## [2.4.0] - 2026-12-18

Version mineure, compatible avec la 2.3.0. Deux migrations appliquées au démarrage : `facturation` 0004
et la nouvelle app `mises_a_jour` 0001. Aucune dépendance ni variable obligatoire. Pour programmer les
déploiements depuis l'écran : tâche planifiée `mises_a_jour` chaque minute (déjà dans le service `taches`
de Docker Compose) et un webhook de redéploiement, voir [docs/mises-a-jour.md](docs/mises-a-jour.md).

### Ajouté

- Contrats récurrents, gérés comme les services d'un contrat Dolibarr :
  - **lignes depuis le catalogue** : choisir un article reprend son libellé, son prix (un prix annuel
    est ramené au mois) et son unité ; remise en % par ligne. Supprimer l'article ne touche pas la ligne ;
  - **dates propres à chaque ligne** (« en service du … au … ») : un service ouvert ou fermé en cours de
    contrat est facturé au prorata des jours ;
  - **mise en pause** d'une ligne ou de tout le contrat, avec date d'effet et motif, puis reprise : les
    jours suspendus ne sont pas facturés, une période sans aucun service en cours est sautée ;
  - **fermer / rouvrir** une ligne ; état de chaque service (en service, suspendu, à venir, fermé) ;
  - **date de renouvellement** modifiable à la main, et bouton **Renouveler le contrat** qui repousse
    l'échéance d'un cycle (et la fin du contrat si elle est fixée) ;
  - prochaine date de facturation affichée. Une pause ou une fermeture sur une période déjà préparée
    le signale (avoir à faire).
- Clients › **Archivés** (anciens clients, dont les tiers clos repris de Dolibarr) : bouton
  **Modifier** qui affiche des cases à cocher pour **supprimer définitivement** plusieurs clients
  d'un coup. Leurs sites, notes, domaines et les contacts qui ne suivaient qu'eux partent avec eux.
- **Réglages › Mises à jour** (administrateurs) : bouton **Rechercher des mises à jour**, qui compare la
  version installée au journal des versions publié (le CHANGELOG.md du dépôt, ou `PSA_MISES_A_JOUR_JOURNAL`)
  et affiche les nouveautés de chaque version plus récente. Le même bouton est sur le journal des
  versions du centre d'aide. Recherche automatique une fois par jour : le numéro de la nouvelle version
  s'affiche en pastille dans le menu.
- **Programmer le déploiement** à une date et une heure, ou **Déployer maintenant** : le PSA appelle le
  webhook de redéploiement de votre plateforme (Coolify, Portainer, serveur de webhooks de la machine
  avec Docker Compose…). Adresse et jeton rangés chiffrés, jamais réaffichés. Historique des
  déploiements : Installé dès que la nouvelle version répond, À vérifier au bout d'une heure sinon.
- `compose.yaml` : `host.docker.internal` déclaré pour joindre un serveur de webhooks sur la machine.

### Modifié

- Le menu Clients s'ouvre sur **Tous les clients**, sans les archivés, qui ont leur propre onglet.
- Fiche client : le panneau **Contacts clés** ne montre plus que les contacts désignés à la main
  (étoile, contrat ou facturation dans l'onglet Contacts) ; plus de choix automatique.
- 1Password : les éléments posés par le PSA dans un nouveau coffre client s'appellent « Vigie PSA -
  Lisez-moi », « Vigie PSA - DMG … » et « Vigie PSA - PDF … » (étiquette `psa/vigie-psa`). Les
  anciens titres « Zapram - … » restent reconnus pour l'image disque et la copie PDF : on peut les
  renommer dans 1Password à son rythme.

### Corrigé

- Supprimer un client (écran, administration ou script) n'emporte plus jamais ses **devis** ni ses
  **contrats** : la suppression est refusée tant qu'il a des devis, contrats, factures, échéanciers,
  bons de commande ou de livraison, tickets ou projets. Supprimer un article du catalogue laisse
  intacts les devis, commandes et factures qui le citaient (libellé, quantité et prix sont recopiés
  sur chaque ligne).

## [2.3.0] - 2026-12-18

Version mineure, compatible avec la 2.2.0 : aucune migration, dépendance ni variable nouvelle.

### Ajouté

- Reprise Dolibarr : les **tiers fournisseurs** deviennent des fournisseurs (Achats › Fournisseurs),
  avec SIREN, TVA intracommunautaire, coordonnées, notes et code fournisseur Dolibarr ; un tiers à la
  fois client et fournisseur devient les deux. Leurs **prix d'achat** par produit deviennent les prix
  fournisseurs des articles (un par fournisseur, le plus petit palier de quantité ; le favori de
  Dolibarr devient le fournisseur habituel). L'export JSON (`--exporter`) contient désormais
  `prix_achat.json`. Relancer la reprise ne crée toujours aucun doublon. Aucune migration.

## [2.2.0] - 2026-12-18

Deux nouvelles migrations `support` (0013 base de connaissances, 0014 tâches et catégories), appliquées
au démarrage. Nouvelles dépendances Python : `nh3`, `css-inline` et `markdownify` (aucune bibliothèque
système). Aucune nouvelle variable.

### Ajouté

- Numéro de la version installée en bas du menu, à droite de « Développé par » (et dans le menu
  **Plus** sur téléphone). Il mène au **journal des versions**, lisible dans le centre d'aide
  (`/aide/versions/`) : ce fichier CHANGELOG.md mis en page, version par version.
- Largeur du menu réglable à la souris : glisser son bord droit (entre 200 et 400 px). Glissé
  plus étroit, le menu passe en icônes seules, comme avec **Réduire le menu** ; tiré depuis les
  icônes, il se déplie. Double-clic sur le bord : largeur d'origine. Au clavier : flèches gauche et
  droite sur le bord. La largeur est mémorisée dans le navigateur, comme le repli.
- Le contrôle de santé (`/sante/`) indique aussi la version : `{"etat": "ok", "version": "2.2.0"}`,
  pour vérifier après une mise à jour que la bonne version est en ligne.
- Base de connaissances : visibilité **Certains clients seulement**, en plus de « Tous les clients » et
  « Interne seulement ». Seul le portail des clients choisis affiche l'article (liste, recherche,
  suggestions pendant la saisie d'une demande).
- Base de connaissances : contenu en **HTML mis en forme**. Zone de collage (navigateur, Word,
  Freshservice, IA), import d'un fichier `.html` ou code source collé, avec un aperçu. Les feuilles de
  style de la page sont recopiées sur chaque élément (variables CSS comprises), puis le HTML est nettoyé
  sur le serveur par liste blanche : ni script, ni formulaire, ni cadre, ni attribut `on*`, ni `url()`,
  liens et images en http(s) seulement, styles de mise en forme seulement. Nettoyé de nouveau à
  l'affichage. L'auteur est prévenu quand quelque chose a été retiré.
- Base de connaissances : **Exporter** un article en PDF (mis en page sur le serveur, comme le ticket) ou en
  Markdown (en-tête YAML), ou toute la base (ou le résultat d'une recherche) en un PDF avec sommaire ou en
  archive `.zip` d'un fichier `.md` par article, rangé par rubrique. Sur le portail, « Télécharger en PDF »
  sous chaque guide. Le PDF ne charge jamais de ressource distante.
- Fiche ticket : panneau **Tâches** et bouton **Tâche** dans l'en-tête. Une tâche de ticket
  (« vérifier la mise à jour », « retirer la licence VPN »…) a une personne et une échéance, se coche
  une fois faite et n'est jamais visible du client. Elle reste distincte des tâches de projet. Un mail
  prévient le collègue à qui on la confie ; écran **Support › Tâches** (les miennes, toute l'équipe,
  faites) avec pastille dans le menu.
- Fiche ticket : bouton **Article** pour insérer un article de la base de connaissances dans la
  réponse (contenu en texte, ou lien vers le portail si le client peut le lire), façon Freshservice.
- **Réglages › Catégories de tickets** : ajouter, renommer, ranger, masquer du portail, désactiver ou
  supprimer (si inutilisée) les catégories, sur deux niveaux. Une catégorie désactivée n'est plus
  proposée mais les tickets qui l'ont la gardent.

## [2.1.0] - 2026-12-15

Nouvelles migrations (catalogue, clients, commandes, commercial), appliquées au démarrage. Aucune
nouvelle variable ni dépendance.

### Ajouté

- Fiche ticket : bouton **Exporter** pour télécharger le ticket entier en PDF (mis en page sur le
  serveur, comme les devis) ou en Markdown (à donner à une IA). Deux versions au choix :
  *Récapitulatif client* (échanges visibles du client seulement) ou *Version complète* (notes
  internes, événements, note privée, temps passé), marquée « usage interne ».
- Fiche ticket : le bouton **Envoyer** a une flèche qui propose « Envoyer et passer en <statut> ».
- Fiche article dans Vigie (`/produits/<id>/`) : création et modification sans passer par l'admin.
- Marques apprises : les marques déjà saisies sont proposées et leur écriture est reprise.
- Contrôle des doublons par référence fabricant (à la marque près) et par EAN, en direct pendant la saisie.
- Dimensions (cm) et poids (kg) des articles, aussi à l'import CSV.
- Historique des prix d'achat (fiche, prix fournisseurs, réceptions, import).
- Quantités réalisées sur le bon de commande (colonne « Réalisé ») : saisies à la main, ou reprises du bon de
  livraison validé, dont le matériel ajouté pendant l'installation (ligne « Ajoutée à la livraison » au prix
  du catalogue). Dès qu'une quantité réalisée existe, la facture de solde reprend les lignes du bon de commande
  au lieu de celles du devis ; les acomptes restent calculés sur le devis signé.
- Tarif selon la quantité sur l'article : prix unitaire dégressif par paliers, table de correspondance (prix total
  « jusqu'à » telle quantité) ou forfait plancher puis prix par unité en plus. Le calcul reste interne.
- Devis relié au catalogue des articles : prix calculé selon la quantité, notes internes (calcul, stock) sous la
  ligne, panneau « Aide à la décision » (calcul, marge, stock interne et Ingram) sur la fiche du devis, jamais sur
  le PDF ni le portail. Le bon de commande reprend l'article de la ligne au lieu de le deviner par le libellé.
- Bilan carbone du matériel (`/produits/carbone/`) : empreinte par article (valeur du fabricant, sinon facteur
  ADEME de sa catégorie, par appareil ou au kg), totaux par client et par article sur les bons de commande
  confirmés. Partage facultatif dans « Devis et factures » du portail, client par client.
- Avec l'option `achats_stock` : plusieurs fournisseurs et le suivi par n° de série se règlent sur la fiche article.

### Modifié

- Fiche ticket : **Envoyer** seul ne change plus le statut du ticket (avant, « En attente du client »
  était prérempli).
- Chrono : **Arrêter** compte la durée en un clic (à distance, facturable) ; le nouveau bouton **Ajuster** déplie la
  durée, le mode et la description pour les corriger avant d'arrêter.

### Corrigé

- Fiche ticket et portail : le texte des messages (note interne, réponse, message client)
  s'affichait dans une carte flottante qui masquait l'auteur et les pièces jointes. Les bulles
  d'aide « i » utilisent désormais leurs propres classes (`aide-bulle`).
- Chrono : **Pause** et **Reprendre** ne rechargent plus la fiche. Plus d'alerte « Quitter la page ? »
  (Firefox, Chrome, Safari) quand la note privée a été modifiée, et une réponse en cours de saisie n'est plus perdue.
- Fiche ticket : envoyer un autre formulaire (réponse, arrêt du chrono, propriétés) enregistre d'abord la note
  privée modifiée, au lieu d'afficher l'alerte.

## [2.0.0] - 2026-12-12

Version majeure : le logiciel s'appelle désormais **Vigie PSA**. Avant de mettre à jour une
installation existante, lire « Modifié » (image Docker et services renommés) et la condition
supplémentaire de la licence (NOTICE).

### Ajouté

- *Réglages › Utilisateurs* : inviter un collègue (lien valable `PSA_INVITATION_JOURS` jours),
  désactiver ou réactiver un compte, régler ses groupes et son rôle d'administrateur, renvoyer
  l'invitation, réinitialiser sa double authentification. Sans fournisseur d'identité, les groupes
  se créent dans *Droits d'accès*. Un compte du fournisseur désactivé ici perd sa session tout de suite.
- *Mon profil* : photo de profil (envoyée, ou reprise du fournisseur d'identité par la revendication
  `picture` ou l'API d'Authentik), affichée dans la barre latérale, les tickets et le planning.
- Comptes locaux : plusieurs méthodes de double authentification par personne, applications
  d'authentification nommées et clés d'accès (WebAuthn : Touch ID, Face ID, Windows Hello, clé de
  sécurité). Ajouter ou retirer une méthode demande de confirmer son mot de passe. Nouvelle
  dépendance `webauthn`, variable facultative `PSA_WEBAUTHN_RP_ID`. La migration reprend
  l'application déjà configurée.
- Agendas : variable `AGENDA_UID_DOMAINE` pour figer le domaine des identifiants des rendez-vous et
  événements poussés dans les agendas. Changer l'adresse du PSA ne les fait plus réapparaître en double.
- Mention discrète « Développé par Zapram », avec le logo de l'éditeur, sous le formulaire de connexion et
  en bas du menu. Elle ne se désactive pas : sa conservation est une condition supplémentaire de la
  licence (article 7 b de l'AGPL, voir NOTICE).
- Connexion : radar « vigie » sur le panneau sombre, dessiné par le logiciel et teinté par la couleur
  `ciel` du thème (aucun thème ne le remplace).
- Thème par défaut : couleurs de la charte Zapram (Bleu Klein #002395, Bleu nuit #001A75,
  Bleu ciel #7DA2FF), à la place des teintes Aqua Splash.
- Connexion sans fournisseur d'identité : identifiant ou adresse mail, « Mot de passe oublié ? »
  (lien d'une heure à usage unique, mail d'avis après le changement), lien de connexion par mail
  (15 minutes, usage unique, confirmé par un clic), double authentification par application
  (TOTP, QR code, 10 codes de secours, obligatoire par défaut), blocage après trop d'essais,
  journal des connexions et page *Sécurité du compte*. Invitation d'un collègue depuis
  l'administration (« Envoyer un lien pour choisir le mot de passe »). Rien ne change avec un
  fournisseur d'identité. Voir `docs/connexion-locale.md`.
- Bons de commande : « Planifier moi-même » demande l'intervenant (menu de l'équipe). Le rendez-vous
  s'écrit dans son agenda (Projets › Planning › Mon agenda), ou dans celui de l'entreprise s'il n'en a
  pas ; la fiche du bon de commande affiche l'intervenant de chaque rendez-vous.
- Support : un ticket déposé par le client (portail ou mail) arrive « à qualifier ». Sa fiche affiche
  un bandeau pour confirmer le client, le demandeur, le type, la catégorie, la priorité et l'assigné ;
  le bandeau disparaît une fois le ticket qualifié (date et auteur gardés, ligne dans l'historique).
  Un demandeur pas encore rattaché au client choisi l'est à la validation. Les tickets déjà déposés,
  encore nouveaux et sans assigné, sont marqués à qualifier par la migration.
- Projets : écran **Planning** (menu Projet) : frise de 1, 2 ou 4 semaines avec les projets ouverts
  sur leur durée prévue, puis une ligne par membre de l'équipe avec ses tâches planifiées et sa charge
  du jour (estimations réparties sur les jours ouvrés, alerte au-delà de `PROJETS_HEURES_JOUR`).
- Projets : plusieurs personnes par projet (champ « Équipe », en plus du responsable) ; « Les miens »
  et le planning en tiennent compte.
- Projets : une tâche a un début et une heure, en plus de l'échéance.
- Projets : synchronisation du planning avec l'agenda de chacun (*Planning › Mon agenda*), dans l'agenda que
  l'entreprise a choisi à l'installation (étape « Agenda de l'entreprise ») : Nextcloud, Infomaniak Calendar,
  Microsoft 365, Google Agenda ou autre serveur CalDAV (variables `AGENDA_*`). Nextcloud, Microsoft 365 et
  Google : le PSA crée lui-même l'agenda « Planning » de la personne ; Infomaniak et CalDAV : la personne
  partage un agenda en écriture au compte de service du PSA et en colle l'adresse (aucun mot de passe
  personnel). Tâches datées (journée, ou créneau si une heure est donnée) et projets dont elle fait partie ;
  seules les modifications sont réécrites. Commande de rattrapage `projets_synchroniser_agendas` (toutes les
  30 min dans `psa_planificateur`).
- Import CSV de contacts (*Réglages › Importation*, onglet Contacts), avec modèle CSV à télécharger,
  correspondances et aperçu avant validation. Chaque contact est rattaché à un client existant,
  repéré par son code client, à défaut par son SIREN, son ancien numéro ou son nom exact ; aucun
  client n'est créé et une ligne sans client trouvé est signalée. Un contact déjà présent chez le
  client (même e-mail, ou même prénom et nom sans e-mail) est mis à jour ; un contact connu chez un
  autre client y est rattaché sans doublon. Colonnes de rôles : contact clé, Contrat, Facturation.
- Import CSV des clients et des contacts : la clé de contrôle du SIREN (ou des 9 premiers chiffres du
  SIRET) est vérifiée. Clients : ligne en erreur ; contacts : colonne SIREN ignorée avec une remarque.
- Note privée du ticket : une seule par ticket, toujours visible en tête de la colonne de droite
  (elle flotte en faisant défiler ; sur téléphone, un bouton de l'en-tête y mène). Insertions
  rapides datées et signées (Action, SAD avec le demandeur, Appel, Rappel), enregistrement sans
  recharger la page (Ctrl + Entrée), historique de toutes les versions et protection contre
  l'écrasement quand deux techniciens l'écrivent en même temps. « Note privée » dans la zone de
  réponse ajoute le texte à la fin de cette note au lieu de créer une note de plus dans le fil.
  À la mise à jour, les notes internes déjà écrites sont reprises dans la note privée de leur
  ticket (elles restent aussi dans le fil). Teinte « privée » tirée de la charte (aqua par défaut).
- Choix de la langue à la première étape de l'assistant d'installation (français, anglais UK ou
  US) : langue par défaut de l'équipe et des documents aux clients. Les étapes du pipeline, SLA,
  catégories et réponses types du support, modèles de projets et articles du tarif horaire créés
  à l'installation passent dans cette langue, s'ils n'ont pas été modifiés. L'assistant lui-même
  et les cartes des serveurs de fichiers sont traduits.
- UniFi : tableau « Clés API UniFi » dans Réglages › Intégrations › UniFi. On colle une clé par
  organisation UniFi (Fabric) : elle est essayée auprès d'UniFi, puis gardée chiffrée en base (clé
  dérivée de `DJANGO_SECRET_KEY`) et n'est plus affichée que par ses 4 derniers caractères. Une clé UniFi
  ne voit que l'organisation où elle a été créée : avec une clé par organisation, le PSA lit toutes les
  consoles des clients. `INTEGRATION_UNIFI_CLE` devient facultatif et accepte aussi plusieurs clés.
- Connecteurs : `bloc_reglages` et `urls_reglages` pour ajouter un bloc et des écrans d'administration à
  la fiche d'un connecteur.
- Connecteur **1Password** (module Documentation) : à l'arrivée d'un client (création au statut Client,
  ou passage de Prospect à Client), son coffre « `<code> - <nom>` » est créé par un compte de service
  1Password, avec l'accès du groupe des techniciens, une note « Lisez-moi » et les mots de passe de
  l'image disque et de la copie PDF générés. Un coffre existant est retrouvé et rattaché, jamais
  dupliqué ; une panne laisse le coffre « en attente », repris par la synchronisation « Coffres » ou
  le bouton de la fiche client. Option : lire les secrets par ce compte de service à la place de
  1Password Connect, qui ne voit pas les coffres créés après son jeton. Page « Nomenclature »
  (« Domaine - Objet - Rôle », 10 domaines, étiquettes `psa/<domaine>`). Nouvelle dépendance
  `onepassword-sdk`. Mode d'emploi : `integrations_onepassword/README.md`.

### Modifié

- Image du conteneur sur Python 3.13 ; gunicorn 27, pikepdf 10, psycopg 3.3.10 et pypdf 7.3.1 (essayées
  avec la suite de tests et la construction de l'image).
- Le logiciel s'appelle désormais **Vigie PSA** (anciennement Zapram PSA) : écrans, e-mails par défaut,
  documentation. Le dépôt devient `vigie-psa`, l'image `ghcr.io/<propriétaire>/vigie-psa`, les services
  systemd `vigie-psa*.service` et les dossiers d'une installation sans conteneur `/opt/vigie-psa`,
  `/etc/vigie-psa`, `/var/lib/vigie-psa`. Une installation existante garde ses services et dossiers
  actuels, rien à renommer. En Docker Compose, l'image par défaut devient `vigie-psa:latest` : elle n'existe
  qu'à partir de la première version publiée sous ce nom ; d'ici là, fixer `PSA_IMAGE` sur l'ancienne
  image `zapram-psa`, qui reste disponible. Restent sous
  l'ancien nom, exprès : le contexte de chiffrement des clés d'intégration (sinon elles deviendraient
  illisibles) et l'attribut `zapram_psa` des groupes clients Authentik.
- Page de connexion : « Vigie PSA réunit pistes, affaires, devis, relances, fiches clients, tickets de
  support et projets. »
- Support : le menu Tickets ouvre la liste de tous les tickets ouverts (en attente compris), avec en
  tête ceux à qualifier, sans client ou sans assigné, marqués d'un repère et annoncés par un bandeau.
  L'onglet « À qualifier » les regroupe ; la pastille du menu passe en alerte tant qu'il en reste.
- Support : les tickets s'appellent désormais TKT + année et mois de création + numéro, par exemple
  TKT2612042 (le numéro reste le compteur global, qui ne repart jamais à zéro : les adresses
  `/support/42/` ne changent pas). La migration renomme les tickets existants. Les références TKT-0042
  et ASK-0042 (versions 1.0 et 1.1) restent reconnues partout (objet des mails, recherche,
  rattachement), sans réglage ; `SUPPORT_PREFIXES_ANCIENS` sert toujours pour d'autres préfixes plus
  anciens. Les pièces jointes déjà rangées restent où elles sont ; les nouvelles vont dans
  `Support/TKT2612042/`.
- Projets : numéros PRJ + année et mois de création + compteur global (PRJ2612001), qui ne repart
  plus à zéro chaque année. La migration renomme les projets existants dans l'ordre de création et
  garde l'ancien numéro (PRJ2026-001), toujours trouvé par la recherche de la liste des projets.
- Chronos de l'en-tête : « TKT2612042 - CLIENT - Sujet du ticket » et « PRJ2612001 - CLIENT - Projet -
  Tâche », libellé visible à côté du temps sur grand écran.
- Thème neutre : l'Aqua Splash (couleur « ciel ») se voit aussi en mode clair, avec des titres de menu,
  un liseré et un fond sur l'entrée active et le symbole du logo en Aqua. Captures FR et EN refaites.
- Réponses types de départ du support signées « L'équipe support » au lieu d'un prénom (nouvelles
  installations ; les réponses déjà créées ne changent pas).

### Documentation et centre d'aide

- **Centre d'aide** dans le logiciel (menu *Centre d'aide*, toute l'équipe) : les guides de `docs/`
  affichés par rubrique, avec une recherche, un plan par guide et un lien vers le dépôt. Une seule
  source : le même fichier Markdown se lit sur le dépôt et dans le logiciel.
- **Bulles d'aide « i »** dans l'assistant d'installation : une explication en langage courant pour
  chaque étape et chaque question, et un lien « Guide pas à pas » sous chaque choix.
- **Une fiche pas à pas par intégration** (`docs/integrations/`, 20 fiches) : avant de commencer, mise
  en place, vérification, usage, dépannage. Leur « Fiche technique » (réglages, secrets,
  synchronisations) est écrite d'après le connecteur par `python manage.py aide_fiches` ; un test
  échoue si elle n'est plus à jour. Bouton « Guide pas à pas » sur l'écran de chaque connecteur.
- Nouveaux guides : essai en dix minutes, premiers pas, société et charte, proxy HTTPS, e-mails,
  agenda et rendez-vous, serveur de fichiers, options. README : installation détaillée étape par
  étape. `docs/README.md` : sommaire de toute la documentation.
- `.env.exemple` : les services facultatifs (fournisseur d'identité, e-mails, portail) sont en
  commentaire, pour qu'une copie avec trois lignes remplies démarre en mode simple.
- Nouvelle dépendance : `Markdown`.

### Installation simple

Vérification faite sur une installation Docker Compose neuve, sans fournisseur d'identité, sans serveur
de mail, sans serveur de fichiers, sans 1Password ni prise de rendez-vous.

- `PSA_ESSAI_LOCAL=1` : essai sur son poste en HTTP (`http://localhost:8000`), sans nom de domaine ni
  certificat, avec un bandeau d'avertissement sur chaque écran.
- Sans serveur d'envoi (`EMAIL_HOST`), l'invitation d'un collègue donne un lien à copier au lieu d'un
  mail perdu, et la page de connexion ne propose plus les liens par mail qui ne partiraient pas.
- Fiche client : le panneau « Dossier » dit où sont rangés les fichiers (serveur branché ou serveur du
  PSA) au lieu d'annoncer Nextcloud.
- Tâche planifiée des droits : plus d'erreur toutes les heures quand aucun fournisseur d'identité
  n'est réglé. gunicorn 27 : plus d'erreur « Control server » au démarrage.
- Contrôle `psa.E001` : message plus clair quand seul `localhost` est déclaré.

### Sécurité

Correctifs issus de la revue de code faite avant cette version.

- Pièces jointes des tickets et annexes des devis : seuls une image (PNG, JPEG, GIF, WebP) ou un PDF
  reconnus à leur contenu s'affichent dans le navigateur. Tout le reste se télécharge. Un fichier SVG
  ou HTML envoyé par mail au support, ouvert par un technicien, aurait pu exécuter un script avec sa
  session.
- Support par mail : une référence de ticket citée dans l'objet par une adresse étrangère au ticket
  n'écrit plus dans le fil du client. Le mail ouvre un ticket à qualifier, lié au premier. Répondre à
  un message du support, ou écrire depuis l'adresse du demandeur, d'un contact ou du domaine du client,
  reste rattaché comme avant.
- Limitation des essais (connexion, liens par mail, portail sans compte) : l'adresse IP du visiteur ne
  se falsifie plus par l'en-tête `X-Forwarded-For`. Nouvelle variable facultative
  `PSA_PROXYS_CONFIANCE` pour un relais à adresse publique. Le journal des accès aux secrets note
  aussi la vraie adresse derrière un proxy.
- Les compteurs de limitation du portail sont communs à tous les processus (cache rangé dans la base,
  table `psa_cache` créée par la migration) au lieu d'un compteur par processus.
- Adresse de retour après une action (`suivant`) : une adresse de la forme `/\site` ne renvoie plus
  vers un autre site.

### Corrigé

- Projets : l'ajout rapide d'une tâche proposait les personnes sous leur identifiant du fournisseur
  d'identité au lieu de leur prénom et nom.
- Achats et stock : la devise principale de l'installation remplace l'euro écrit en dur (devise
  par défaut des fournisseurs et des commandes, taux de change, valeur du stock, totaux convertis).
  Devise CAD ajoutée aux achats.
- Bandeau du chrono : « ce ticket », « ce problème », « cette tâche » suivent la langue de la page.

## [1.1.0] - 2026-12-04

**Mise à jour depuis 1.0.0** : les migrations s'appliquent au démarrage. Sur une installation déjà
configurée par l'environnement, poser `PSA_ASSISTANT=0` pour que l'assistant d'installation ne
s'ouvre pas. Les autres nouvelles variables ont un défaut qui garde le comportement actuel
(`PSA_LANGUE=fr`, `PSA_DEVISE=EUR`, `SERVEUR_FICHIERS` vide = Nextcloud si `NEXTCLOUD_URL` est
renseigné, `PSA_OPTIONS` vide).

### Ajouté
- Assistant d'installation (*Réglages › Installation*), ouvert aux administrateurs au premier
  lancement : nom et sigle de la société, charte graphique (couleurs, import des logos), fournisseur
  d'identité, proxy, prise de rendez-vous et agenda, serveur de fichiers (Nextcloud, kDrive, Dropbox,
  NAS Synology en SMB, Google Drive, OneDrive) et options. Chaque étape peut être passée et reprise
  plus tard. Les choix sont rangés en base ; les secrets restent dans l'environnement. Une option est
  active si elle est cochée dans l'assistant ou déclarée dans `PSA_OPTIONS`
  (`installation.options.option_active`). `PSA_ASSISTANT=0` coupe l'ouverture au lancement.
- Interface multilingue : français, anglais britannique (`en-gb`) et anglais américain (`en-us`),
  avec les formats de date, d'heure et de nombre de chacun. Langue par défaut de l'installation
  par `PSA_LANGUE`, choix personnel en bas du menu et sur la page de connexion
  ([docs/langues.md](docs/langues.md)). Premiers écrans traduits : menu et connexion.
- Devise principale de l'installation (EUR, USD, GBP, CHF, CAD), choisie dans l'assistant
  d'installation (étape Société) ou par `PSA_DEVISE`, et modifiable ensuite dans
  *Réglages › Installation*. Les montants s'écrivent selon la langue : `12 345,60 $` en français,
  `$12,345.60` en anglais. Les prix des distributeurs (TD SYNNEX) s'affichent dans leur propre devise.
- Écrans Commerce et Relation client en anglais : clients, contacts, contrats, pipeline, pistes,
  devis, relances, catalogue, bons de commande, facturation, envois et proposition commerciale.
  Les documents et mails aux clients suivent la langue de l'installation.
- Support, portail client, parc et contrats MSP, prise en main à distance, visio, chrono,
  documentation et projets en anglais, mails aux clients compris. Les noms des champs des
  formulaires se traduisent aussi, sans migration.
- Réglages en anglais : droits d'accès, importation CSV et les 18 intégrations (fiches,
  écrans, messages de test et de synchronisation, panneaux des fiches clients). Les textes des
  scripts suivent aussi la langue choisie.
- Serveur de fichiers choisi à l'installation (`SERVEUR_FICHIERS` ou l'assistant d'installation) :
  Nextcloud, kDrive d'Infomaniak (WebDAV), Dropbox, NAS Synology ou autre partage SMB
  (`smbprotocol`), Google Drive (drive partagé) ou OneDrive / SharePoint (Microsoft Graph), avec une carte par fournisseur dans *Réglages › Intégrations*
  (thématique « Serveur de fichiers ») et une vérification au démarrage. Les installations qui
  renseignent `NEXTCLOUD_URL` sans `SERVEUR_FICHIERS` restent sur Nextcloud.
- Option `contrats_recurrents` : conditions de facturation par contrat (périodicité mensuelle,
  trimestrielle, semestrielle ou annuelle, à échoir ou échu, prorata de la dernière période),
  durée d'engagement, reconduction tacite et préavis, lignes multiples à prix mensuel et dates
  communes, reprise des lignes mensuelles d'un bon de commande, règles d'arrondi du temps par
  contrat (pas de 5 min, minimum à distance, première heure indivisible sur place). Les échéances
  sont préparées et émises par la tâche planifiée Pennylane, comme les mensualités des devis.
- Option `controle_parc` : une ligne de contrat peut être liée à un compteur du périmètre
  (appareils, ordinateurs, utilisateurs, services…). Seuls les contrats sans écart avec le parc
  remonté sont facturés automatiquement ; les autres sont signalés (alignement ou facturation
  forcée à la main). Détail du périmètre en option dans le texte libre de la facture.
- Option `achats_stock` : fournisseurs et prix d'achat par fournisseur, commandes fournisseurs
  reliées à plusieurs bons de commande, achats en devises avec taux de change, réceptions partielles,
  stock multi-entrepôts valorisé au coût moyen pondéré, numéros de série, inventaires et transferts,
  bons de livraison.
- Option `pennylane` : finance complète via Pennylane, en lecture seule (Pennylane fait foi) :
  trésorerie (soldes des comptes, opérations des 4 derniers mois, opérations à justifier),
  factures fournisseurs (reste à payer, échéance, statut de paiement), mandats de prélèvement
  SEPA et GoCardless sur la fiche client avec demande de mandat envoyée par Pennylane, alerte
  impayés sur les tickets et les propositions, export FEC pour le cabinet (administrateurs),
  TVA intracommunautaire et contacts de facturation envoyés avec le client.
- Option `reprise_dolibarr` : commande `dolibarr_reprendre` qui reprend d'un Dolibarr les produits,
  clients (codes CUAAMM-XXXX gardés), contacts, contrats et le parc (CSV), avec essai à blanc,
  rapport CSV, export JSON et relance sans doublon.

### Modifié
- Thème par défaut (`neutre`) : nouvelle palette déclinée du Pantone 14-4812 Aqua Splash
  (#85CED1), contrastes WCAG AA en mode clair et sombre (docs/configuration.md).
- README bilingue français et anglais (US), avec des captures dans les deux langues.
- Une seule lecture des options (`installation.options.option_active`) : une option cochée dans
  l'assistant active aussi les contrats récurrents, le contrôle par le parc, les achats et le
  stock, la finance Pennylane et la reprise Dolibarr.

### Corrigé
- La langue choisie ne déborde plus d'une requête sur la suivante (tests parallèles bloqués).

## [1.0.0] - 2026-12-02

### Ajouté
- Première publication en logiciel libre (AGPL-3.0) : CRM et pipeline commercial, devis et
  bons de commande, facturation via Pennylane, support (tickets, portail client, base de
  connaissances, problèmes), parc et contrats MSP, documentation clients, projets, marketplace
  d'intégrations.
- Installation par Docker Compose (`compose.yaml`) : PSA, tâches planifiées
  (`psa_planificateur`), PostgreSQL et HTTPS automatique en option (Caddy).
- Secrets lus dans des fichiers (`NOM_FILE`), un fichier par secret.
- Dossier de secrets (`PSA_SECRETS_DOSSIER`) : chaque fichier `NOM.txt` devient la variable `NOM`.
- Secrets chiffrés sur le disque par la machine (`systemd-creds`, clé liée à la puce TPM 2.0 si
  elle existe) et déchiffrés en mémoire au démarrage : outil `outils/psa-secrets`, services
  `systemd/` (compose, application et tâches sans conteneur, bac à sable strict), lecture de
  `$CREDENTIALS_DIRECTORY`. Base PostgreSQL locale sans mot de passe (socket, `peer`).
- Tout fournisseur OpenID Connect (Keycloak, Microsoft Entra ID…) : adresses `OIDC_OP_*_ENDPOINT`,
  `OIDC_RP_SCOPES` et revendication des groupes `OIDC_CLAIM_GROUPES` ; groupes, rôles et adresse lus
  dans le jeton d'identité quand l'userinfo ne les donne pas.
- SMTP en STARTTLS (`EMAIL_USE_TLS`).
- Documentation d'installation (Docker Compose, Coolify, VM sans conteneur, Kubernetes),
  référence des réglages, fournisseurs d'identité et exploitation (`docs/`).
- Base PostgreSQL décrite par `DATABASE_URL` ou par `POSTGRES_HOST`, `POSTGRES_DB`,
  `POSTGRES_USER`, `POSTGRES_PASSWORD(_FILE)`.
- Lien vers le code source sur la page de connexion et le portail client (`PSA_SOURCE_URL`), pour
  respecter l'article 13 de l'AGPL, y compris avec une version modifiée.
- Thèmes (couleurs, logos, identité des PDF) et réglages métier sans valeur propre à une société.

[Non publié]: https://github.com/fred-zapram/vigie-psa/compare/v2.14.0...HEAD
[2.14.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.13.0...v2.14.0
[2.13.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.12.0...v2.13.0
[2.12.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.11.1...v2.12.0
[2.11.1]: https://github.com/fred-zapram/vigie-psa/compare/v2.11.0...v2.11.1
[2.11.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.10.0...v2.11.0
[2.10.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.9.0...v2.10.0
[2.9.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.7.1...v2.8.0
[2.7.1]: https://github.com/fred-zapram/vigie-psa/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.4.2...v2.5.0
[2.4.2]: https://github.com/fred-zapram/vigie-psa/compare/v2.4.1...v2.4.2
[2.4.1]: https://github.com/fred-zapram/vigie-psa/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/fred-zapram/vigie-psa/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/fred-zapram/vigie-psa/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/fred-zapram/vigie-psa/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/fred-zapram/vigie-psa/releases/tag/v1.0.0

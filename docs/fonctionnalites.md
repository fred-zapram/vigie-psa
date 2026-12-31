# Fonctionnalités et règles métier

Ce document décrit les écrans et les règles codées dans Vigie PSA. Pour installer, voir le
[README](../README.md).

## Écrans

L'espace de travail est à la racine du site ; `/admin/` ne sert plus qu'aux réglages.

- **Tableau de bord** : relances du jour et en retard, pipeline par étape, prévision pondérée par mois, nouvelles pistes, affaires endormies, transformation par source.
- **Pipeline** : quatre vues sur les mêmes affaires (`commercial/vues.py`) : *Colonnes* par étape, *Tableau* modifiable dans la ligne, *Prévision* par mois de clôture, *Priorités* (ce qui demande une action). Les pistes à traiter y figurent hors montants ; en glisser une vers une étape la convertit. Glisser-déposer. Gagnée : la société passe cliente et la fiche propose la suite d'après les lignes du devis (`commercial/suites.py`) : contrat pour les lignes mensuelles, commande pour le matériel, projet pour les prestations (un seul par devis). Perdue : motif obligatoire, comme pour un devis refusé.
- **Pistes** : tri des demandes, conversion en affaire (crée la fiche société et le contact).
- **Propositions** : lignes tirées du catalogue, versions, statuts ; « envoyée » crée la relance à 10 jours (`RELANCE_PROPOSITION_JOURS`).
- **Sociétés** : fiche à 360° (affaires, relances, contacts, sites et déplacement, contrats, frise de l'historique).
- **Contacts, contrats, déplacements** (grille et calculette).
- **Annuaire des entreprises** (`clients/annuaire.py`) : « Nouvelle société » se préremplit depuis l'API Recherche d'entreprises de l'État (gratuite, sans clé) ; « Mettre à jour » sur une fiche relit secteur, effectif et siège à partir du SIREN. Le conteneur doit pouvoir joindre `recherche-entreprises.api.gouv.fr` en HTTPS ; sinon la saisie manuelle reste possible.

Pour un nouvel écran : étendre `espace/base.html`, réutiliser les classes de `crm.css`
(`entete`, `panneau`, `tableau`, `liste`, `pastille`, `bouton`, `onglets`, `frise`, `kanban`)
et les balises de `espace/templatetags/espace.py` (`icone`, `pastille`, `euros`, `relatif`).

## Chrono

En ouvrant un ticket de service (incident ou demande, réglage `CHRONO_TYPES_INVITATION`) encore ouvert,
le PSA propose de lancer le chrono. Il tourne côté serveur et la pastille de l'en-tête le rappelle partout ; ouvrir
une autre fiche le met en pause. Un seul chrono tourne à la fois par personne (en démarrer un met l'autre en pause).
**Pause** et **Reprendre** agissent sans recharger la page : une réponse ou une note privée en cours de saisie
reste à l'écran. **Arrêter** compte tout de suite la durée du chrono (à distance, facturable) en saisie de temps,
décomptée au quart d'heure, une heure au moins sur place, sur le forfait du client ; **Ajuster** permet d'abord de
corriger la durée, le mode ou la description. Une réponse au client peut aussi « compter le chrono ».

Pour une autre fiche (tâche de projet…) : `chrono.cibles.enregistrer(Modele, libelle=…, url=…, consigner=…)` dans
le `ready()` de l'app, puis `{% load chrono %}{% chrono_panneau objet %}` dans le gabarit.

## Projets

Projets PRJ2612001 (PRJ + année et mois de création + compteur global), créés depuis un bon de commande ou
à la main, avec un responsable et une équipe (plusieurs membres), des tâches (étape, assignée, début, heure,
échéance, estimation) en tableau ou en liste, des modèles de tâches et le temps passé (saisi ou par le chrono,
libellé « PRJ2612001 - CLIENT - Projet - Tâche »).

- **Planning** (`/projets/planning/`) : frise de 1, 2 ou 4 semaines. En haut, les projets ouverts sur leur durée
  prévue ; en bas, une ligne par membre de l'équipe avec ses tâches et sa charge du jour (estimation répartie sur
  les jours ouvrés de la tâche, alerte au-delà de `PROJETS_HEURES_JOUR`). Filtre par personne.
- **Agenda de chacun** (*Planning › Mon agenda*) : le PSA écrit, dans l'agenda que l'entreprise a choisi à
  l'installation (Nextcloud, Infomaniak Calendar, Microsoft 365, Google Agenda ou autre serveur CalDAV), les
  tâches datées assignées à la personne (sur la journée, ou en créneau si une heure est donnée) et les projets
  dont elle est responsable ou membre (en « disponible »). Nextcloud : l'agenda « Planning » est créé dans le
  compte de service et partagé en lecture à la personne. Microsoft 365 et Google : il est créé directement dans
  le compte de la personne. Infomaniak et CalDAV : la personne partage un agenda en écriture au compte de service
  et en colle l'adresse CalDAV. Synchronisation à chaque enregistrement, rattrapage par
  `projets_synchroniser_agendas`.

## Facturation (le PSA prépare, Pennylane émet)

Le PSA calcule les factures, Pennylane les numérote (numérotation continue
et unique), y met les mentions légales réglées chez lui, produit le PDF et les envoie. Le PSA ne fabrique
jamais de numéro de facture ; sa référence (`P2027-004-AC1`, `-SOL`, `-FAC`, `-M20270101`, `-AV1`) est
la référence externe chez Pennylane, ce qui évite les doublons si un envoi est relancé.

- **Devis accepté** (à la main, par Pennylane ou par la signature) : l'échéancier s'ouvre et la facture
  d'acompte (30 % du ponctuel HT par défaut, `FACTURATION_ACOMPTE_POURCENTAGE`) attend « à émettre ».
  Rien ne part chez Pennylane sans un clic.
- **Acomptes** : un ou plusieurs, 100 % au plus. **Solde** : reprend les lignes ponctuelles du devis et
  déduit chaque acompte en citant son numéro, donc les acomptes doivent être émis avant. Sans acompte,
  c'est une **facture totale**.
- **Mensualités** (lignes « mensuel » du devis) : à partir de la date de début de l'échéancier, à échoir
  ou à terme échu, jusqu'à la date de fin. La synchro Pennylane « Mensualités » (toutes les 6 h) les
  prépare et les envoie en brouillon, ou finalisées si l'échéancier le prévoit.
- **Avoir** : seule correction d'une facture émise (lignes en négatif, `credited_invoice_id` chez Pennylane).
  Une facture pas encore émise se modifie ou s'abandonne.
- Écrans sous `/facturation/` (module Commercial) ; panneau *Facturation* sur la fiche d'un devis accepté.
- Avant la première facture réelle : régler dans Pennylane la numérotation des factures, les mentions
  (pénalités de retard, indemnité forfaitaire de 40 € entre pros, escompte) et le modèle de PDF.

### Client employeur CESU : hors facturation

Case **Employeur CESU (hors facturation)** de la fiche d'un particulier (*Modifier*, sous le type de client). Le
client est l'employeur et déclare les heures lui-même sur le portail CESU : le PSA ne prépare plus aucune facture
pour lui et n'envoie ni devis ni client à Pennylane.

- **Ce qui continue** : devis, signature, bons de commande, projets, tickets, portail, e-mails. Le temps des tickets
  sur place se note avec la mention « CESU, hors facturation » ; un forfait d'heures déjà vendu reste décompté.
- **Quand on coche** : mensualités et échéances de contrat s'arrêtent. Les factures déjà préparées ne peuvent plus
  partir : elles sont signalées, à abandonner. Une facture déjà émise reste valable et se corrige par un avoir.
- **Quand on décoche** : le temps saisi pendant la période CESU ne se facture jamais. Mensualités et contrats
  restent arrêtés ; vérifier leur date de début avant de les relancer, sinon les mois passés seraient dus.
- Repérer ces clients : pastille « CESU » sur la fiche, filtre *Employeurs CESU* de la liste des clients.

**Devis CESU** : heures et taux horaire net, sans TVA, avec la mention « À déclarer par vos soins au CESU ». Il reste
émis par la société, sans ses mentions de bas de page ; `DEVIS_CESU_SALARIE` y ajoute le nom de la personne à déclarer.
Sous le salaire net figurent une estimation des cotisations (salariales et patronales) et le coût total, à titre
indicatif : hors Alsace-Moselle, exonérations liées à l'âge ou au handicap non comptées, taux réglables
(`DEVIS_CESU_TAUX_…`) à revoir chaque année. Un brouillon suit la case du client ;
un devis envoyé garde sa présentation, même si la case change ensuite. Un devis CESU accepté ne se facture jamais :
créer une nouvelle version pour repasser en HT et TVA. Si une ligne du catalogue n'est pas vendue à l'heure, les
colonnes redeviennent « Qté » et « Prix unitaire », sans estimation.

**Déplacement sur un devis CESU** : le bouton *Déplacement* du devis ajoute une ligne au prix de la grille (Réglages des
déplacements), d'après la distance du site du client. Le trajet est compté à part des heures et sans cotisations ; il se
déclare en indemnités kilométriques. Au-delà du barème fiscal, l'excédent est soumis à cotisations : à vérifier.

**Articles pour les particuliers** : `python manage.py articles_particuliers --tarif 80` crée l'heure à domicile
(`SUPPORT-CESU`, taux net, sans TVA) et les forfaits à distance de 2 h et 5 h (`--heures` pour d'autres durées), au tarif
horaire donné, HT. `--remise 5:10` retire 10 % au forfait de 5 h. Relancée, la commande ne modifie rien. Un article qui porte des *heures d'assistance à distance* se
vend d'un clic depuis les contrats d'un client CESU ; pour les autres clients, le devis accepté propose le contrat
pré-rempli. Il est refusé sur un devis CESU, car il a sa propre facture.

**Forfait d'assistance à distance** : téléphone et prise en main à distance ne relèvent pas du CESU ; la société les vend
et les facture avec TVA. *Contrats › Nouveau contrat*, type *Forfait d'heures prépayé*, cocher *Assistance à distance
seulement*, puis renseigner heures et montant HT. Chaque saisie à distance se décompte par tranche de 30 min entamée ; le
temps sur place n'y touche pas et reste au CESU. *Préparer la facture* (fiche du client ou du contrat) crée la facture,
seule exception au blocage, à émettre à la main. Forfait épuisé ou absent : le temps à distance est noté, pas facturé.
Pour un client ordinaire, ce forfait se facture par son devis.

Le PSA ne déclare rien au CESU et ne calcule aucun avantage fiscal. L'assistance à distance (téléphone, prise
en main) et le dépannage de matériel n'entrent pas dans l'[assistance informatique à
domicile](https://www.servicesalapersonne.gouv.fr/tout-savoir-sur-les-services-la-personne/les-26-activites-de-services-la-personne).

## Droits d'accès par module

Chaque groupe de la barre latérale est un module (`droits/modules.py`) : Relation client, Commercial,
Support, Documentation, Projet, Produits/Services. Un module s'ouvre à tous ou à des groupes du fournisseur d'identité, réglés par un
administrateur dans *Réglages › Droits d'accès* (`/reglages/droits/`), qui synchronise aussi les groupes
et leurs membres depuis l'API d'Authentik (avec un autre fournisseur, les groupes sont relus à chaque connexion). Le menu, le bouton « Nouveau », le tableau de bord, la fiche
client et la recherche n'affichent que les modules ouverts, et `droits.middleware` refuse (403) les adresses
des autres. Dans un gabarit : `{% if 'commercial' in modules %}`. Un nouveau module = une ligne dans
`CATALOGUE` (avec ses débuts d'adresse) ; sa ligne de réglage se crée au `migrate` suivant. Un module
qui dépend d'une option d'installation (`option=` dans `CATALOGUE`, voir `PSA_OPTIONS`) n'existe pour
personne tant que l'option n'est pas activée : ses adresses répondent 404.

Les écrans d'administration sont réunis sur la page *Réglages* (`/reglages/`), en chapitres : la barre latérale n'a
qu'une entrée. Un nouvel écran de réglage = une ligne dans `CHAPITRES` (`droits/reglages.py`).
L'administration (`/admin/`) s'ouvre sur ses propres chapitres (`droits/administration.py`), puis sur la liste de toutes
les données : un modèle enregistré dans l'admin y apparaît tout seul. Les listes et les fiches restent celles de Django,
habillées par `templates/admin/base_site.html` et `static/zapram/administration.css`.

Chacun range les modules de sa barre latérale comme il veut : glisser le titre du module (souris ou doigt),
ou flèches haut et bas quand le titre a le focus. L'ordre est enregistré par personne (`PreferenceMenu`,
`/preferences/menu/`), donc le même sur ordinateur et sur téléphone.

## Catalogue des articles

Module « Produits et services » (`/produits/`), application `catalogue`. Chaque article a sa fiche
(`/produits/<id>/`) et se crée ou se modifie dans Vigie.

- **Marque apprise** : les marques déjà saisies sont proposées ; « ubiquiti » devient « Ubiquiti » si
  cette écriture existe déjà.
- **Doublons** : même référence fabricant (sans tenir compte des espaces, tirets, barres) chez la même
  marque, ou même EAN. Signalé pendant la saisie, puis refusé à l'enregistrement sauf confirmation.
- **Dimensions et poids** de la fiche fabricant (cm, kg), importables en CSV.
- **Historique des prix d'achat** (`PrixAchat`) : chaque changement du prix de la fiche, d'un prix
  fournisseur, chaque réception et chaque import.
- Avec `achats_stock` : tableau des fournisseurs (un seul « habituel », qui renseigne le champ
  fournisseur de l'article) et case « Suivi par numéro de série ».

## Tarif selon la quantité et aide à la décision sur le devis

Un article a un mode de tarif : prix unitaire fixe ; prix unitaire dégressif (paliers « à partir de ») ;
table de correspondance (paliers « jusqu'à », prix total, ex. sauvegarde par To) ; forfait plancher pour N
unités puis prix par unité en plus (ex. infogérance réseau). `Article.calculer_prix(quantité)` donne le prix
de la ligne ; quand le total ne se divise pas au centime, la ligne passe à 1 au prix total, avec la quantité
dans le libellé.

Sur le devis, une ligne peut venir d'une prestation ou d'un article. Avec un article, le prix est calculé
d'après la quantité et le calcul est gardé dans `LigneProposition.detail_calcul`. Sous la ligne et dans le
panneau « Aide à la décision » de la fiche du devis : calcul, marge, stock interne (option `achats_stock`) et
stock fournisseur (Ingram si le connecteur est actif, 15 minutes de cache ; `catalogue/disponibilites.py`).
Rien de cela n'apparaît sur le PDF, l'envoi ni le portail.

Une ligne récurrente est mensuelle : le prix d'un article vendu à l'année est divisé par 12.

**Quantités à virgule** : le champ « quantités à virgule » de l'article les autorise ou non ; « Selon le type » les
interdit pour un produit et les autorise pour un service. Le contrôle vaut sur les devis, commandes, achats,
livraisons et contrats. Une ancienne quantité n'est revérifiée que si on la modifie.

**Précisions** : chaque ligne a un texte libre (`description`), copié du devis à la commande, au contrat, à la
facture et à Pennylane.

## Champs de recherche

Un champ qui choisit un client, un contact, une affaire ou un article se remplit en tapant. Dans un formulaire :
`rechercher(self, "contact", "contacts", depend="client")` (`espace/recherche.py`) ; les réponses viennent de
`/suggestions/<genre>/` (`espace/suggestions.py`), limitées aux modules de la personne. Avec `depend`, seuls les
éléments du client choisi sont proposés ; le formulaire doit le vérifier aussi (`contact_du_client`).

## Bilan carbone

Chaque article peut avoir une catégorie carbone (`CategorieCarbone` : facteur ADEME par appareil, ou au kg
multiplié par le poids de l'article) et une valeur du fabricant (fiche PCF), prioritaire. Sept catégories
ADEME (Impact CO2, cycle de vie complet) sont installées par la migration `catalogue 0004` ; les autres se
créent dans l'admin. La page `/produits/carbone/` additionne les lignes « produit » des bons de commande
confirmés, en cours ou terminés (quantités réalisées), par client et par article, et liste le matériel sans
donnée. La case « montrer l'empreinte carbone du matériel sur le portail » de la fiche client l'affiche aux
responsables du client dans « Devis et factures ». Le transport jusqu'au client n'est pas compté à part.

## Quantités réalisées et facture de solde

Chaque ligne du bon de commande a une « quantité réalisée » (vide : la quantité commandée). Elle se
saisit dans « Modifier » ou vient du bon de livraison : à sa validation, les quantités livrées deviennent
les quantités réalisées, et une ligne du BL sans ligne de BC (matériel ajouté sur place) devient une ligne
« Ajoutée à la livraison », au prix de vente du catalogue.

Dès qu'une quantité réalisée existe, la facture de solde (ou totale) reprend les lignes ponctuelles du bon
de commande avec ces quantités, et cite le bon de commande et les livraisons. Une ligne réalisée à 0
disparaît. Les acomptes restent calculés sur le devis signé ; si le réalisé est inférieur aux acomptes,
le solde est refusé et se règle par un avoir.

## Achats et stock (option `achats_stock`)

Activé par `PSA_OPTIONS=achats_stock`. Module « Achats et stock » (`/achats/`), application `achats`.

- **Fournisseurs** : coordonnées, SIREN, TVA, devise, notre n° client, délai. Un article peut avoir un
  prix et une référence chez plusieurs fournisseurs (`ArticleFournisseur`), dans la devise du fournisseur.
- **À commander** (`/achats/besoins/`) : les lignes « à commander » des bons de commande ouverts qui ne
  sont dans aucune commande fournisseur. On coche celles d'un fournisseur : une seule commande en
  brouillon, les quantités d'un même article additionnées en une ligne reliée à toutes les lignes
  clients qu'elle sert (une commande fournisseur peut donc servir plusieurs bons de commande). Le prix
  vient du tarif du fournisseur, sinon du prix d'achat de l'article.
- **Commande passée** : les lignes clients servies passent « Commandé » avec le n° de commande du
  fournisseur et le bon de commande passe « En cours ». Annuler une commande passée les remet « À commander ».
- **Devises** : prix saisis dans la devise de la commande ; le taux de change de la commande
  (valeur d'une unité dans la devise principale de l'installation) donne le coût des articles reçus.
- **Réception** : partielle ou complète, dans un entrepôt, avec le n° du BL fournisseur et les n° de
  série. Les articles du catalogue de type produit entrent en stock à leur coût dans la devise principale. Une ligne
  entièrement reçue passe les lignes clients servies en « Reçu ». On ne reçoit pas plus que commandé.
- **Stock** : somme des mouvements (réception, livraison, transfert, inventaire), par entrepôt.
  Valorisation au coût moyen pondéré des entrées valorisées. Par article : stock minimum (alerte),
  emplacement, suivi par n° de série (obligatoire alors à chaque réception, livraison et transfert).
  Inventaire = ramener le stock d'un entrepôt à la quantité comptée.
- **Bons de livraison** : préparés depuis un bon de commande (ses lignes « produit ») ou à la main,
  imprimables avec une zone de signature. La validation refuse une livraison sans stock suffisant ou
  avec un n° de série absent de l'entrepôt ; elle sort les articles du stock et attribue les n° de
  série au client (`/achats/stock/series/` dit où est chaque pièce).
- **Bon de commande** : la fiche montre ses commandes fournisseurs et bons de livraison, et propose
  « Préparer la commande fournisseur » et « Préparer un bon de livraison ».

## Support

Écrans de l'équipe sous `/support/` ; portail client sur son propre nom d'hôte, `SUPPORT_HOTE_PORTAIL` (même application,
choisie selon le nom d'hôte). Un seul fichier clients : chaque ticket pointe vers la société
et le contact du CRM, les forfaits sont les contrats « Forfait d'heures prépayé ».

- **Tickets TKT2612001** (TKT + année et mois de création + numéro global ; anciennes références TKT-0001 et ASK-0001 toujours reconnues) : mail (relève IMAP, `support_relever_mails`), portail, téléphone, sur place. Types, catégories sur deux niveaux, priorités, statuts dont « en attente du client » et « en attente d'un tiers », étiquettes, tickets liés, fusion des doublons.
- **Assignation** : un ticket sans assigné s'assigne directement, depuis la liste ou le panneau *Équipe* de sa fiche (*Assigner*, *Me l'assigner*). Ensuite, l'assigné se change par *Modifier* : le changement est noté dans le fil et l'ancien assigné reste intervenant.
- **Mails** : accusé de réception, réponses envoyées au client avec ses pièces jointes, `[TKT2612001]` dans l'objet pour rattacher les réponses (ou `In-Reply-To`), historique cité retiré, réponses automatiques ignorées. Un message sur un ticket fermé ouvre un nouveau ticket lié.
- **SLA** (*Politiques SLA* dans l'admin) : première réponse et résolution par priorité, et par type de client si besoin ; heures ouvrées lun.–ven. 9 h–18 h hors jours fériés (`SUPPORT_HORAIRES`) ; le délai s'arrête pendant l'attente du client ou d'un tiers. Alerte par mail 2 h avant l'échéance.
- **Conversation** : réponses au client, notes internes, réponses types (variables `{prenom}`, `{client}`, `{ticket}`, `{sujet}`, `{portail}`), pièces jointes dans `<dossier client>/Espace client/Support/TKT2612001/` sur Nextcloud.
- **Export du ticket** (bouton *Exporter* de la fiche) : PDF mis en page sur le serveur, aux couleurs de l'installation, ou fichier Markdown pensé pour être donné à une IA. Deux versions au choix : *récapitulatif client* (seulement les échanges que le client a vus) ou *version complète* (notes internes, note privée, temps passé et suivi interne, marquée « usage interne »).
- **Temps passé** : au quart d'heure entamé à distance, une heure minimum sur place (plus si la grille des déplacements le prévoit) ; décompté du forfait prépayé en cours (valable un an, le plus ancien d'abord) ; frais de déplacement repris de la grille selon le site du ticket. Un contrat de maintenance peut limiter le temps à distance inclus à tant de minutes par utilisateur et par mois (mis en commun, sans report) : le dépassement et le temps sur place se facturent en fin de mois, avec le décompte.
- **Automatisations** : règles à la création (si canal, type de client, mots, client → priorité, catégorie, type, étiquette, assignation), relance du client après 3 jours d'attente, résolution sans réponse 7 jours après, fermeture 5 jours après résolution (`support_automatismes`).
- **Tickets récurrents** (*Support › Récurrents*) : ce qui revient à date fixe (mot de passe à renouveler, sauvegarde à vérifier). Le ticket s'ouvre tout seul tous les N jours, semaines, mois ou ans et prévient la personne assignée. Si le précédent est encore ouvert, il reçoit une ligne au lieu d'être doublé. Une pause ou un arrêt du serveur ne fait pas rattraper les dates manquées une par une. Ouverture par `support_automatismes`.
- **Base de connaissances** : articles visibles de tous les clients, de certains clients seulement (leur portail seul les affiche) ou internes, suggérés pendant la saisie d'une demande sur le portail, votes « utile ». **Gabarit commun** sur le portail, dans l'aperçu et dans le PDF : logo de la société, logo du client si l'article est réservé à ce seul client (champ *Logo* de sa fiche), titre, date et niveau **TLP** déduit de la visibilité (`GREEN` pour tous les clients, `AMBER` pour certains, `AMBER+STRICT` en interne). Trois modèles de départ : tutoriel pas à pas, dépannage, question-réponse. Contenu en texte simple, en **Markdown** (saisi ou importé d'un fichier `.md`) ou en **HTML déjà mis en forme** : collé depuis un navigateur, Word, Freshservice ou une IA, ou importé depuis un fichier `.html` ; les feuilles de style de la page sont recopiées sur chaque élément, puis le HTML est nettoyé sur le serveur (ni script, ni formulaire, ni cadre, styles de mise en forme seulement), avec un aperçu avant d'enregistrer. **Images** (PNG, JPEG, WebP, GIF, 10 Mo chacune) : celles contenues dans une page importée ou collée sont gardées, et *Insérer une image*, un collage de capture d'écran ou un glisser-déposer en ajoute ; dans l'aperçu, cliquer un passage choisit l'endroit, cliquer une image permet de la décrire ou de la retirer. Elles sont rangées en base de données (donc dans sa sauvegarde), réduites à 2 400 pixels, et visibles sur le portail seulement par les clients qui voient l'article. Une page « enregistrée sous » dont les images sont des fichiers à part ne les apporte pas : l'écran le signale. **Export** d'un article en PDF (mis en page sur le serveur) ou en Markdown (avec un dossier `images/` dans une archive `.zip` si l'article en contient), et de toute la base en un PDF avec sommaire ou en archive `.zip` de fichiers `.md` rangés par rubrique. Les clients peuvent télécharger un guide en PDF depuis le portail.
- **Rapports** : ouverts, retards, délais tenus, satisfaction, temps par client, forfaits à renouveler, catégories, canaux.
- **Portail** : demandes du contact (ou de toute sa société, case « voit tous les tickets »), nouvelle demande avec urgence, réponses et fichiers, « mon problème est réglé », avis en un clic, solde du forfait, aide.

Laissés de côté (faits pour des équipes) : changements et approbations, groupes d'agents, inventaire des équipements, chat en direct.

## Documentation clients (documentation permanente)

Sous `/documentation/` et depuis la fiche client (onglet *Infrastructure*). Au premier accès, on choisit
un modèle : c'est le plan de départ. Le plan appartient ensuite au client.

- **Plan** (onglet *Plan*) : quatre niveaux, partie, chapitre, section et titre (une ligne `##` du texte). Chacun
  s'ajoute, se renomme en cliquant sur son nom, se déplace (flèches ou poignée) et se supprime. Les *chapitres prêts à
  l'emploi* ajoutent d'un coup un site, un service hébergé, une application, une alerte, la téléphonie ou une migration.
- **Corbeille** : une section rédigée retirée du plan garde son texte dans la corbeille, d'où elle se remet ou s'efface.
  Une section vide disparaît tout de suite. Un texte à la corbeille ne sort ni dans le `.tex` ni dans le PDF.
- **Modèles** (*Réglages > Modèles de rédaction*, ou *Documentation clients > Modèles*) : six au départ (Complète, Essentielle, Particulier,
  SI hébergé, Infogérance par fiches, Cartographie et sécurité), modifiables avec le même éditeur. Chaque modèle peut être
  conseillé pour des types de client ; chaque section peut porter une indication et un contenu type,
  qui s'écrit avec aperçu. On crée un modèle à partir
  d'une page blanche, d'un autre modèle ou du plan d'un client (jamais ses textes).
- **Un modèle modifié ne touche pas les documentations commencées** : l'onglet *Plan* propose d'ajouter les sections qui
  manquent, ou de changer de modèle. Les textes rédigés sont alors gardés.
- **À compléter** (onglet) : toutes les zones `[[texte]]` et les sections vides, avec un lien vers chacune.
- **Choix du modèle** : au type de client s'ajoutent les données (courantes ou sensibles) et le niveau du lecteur, réglés sur
  chaque modèle.
- **Rédaction** en Markdown réduit (`documentation/rendu.py`) avec aperçu ; `[[texte]]` marque une zone à compléter ;
  trames pour réseau, serveurs, imprimantes, APNs, comptes, procédures, PRA ; « Informations globales » se remplit
  depuis la fiche.
- **Secrets** : jamais dans le CRM. Le texte cite `{{secret:cle}}`, la valeur vit dans 1Password (coffre « <code> - <nom> » du client,
  élément titré par la clé). Lecture à la demande par un serveur 1Password Connect (`documentation/onepassword.py`),
  chaque affichage ou copie inscrit au *Journal des accès*.
- **Génération** : `.tex` pour `zapram.cls` (niveau TLP, version finale, `\importpassword{cle}` à la place des secrets),
  aperçu expurgé, **PDF sans les secrets** au logo et aux couleurs de la société (WeasyPrint, `documentation/pdf_charte.py`,
  avec la liste de ce qui manque tant qu'il n'est pas final), PDF compilé sur le serveur, dépôt du `.tex` dans Nextcloud, et script macOS qui met à jour une
  image disque chiffrée du client depuis 1Password, compile puis l'éjecte.

## Documents de projet

Études, propositions, audits et dossiers de réalisation, sous `/documents/` et depuis la fiche client (*Vue d'ensemble*),
le devis et le projet. Accès : module Commerce ou Projet. Code : `documents_projet/`.

- **Chapitrages** (*Réglages > Modèles de rédaction > Documents de projet*, ou *Nouveau document > Gérer les modèles*) : Étude de modernisation du SI, Gestion moderne de parc,
  Proposition courte, Migration, Audit du SI, Dossier de réalisation, ou page blanche. Un document créé a son propre
  plan : modifier un modèle ne le change pas. *En faire un modèle* reprend le plan et les textes d'exemple, jamais ce qui
  a été rédigé.
- **Rédaction** : même Markdown réduit que la documentation permanente. `[[texte]]` marque une zone à compléter,
  `{{couts}}` reprend les lignes du devis relié, `{{image:id|légende}}` place une image (bouton, collage ou
  glisser-déposer). `{{secret:…}}` est refusé : un document remis au client ne cite aucun secret.
- **Devis relié** : une nouvelle version du devis est suivie toute seule. Les montants, et tout PDF qui les montre,
  demandent le module Commerce.
- **PDF** (`zapram.cls`, XeLaTeX) : le *brouillon* se télécharge, avec filigrane et zones à compléter en jaune. La
  *version finale* attend que toutes les zones soient remplies, omet les sections vides et se range dans le dossier du
  client, `Projets/<titre> - vN.pdf` ou `Projets/<n° du devis>/<titre> - vN.pdf`. Un dépôt ne remplace jamais le
  précédent.
- **Ce qui ne change pas** : la proposition commerciale du devis et sa signature. Le document n'est pas joint tout seul à
  la signature.

## Règles métier déjà codées

- **Client** : case Professionnel / Particulier, statut suspect → prospect → client → ancien, source, apporteur, responsable du compte.
- **Code client** `CUAAMM-XXXX` (compteur global, jamais réutilisé) et dossier Nextcloud `<NEXTCLOUD_RACINE_CLIENTS>/<code>/` remplis automatiquement. La liste des clients se trie par nom ou par code client ; le choix est retenu pour chaque utilisateur.
- **Déplacement** (*Déplacements › Modifier la grille*, administrateurs) : une ligne par zone autour de `DEPLACEMENT_DEPART`, avec deux prix. Un particulier lit la distance aller et paie un prix TTC ; une entreprise lit la distance aller-retour et paie un prix HT. Prix vide : sur devis ; 0 : gratuit. S'ajoutent la majoration montagne `DEPLACEMENT_MAJORATION_MONTAGNE`, puis le péage aller-retour.
- **Minimum sur place** : une zone peut fixer une durée minimale pour les particuliers (2 h au-delà de 30 km par exemple). Le temps sur place des tickets la reprend selon le site, sauf pour un client employeur CESU ou un contrat qui a ses propres règles d'arrondi.
- La distance (toujours aller-retour), le péage et la case montagne se saisissent sur le site du client.

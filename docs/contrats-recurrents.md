# Contrats récurrents et contrôle du parc

Deux options, désactivées par défaut, à activer à l'installation :

```sh
PSA_OPTIONS=contrats_recurrents,controle_parc
```

## `contrats_recurrents`

Chaque contrat (menu Contrats, lien « facturation ») reçoit des **conditions** :

- **Périodicité** : mensuelle, trimestrielle, semestrielle ou annuelle ; terme à échoir (facture
  au début de la période) ou échu (au lendemain de sa fin). Une période coupée par la fin du
  contrat est facturée au prorata des jours (option décochable).
- **Engagement** : durée en mois (0 : sans), reconduction tacite pour la même durée (12 mois si
  sans engagement), préavis en mois. Avec « puis sans engagement, reconduit mois par mois », le contrat
  continue après l'engagement sans nouvelle durée ferme : la facturation se poursuit et le client peut partir
  à chaque fin de mois, avec le préavis. Sans fin ni reconduction, la facturation s'arrête à la fin du
  premier engagement. L'écran « Contrats récurrents » liste les contrats dont la date limite de
  résiliation tombe dans les 90 jours.
- **Lignes** : prestation, licences… à prix **mensuel** HT, toutes aux dates du contrat. Une
  échéance trimestrielle facture 3 mois, une annuelle 12 mois. Les lignes mensuelles d'un bon de
  commande se reprennent d'un clic (refusé si le devis d'origine facture déjà ses mensualités par
  son échéancier, pour éviter la double facturation).
- **Prix verrouillés** : le prix d'une ligne enregistrée ne change ni avec le catalogue, ni par une saisie
  distraite. Pour le réviser, ouvrir le cadenas à côté du prix ; l'ancien prix, la date et la personne restent
  affichés sous le service.
- **Précisions** : texte libre sous le libellé d'une ligne, repris sur la facture.
- **Arrondis du temps** des tickets rattachés au contrat : pas (5, 10, 15 min…), minimum à
  distance, minimum sur place (60 : première heure indivisible). Sans réglage : quart d'heure
  entamé, une heure minimum sur place.

Les échéances dues sont préparées et émises (brouillon ou finalisées) par la tâche planifiée
« Mensualités » du connecteur Pennylane, ou à la main depuis l'écran du contrat. Pennylane les
numérote, comme toutes les factures.

## Suspendre un contrat

Suspendre n'est pas clore : le contrat reste ouvert et reprend quand on le décide. Depuis la page du contrat,
« Suspendre le contrat » demande une date d'effet et un motif (impayés, fermeture temporaire…). Cela marche même
sans l'option `contrats_recurrents`.

- Les jours suspendus ne sont pas facturés : une période entamée est facturée au prorata, une période entière est
  sautée. Les échéances déjà préparées ne changent pas ; elles sont signalées, à corriger par un avoir si besoin.
- Un contrat suspendu ne couvre plus les nouveaux tickets (forfait d'heures ou maintenance).
- « Remettre en service » fixe la date de reprise. Reprendre avant la date d'effet annule la suspension.
- La liste des contrats a un onglet « Suspendus ».

Une seule ligne peut aussi être mise en pause dans « Services du contrat ». Pour arrêter le contrat, renseigner sa
date de fin.

## `controle_parc`

Une ligne de contrat peut être liée à un compteur du périmètre : appareils, ordinateurs,
téléphones, tablettes, serveurs, équipements réseau, utilisateurs ou services couverts. Si le
contrat a « contrôler les quantités avec le parc » coché et qu'une quantité facturée diffère de
ce que remontent les outils (Datto RMM, Mosyle, Jamf, Intune), l'échéance **n'est pas préparée**
automatiquement : le contrat est signalé dans l'écran « Contrats récurrents » et dans le journal
de la tâche. On aligne alors les quantités sur le parc, ou on prépare l'échéance quand même.

« Détail du périmètre sur la facture » ajoute la liste des appareils et utilisateurs couverts au
texte libre de la facture.

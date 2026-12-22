# Connecteur Mosyle (MDM Apple)

Montre sur la fiche d'un client (panneau « Appareils Apple », module Support) ses Mac, iPhone, iPad
et Apple TV gérés dans Mosyle : nom, modèle, numéro de série, système, utilisateur, disque, dernier
contact. Un appareil sans contact depuis 30 jours est signalé « Silencieux ».

## Mise en service

Pas à pas détaillé : `docs/integrations/mosyle.md`.

1. Mosyle Business : Organization › API Integration, activer l'API, créer un jeton d'accès.
   Créer un administrateur dédié « Vigie PSA » (droits limités) : l'API exige son e-mail et son mot de passe.
2. Ranger le jeton et le mot de passe dans votre coffre à secrets, puis les déclarer en variables
   d'environnement secrètes `INTEGRATION_MOSYLE_JETON` et `INTEGRATION_MOSYLE_MOT_DE_PASSE`, puis redéployer.
3. Réglages › Intégrations › Mosyle : e-mail de l'administrateur, « Tester », puis activer.
4. Fiche client › « Relier à Mosyle » :
   - **Compte Mosyle de la société** : les appareils du client portent dans Mosyle le tag de son code client
     (`CUAAMM-XXXX`) ou l'étiquette choisie ;
   - **Compte dédié au client** (MSP) : élément « API - Mosyle - Nom du client » de son coffre 1Password, lu à chaque synchro et
     jamais enregistré.

`/integrations/mosyle/cles/` liste tous les clients avec l'état de leur clé (`cles.py` lit et reconnaît les
champs, `CleMosyle` garde l'état sans aucune valeur, `etats.py` prépare l'écran). La synchro « cles » relit les
coffres une fois par jour sans appeler Mosyle, qui bloque un compte après cinq refus.

Synchronisation automatique toutes les 6 heures (tâche `integrations_synchroniser`), ou bouton
« Synchroniser » du panneau (ce client seulement). Lecture seule : rien n'est écrit dans Mosyle.

## API

`api.py` : POST `/login` (jeton d'accès en en-tête + e-mail + mot de passe) renvoie un JWT dans l'en-tête
`Authorization` (24 h), puis la liste des appareils par système (`mac`, `ios`, `tvos`, `visionos`),
200 par page : POST `/devices` avec `"operation": "list"` chez Mosyle Business, POST `/listdevices` avec
le jeton dans le corps chez Mosyle Manager (reconnu à son adresse `managerapi.`). Une colonne que Mosyle
ne connaît pas (`UNKNOWN_COLUMNS`) est retirée et l'appel recommencé.

Mosyle ne publie sa documentation que dans sa console : ces formes viennent d'une copie non officielle
et d'intégrations tierces. À vérifier au premier essai réel.

# Agenda de l'entreprise et prise de rendez-vous

Deux briques distinctes, toutes deux facultatives, réglées à l'étape « Agenda et rendez-vous » de
l'assistant :

- l'**agenda de l'entreprise** : le logiciel y écrit les interventions des bons de commande et le
  planning des projets ;
- la **prise de rendez-vous** : vos clients réservent eux-mêmes un créneau depuis un lien.

Sans agenda, les interventions se planifient quand même dans le logiciel ; elles n'apparaissent
simplement dans aucun agenda extérieur.

## Comment ça marche

Le logiciel n'enregistre **aucun mot de passe personnel**. Il utilise un compte de service, à qui
chaque personne donne le droit d'écrire dans son agenda.

- *Bon de commande › Planifier moi-même* : choisissez l'intervenant ; l'intervention va dans son
  agenda. S'il n'en a pas déclaré, elle va dans l'agenda commun `AGENDA_RDV`.
- *Projets › Planning › Mon agenda* : chaque personne y relie son agenda ; ses tâches et projets
  planifiés s'y écrivent.
- Annuler une intervention dans le logiciel la retire du même agenda.

## Choisir son agenda

| Agenda | Ce qu'il faut préparer | Variables |
| --- | --- | --- |
| Nextcloud Agenda | un compte de service Nextcloud et son mot de passe d'application | `NEXTCLOUD_URL`, `NEXTCLOUD_UTILISATEUR`, `NEXTCLOUD_MOT_DE_PASSE` (secret), `NEXTCLOUD_AGENDA` |
| Infomaniak Calendar | l'identifiant de synchronisation du compte de service et un mot de passe d'application | `AGENDA_CALDAV_UTILISATEUR`, `AGENDA_CALDAV_MOT_DE_PASSE` (secret) |
| Microsoft 365 (Outlook) | une application Entra ID avec la permission d'application `Calendars.ReadWrite` | `AGENDA_M365_LOCATAIRE`, `AGENDA_M365_CLIENT_ID`, `AGENDA_M365_SECRET` (secret) |
| Google Agenda | un compte de service avec délégation à l'échelle du domaine | `AGENDA_GOOGLE_CLE_JSON` (secret) |
| Autre serveur CalDAV (SOGo, Radicale, Baïkal) | un compte de service | `AGENDA_CALDAV_URL`, `AGENDA_CALDAV_UTILISATEUR`, `AGENDA_CALDAV_MOT_DE_PASSE` (secret) |

## Mise en place pas à pas : Nextcloud

1. Dans Nextcloud, créez un compte dédié (par exemple `vigie-psa`). Connecté avec ce compte :
   *Paramètres › Sécurité › Appareils et sessions*, créez un **mot de passe d'application**.
2. Dans `.env` : `NEXTCLOUD_URL=https://cloud.example.com` et `NEXTCLOUD_UTILISATEUR=vigie-psa`.
3. `sudo psa-secrets ajouter NEXTCLOUD_MOT_DE_PASSE`, puis `sudo systemctl restart vigie-psa`.
4. *Réglages › Installation › Agenda et rendez-vous* : choisissez « Nextcloud Agenda ».
5. Chaque personne ouvre *Projets › Planning › Mon agenda* : le compte de service crée son agenda
   « Planning » et le lui partage.

## Mise en place pas à pas : Infomaniak Calendar

1. Avec le compte Infomaniak qui servira de compte de service : dans les réglages de synchronisation
   des contacts et calendriers, choisissez la synchronisation manuelle. Notez l'**identifiant de
   synchronisation** (en majuscules, par exemple `AB12345`) et générez un **mot de passe
   d'application**.
2. Dans `.env` : `AGENDA_CALDAV_UTILISATEUR=AB12345`. Laissez `AGENDA_CALDAV_URL` vide.
3. `sudo psa-secrets ajouter AGENDA_CALDAV_MOT_DE_PASSE`.
4. Agenda commun des interventions : dans Infomaniak Calendar, partagez-le au compte de service avec
   le droit « Peut modifier », puis déclarez son adresse :
   `AGENDA_RDV=https://sync.infomaniak.com/calendars/AB12345/<agenda>/`.
5. Redémarrez, puis choisissez « Infomaniak Calendar » dans l'assistant.
6. Chaque personne partage son agenda au compte de service (« Peut modifier ») et colle son adresse
   CalDAV dans *Projets › Planning › Mon agenda*.

## Mise en place pas à pas : Microsoft 365

1. Portail Entra › *Inscriptions d'applications › Nouvelle inscription* (locataire unique).
2. *Autorisations d'API › Microsoft Graph › Autorisations d'application* : `Calendars.ReadWrite`,
   puis « Accorder le consentement d'administrateur ».
3. *Certificats et secrets › Nouveau secret client*. Notez son échéance pour le renouveler.
4. Dans `.env` : `AGENDA_M365_LOCATAIRE` (domaine ou ID du locataire) et `AGENDA_M365_CLIENT_ID`.
   Secret : `sudo psa-secrets ajouter AGENDA_M365_SECRET`.
5. Agenda commun : `AGENDA_RDV_COMPTE=planning@example.com` (la boîte qui le porte).

## Mise en place pas à pas : Google Agenda

1. Console Google Cloud : créez un projet, activez l'API Google Calendar, créez un **compte de
   service** et téléchargez sa clé JSON.
2. Console d'administration Google Workspace › *Sécurité › Contrôle des accès aux API › Délégation
   à l'échelle du domaine* : ajoutez l'ID client du compte de service avec la portée
   `https://www.googleapis.com/auth/calendar`.
3. `sudo psa-secrets ajouter AGENDA_GOOGLE_CLE_JSON < cle.json`, puis supprimez le fichier.

## Prise de rendez-vous par les clients (Cal.diy)

Avec un serveur Cal.diy, un bon de commande peut envoyer au client un lien pour réserver lui-même son
créneau. La réservation revient dans le bon de commande.

1. Dans Cal.diy, créez un type de rendez-vous pour les interventions (durée, lieu). Reliez-y l'agenda
   de l'entreprise pour les disponibilités.
2. Cal.diy › *Paramètres › Développeur › Webhooks* : adresse
   `https://psa.example.com/commandes/caldiy/webhook/`, événements « réservation créée »,
   « reprogrammée » et « annulée », avec un secret tiré au hasard.
3. Dans `.env` : `CALDIY_URL=https://cal.example.com` et `CALDIY_TYPE_RDV=utilisateur/type`
   (la fin de l'adresse du type de rendez-vous).
4. `sudo psa-secrets ajouter CALDIY_WEBHOOK_SECRET` (le même secret qu'à l'étape 2), puis redémarrez.

Le secret peut aussi se coller à l'écran, dans *Réglages › Intégrations › Cal.diy*. Ce connecteur, une fois
activé, crée aussi le prospect quand un inconnu prend rendez-vous : voir [Cal.diy](../integrations/caldiy.md).

Calendly et Microsoft Bookings sont proposés dans l'assistant avec la mention « bientôt » : le choix
est noté, le connecteur arrive dans une prochaine version.

## Vérifier

Sur un bon de commande avec une intervention : « Planifier moi-même », choisissez un intervenant et un
créneau. Le message confirme l'agenda utilisé, et l'événement apparaît dans cet agenda. Annulez-le : il
disparaît.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « pas d'agenda : agenda de l'entreprise » à côté d'un intervenant | cette personne n'a pas relié son agenda dans *Mon agenda* |
| L'événement n'apparaît pas | l'agenda n'est pas partagé **en écriture** au compte de service |
| Événements en double après un changement de nom de domaine | gardez l'ancien domaine dans `AGENDA_UID_DOMAINE` |
| Les réservations Cal.diy ne remontent pas | webhook injoignable ou secret différent : voir le journal des webhooks dans Cal.diy |

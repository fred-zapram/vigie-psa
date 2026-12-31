# Serveur de fichiers

Où le logiciel range les fichiers des clients : pièces jointes des tickets, annexes des devis, devis
signés, documentation permanente. **Un seul** serveur par installation.

Sans rien régler, les fichiers sont gardés sur le serveur du logiciel (dossier `media`, à sauvegarder).
C'est suffisant pour démarrer ; brancher un serveur de fichiers permet à l'équipe de retrouver ces
dossiers dans son outil habituel.

## Choisir

| Serveur | À savoir |
| --- | --- |
| Nextcloud | sert aussi pour l'agenda et les visios Talk |
| Infomaniak kDrive | passe par WebDAV, absent des offres kSuite Free, kSuite Standard et my kSuite |
| Dropbox | une application Dropbox à créer une fois |
| NAS (SMB, par exemple Synology) | le port 445 du NAS doit être joignable depuis le logiciel (réseau local, VPN) |
| Google Drive | exige un **drive partagé** (Google Workspace) |
| OneDrive / SharePoint | une application Entra ID avec la permission `Files.ReadWrite.All` |

## Le principe, quel que soit le serveur

1. Créez un **compte dédié** au logiciel sur le serveur de fichiers, avec lecture et écriture.
2. Créez le dossier des clients (par défaut `CLIENTS`). Le logiciel y crée un sous-dossier par client,
   nommé par son code client.
3. Déclarez le serveur dans `.env` : `SERVEUR_FICHIERS=` suivi de `nextcloud`, `kdrive`, `dropbox`,
   `smb`, `google_drive` ou `onedrive`, et les variables du tableau ci-dessous.
4. Enregistrez le mot de passe ou la clé avec `sudo psa-secrets ajouter <NOM>`.
5. Redémarrez : `sudo systemctl restart vigie-psa`.
6. *Réglages › Intégrations*, thème « Serveur de fichiers » : la carte du serveur choisi est activée.
   Ouvrez-la et cliquez **Tester la connexion**.

## Variables par serveur

| Serveur | Dans `.env` | Secret |
| --- | --- | --- |
| Nextcloud | `NEXTCLOUD_URL`, `NEXTCLOUD_UTILISATEUR` | `NEXTCLOUD_MOT_DE_PASSE` (mot de passe d'application) |
| kDrive | `KDRIVE_ID` (le nombre qui suit `/drive/` dans l'adresse), `KDRIVE_UTILISATEUR` | `KDRIVE_MOT_DE_PASSE` (mot de passe d'application) |
| Dropbox | `DROPBOX_CLE_APP` | `DROPBOX_SECRET_APP`, `DROPBOX_JETON_RENOUVELLEMENT` |
| NAS (SMB) | `SMB_SERVEUR`, `SMB_PARTAGE`, `SMB_UTILISATEUR` | `SMB_MOT_DE_PASSE` |
| Google Drive | `GOOGLE_DRIVE_ID` (fin de l'adresse du drive partagé) | `GOOGLE_DRIVE_CLE_JSON` |
| OneDrive / SharePoint | `ONEDRIVE_LOCATAIRE`, `ONEDRIVE_CLIENT_ID`, et `ONEDRIVE_UTILISATEUR` ou `ONEDRIVE_LECTEUR` | `ONEDRIVE_SECRET_CLIENT` |

Chaque serveur accepte aussi un dossier parent (`KDRIVE_DOSSIER`, `DROPBOX_DOSSIER`, `SMB_DOSSIER`,
`GOOGLE_DRIVE_DOSSIER`, `ONEDRIVE_DOSSIER`) si la racine des clients n'est pas à la racine du
stockage. Le nom du dossier des clients se change avec `NEXTCLOUD_RACINE_CLIENTS` (nom historique,
valable pour tous les serveurs). Le détail de chaque variable : « Serveur de fichiers » dans
[Configuration](../configuration.md).

## Exemple complet : Nextcloud

1. Dans Nextcloud, créez l'utilisateur `vigie-psa`. Connecté avec lui, *Paramètres › Sécurité* :
   créez un mot de passe d'application.
2. Créez le dossier `CLIENTS`, ou partagez au compte un dossier existant. Si le dossier partagé porte
   un autre nom vu depuis le compte de service, déclarez-le dans `NEXTCLOUD_RACINE_COMPTE`.
3. `.env` :

    ```ini
    SERVEUR_FICHIERS=nextcloud
    NEXTCLOUD_URL=https://cloud.example.com
    NEXTCLOUD_UTILISATEUR=vigie-psa
    ```

4. `sudo psa-secrets ajouter NEXTCLOUD_MOT_DE_PASSE`, puis `sudo systemctl restart vigie-psa`.
5. Testez depuis la carte « Nextcloud » de *Réglages › Intégrations*.

## Exemple complet : NAS en SMB

1. Sur le NAS, créez un dossier partagé et un compte dédié avec lecture et écriture sur ce partage.
2. `.env` :

    ```ini
    SERVEUR_FICHIERS=smb
    SMB_SERVEUR=nas.example.lan
    SMB_PARTAGE=Clients
    SMB_UTILISATEUR=vigie-psa
    ```

3. `sudo psa-secrets ajouter SMB_MOT_DE_PASSE`, puis redémarrez.

Le chiffrement SMB 3 est exigé. `SMB_CHIFFREMENT=0` ne se justifie que sur un réseau de confiance avec
un NAS ancien.

## Ce que le logiciel dépose tout seul

- **Le dossier du client**, dans la minute qui suit son passage au statut Client, ou la création de sa fiche à ce
  statut (tâche `clients_dossiers`). Suspects, prospects et anciens clients n'en ont pas : importer d'anciens clients ne
  crée aucun dossier. Un premier fichier (devis signé, pièce jointe) crée quand même le dossier. Si le serveur de
  fichiers est en panne, la fiche est créée et le dossier suit dès qu'il répond.
- **Ses sous-dossiers**, créés vides en même temps : `Administratif` (Kbis, mandat de prélèvement…), `Charte graphique`,
  `Contrats`, `Fichiers transmis par le client` et `Projets` (le logiciel y range aussi les annexes des devis, dans
  `Projets/<numéro du devis>/`). Pour une autre liste, `CLIENTS_SOUS_DOSSIERS`, noms séparés par des points-virgules ;
  vide pour n'en créer aucun. Changer la liste ne renomme et ne supprime rien.
- **Le logo du client**, `Charte graphique/Logo.png` (ou `.jpg`, `.webp`), dans la minute qui suit son ajout sur la fiche
  (même tâche), si le dossier du client existe. Un nouveau logo remplace le précédent. Retirer le logo de la fiche laisse le fichier dans le
  dossier. Sans serveur de fichiers, il attend en base et sera rangé le jour où un serveur est branché.
- **Ses devis, bons de commande et factures**, en PDF, dans la minute (même tâche) :
    - `Devis/` : chaque devis envoyé ou accepté. Le PDF signé en ligne et sa piste d'audit s'y ajoutent.
    - `Bons de commande/` : chaque bon confirmé ; le PDF est remplacé si le bon change ensuite.
    - `Factures/` : factures et avoirs numérotés par Pennylane, si le connecteur est actif. Seulement ceux de moins de
      31 jours : relier un compte déjà rempli ne rapatrie pas des années de factures.

  Un prospect n'a pas de dossier : ses devis y sont rangés quand il devient client. Si Pennylane ne donne pas un PDF,
  nouvel essai une heure plus tard. Un bon annulé garde son dernier PDF. Les devis et bons d'avant cette fonction
  ne sont déposés que sur demande, avec la commande `--existants` ci-dessous.
- **Le PDF sans les secrets** de sa documentation, dans `Documentation permanente/`, quelques minutes après la dernière
  modification (tâche `documentation_deposer`). Il remplace le précédent. Rien n'est déposé tant qu'aucune
  section n'est rédigée.

Les clients créés avant la version qui apporte cette fonction gardent leur fonctionnement : dossier créé au premier
fichier. Pour créer aussi ceux des fiches au statut Client, 50 par minute : `python manage.py clients_dossiers --existants`.
La même commande, lancée une fois, ajoute les sous-dossiers manquants aux clients qui ont déjà leur dossier, et y dépose
les devis, bons de commande et factures antérieurs. Elle n'efface aucun fichier. Beaucoup de documents : comptez
plusieurs minutes.

Pour ne pas en vouloir, ajoutez le nom de la tâche à `PSA_TACHES_DESACTIVEES`.

## Vérifier

Ouvrez la fiche d'un client : le panneau « Dossier » nomme le serveur utilisé. Ajoutez une pièce
jointe à un ticket de ce client : elle apparaît dans son dossier sur le serveur de fichiers.

## Changer de serveur plus tard

Le logiciel ne déplace pas les fichiers déjà rangés. Copiez d'abord le dossier des clients de l'ancien
serveur vers le nouveau, en gardant les mêmes noms, puis changez `SERVEUR_FICHIERS`.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| La carte indique des variables manquantes | une variable du tableau n'est pas déclarée, ou le service n'a pas été redémarré |
| « n'est pas le serveur de fichiers de cette installation » | vous testez la carte d'un autre serveur que celui de `SERVEUR_FICHIERS` |
| Refus d'authentification | double authentification sur le compte : il faut un mot de passe d'application |
| NAS injoignable | port 445 fermé entre le logiciel et le NAS |

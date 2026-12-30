# Intégrations : comment ça marche

*Réglages › Intégrations* liste les connecteurs de Vigie PSA, rangés par thème. Aucun n'est
obligatoire : un connecteur éteint ne change rien au logiciel, ses panneaux n'apparaissent simplement
pas. Chaque connecteur a sa fiche pas à pas dans ce centre d'aide.

## Les connecteurs

| Thème | Connecteurs |
| --- | --- |
| Commerce | [Pennylane](pennylane.md) (devis, factures), [Sign](docuseal.md) (signature électronique), [Cal.diy](caldiy.md) (prospects depuis les rendez-vous) |
| Produits et services | [Ingram Micro](ingram.md), [TD SYNNEX](tdsynnex.md), [Pax8](pax8.md) |
| Parc des clients | [Datto RMM](datto.md), [Mosyle](mosyle.md), [Jamf Pro](jamf.md), [Microsoft Intune](intune.md), [UniFi](unifi.md), [Infomaniak](infomaniak.md) |
| Support | [RustDesk](rustdesk.md), [TeamViewer](teamviewer.md), [AnyDesk](anydesk.md), [Nextcloud Talk](talk.md), [Zoom](zoom.md), [Slack](slack.md) |
| Contacts | [Annuaires clients](annuaires.md) (Microsoft 365, Google Workspace, SCIM, Active Directory) |
| Secrets | [1Password](onepassword.md) |
| Fichiers | [Serveurs de fichiers](fichiers.md) |

## Activer un connecteur : toujours les mêmes étapes

1. **Préparer le logiciel tiers.** Créez-y un accès dédié à Vigie PSA (clé d'API, compte de service,
   application), avec les droits les plus faibles possibles. La fiche du connecteur dit où cliquer.
2. **Coller la clé** dans le panneau « Clés et secrets » du connecteur (voir ci-dessous).
3. **Régler à l'écran.** *Réglages › Intégrations*, ouvrez la carte du connecteur, remplissez les
   réglages et enregistrez. Le bandeau « À configurer avant activation » liste ce qui manque encore.
4. **Tester la connexion.** Le bouton répond « Connecté à … » ou donne la raison du refus.
5. **Activer** l'interrupteur en haut à droite.
6. **Lancer la première synchronisation** depuis la carte, puis laisser faire : les suivantes sont
   automatiques.

## Poser un secret

Une clé d'API ou un mot de passe se colle à l'écran, dans un champ masqué. Rien à faire sur le serveur, et
pas de redémarrage. Il ne s'écrit jamais dans `.env`.

1. Rangez la valeur dans le coffre de l'entreprise (1Password, Bitwarden, KeePass) : c'est la copie de
   référence.
2. *Réglages › Intégrations*, ouvrez le connecteur. Dans le panneau **Clés et secrets**, collez la valeur
   et enregistrez. Si plus rien ne manque, la connexion est testée aussitôt.
3. L'écran indique « Définie le … par … ». La valeur ne s'affiche plus jamais, même pour un administrateur.

Pour **remplacer** une clé, collez la nouvelle par-dessus : une case laissée vide ne change rien. Pour la
retirer, **Effacer**. « Historique des clés » garde qui a fait quoi et quand, sans la valeur.

La clé est chiffrée en base (AES-256-GCM) avec une clé tirée de `DJANGO_SECRET_KEY`, qui n'est pas dans la
base : voir [Secrets](../secrets.md#cles-saisies-a-lecran).

### Passer plutôt par le serveur

Les variables du serveur fonctionnent toujours. L'écran du connecteur donne leur nom dans « Passer plutôt
par le serveur ». **La valeur saisie à l'écran l'emporte** ; l'effacer rend la main à la variable.

1. Enregistrez la valeur sous le nom indiqué, puis redémarrez :

    ```sh
    sudo psa-secrets ajouter INTEGRATION_PENNYLANE_JETON     # saisie masquée : coller, puis Entrée
    sudo systemctl restart vigie-psa
    ```

    Avec Coolify ou Kubernetes : déclarez la même variable comme secret de l'application, puis
    redéployez.
2. Rechargez l'écran du connecteur : la clé est marquée « Lue dans la variable du serveur ».

## Synchronisations et journal

- Chaque synchronisation a un bouton pour la lancer tout de suite et, souvent, un rythme automatique.
  Les passages automatiques sont lancés par les tâches planifiées du logiciel (service `taches`,
  commande `integrations_synchroniser`).
- Le **journal** de la carte garde chaque passage : ce qui a été créé, mis à jour, ignoré, et les
  erreurs en clair.
- Une panne du logiciel tiers n'arrête pas Vigie PSA : la synchronisation échoue, le journal le dit,
  et le passage suivant reprend.

## Rattacher les données aux clients

La plupart des connecteurs de parc retrouvent le client tout seuls quand son **code client** (de la
forme `CUAAMM-XXXX`, affiché sur sa fiche) figure dans le nom du site, de l'organisation ou de la
référence côté logiciel tiers. Sinon, l'écran du connecteur propose de rattacher à la main, une fois
pour toutes.

## Qui voit quoi

La configuration est réservée aux administrateurs. Les écrans et les panneaux d'un connecteur
s'ouvrent aux personnes qui ont le droit sur son module (Support, Commerce, Produits et services,
Documentation), réglé dans *Réglages › Droits d'accès*.

## Désactiver

Éteignez l'interrupteur : les synchronisations s'arrêtent et les panneaux disparaissent. Les données
déjà recopiées restent en base. Pour retirer aussi l'accès, supprimez la clé dans le logiciel tiers,
puis effacez-la de l'écran (ou du serveur : `sudo psa-secrets supprimer <NOM>`).

## Dépannage commun

| Symptôme | Cause probable |
| --- | --- |
| L'interrupteur refuse de s'activer | un réglage ou un secret obligatoire manque : voir le bandeau en haut de la carte |
| Clé « Absente » après l'avoir posée sur le serveur | le service n'a pas été redémarré, ou le nom de variable diffère de celui de l'écran |
| Clé « Illisible » | `DJANGO_SECRET_KEY` a changé : coller la clé à nouveau, ou voir [Changer `DJANGO_SECRET_KEY`](../secrets.md#changer-django_secret_key) |
| Une variable changée sur le serveur reste sans effet | une valeur saisie à l'écran l'emporte : l'effacer |
| « Refus d'accès » au test | clé révoquée, expirée, ou droits insuffisants dans le logiciel tiers |
| Rien ne se synchronise tout seul | le service `taches` est arrêté : `docker compose ps`, puis `docker compose logs --tail 50 taches` |
| Erreur réseau | le serveur n'a pas de sortie HTTPS vers l'adresse du logiciel tiers |

Pour écrire un nouveau connecteur : `integrations/README.md` dans le dépôt.

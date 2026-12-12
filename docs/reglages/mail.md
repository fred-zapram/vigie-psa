# E-mails : envoyer et relever

Trois usages, du plus simple au plus complet. Chacun est facultatif.

| Usage | Ce qu'il permet | Ce qu'il faut |
| --- | --- | --- |
| Envoi système | invitations, liens de connexion, mot de passe oublié, notifications | un compte SMTP |
| Boîte du support | les mails des clients deviennent des tickets, les réponses partent de cette adresse | une boîte relevée en IMAP |
| Boîte commerciale | devis et factures envoyés depuis l'adresse d'un commercial | une seconde boîte (facultatif) |

Sans serveur d'envoi, le logiciel fonctionne : une invitation affiche un **lien à copier**, et la page
de connexion ne propose pas les liens par e-mail.

## 1. Envoi système (SMTP)

1. Créez une boîte dédiée chez votre hébergeur de messagerie, par exemple `psa@example.com`. Si la
   double authentification y est active, générez un **mot de passe d'application**.
2. Dans `.env` :

    ```ini
    EMAIL_HOST=smtp.example.com
    EMAIL_HOST_USER=psa@example.com
    ```

    Par défaut : port 465 en SSL. Pour le port 587 en STARTTLS : `EMAIL_PORT=587`, `EMAIL_USE_SSL=0`,
    `EMAIL_USE_TLS=1`.
3. Enregistrez le mot de passe comme secret (jamais dans `.env`) :

    ```sh
    sudo psa-secrets ajouter EMAIL_HOST_PASSWORD
    ```

4. Redémarrez : `sudo systemctl restart vigie-psa`.
5. Vérifiez : dans *Réglages › Utilisateurs*, ouvrez un compte et cliquez « Renvoyer l'invitation »,
   ou utilisez « Mot de passe oublié ? » sur la page de connexion.

## 2. Boîte du support

1. Créez la boîte, par exemple `support@example.com`.
2. Dans `.env` : `SUPPORT_EMAIL=support@example.com`. Si le serveur IMAP n'est pas le même que le
   serveur SMTP : `IMAP_HOTE=imap.example.com`.
3. Secret : `sudo psa-secrets ajouter SUPPORT_IMAP_MOT_DE_PASSE`, puis redémarrez.

La boîte est relevée toutes les deux minutes. Un mail d'une adresse connue ouvre un ticket rattaché à
son client ; une adresse inconnue donne un ticket « à qualifier ». Une réponse à un mail du support
rejoint son ticket.

Vérifier : écrivez à la boîte depuis une autre adresse, attendez deux minutes, ouvrez *Support*. En
cas de doute : `docker compose logs --tail 50 taches`.

## 3. Boîte commerciale (devis et factures)

Sans réglage, devis et factures partent de la boîte système. Pour les envoyer depuis une autre
adresse : `ENVOIS_EMAIL=commercial@example.com`, `ENVOIS_NOM=Prénom Nom`, et le secret
`ENVOIS_SMTP_MOT_DE_PASSE`. Une copie de chaque envoi est rangée dans le dossier « Envoyés » de la
boîte (`ENVOIS_IMAP_ENVOYES`, `Sent` par défaut).

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Le mail n'est pas parti » | serveur, port ou mot de passe : `docker compose logs psa` donne la réponse du serveur SMTP |
| Refus d'authentification | double authentification sur la boîte : il faut un mot de passe d'application |
| Les mails arrivent en indésirables | ajoutez votre serveur au SPF du domaine et signez en DKIM (chez l'hébergeur de messagerie) |
| Les mails ne deviennent pas des tickets | secret `SUPPORT_IMAP_MOT_DE_PASSE` absent, ou dossier différent de `INBOX` (`SUPPORT_IMAP_DOSSIER`) |

Toutes les variables : « E-mails », « Commerce » et « Support et portail client » dans
[Configuration](../configuration.md).

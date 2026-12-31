# E-mails : envoyer et relever

Trois usages, du plus simple au plus complet. Chacun est facultatif.

| Usage | Ce qu'il permet | Ce qu'il faut |
| --- | --- | --- |
| Envoi système | invitations, liens de connexion, mot de passe oublié, notifications | un compte SMTP |
| Boîte du support | les mails des clients deviennent des tickets, les réponses partent de cette adresse | une boîte relevée en IMAP |
| Boîtes d'envoi | devis, factures et relances envoyés depuis l'adresse de chacun ou une adresse partagée | un mot de passe d'application par boîte (facultatif) |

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

## 3. Boîtes d'envoi (devis, factures, relances)

Sans réglage, les mails aux clients partent de la boîte système. Pour une autre adresse par défaut :
`ENVOIS_EMAIL=commercial@example.com`, `ENVOIS_NOM=Prénom Nom`, et le secret `ENVOIS_SMTP_MOT_DE_PASSE`.

D'autres boîtes s'ajoutent à l'écran, sans redémarrage. Au moment d'écrire, le champ *De* propose à
chacun celles auxquelles il a droit. Les réponses arrivent dans la boîte choisie.

| Boîte | Où l'ajouter | Qui s'en sert |
| --- | --- | --- |
| Personnelle | *Mon profil › Ma boîte d'envoi* | la personne seule |
| Partagée (`contact@`, `commercial@`) | *Réglages › Boîtes d'envoi* (administrateur) | les personnes cochées |
| Boîte du serveur (`ENVOIS_EMAIL`) | variables ci-dessus | tout le module Commerce, ou les personnes choisies avec *Choisir les personnes* |

1. Chez votre hébergeur de messagerie, créez un **mot de passe d'application** pour la boîte.
2. Ajoutez la boîte et collez ce mot de passe. Il est essayé tout de suite, puis rangé chiffré ; il n'est
   jamais réaffiché. Après cinq refus en une heure, il faut attendre.
3. Pour un **alias** d'une boîte déjà réglée : laissez le mot de passe vide s'il dépend du compte du
   serveur ; sinon, indiquez l'adresse principale dans *Compte de connexion*, avec son mot de passe.

Toutes les boîtes passent par le serveur `EMAIL_HOST` : une adresse d'un autre hébergeur n'est pas
utilisable. Beaucoup de serveurs refusent un expéditeur qui n'est ni le compte ni un de ses alias.
Une copie de chaque envoi est rangée dans le dossier « Envoyés » de la boîte (`ENVOIS_IMAP_ENVOYES`,
`Sent` par défaut).

### Signature

Chaque boîte ajoutée à l'écran a sa signature, à régler sur la fiche de la boîte :

- **Automatique** : nom de la personne, société et adresse ;
- **Composée dans l'éditeur** : écrivez-la comme dans une messagerie (gras, italique, taille, couleur, lien, image),
  ou collez-y celle de votre messagerie ;
- **Code HTML collé** : collez le code source de votre signature (Outlook, Gmail, générateur en ligne). Il est nettoyé
  (pas de script ni de formulaire) et l'aperçu montre ce qui partira.

`{nom}` est remplacé par le nom de la personne qui écrit, utile pour une boîte partagée. Les images doivent avoir une
adresse `https` ou être contenues dans le code (`data:`) ; celles qui pointent vers votre ordinateur sont retirées. La
boîte du serveur signe toujours en automatique : ajoutez la même adresse dans *Boîtes d'envoi* pour lui donner une
signature.

Au moment d'écrire, la signature s'affiche sous le message. Décochez *Ajouter la signature de la boîte* pour un mail
déjà signé ; c'est fait d'office quand un brouillon préparé finit par votre nom.

Pour envoyer une relance : créez-la avec le type *Mail*, puis cliquez *Écrire*. Pour préparer le
mail à l'avance, rangez-le dans le *Résultat* de la relance : une ligne `À : …` (facultative), une
ligne `Objet : …`, puis le texte avec sa signature. *Écrire* le reprend tel quel.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Le mail n'est pas parti » | serveur, port ou mot de passe : `docker compose logs psa` donne la réponse du serveur SMTP |
| Refus d'authentification | double authentification sur la boîte : il faut un mot de passe d'application |
| Les mails arrivent en indésirables | ajoutez votre serveur au SPF du domaine et signez en DKIM (chez l'hébergeur de messagerie) |
| Les mails ne deviennent pas des tickets | secret `SUPPORT_IMAP_MOT_DE_PASSE` absent, ou dossier différent de `INBOX` (`SUPPORT_IMAP_DOSSIER`) |

Toutes les variables : « E-mails », « Commerce » et « Support et portail client » dans
[Configuration](../configuration.md).

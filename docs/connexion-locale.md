# Connexion sans fournisseur d'identité : comptes locaux

Sans fournisseur d'identité (OpenID Connect), l'équipe se connecte avec des **comptes locaux** de
Vigie PSA. Tout ce qu'un fournisseur apporterait d'ordinaire est alors fourni par le PSA lui-même :

| Besoin | Ce que fait le PSA |
| --- | --- |
| Se connecter | Identifiant **ou** adresse mail, et mot de passe (12 caractères au moins). |
| Mot de passe oublié | Lien par mail, valable 1 heure, à usage unique. Un mail prévient ensuite que le mot de passe a changé. |
| Entrer sans mot de passe | **Lien de connexion** (« lien magique ») par mail, valable 15 minutes, à usage unique. |
| Double authentification | Une ou plusieurs méthodes par personne : applications d'authentification (TOTP) et clés d'accès (Touch ID, Face ID, Windows Hello, clé de sécurité), + 10 codes de secours. **Obligatoire par défaut.** |
| Attaques par essais | Blocage 15 minutes après 5 échecs sur un identifiant ou 20 depuis une adresse IP. |
| Traçabilité | Journal des connexions (90 jours) dans *Administration › Journal des connexions*, et les 8 derniers événements de chacun dans *Sécurité du compte*. |

Avec un fournisseur d'identité, rien de cela ne s'affiche par défaut : c'est lui qui gère mots de
passe et double authentification ([identite.md](identite.md)). Le formulaire local reste celui du
compte de secours.

## Mettre en route

1. Vérifier que le PSA envoie des mails (`EMAIL_HOST`, `EMAIL_HOST_USER`, `DEFAULT_FROM_EMAIL` :
   [configuration.md](configuration.md#e-mails)). Sans mail, ni lien de connexion ni mot de passe
   oublié.
2. Créer le premier administrateur : `python manage.py createsuperuser` (avec son adresse mail).
3. À sa première connexion, le PSA l'emmène sur *Sécurité du compte* pour activer la double
   authentification : scanner le QR code, saisir le code, **ranger les 10 codes de secours** dans
   un gestionnaire de mots de passe.
4. Pour chaque collègue : *Réglages › Utilisateurs › Inviter un collègue* (prénom, nom, adresse,
   groupes, administrateur ou non). Il reçoit un lien pour choisir son mot de passe, valable
   `PSA_INVITATION_JOURS` jours (7 par défaut) tant qu'il ne s'est jamais connecté, et à usage
   unique. Personne d'autre ne connaît son mot de passe.
## Gérer l'équipe (Réglages › Utilisateurs)
- **Désactiver** coupe l'accès tout de suite (les sessions ouvertes tombent à la page suivante),
  sans rien effacer ; **Réactiver** le rend. On ne peut pas se désactiver soi-même, et il reste
  toujours au moins un administrateur actif.
- **Groupes** : sans fournisseur d'identité, les groupes se créent dans *Réglages › Droits d'accès*
  (« Nouveau groupe »), s'attachent aux modules sur la même page et se donnent aux personnes sur
  leur fiche. Les groupes de départ (Sales, IT, Office) existent déjà.
- **Renvoyer l'invitation** (compte jamais connecté) ou **Envoyer un lien pour changer de mot de
  passe** ; **Réinitialiser la double authentification** (téléphone perdu, voir plus bas).
- Avec un fournisseur d'identité, la page liste aussi ses comptes : nom, rôle et groupes viennent de
  lui, mais on peut leur couper l'accès au PSA (désactiver) même s'il les autorise encore.
## Photo de profil
Chacun la choisit dans *Mon profil* (lien sous son nom, en bas de la barre latérale) : PNG, JPEG,
WebP ou GIF, recadrée en carré de 256 pixels et réencodée en WebP, rangée dans la base, servie aux
seuls comptes connectés de l'équipe. Avec un fournisseur d'identité, la photo suit la sienne tant que
la personne n'en a pas choisi une :
- à chaque connexion, par la revendication OIDC `picture` (`OIDC_CLAIM_PHOTO`) ;
- avec Authentik, aussi par l'API (champ `avatar`) au bouton *Synchroniser avec Authentik* et au
  bouton *Reprendre la photo d'Authentik* de *Mon profil* (jeton `SUPPORT_AUTHENTIK_JETON`).

Authentik n'envoie pas `picture` par défaut. Pour l'avoir dès la connexion, créer un *Scope Mapping*
(scope `profile`, expression ci-dessous) et l'ajouter au fournisseur OAuth2 du PSA. L'avatar dépend
du réglage *System › Settings › Avatars* d'Authentik (`gravatar,initials` par défaut ; `attributes.avatar`
pour une photo déposée) ; les initiales dessinées par Authentik (SVG) sont ignorées.

```python
return {"picture": request.user.avatar}
```

## Plusieurs méthodes de double authentification

Chacun gère ses méthodes dans *Sécurité du compte* (lien depuis *Mon profil*) :

- **Applications d'authentification** : autant que voulu (téléphone, 1Password, tablette…), chacune
  nommée. N'importe laquelle donne un code valable.
- **Clés d'accès** (WebAuthn / passkeys) : Touch ID ou Face ID sur Mac et iPhone, Windows Hello,
  Android, clé de sécurité USB ou NFC. À la connexion, le bouton **Utiliser ma clé d'accès**
  remplace la saisie du code.
- Ajouter ou retirer une méthode demande d'avoir confirmé son mot de passe depuis moins de 15
  minutes (ou de venir de se connecter). Avec `PSA_MFA_OBLIGATOIRE=1`, la dernière méthode ne se
  retire pas.
- Les codes de secours sont donnés à l'ajout de la première méthode et valent pour toutes.

Une clé d'accès est liée au nom de domaine du PSA : si l'adresse change (autre domaine), chacun doit
recréer ses clés. `PSA_WEBAUTHN_RP_ID` permet de la lier au domaine parent (par exemple
`exemple.fr` pour `psa.exemple.fr`) ; il doit rester le même ou les clés existantes ne marchent plus.
Les clés d'accès exigent HTTPS (sauf `localhost`).

## Réglages

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `PSA_CONNEXION_PAR_MAIL` | `1` sans fournisseur, `0` avec | Liens « Mot de passe oublié ? » et « Recevoir un lien de connexion ». |
| `PSA_MFA_OBLIGATOIRE` | `1` sans fournisseur, `0` avec | Un compte local sans double authentification ne voit que *Sécurité du compte* tant qu'il ne l'a pas activée. |
| `PSA_LIEN_CONNEXION_MINUTES` | `15` | Validité du lien de connexion. |
| `PSA_LIEN_MOT_DE_PASSE_SECONDES` | `3600` | Validité du lien « mot de passe oublié » (et des invitations). |
| `PSA_CONNEXION_ESSAIS_COMPTE` | `5` | Échecs tolérés sur un identifiant en 15 minutes. |
| `PSA_CONNEXION_ESSAIS_IP` | `20` | Échecs tolérés depuis une adresse IP en 15 minutes. |
| `PSA_WEBAUTHN_RP_ID` | nom d'hôte de la page | Domaine auquel les clés d'accès sont liées. Ne pas changer une fois des clés créées. |

## Comment c'est protégé

- **Aucune fuite d'existence de compte.** Mêmes messages et même durée de réponse, que l'adresse
  ou l'identifiant existe ou non. Le mail part seulement vers l'adresse enregistrée sur le compte.
- **Liens à usage unique.** Le lien de connexion est signé par `DJANGO_SECRET_KEY` et lié à l'état
  du compte : il meurt dès que le compte se connecte, change de mot de passe ou d'adresse, ou au
  bout de 15 minutes. Le lien de mot de passe (mécanisme de Django) meurt dès que le mot de passe
  change. Changer `DJANGO_SECRET_KEY` invalide tous les liens en cours.
- **Ouvrir un lien ne connecte pas.** La page demande un clic sur « Se connecter » : les antivirus
  de messagerie qui visitent les liens à l'avance ne consomment ni n'utilisent rien.
- **La double authentification s'applique partout** : après le mot de passe, après un lien de
  connexion et après un nouveau mot de passe. Un code déjà servi est refusé (rejeu). Une clé d'accès
  ne répond qu'au domaine du PSA (pas d'hameçonnage possible) et chaque défi ne sert qu'une fois.
  Chaque secret d'application est
  chiffré en base avec une clé dérivée de `DJANGO_SECRET_KEY` ; les codes de secours ne sont gardés
  que sous forme d'empreintes.
- **Limites** : 3 demandes de lien par adresse et 10 par adresse IP sur une heure.
- **Changement de mot de passe** : les autres sessions du compte sont fermées et un mail prévient
  le titulaire.
- Les comptes créés par un fournisseur d'identité ne peuvent ni demander de lien ni changer de
  mot de passe dans le PSA.

Derrière un proxy, l'adresse IP du visiteur se lit dans `X-Forwarded-For` de droite à gauche : la
première adresse qui n'est pas celle d'un relais de confiance. Les réseaux privés (Docker, Caddy,
Traefik, tunnel) sont toujours de confiance ; un relais à adresse publique (CDN) se déclare dans
`PSA_PROXYS_CONFIANCE`. Ce que le visiteur écrit lui-même dans cet en-tête n'est jamais cru.

## Téléphone perdu

- Avec une autre méthode (clé d'accès, deuxième application) : se connecter avec, puis retirer
  le téléphone perdu dans *Sécurité du compte*.
- Avec un code de secours : le saisir à la place du code, puis générer de nouveaux codes dans
  *Sécurité du compte*.
- Sans code de secours : un administrateur clique sur **Réinitialiser la double authentification**
  dans *Réglages › Utilisateurs*, sur la fiche de la personne. Toutes ses méthodes sont retirées ; elle en reconfigure une à sa connexion
  suivante (obligatoire si `PSA_MFA_OBLIGATOIRE=1`). Vérifier d'abord, par un autre canal, que la
  demande vient bien d'elle.

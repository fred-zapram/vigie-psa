# Connexion sans fournisseur d'identité : comptes locaux

Sans fournisseur d'identité (OpenID Connect), l'équipe se connecte avec des **comptes locaux** de
Vigie PSA. Tout ce qu'un fournisseur apporterait d'ordinaire est alors fourni par le PSA lui-même :

| Besoin | Ce que fait le PSA |
| --- | --- |
| Se connecter | Identifiant **ou** adresse mail, et mot de passe (12 caractères au moins). |
| Mot de passe oublié | Lien par mail, valable 1 heure, à usage unique. Un mail prévient ensuite que le mot de passe a changé. |
| Entrer sans mot de passe | **Lien de connexion** (« lien magique ») par mail, valable 15 minutes, à usage unique. |
| Double authentification | Application d'authentification (TOTP) + 10 codes de secours. **Obligatoire par défaut.** |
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
4. Pour chaque collègue : *Administration › Utilisateurs › Ajouter*, avec « authentification par
   mot de passe : désactivée » ; sur la fiche, renseigner l'adresse mail et cocher **Statut
   équipe** ; puis, dans la liste, l'action **« Envoyer un lien pour choisir le mot de passe »**. La personne choisit elle-même son
   mot de passe ; personne d'autre ne le connaît.

## Réglages

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `PSA_CONNEXION_PAR_MAIL` | `1` sans fournisseur, `0` avec | Liens « Mot de passe oublié ? » et « Recevoir un lien de connexion ». |
| `PSA_MFA_OBLIGATOIRE` | `1` sans fournisseur, `0` avec | Un compte local sans double authentification ne voit que *Sécurité du compte* tant qu'il ne l'a pas activée. |
| `PSA_LIEN_CONNEXION_MINUTES` | `15` | Validité du lien de connexion. |
| `PSA_LIEN_MOT_DE_PASSE_SECONDES` | `3600` | Validité du lien « mot de passe oublié » (et des invitations). |
| `PSA_CONNEXION_ESSAIS_COMPTE` | `5` | Échecs tolérés sur un identifiant en 15 minutes. |
| `PSA_CONNEXION_ESSAIS_IP` | `20` | Échecs tolérés depuis une adresse IP en 15 minutes. |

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
  connexion et après un nouveau mot de passe. Un code déjà servi est refusé (rejeu). Le secret est
  chiffré en base avec une clé dérivée de `DJANGO_SECRET_KEY` ; les codes de secours ne sont gardés
  que sous forme d'empreintes.
- **Limites** : 3 demandes de lien par adresse et 10 par adresse IP sur une heure.
- **Changement de mot de passe** : les autres sessions du compte sont fermées et un mail prévient
  le titulaire.
- Les comptes créés par un fournisseur d'identité ne peuvent ni demander de lien ni changer de
  mot de passe dans le PSA.

Derrière un proxy, l'adresse IP retenue est la première de `X-Forwarded-For` : le proxy doit
remplacer cet en-tête, pas le compléter, sinon le blocage par IP se contourne (le blocage par
identifiant tient toujours).

## Téléphone perdu

- Avec un code de secours : le saisir à la place du code, puis générer de nouveaux codes dans
  *Sécurité du compte*.
- Sans code de secours : un administrateur supprime la ligne de la personne dans
  *Administration › Doubles authentifications*. Elle reconfigure une application à sa connexion
  suivante (obligatoire si `PSA_MFA_OBLIGATOIRE=1`). Vérifier d'abord, par un autre canal, que la
  demande vient bien d'elle.

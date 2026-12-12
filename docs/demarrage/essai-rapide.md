# Essayer Vigie PSA en dix minutes

Pour voir le logiciel avant de l'installer pour de bon : un essai sur votre propre poste, sans nom de
domaine, sans certificat, sans fournisseur d'identité et sans aucune intégration. Tout ce qui est
facultatif reste éteint, et le logiciel fonctionne quand même.

> Cet essai n'est pas une installation : les secrets ne sont pas chiffrés et la connexion se fait en
> HTTP. Ne l'ouvrez pas sur Internet. Pour une vraie installation, suivez
> [Installer avec Docker Compose](../installation/docker-compose.md).

## Ce qu'il vous faut

- Un poste Linux, macOS ou Windows avec **Docker** (Docker Desktop, ou Docker Engine et son greffon
  Compose). Vérifiez avec `docker compose version` : il faut la version 2 ou plus.
- `git`, et environ 3 Go de disque libres.

## 1. Récupérer le logiciel

```sh
git clone https://github.com/fred-zapram/vigie-psa.git
cd vigie-psa
```

## 2. Écrire les deux réglages de l'essai

Créez un fichier `.env` qui ne contient que ces deux lignes :

```ini
PSA_SOCIETE_NOM=Mon entreprise
PSA_ESSAI_LOCAL=1
```

`PSA_ESSAI_LOCAL=1` dit au logiciel d'accepter `http://localhost:8000`. Un bandeau le rappelle en haut
de chaque écran.

## 3. Créer les deux secrets

Le logiciel a besoin d'une clé de signature et d'un mot de passe pour sa base de données. Ils sont tirés
au hasard, vous n'avez pas à les connaître :

```sh
mkdir -m 700 secrets
openssl rand -base64 48 | tr -d '\n' > secrets/DJANGO_SECRET_KEY.txt
openssl rand -base64 32 | tr -d '\n' > secrets/POSTGRES_PASSWORD.txt
sudo chown -R 10001:10001 secrets && sudo chmod 600 secrets/*
```

La dernière ligne donne ces fichiers au compte sous lequel tourne le logiciel dans son conteneur
(numéro 10001). Sous Docker Desktop (macOS, Windows), elle n'est pas nécessaire.

## 4. Démarrer

```sh
docker compose up -d
docker compose ps
```

Le premier lancement télécharge les images (quelques minutes). Attendez que `psa` et `db` soient
marqués `healthy`. Pour construire l'image sur place au lieu de la télécharger :
`docker compose up -d --build`.

## 5. Créer votre compte

```sh
docker compose exec psa python manage.py createsuperuser
```

Donnez un identifiant, votre adresse e-mail et un mot de passe d'au moins 12 caractères.

## 6. Se connecter

Ouvrez <http://localhost:8000>. À la première connexion, le logiciel vous demande d'ajouter une
double authentification : scannez le QR code avec une application comme 1Password, Bitwarden, Google
Authenticator ou Microsoft Authenticator, puis saisissez le code à six chiffres. Gardez les codes de
secours affichés ensuite.

Vous arrivez sur l'**assistant d'installation**. Vous pouvez tout passer : chaque étape se reprend plus
tard depuis *Réglages › Installation*. Voir [Premiers pas](premiers-pas.md).

## Ce qui marche sans rien brancher

| Sans… | Le logiciel fait quand même… |
| --- | --- |
| fournisseur d'identité | des comptes locaux avec mot de passe et double authentification ([connexion locale](../connexion-locale.md)) |
| serveur de mail | tout, sauf envoyer : une invitation donne un **lien à copier**, les réponses aux tickets restent dans le logiciel |
| serveur de fichiers | les pièces jointes, annexes et PDF sont gardés sur le serveur du logiciel |
| 1Password | la documentation des clients garde les références des secrets, sans lire leurs valeurs |
| agenda, prise de rendez-vous | les interventions se planifient dans le logiciel, sans écriture dans un agenda |
| connecteurs (Pennylane, Datto, UniFi…) | les fiches clients n'affichent simplement pas leurs panneaux |

## Arrêter, ou tout effacer

```sh
docker compose down          # arrête, garde les données
docker compose down -v       # arrête et efface la base et les fichiers de l'essai
```

## Si ça ne démarre pas

| Ce que vous voyez | Ce qu'il faut faire |
| --- | --- |
| `psa` redémarre en boucle | `docker compose logs psa` : le message dit quelle variable manque |
| « DJANGO_SECRET_KEY doit être défini » | les fichiers de `secrets/` manquent ou ne sont pas lisibles : refaire l'étape 3 |
| Page « Bad Request (400) » | vous n'ouvrez pas `http://localhost:8000` (autre nom ou autre port) : l'essai n'accepte que `localhost` et `127.0.0.1` |
| La connexion revient sans cesse au formulaire | `PSA_ESSAI_LOCAL=1` manque dans `.env` : l'ajouter, puis `docker compose up -d` |
| Le port 8000 est déjà pris | ajouter `PSA_PORT=127.0.0.1:8080` dans `.env` et ouvrir `http://localhost:8080` |

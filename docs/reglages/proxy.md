# Proxy HTTPS

Le logiciel écoute en HTTP sur le port 8000 de la machine. Un **proxy inverse** se place devant lui :
il reçoit les visiteurs en HTTPS, présente le certificat, et transmet les demandes au logiciel.
L'étape « Proxy » de l'assistant note simplement lequel vous utilisez.

## Lequel choisir

| Votre situation | Choix |
| --- | --- |
| Une machine dédiée, ouverte sur Internet | **Caddy**, fourni avec le logiciel : rien à installer, certificats automatiques |
| Vous avez déjà un proxy (Traefik, Nginx, Nginx Proxy Manager, HAProxy) | gardez-le |
| Coolify, un pare-feu ou un répartiteur de charge fait déjà ce travail | « Autre » |

## Avec Caddy (fourni)

1. Faites pointer le nom de l'application (par exemple `psa.example.com`) vers l'adresse publique de la
   machine, chez votre hébergeur DNS. Vérifiez : `dig +short psa.example.com`.
2. Ouvrez les ports 80 et 443 de la machine. Le port 80 sert à obtenir le certificat.
3. Dans `.env` :

    ```ini
    DJANGO_ALLOWED_HOSTS=psa.example.com
    PSA_DOMAINE=psa.example.com
    COMPOSE_PROFILES=https
    ```

4. Redémarrez : `sudo systemctl restart vigie-psa`. Caddy obtient le certificat Let's Encrypt en moins
   d'une minute et le renouvelle seul.

Avec un portail client, ajoutez son nom : `DJANGO_ALLOWED_HOSTS=psa.example.com,support.example.com`
et `PSA_DOMAINE_PORTAIL=support.example.com`.

## Avec un autre proxy

1. Retirez `COMPOSE_PROFILES=https` de `.env` : Caddy n'est pas lancé.
2. Faites pointer votre proxy vers `http://127.0.0.1:8000` (ou l'adresse de la machine, en réglant
   `PSA_PORT`).
3. Le proxy **doit transmettre** trois en-têtes, sinon les formulaires sont refusés :

    | En-tête | Valeur |
    | --- | --- |
    | `Host` | le nom demandé par le visiteur |
    | `X-Forwarded-Proto` | `https` |
    | `X-Forwarded-For` | l'adresse du visiteur |

4. Déclarez le nom public : `DJANGO_ALLOWED_HOSTS=psa.example.com`, puis redémarrez.

Exemple pour Nginx :

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    client_max_body_size 30m;
}
```

Si votre proxy ne le fait pas lui-même, demandez au logiciel d'envoyer l'en-tête HSTS
(`DJANGO_HSTS_SECONDES=31536000`) et de rediriger HTTP vers HTTPS (`DJANGO_REDIRECTION_HTTPS=1`).

## Relais à adresse publique (CDN)

Le logiciel bloque les essais de connexion répétés d'après l'adresse du visiteur. Il fait confiance aux
proxys des réseaux privés. Si un relais à **adresse publique** (CDN, relais chez un hébergeur) est
placé devant, déclarez son adresse ou son réseau : `PSA_PROXYS_CONFIANCE=203.0.113.0/24`. Pour savoir
si c'est nécessaire, connectez-vous puis ouvrez *Sécurité du compte* : l'adresse notée doit être la
vôtre, pas celle du relais.

## Vérifier

```sh
curl -fsS https://psa.example.com/sante/      # {"etat": "ok"}
```

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Erreur 400 « Bad Request » | le nom ouvert n'est pas dans `DJANGO_ALLOWED_HOSTS` |
| Erreur CSRF à l'envoi d'un formulaire | le proxy ne transmet pas `X-Forwarded-Proto: https`, ou `Host` |
| Pas de certificat avec Caddy | le DNS ne pointe pas encore vers la machine, ou le port 80 est fermé : `docker compose logs caddy` |
| Tout le monde semble venir de la même adresse | relais public non déclaré dans `PSA_PROXYS_CONFIANCE` |

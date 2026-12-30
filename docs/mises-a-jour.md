# Mises à jour depuis l'écran

*Réglages › Mises à jour* (administrateurs seulement) répond à trois questions sans ouvrir de
terminal : y a-t-il une nouvelle version ? Qu'est-ce qui change ? Quand la mettre en ligne ?

1. **Rechercher des mises à jour** lit le journal des versions publié (le `CHANGELOG.md` du dépôt) et
   le compare à la version installée (celle de `/sante/`). Les nouveautés de chaque version plus
   récente s'affichent, de la plus récente à la plus ancienne. Le bouton existe aussi sur le
   journal des versions du centre d'aide (numéro de version en bas du menu).
2. **Programmer** choisit la date et l'heure du déploiement (fuseau horaire de l'installation), par exemple ce soir
   21 h. **Déployer maintenant** le lance tout de suite.
3. À l'heure dite, le PSA appelle le **webhook de redéploiement** de votre plateforme, qui récupère la
   dernière version et redémarre le logiciel. La page passe à **Installé** dès que la nouvelle
   version répond, ou à **À vérifier** si elle n'est pas en ligne une heure après.

Le PSA recherche aussi seul une fois par jour : quand une version est disponible, son numéro
s'affiche en pastille à côté de *Réglages › Mises à jour*.

Avant de déployer, lisez les nouveautés : une version peut demander une nouvelle variable
d'environnement, à déclarer **avant** le déploiement (voir [Exploiter Vigie PSA](exploitation.md)).
Vérifiez aussi que la sauvegarde de la nuit a réussi.

## Ce qu'il faut

- **La tâche planifiée `mises_a_jour`**, qui appelle le webhook à l'heure programmée. Avec Docker
  Compose, le service `taches` la lance déjà chaque minute. Avec Coolify ou cron, ajoutez
  `python manage.py mises_a_jour` toutes les minutes (`* * * * *`).
- **Un webhook de redéploiement** : une adresse que le PSA appelle et qui relance le déploiement.
  Le PSA ne sait pas lui-même se remplacer ; c'est la plateforme qui le fait.
- L'accès sortant en HTTPS vers le journal des versions (`raw.githubusercontent.com` par défaut).

## Régler le webhook

Dans *Réglages › Mises à jour*, panneau **Webhook de redéploiement** :

| Champ | Rôle |
| --- | --- |
| Adresse du webhook | L'adresse qui relance le déploiement. Rangée **chiffrée** en base, jamais réaffichée (seul son nom d'hôte apparaît). |
| Méthode | `POST` (avec un corps JSON : `{"evenement": "mise_a_jour", "version_installee": …, "version_visee": …}`) ou `GET`. |
| En-tête du jeton | `Authorization` par défaut : le jeton part alors en `Bearer <jeton>`. Sinon, le nom de l'en-tête attendu (par exemple `X-Jeton`). |
| Jeton | Facultatif, rangé chiffré, jamais réaffiché. Laisser vide garde celui qui est enregistré. |
| Journal des versions publiées | Facultatif : un autre `CHANGELOG.md` en texte brut (votre propre dépôt, par exemple). Vide : `PSA_MISES_A_JOUR_JOURNAL`, sinon celui du dépôt de `PSA_SOURCE_URL`. |

Le jeton se colle directement dans le champ, depuis votre coffre : il ne passe par aucun fichier.
Le PSA ne suit jamais une redirection et n'accepte que des adresses `http(s)`. Une réponse 2xx
vaut lancement ; toute autre réponse est inscrite dans l'historique en **Échec**.

### Coolify

1. Coolify, *Keys & Tokens › API tokens* : créer un jeton avec la seule permission **deploy**.
   L'API doit être activée (*Settings › Advanced › API Access*).
2. Application, onglet *Webhooks* : copier l'adresse **Deploy Webhook**
   (`https://coolify.example.com/api/v1/deploy?uuid=…&force=false`).
3. Dans le PSA : cette adresse, méthode `POST` (si Coolify ne lance rien, essayez `GET`), en-tête
   `Authorization`, le jeton.
4. Ajouter la tâche planifiée de l'application : `python manage.py mises_a_jour`, `* * * * *`.

Coolify déploie la branche ou l'étiquette réglée sur l'application : pour suivre les versions
publiées, réglez-la sur `main` (ou mettez à jour l'étiquette avant l'heure programmée).

### Docker Compose (serveur de webhooks sur la machine)

Le conteneur ne peut pas se mettre à jour lui-même : un petit serveur de webhooks, sur la machine,
lance la mise à jour. Exemple avec [`webhook`](https://github.com/adnanh/webhook) (paquet `webhook`
d'Ubuntu et Debian) :

1. Script `/usr/local/sbin/psa-mettre-a-jour` (`chmod 700`) :

    ```sh
    #!/bin/sh
    set -e
    cd /opt/vigie-psa
    /usr/local/sbin/psa-sauvegarde            # voir exploitation.md
    git fetch --tags
    git checkout "$(git tag --sort=-v:refname | head -n 1)"    # dernière version publiée
    docker compose pull
    systemctl restart vigie-psa
    ```

2. `/etc/webhook.conf` (`chmod 600`, lisible par `root` seul), avec un jeton tiré au hasard
   (`openssl rand -hex 32`), gardé aussi dans votre coffre :

    ```json
    [{"id": "vigie-psa", "execute-command": "/usr/local/sbin/psa-mettre-a-jour",
      "trigger-rule": {"match": {"type": "value", "value": "LE_JETON",
                                 "parameter": {"source": "header", "name": "X-Jeton"}}}}]
    ```

3. Ne l'écouter que sur l'interface du pont Docker, jamais sur Internet :
   `webhook -hooks /etc/webhook.conf -ip 172.17.0.1 -port 9000` (service systemd fourni par le paquet).
4. Dans le PSA : adresse `http://host.docker.internal:9000/hooks/vigie-psa`, méthode `POST`,
   en-tête `X-Jeton`, le jeton. Le `compose.yaml` fourni déclare `host.docker.internal` pour les
   services `psa` et `taches`.

### Autres plateformes

Portainer (*webhook* d'un service ou d'une stack), Dokploy, CapRover, une chaîne d'intégration
continue (`workflow_dispatch` de GitHub Actions, avec un jeton en `Authorization`) : toute adresse
qui relance le déploiement convient.

## En cas de problème

| Ce qu'affiche l'historique | Que faire |
| --- | --- |
| **Échec** « Le webhook a répondu 401 » (ou 403) | Jeton ou en-tête faux : le remplacer dans le panneau. |
| **Échec** « Webhook injoignable » | Adresse fausse, ou plateforme injoignable depuis le conteneur (pare-feu, réseau). |
| **À vérifier** | Le webhook a répondu mais la nouvelle version n'est pas en ligne au bout d'une heure : regarder les journaux de déploiement de la plateforme (construction ratée, variable manquante, `psa.E***`). L'ancienne version reste en service. |
| « Un déploiement vient d'être lancé » | Le précédent lancement date de moins de 10 minutes. Passé ce délai, un nouveau clic le classe **À vérifier** et relance. |
| Le déploiement programmé reste **Programmé** après l'heure | La tâche planifiée `mises_a_jour` ne tourne pas. |
| « Journal des versions injoignable » | Accès sortant bloqué : autoriser `raw.githubusercontent.com`, ou régler un autre journal. |

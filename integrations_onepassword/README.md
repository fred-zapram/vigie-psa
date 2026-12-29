# 1Password : un coffre par client, créé tout seul

Mémo pas à pas. À l'arrivée d'un client (création au statut Client, ou passage de Prospect à Client),
le PSA crée son coffre 1Password « `<code client> - <nom>` », donne l'accès au groupe des techniciens,
y pose une note « Vigie PSA - Lisez-moi » et génère les mots de passe de l'image disque et de la copie PDF.
Il peut aussi lire les secrets à la place de 1Password Connect.

## Pourquoi un compte de service, et pas Connect

| | 1Password Connect | Compte de service (ce connecteur) |
|---|---|---|
| Créer un coffre | non | oui, si « Can create vaults » est coché à sa création |
| Donner l'accès à un groupe | non | oui, sur les coffres qu'il a créés |
| Voir un coffre créé après son jeton | non (nouveau jeton + redémarrage) | oui, les coffres qu'il crée |
| Limites (1Password Business) | aucune | 10 000 lectures et 1 000 écritures par heure |

Les droits d'un compte de service sont **fixés à sa création** : pour en changer, on en crée un autre.
Il ne peut ni modifier ni supprimer un coffre qu'il n'a pas créé.

## 1. Préparer 1Password (administrateur, une fois)

1. **Groupe des techniciens.** 1password.com › Groupes › Nouveau groupe, par exemple « Techniciens », et y
   ajouter les comptes. Relever son identifiant : `op group get "Techniciens"` (ligne ID), ou la fin de
   l'adresse de la page du groupe.
2. **Compte de service.** 1password.com › Developer › Directory › Service accounts › New service account
   (ou `op service-account create "PSA" --can-create-vaults --vault "<coffre>:read_items" …`) :
   - nom : « PSA » (ou celui de l'installation) ;
   - cocher **Can create vaults** ;
   - donner la **lecture** des coffres clients qui existent déjà (pour les retrouver sans doublon et,
     si on remplace Connect, lire leurs secrets) ;
   - copier le jeton `ops_…` affiché une seule fois.

## 2. Ranger le jeton (jamais dans un .env)

1. Coffre à secrets de l'exploitant : fichier `psa-onepassword-jeton.txt`, le jeton seul.
2. *Réglages › Intégrations › 1Password*, « Clés et secrets » : coller le jeton. Ou secrets du serveur : variable `INTEGRATION_ONEPASSWORD_JETON` (case « secret »), valeur recopiée
   depuis ce fichier, puis redéploiement. Docker Compose : `INTEGRATION_ONEPASSWORD_JETON_FILE` peut
   pointer vers le fichier.

## 3. Régler le connecteur (Réglages › Intégrations › 1Password)

| Réglage | Conseil |
|---|---|
| Identifiant du groupe des techniciens | celui relevé à l'étape 1 |
| Droits du groupe | « Voir, créer et modifier (sans supprimer) » |
| Les administrateurs voient les nouveaux coffres | coché |
| Note « Lisez-moi » et mots de passe générés | coché |
| Créer dès le statut Prospect | décoché : un coffre par vrai client |
| Pas de coffre automatique pour les particuliers | à cocher si vous suivez beaucoup de particuliers : leur coffre se crée alors depuis leur fiche |
| Créer aussi les coffres des clients déjà présents | décoché au début ; le cocher une fois les coffres existants visibles par le compte de service |
| Lire les secrets par le compte de service | coché une fois le test réussi : Connect n'est plus nécessaire |

Puis **Tester** (« Connecté : N coffre(s) visibles ») et **activer** l'interrupteur.

## 4. Vérifier avec un client d'essai

1. Créer un client au statut Client. Sa fiche montre le panneau « Coffre 1Password » avec le nom du coffre.
2. Dans 1Password : le coffre existe, le groupe y a accès, la note et les deux mots de passe sont là.
3. Supprimer le client d'essai dans le PSA, puis son coffre dans 1Password (le PSA ne supprime jamais
   de coffre).

## Au quotidien

- **Panne de 1Password** à la création : le client est enregistré quand même, son coffre passe
  « en attente ». La synchronisation « Coffres » (toutes les 15 minutes, tâche planifiée
  `integrations_synchroniser`) ou le bouton **Créer le coffre** de la fiche le reprend.
- **Coffre déjà là** (créé à la main) : le PSA le retrouve par son nom ou par le préfixe
  « `<code> - ` » et le rattache, sans doublon.
- **Client renommé** : le coffre garde son nom ; le PSA le retrouve par le code.
- **Nomenclature** : page *Intégrations › 1Password › Nomenclature*, à suivre par toute l'équipe.
  Titre d'un élément = « Domaine - Objet - Rôle », domaine pris dans la liste (Poste, Serveur, Réseau,
  M365, Google, Apple, Cloud, Logiciel, API, Vigie PSA), étiquette `psa/<domaine>`. Le titre est la clé
  citée dans la Documentation permanente : `{{secret:Réseau - Wi-Fi Bureau}}`.
- **Journal** : chaque création, rattachement ou erreur apparaît dans le journal du connecteur.

## Fichiers

`connecteur.py` (réglages, test, synchronisation), `coffres.py` (création, rattachement, attente),
`signaux.py` (déclenchement à l'enregistrement d'un client), `lecture.py` (lecture des secrets,
utilisée par `documentation/onepassword.py`), `nomenclature.py` (domaines et titres), `sdk.py`
(appels au SDK officiel `onepassword-sdk`, asynchrone, dans une boucle à part).

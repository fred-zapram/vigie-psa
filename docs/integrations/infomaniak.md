# Infomaniak : produits et échéances des clients

Domaines, hébergements, messageries et kSuite gérés chez Infomaniak, avec leurs échéances, sur la
fiche de chaque client. Lecture seule.

## Mise en place pas à pas

1. Dans le Manager Infomaniak : menu du profil › *Développeur › Jetons API*. Créez un jeton ; les
   droits de lecture suffisent. Copiez-le dans le coffre.
2. *Réglages › Intégrations › Infomaniak*, panneau « Clés et secrets » :
   collez le jeton, puis enregistrez.
3. *Réglages › Intégrations › Infomaniak* : **Tester la connexion** (« Connecté à Infomaniak » et le
   nombre de produits visibles), puis activez.
4. Lancez **Produits**.
5. Écran *Comptes* : rattachez chaque compte Infomaniak à son client.

## Au quotidien

Synchronisation une fois par jour. L'écran *Produits* liste tout ce que le jeton voit ; la fiche d'un
client rattaché montre ses produits et leurs échéances.

## Limite connue

Le jeton montre ce que son propriétaire voit dans le Manager. Les produits des clients qui vous ont
délégué leur gestion (programme partenaire) devraient apparaître chacun sous son propre compte :
vérifiez-le à la première synchronisation.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Refus au test | jeton révoqué |
| Produits d'un client absents | ils sont sur un compte auquel le propriétaire du jeton n'a pas accès |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Infomaniak*. Catégorie : Hébergement. Éditeur : Infomaniak. Site : <https://www.infomaniak.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| **Adresse de l'API** | adresse | `https://api.infomaniak.com` |  |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton d'API | `INTEGRATION_INFOMANIAK_JETON` | oui |  |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Produits | vers le PSA | chaque jour | Produits visibles avec le jeton, et les comptes Infomaniak qui les portent. |

<!-- fiche:fin -->

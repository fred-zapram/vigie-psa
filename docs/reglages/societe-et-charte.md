# Société et charte graphique

Les deux premières étapes de l'assistant d'installation (*Réglages › Installation*). Tout se règle à
l'écran, sans toucher au serveur, et se change quand vous voulez.

## Société

| Champ | À quoi il sert |
| --- | --- |
| Langue | Langue de l'interface et des documents envoyés aux clients. Chaque personne peut ensuite choisir la sienne en bas du menu. |
| Nom de la société | Affiché dans l'interface, les e-mails, les devis, le portail client et les PDF. |
| Sigle | Forme courte, utilisée là où la place manque. |
| Devise | Devise des prix (EUR, USD, GBP, CHF, CAD). À choisir avant de saisir le catalogue. |

Laissé vide, le nom est celui déclaré sur le serveur dans `PSA_SOCIETE_NOM`. Le nom saisi dans
l'assistant l'emporte.

Changer la langue adapte aussi les données de départ (étapes du pipeline, réponses types) tant
qu'elles n'ont pas été modifiées.

## Charte graphique

Six couleurs et quatre logos. Rien n'est obligatoire : sans logo, le logiciel affiche le nom de la
société ; sans couleur, celles du thème.

**Couleurs.** Six champs : couleur principale, couleur sombre (menu), couleur claire, fond pâle, et
deux accents pour le mode sombre. La couleur principale sert aux boutons et aux liens : prenez une
teinte assez foncée pour rester lisible sur du blanc. Un champ laissé vide garde la couleur du thème.

**Logos.** SVG de préférence (net à toutes les tailles), sinon PNG, JPEG ou WebP, 2 Mo au plus.

| Logo | Où il apparaît |
| --- | --- |
| Logo | page de connexion, portail client, documents |
| Logo blanc (fonds sombres) | en haut de la barre latérale |
| Symbole blanc (menu) | barre latérale repliée |
| Icône (onglet, écran d'accueil) | onglet du navigateur, icône sur téléphone |

Pour retirer un logo importé, cochez « Retirer » sous son aperçu et enregistrez.

La mention « Développé par Zapram » reste affichée sur toutes les installations : c'est une condition
de la licence (voir le fichier NOTICE du dépôt).

## Pour aller plus loin

Un thème complet (polices, fond, pied du portail) se prépare dans un dossier de thème : voir
« Société et apparence » dans [Configuration](../configuration.md).

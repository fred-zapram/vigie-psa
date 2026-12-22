# Pennylane : devis, factures et comptabilité

Vigie PSA prépare, Pennylane numérote et émet. Les devis et factures se créent dans Pennylane depuis le
logiciel ; leur numéro, leur statut et le reste à payer reviennent sur la fiche du client.

## À quoi ça sert

- Envoyer un devis du logiciel vers Pennylane en un clic, avec ses lignes et sa TVA.
- Émettre les factures préparées dans *Facturation* (acompte, solde, mensualité, avoir).
- Voir sur la fiche client ses devis, ses factures et ce qu'il doit encore.
- Avec l'option « Finance Pennylane » : trésorerie, factures fournisseurs, mandats de prélèvement,
  alerte impayés et export comptable ([Options](../reglages/options.md)).

## Avant de commencer

- Un compte Pennylane en offre Essentiel ou plus, avec le rôle dirigeant ou expert-comptable.
- Pour un essai sans risque : l'« Environnement de test » de Pennylane (menu du profil), qui a son
  propre jeton.

## Mise en place pas à pas

1. Dans Pennylane : *Paramètres › Connectivité › Développeurs › Générer un jeton d'API*. Nom
   « Vigie PSA », API V2, droits « Read and write ». Le jeton n'est montré qu'une fois : copiez-le dans
   le coffre de l'entreprise.
2. *Réglages › Intégrations › Pennylane*, panneau « Clés et secrets » : collez le jeton, puis enregistrez
   ([Poser un secret](README.md#poser-un-secret)).
3. *Réglages › Intégrations › Pennylane* : choisissez le taux de TVA des devis, enregistrez.
4. **Tester la connexion** : « Connecté à Pennylane : » suivi du nom de votre société.
5. Activez l'interrupteur.
6. Lancez la synchronisation **Clients**, puis **Devis et factures**.
7. Ouvrez *Clients à rattacher* : les clients déjà présents dans Pennylane sans code client attendent
   ici. Rattachez chacun à sa fiche.

## Vérifier

Ouvrez la fiche d'un client rattaché : le panneau « Facturation » montre ses devis et factures.
Depuis un devis du logiciel, « Devis Pennylane » crée le devis là-bas ; il apparaît dans Pennylane avec
le numéro du devis en référence.

## Au quotidien

- Les clients se rattachent tout seuls par leur **code client** (référence externe dans Pennylane),
  sinon par leur SIREN s'il est unique.
- Un devis accepté ou refusé dans Pennylane met à jour le devis du logiciel.
- Une facture se prépare dans *Facturation* puis part en « Brouillon Pennylane » ou en « Émettre »
  (finalisée et numérotée). Un nouvel essai ne crée pas de doublon.
- Le PDF s'ouvre depuis le logiciel ; il est redemandé à Pennylane à chaque clic.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| « Refus d'accès » au test | jeton expiré ou créé sans « Read and write » |
| Un client n'est pas rattaché | pas de code client en référence externe, et SIREN absent ou partagé : passer par *Clients à rattacher* |
| Les mandats ne remontent pas | le jeton n'a pas la portée des mandats : le journal le note, rien n'est effacé |
| Statut pas à jour | Pennylane n'envoie pas de notification : la lecture se fait toutes les 30 minutes, ou lancez *Devis et factures* |

<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->
## Fiche technique

Écran : *Réglages › Intégrations › Pennylane*. Catégorie : Comptabilité. Éditeur : Pennylane. Site : <https://www.pennylane.com>.

### Réglages à l'écran

| Réglage | Type | Valeur de départ | Précision |
| --- | --- | --- | --- |
| Adresse de l'API | adresse | `https://app.pennylane.com/api/external/v2` | À changer seulement pour un autre point d'accès fourni par Pennylane. |
| Taux de TVA des devis | liste | 20 % | Appliqué à chaque ligne des devis créés depuis une proposition, et taux de départ de la facturation d'un devis accepté. |
| Créer les clients dans Pennylane au besoin | case à cocher | cochée | À l'envoi d'une proposition, crée le client chez Pennylane s'il n'y est pas encore. |

En gras : obligatoire avant d'activer.

### Clés et secrets

| Secret | Variable du serveur | Obligatoire | Précision |
| --- | --- | --- | --- |
| Jeton d'API | `INTEGRATION_PENNYLANE_JETON` | oui | Jeton d'entreprise, droits « Read and write » sur l'API V2. |

À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir [Poser un secret](README.md#poser-un-secret).

### Synchronisations

| Synchronisation | Sens | Fréquence | Ce qu'elle fait |
| --- | --- | --- | --- |
| Clients | vers le PSA | toutes les heures | Lit les clients Pennylane et les rattache aux fiches du PSA par code client (référence externe), sinon par SIREN. |
| Devis et factures | vers le PSA | toutes les 30 minutes | Copie les devis et factures (montants, statuts, reste à payer). Un devis accepté ou refusé dans Pennylane met à jour la proposition du PSA. |
| Mensualités | vers le logiciel | toutes les 6 heures | Prépare les mensualités dues des devis acceptés et les crée dans Pennylane (en brouillon, ou finalisées si l'échéancier le prévoit). |

<!-- fiche:fin -->

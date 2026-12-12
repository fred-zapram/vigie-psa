# Options : modules facultatifs

La dernière étape de l'assistant d'installation. Chaque option ajoute des écrans ; décochée, ils
n'existent pas. Vous pouvez les activer plus tard depuis *Réglages › Installation › Options*.

| Option | Ce qu'elle ajoute | Quand l'activer |
| --- | --- | --- |
| Contrats récurrents | périodicités, engagement, lignes et arrondis par contrat, échéances facturées | vous vendez des contrats au mois ou à l'année ([détail](../contrats-recurrents.md)) |
| Facturation contrôlée par le parc | ne facture que les contrats dont les quantités correspondent au parc remonté par les connecteurs, et alerte sur les écarts | vous facturez au poste ou à l'utilisateur, avec un connecteur de parc actif (Datto, Mosyle, Intune, Jamf) |
| Achats et stock | commandes fournisseurs, réceptions, stock par entrepôt, numéros de série, bons de livraison | vous revendez du matériel |
| Finance Pennylane | trésorerie, factures fournisseurs, mandats de prélèvement, alerte impayés, export comptable | vous utilisez Pennylane et voulez ces vues dans le logiciel ([connecteur Pennylane](../integrations/pennylane.md)) |
| Reprise d'un Dolibarr | commande de reprise des articles, clients, contacts, contrats et parc | vous quittez Dolibarr ([détail](../reprise-dolibarr.md)) |

« Facturation contrôlée par le parc » active aussi « Contrats récurrents ».

## Options imposées par le serveur

Une option déclarée dans la variable `PSA_OPTIONS` du serveur (par exemple
`PSA_OPTIONS=contrats_recurrents,achats_stock`) apparaît cochée et grisée, avec la mention « imposée
par PSA_OPTIONS ». Pour la gérer depuis l'écran, retirez-la de la variable et redémarrez.

## Après avoir coché une option

Les nouveaux écrans apparaissent dans le menu de ceux qui ont le droit sur le module concerné. Pour
« Achats et stock », ouvrez le module aux bonnes personnes dans *Réglages › Droits d'accès*.

# ADR 0034 — Répartition du linéaire : rugosité du modèle, matériau écarté

- **Décision feuille de route :** répartition du linéaire par vitesse, diamètre et rugosité (décision du propriétaire, 26/12/2026)
- **Statut :** Acceptée ; remplace l'ADR 0033
- **Date :** 2026-12-26

## Contexte

L'ADR 0033 lisait le matériau dans la description des conduites et montrait la rugosité quand il manquait. EPANET n'a pas de champ
« matériau », et la plupart des modèles ne le nomment pas : la même figure changeait donc de contenu d'un projet à l'autre.

## Décision

1. La troisième répartition est toujours par rugosité, avec les valeurs du modèle EPANET et le nom du coefficient (Hazen-Williams,
   Darcy-Weisbach en millimètres, Manning). Une barre par valeur, ou des tranches égales au-delà de six valeurs.
2. Le matériau est écarté de cette figure pour le moment. La page « Qualité du modèle » garde son propre relevé des matériaux nommés.
3. Les diamètres suivent toujours les classes de l'ADR 0029.

## Conséquences

- La figure a le même contenu pour tous les projets et ne montre que des données d'EPANET.
- `/network_data` ne renvoie plus `materiau`.

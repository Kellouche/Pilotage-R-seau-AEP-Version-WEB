# ADR 0002 — Multi-tenancy mutualisé dans PostgreSQL

- **Décision feuille de route :** D2
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

Chaque client HydroPilot doit être strictement isolé des autres. Il faut choisir un modèle de tenancy simple à exploiter pour quelques centaines de clients, tout en rendant l'isolement testable sur chaque route et chaque requête.

## Décision

Toutes les organisations partagent une **base PostgreSQL unique**. Chaque table produit porte un `org_id`, avec des clés étrangères et des index composés commençant par `org_id` lorsque pertinent. L'unicité du slug d'un projet est garantie par `(org_id, slug)`.

L'accès passe par une résolution centralisée du projet et des décorateurs d'autorisation. Les tests doivent prouver qu'un utilisateur d'une autre organisation reçoit `404` et qu'un lecteur ne peut pas écrire. La sécurité au niveau des lignes PostgreSQL (**RLS**) pourra être ajoutée ultérieurement comme défense supplémentaire.

## Alternatives écartées

- **Un schéma par organisation :** migrations et exploitation plus complexes.
- **Une base par organisation :** isolement fort, mais coût opérationnel excessif pour le MVP.

## Conséquences

- Le modèle reste simple à sauvegarder, migrer et superviser.
- L'omission d'un filtre `org_id` constitue une anomalie bloquante.
- Les migrations, requêtes, tâches et artefacts doivent conserver le contexte d'organisation.
- L'isolement automatisé des routes et des jobs est un critère obligatoire du jalon de phase 1.

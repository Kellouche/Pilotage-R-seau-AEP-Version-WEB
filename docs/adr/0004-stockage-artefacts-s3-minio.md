# ADR 0004 — Stockage des artefacts via une interface S3

- **Décision feuille de route :** D4
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

Les projets et leurs résultats résident actuellement dans `projects/<id>/`. Ce modèle lie l'application à un disque local et ne convient ni à plusieurs réplicas ni au cloisonnement SaaS. PostgreSQL doit devenir la source de vérité des métadonnées, sans stocker tous les gros fichiers dans la base.

## Décision

Une interface unique **`ArtifactStore`** gère les artefacts avec les opérations `put`, `get`, `delete` et `presigned_url`. Deux implémentations sont prévues :

- **LocalStore** pour le développement et les tests ;
- **S3Store** via `boto3` pour le staging et la production, avec **MinIO** dans l'environnement local conteneurisé.

Les clés sont préfixées par `{org_id}/{project_id}/…`. Les fichiers INP, résultats, exports et rapports utilisent ce stockage ; leurs métadonnées et leur index résident dans PostgreSQL.

## Alternatives écartées

- **Disque partagé monté :** dépendance infrastructurelle et moindre portabilité.
- **Blobs exclusivement dans PostgreSQL :** croissance et sauvegardes moins adaptées aux gros artefacts.

## Conséquences

- Le code web ne doit plus construire directement de chemins sous `projects/`.
- Les téléchargements sensibles doivent vérifier l'autorisation avant de générer une URL pré-signée.
- Les écritures doivent être idempotentes et une réconciliation entre base et stockage sera nécessaire.
- La migration des projets existants sera réalisable en `--dry-run`, puis vérifiée avant suppression de toute source.

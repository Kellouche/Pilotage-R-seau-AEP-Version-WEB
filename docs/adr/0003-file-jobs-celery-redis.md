# ADR 0003 — File de jobs avec Celery et Redis

- **Décision feuille de route :** D3
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

Les simulations s'exécutent actuellement dans des threads du processus Flask. Elles doivent devenir asynchrones afin que le serveur web reste disponible, que plusieurs organisations puissent travailler en parallèle et que les longs calculs soient supervisables.

## Décision

La file de jobs utilise **Celery avec Redis comme broker**. Redis peut également servir de cache. Les simulations, workflows, analyses détaillées, rapports et notifications sont soumis à des workers distincts du processus web.

Chaque job EPANET s'exécute dans un processus worker isolé (`solo` ou `prefork` limité à un). L'état durable est enregistré dans PostgreSQL avec progression, horodatage et erreur. Les retries sont limités aux erreurs transitoires ; les fichiers INP invalides ne sont pas relancés.

## Alternatives écartées

- **RQ + Redis :** plus simple, mais moins complet pour les retries, files et tâches planifiées.
- **File fondée sur PostgreSQL :** viable, mais moins alignée avec les besoins de priorités et de planification retenus.

## Conséquences

- Redis et des workers deviennent des dépendances d'exploitation.
- Le lancement d'une simulation retourne immédiatement un `job_id`.
- Le polling existant est conservé autant que possible pour limiter les changements frontend.
- Les workers doivent utiliser des répertoires temporaires ASCII et des chemins compatibles avec EPANET, puis nettoyer leur espace de travail.
- La concurrence par organisation et les priorités de plan seront appliquées au niveau de la file.

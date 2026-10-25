# ADR 0008 — Périmètre du MVP SaaS et du premier pilote

- **Décision feuille de route :** D8
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

La transformation complète couvre l'authentification, le cloisonnement, le stockage, les jobs, l'exploitation et la facturation. Il faut livrer un premier produit utile sans repousser le pilote derrière des fonctionnalités commerciales non indispensables.

## Décision

Le **MVP SaaS commercialisable en pilote** comprend :

1. la phase 0 — assainissement, configuration et tests ;
2. la phase 1 — authentification, organisations, cloisonnement et persistance PostgreSQL/artefacts ;
3. la phase 2 — simulations asynchrones et scalabilité ;
4. la phase 4 — conteneurisation, CI/CD, observabilité et sauvegardes ;
5. le minimum de phase 3 nécessaire au pilote : inscription, essai manuel et parcours jusqu'au premier rapport.

Le pilote utilise une **facturation B2B sur devis**, sans paiement Stripe en ligne. La phase 3 complète, l'API publique de la phase 5 et les améliorations UX non bloquantes suivent le MVP. Les exigences de sécurité et de conformité nécessaires au lancement restent obligatoires.

## Alternatives écartées

- **Attendre toutes les phases avant le pilote :** délai commercial trop long.
- **Lancer sans industrialisation ni sauvegardes :** risque d'exploitation inacceptable.
- **Réécrire le frontend en SPA ou le moteur métier :** explicitement hors périmètre.

## Critères de succès

- Deux organisations ne peuvent accéder à aucune donnée l'une de l'autre.
- Le processus web ne lance aucune simulation et reste disponible pendant les jobs.
- Un nouvel utilisateur peut s'inscrire, importer un INP et obtenir un rapport.
- L'environnement est déployable, observable, sauvegardé et restaurable.
- Tous les tests, notamment le golden master hydraulique, sont verts.

## Conséquences

- Le MVP vise un pilote maîtrisé plutôt qu'une acquisition entièrement self-service.
- Stripe, les quotas commerciaux complets et l'onboarding automatisé avancé ne bloquent pas ce jalon.
- Toute demande additionnelle devra être évaluée au regard de ce périmètre avant d'être acceptée.

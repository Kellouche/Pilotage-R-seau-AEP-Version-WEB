# ADR 0005 — Hébergement portable sans verrouillage fournisseur

- **Décision feuille de route :** D5
- **Statut :** Acceptée pour l'architecture ; fournisseur à sélectionner avant le déploiement
- **Date :** 2026-10-25

## Contexte

L'hébergement devra répondre aux attentes de souveraineté de clients publics et d'acteurs de l'eau, sans figer prématurément le fournisseur. Le choix commercial dépendra des marchés visés, des coûts et des exigences contractuelles.

## Décision

HydroPilot reste **agnostique vis-à-vis de l'hébergeur**. L'application est conteneurisée et configurable par variables d'environnement, avec PostgreSQL, Redis et une interface S3 standards. Les environnements doivent pouvoir être décrits avec Docker Compose et rester portables vers Kubernetes si nécessaire.

Aucun service propriétaire indispensable n'est introduit pour le fonctionnement cœur. Le choix entre **OVH, Scaleway, AWS, GCP ou un hébergement dédié** est différé à la préparation du staging, avec une décision documentée fondée sur localisation des données, certifications, coût, support et réversibilité.

## Alternatives écartées

- **Adopter immédiatement un fournisseur et ses services managés propriétaires :** risque de verrouillage avant validation du marché.
- **Imposer Kubernetes dès le MVP :** complexité opérationnelle injustifiée.

## Conséquences

- La conteneurisation d'EPANET/epyt devient un prototype prioritaire de la phase 4.
- Des workers Windows restent une solution de repli si la conteneurisation Linux du moteur échoue.
- Le fournisseur n'est pas encore choisi ; cette décision ne vaut donc pas sélection d'un hébergement de production.
- Les sauvegardes et la restauration doivent rester testables indépendamment du fournisseur.

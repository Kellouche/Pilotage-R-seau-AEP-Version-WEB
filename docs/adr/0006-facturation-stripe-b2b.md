# ADR 0006 — Facturation Stripe et paiement sur facture pour les grands comptes

- **Décision feuille de route :** D6
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

La version commerciale doit gérer les abonnements en ligne, tout en acceptant les pratiques des collectivités et clients publics qui peuvent exiger devis, bon de commande et facture. Le MVP pilote doit néanmoins rester réalisable sans intégration de paiement.

## Décision

**Stripe Checkout et Customer Portal** sont retenus pour la facturation self-service de la phase 3. Les webhooks sont traités de manière idempotente et pilotent le cycle d'essai, d'activation, d'impayé et de suspension.

Le plan Entreprise prend également en charge le **paiement sur facture**, avec activation manuelle par l'administration interne. Pour le premier client pilote du MVP, un essai manuel et une facturation B2B classique sur devis suffisent ; Stripe n'est pas un prérequis du jalon MVP technique.

## Alternatives écartées

- **Paddle :** intéressant comme marchand de record, mais moins aligné avec le besoin de combiner self-service et gestion B2B personnalisée.
- **Facturation exclusivement manuelle :** acceptable pour le pilote, insuffisante pour l'autonomie commerciale visée.
- **Paiement en ligne obligatoire dès le MVP :** rejeté pour ne pas retarder le premier pilote.

## Conséquences

- Les secrets et webhooks Stripe seront configurés uniquement par variables d'environnement.
- Les montants et droits effectifs seront déterminés côté serveur, jamais à partir du navigateur.
- La suspension et l'archivage devront préserver les données selon la politique de rétention.
- Les tests devront couvrir les doublons de webhooks, les impayés et le changement de plan.

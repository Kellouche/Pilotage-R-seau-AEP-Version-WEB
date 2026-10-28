# ADR 0006 — Facturation B2B/B2G DZD (Bons de Commande, Proforma) et Paiement en Ligne

- **Décision feuille de route :** D6
- **Statut :** Acceptée (Amendée le 2026-10-27 suite au pivot B2B/B2G Dinars Algériens)
- **Date :** 2026-10-25 (Mise à jour : 2026-10-27)

## Contexte

La commercialisation de la plateforme HydroPilot cible principalement les régies publiques d'eau (ADE, SEAAL, SEOR) et les bureaux d'études hydrauliques (BET). Dans ce contexte sectoriel et géographique (Dinar Algérien - DZD), l'achat de logiciel d'entreprise passe impérativement par des procédures de marchés publics, des factures proforma certifiées et des bons de commande administratifs avec engagement et virement bancaire.

## Décision

1. **Priorité 1 — Circuit B2B/B2G & Marché Public (DZD) :**
   - Émission instantanée de factures proforma PDF réglementaires (TVA 19%, NIF, NIS, RC, RIB bancaire BNA).
   - Dépôt de bon de commande administratif signé/scanné par l'organisation cliente.
   - Validation officielle dans la Console Opérateur SaaS SuperAdmin (`/admin/licenses`) avec génération automatique de clés d'activation sécurisées (`HP-LIC-...`).
   - Notification asynchrone par email avec instructions et clé de licence.
   - Outils d'exploitation du parc abonnés : prolongation d'essai (+14j), surclassement manuel, suspension/réactivation.

2. **Priorité 2 — Self-service par carte bancaire (Différée) :**
   - Stripe Checkout ou passerelle locale CIB/Edahabia pour le paiement autonome instantané par carte, activable dans un second temps sans impacter le déploiement commercial B2B.

## Alternatives écartées

- **Paiement Stripe exclusif :** inadapté aux régies publiques et aux entreprises locales n'ayant pas de carte bancaire internationale pour des abonnements institutionnels en devises.
- **Facturation 100% manuelle sans outil :** rejetée au profit d'un workflow intégré dans la console opérateur (traçabilité, PDF viewer officiel, audits logs).

## Conséquences

- Les montants officiels sont modélisés en Dinar Algérien (DZD).
- Les licences sont matérialisées par des jetons infalsifiables reliés à l'organisation cliente.
- L'administration de plateforme dispose d'un tableau de bord de pilotage du chiffre d'affaires consolidé et des échéances contractuelles.

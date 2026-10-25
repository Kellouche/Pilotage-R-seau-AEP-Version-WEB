# Grille Tarifaire & Définition des Plans — HydroPilot SaaS

> **Version** : 1.0 (Phase 0.5 — cadrage initial)  
> **Date** : Octobre 2026  
> **Cible de mise en œuvre** : Phase 3 (Monétisation & Facturation Stripe)  

---

## 1. Vue d'Ensemble des Niveaux de Service

HydroPilot adopte un modèle d'abonnement SaaS B2B basé sur la valeur métier apportée et la capacité de calcul consommée :

| Critères / Plans | **Découverte (Freemium)** | **Professionnel (Pro)** | **Entreprise (Sur Mesure)** |
|---|---|---|---|
| **Tarif indicatif** | **0 € / mois** | **79 € HT / mois** (ou 790 € / an) | **Sur devis** (dès 490 € HT / mois) |
| **Période d'essai** | Permanente | 14 jours d'essai gratuit | POC dédié avec accompagnement |
| **Public cible** | Découverte, étudiants, indépendants | PME d'ingénierie, exploitants de régies moyennes | Grands délégataires, métropoles, grands bureaux d'études |
| **Organisations incluses** | 1 organisation | 1 organisation | Multi-filiales / Multi-régies |
| **Comptes utilisateurs** | 2 utilisateurs (1 admin, 1 viewer) | 10 utilisateurs (rôles granulaires) | Illimité avec SSO / SAML (option) |
| **Projets actifs simultanés** | 1 projet | Illimité | Illimité |
| **Simulations mensuelles** | 10 simulations | 200 simulations incluses | Volume contractuel sur mesure |
| **Taille max du fichier `.inp`** | 1 Mo (~500 nœuds) | 16 Mo (~20 000 nœuds) | Dédié / Sans limite technique stricte |
| **Rétention des artefacts (S3)** | 30 jours | 12 mois | Durée personnalisable (1 à 10 ans) |
| **Export haute résolution** | Standard (100 DPI) | Haute résolution (300 DPI) | Haute résolution + gabarits sur mesure |
| **Notifications WhatsApp / Email** | Email basique | Email + Alertes WhatsApp | Email + WhatsApp + Webhooks custom |
| **API Publique REST** | — | Accès en lecture (rapports/résultats) | Accès complet (lecture + déclenchement de calculs) |
| **Support & SLA** | Forum / Communauté | Support email prioritaire (< 48h ouvrées) | SLA contractuel garanti (< 4h) + CSM dédié |
| **Mode d'hébergement** | Cloud partagé | Cloud partagé (Union Européenne) | Cloud dédié ou on-premise souverain |

---

## 2. Quotas et Politique d'Usage Raisonnable (Fair-Use)

### 2.1 Calcul et Temps CPU
- Les simulations hydrauliques EPANET s'exécutent en arrière-plan via des files de tâches distribuées (Celery/Redis).
- Chaque calcul sur le plan **Pro** est plafonné à 10 minutes d'exécution continue par simulation (largement suffisant pour 99,5% des réseaux AEP étendus de 24 à 168 heures).
- Sur le plan **Entreprise**, des workers dédiés à haute performance mémoire/CPU sont alloués sans restriction de durée.

### 2.2 Dépassement de Quota
- Les utilisateurs du plan Pro atteignant 80% puis 100% de leur quota de simulations reçoivent une alerte par email.
- Un pack additionnel de calculs (**Recharge 50 simulations : 25 € HT**) est activable en 1 clic dans l'interface de gestion sans interruption de service.

---

## 3. Offre Spécifique Académique et Recherche

Afin de soutenir l'enseignement supérieur et les travaux de recherche doctorale en hydraulique urbaine :
- **Pack Recherche** : Équivalent aux fonctionnalités du plan **Pro**, accordé gratuitement ou à tarif préférentiel (19 € / mois) sur justificatif universitaire valide (adresse institutionnelle, labo de recherche).
- Mention obligatoire de l'outil dans les publications scientifiques issues des travaux.

---

## 4. Intégration Technique de la Facturation (Jalon Phase 3)

1. **Fournisseur de paiement** : Stripe Billing (Abonnements récurrents, facturation SEPA / Carte bancaire B2B).
2. **Facturation conforme** : Émission automatique de factures PDF avec TVA intracommunautaire et mentions légales.
3. **Portail Client Stripe** : Permet au client de mettre à jour son moyen de paiement, télécharger ses factures et changer de plan en autonomie.

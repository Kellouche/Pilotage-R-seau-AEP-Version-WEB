# HydroPilot — Plateforme SaaS de Pilotage et d'Optimisation des Réseaux d'Eau Potable (AEP)

> **Plateforme SaaS Multi-Tenant d'Aide à la Décision Hydraulique, Diagnostic de Performance et Efficacité Énergétique**  
> **Version :** SaaS 2.0 (Application Factory Flask, Worker Asynchrone, Multi-Tenant PostgreSQL, Stockage S3/MinIO, Console Opérateur)  
> **Date :** Octobre 2026

---

## 🎯 Présentation du Projet

**HydroPilot** transforme le pilotage hydraulique traditionnel des réseaux d'Alimentation en Eau Potable (AEP) en une solution SaaS collaborative, moderne et souveraine. Accessible directement depuis un navigateur web sans installation de logiciel lourd, la plateforme permet aux gestionnaires de réseaux, directeurs d'exploitation, régies publiques et bureaux d'études de :

1. **Diagnostiquer** en quelques secondes l'état de pression et de vitesse de service (norme 20 mCE à 70 mCE).
2. **Identifier automatiquement les chemins critiques** et les goulots d'étranglement hydrauliques (pertes de charge majeures par réservoir).
3. **Simuler et comparer des scénarios opérationnels** (modulations de demande, coupures de vannes, défense incendie, réhabilitation de conduites).
4. **Optimiser la facture énergétique** des stations de pompage (effacement tarifaire heures de pointe).
5. **Générer des rapports d'audit exécutifs certifiés** et des planches cartographiques haute résolution (300 DPI).

---

## 🏗️ Architecture Technique SaaS

```
                    ┌──────────────────────────────────────────────┐
                    │          Navigateur Web (HTML5 / JS)         │
                    │   Jinja2 + Composants Responsive + Leaflet   │
                    └──────────────────────┬───────────────────────┘
                                           │ HTTPS
                                  ┌────────▼────────┐
                                  │  Reverse Proxy  │  Nginx / Caddy (SSL & Rate Limit)
                                  └────────┬────────┘
                                           │
                    ┌──────────────────────▼──────────────────────┐
                    │      HydroPilot Web API (Flask Factory)     │  Gunicorn multi-workers
                    │  - Blueprints modulaires (104 endpoints)    │
                    │  - Authentification Argon2id & Sessions     │
                    │  - Isolation stricte multi-tenant (org_id)   │
                    │  - Feature Gating & Quotas Métier           │
                    │  - Console Opérateur SuperAdmin             │
                    └───┬──────────────┬──────────────┬───────────┘
                        │              │              │
             ┌──────────▼───┐   ┌──────▼──────┐   ┌───▼──────────┐
             │  PostgreSQL  │   │    Redis    │   │   S3/MinIO   │
             │  - Tenants   │   │  - Cache    │   │  - Fichiers  │
             │  - Projets   │   │  - Broker   │   │    .INP      │
             │  - Licences  │   └──────┬──────┘   │  - Résultats │
             │  - Jobs      │          │          │  - PDF / CSV │
             └──────────────┘   ┌──────▼──────┐   └──────────────┘
                                │ Worker Async│
                                │ core.worker │  EPANET C Toolkit
                                └─────────────┘
```

---

## 🚀 Démarrage Rapide

### 1. Via Docker Compose (Recommandé en Production / Staging)

Un environnement complet (PostgreSQL 16, Redis 7, MinIO S3, Mailpit SMTP, Serveur Web Gunicorn, Worker Asynchrone) démarre en une commande, une fois ses trois secrets
écrits dans `.env` (jamais dans le dépôt) :

```bash
for nom in SECRET_KEY POSTGRES_PASSWORD MINIO_PASSWORD; do echo "DOCKER_$nom=$(openssl rand -hex 32)" >> .env; done
docker compose up -d
```

La base, la file de calculs, MinIO et Mailpit n'écoutent que sur la machine elle-même : pour les consulter sur un
serveur distant, passer par un tunnel SSH (`ssh -L 9001:127.0.0.1:9001 serveur`).

- **Application Web :** http://localhost:5000
- **Console MinIO :** http://localhost:9001 (`minioadmin` / valeur de `DOCKER_MINIO_PASSWORD`)
- **Webmail de Test (Mailpit) :** http://localhost:8025

### 2. En Environnement Virtuel Local (Développement)

```bash
# Activation de l'environnement virtuel
.venv\Scripts\activate

# Lancement des tests automatisés (318 tests validés)
pytest tests/ --ignore=.kilo

# Lancement du serveur de développement
python app.py
```

---

## 👥 Modèle de Gouvernance & Rôles

1. **Super-Administrateur Plateforme (`is_superadmin = True`)** :
   - Accès exclusif à la Console Opérateur `/admin/*`.
   - Validation des bons de commande administratifs B2B/B2G et génération des clés de licence officielles.
   - Suivi consolidé du parc abonnés (jours restants, prolongations d'essai, bascule de plans).
2. **Direction d'Entreprise / Responsable BET (`owner` / `admin`)** :
   - Gestion de l'équipe locale (`/organization/collaborators`).
   - Téléchargement des devis proforma réglementaires en Dinars Algériens (DZD).
   - Soumission des bons de commande et activation des clés de licence.
3. **Ingénieur d'Études (`engineer`)** :
   - Importation de modèles `.inp` (jusqu'à 1 500 nœuds en essai et BET, illimité en Exploitation).
   - Calculs hydrauliques et génération des planches de schémas directeurs.
4. **Observateur (`viewer`)** :
   - Consultation des résultats en lecture seule.

---

## 📚 Documentation Détaillée

- **Feuille de Route SaaS & Suivi :** [`docs/13_ROADMAP_SAAS.md`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/13_ROADMAP_SAAS.md)
- **Inventaire Exhaustif des Endpoints (104 routes) :** [`docs/09_ENDPOINTS_DOCUMENTATION.md`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/09_ENDPOINTS_DOCUMENTATION.md)
- **Grille Tarifaire & Plans Métier :** [`docs/15_PLANS_TARIFAIRES.md`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/15_PLANS_TARIFAIRES.md)
- **Fiche Produit & Personas :** [`docs/14_FICHE_PRODUIT_CADRAGE.md`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/14_FICHE_PRODUIT_CADRAGE.md)
- **Glossaire & Garantie Scientifique :** [`docs/14_GLOSSAIRE_ET_GARANTIES.md`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/14_GLOSSAIRE_ET_GARANTIES.md)
- **Module « Modèle du réseau » (fiche, cahier des charges, feuille de route) :** [`docs/modele_reseau/`](modele_reseau/01_FICHE.md)
- **Décisions d'Architecture (ADRs) :** [`docs/adr/`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/docs/adr/)

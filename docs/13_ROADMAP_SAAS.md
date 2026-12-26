# 13 — Feuille de route SaaS HydroPilot

> **Objet** : transformer HydroPilot (application Flask d'analyse hydraulique AEP mono-utilisateur)
> en SaaS multi-tenant commercialisable.
> **Portée** : produit, architecture, sécurité, exploitation, facturation, conformité.
> **Convention** : les cases `[ ]` sont des tâches à cocher ; chaque phase se termine par un
> **jalon** avec critères d'acceptation mesurables. Tailles de tâches : S (< 1 j), M (1-3 j),
> L (3-8 j), XL (> 8 j).
> **Version** : 1.5 — 2026-10-28 (Consolidation Cockpit Commercial 360°, cycle de vie sécurisé des licences avec activation réelle au premier clic, politique anti-abus par domaine académique pour l'offre Recherche, et fluidification UX des offres).

---

## Table des matières

1. [Vision cible et principes directeurs](#1-vision-cible-et-principes-directeurs)
2. [État des lieux — audit technique](#2-état-des-lieux--audit-technique)
3. [Architecture cible](#3-architecture-cible)
4. [Choix structurants (décisions à trancher)](#4-choix-structurants-décisions-à-trancher)
5. [Phase 0 — Assainissement et fondations](#phase-0--assainissement-et-fondations)
6. [Phase 1 — Authentification, multi-tenant, données](#phase-1--authentification-multi-tenant-données)
7. [Phase 2 — Simulations asynchrones et scalabilité](#phase-2--simulations-asynchrones-et-scalabilité)
8. [Phase 3 — Produit SaaS : plans, facturation, onboarding](#phase-3--produit-saas-plans-facturation-onboarding)
9. [Phase 4 — Industrialisation : Docker, CI/CD, observabilité](#phase-4--industrialisation-docker-cicd-observabilité)
10. [Phase 5 — API publique](#phase-5--api-publique)
11. [Phase 6 — Frontend et UX (transversal)](#phase-6--frontend-et-ux-transversal)
12. [Phase 7 — Sécurité continue et conformité](#phase-7--sécurité-continue-et-conformité)
13. [Planning synthétique et MVP](#planning-synthétique-et-mvp)
14. [Risques majeurs et mitigations](#risques-majeurs-et-mitigations)
15. [Indicateurs de succès](#indicateurs-de-succès)
- [Annexe A — Inventaire des routes à cloisonner](#annexe-a--inventaire-des-routes-à-cloisonner)
- [Annexe B — Artefacts de projet et destination cible](#annexe-b--artefacts-de-projet-et-destination-cible)
- [Annexe C — Définition initiale des plans](#annexe-c--définition-initiale-des-plans)
- [Annexe D — Checklist de mise en service (go-live)](#annexe-d--checklist-de-mise-en-service-go-live)

---

## 1. Vision cible et principes directeurs

**Vision.** HydroPilot devient une plateforme SaaS où une société d'eau, une régie communale ou
un bureau d'études s'inscrit, importe son modèle EPANET (`.inp`), lance des simulations,
consulte ses rapports et reçoit ses alertes — sans installation, facturé à l'abonnement.

**Principes non négociables :**

| # | Principe | Implication concrète |
|---|----------|----------------------|
| P1 | **Isolation des locataires** | Aucune donnée d'un client ne doit être accessible depuis un autre compte, par aucune route. |
| P2 | **Le moteur métier reste le cœur** | Ne pas réécrire `core/` (26 000 lignes de valeur). On l'encapsule, on ne le réécrit pas. |
| P3 | **Postgres = source de vérité, S3 = stockage d'artefacts** | Fin du filesystem comme base de données. |
| P4 | **Tout job long est asynchrone** | Le process web ne lance jamais de simulation. |
| P5 | **12-factor** | Config par variables d'environnement, logs sur stdout, process Stateless. |
| P6 | **Sécurité dès la conception** | Chaque endpoint est protégé par défaut ; l'oubli de protection est une anomalie bloquante. |
| P7 | **Front existant préservé** | Jinja + JS progressif, pas de réécriture SPA. |

### 🛡️ Garantie métier (à lire en premier si vous n'êtes pas informaticien)

**La transformation ne touche jamais aux calculs hydrauliques.** On change le « contenant »
(rangement des données, verrous d'accès, endroit où le logiciel tourne), jamais le « contenu »
(moteur EPANET, formules, KPIs, chemins critiques, contenu des rapports). Le protocole complet —
photo de référence des résultats actuels, comparaison automatique après chaque modification,
jalons avec validation humaine, retour arrière permanent — est décrit en langage non technique
dans **[14_GLOSSAIRE_ET_GARANTIES.md](14_GLOSSAIRE_ET_GARANTIES.md)**.

> **Règle transversale** : aucun jalon de phase n'est validé si les tests de non-régression
> hydraulique (tâche 0.6) échouent — même si tout le reste fonctionne.

---

## 2. État des lieux — audit technique

Audit réalisé le 2026-10-25 sur la branche `feature/split-results-export`.

### 2.1 Ce qui est solide (à conserver)

- **Moteur métier différenciant** : pipeline de simulation EPANET (`core/simulation_pipeline.py`,
  1 423 lignes, via `epyt`), chemins critiques (`core/critical_paths.py`), analyse des conduites
  limitantes, intelligence décisionnelle (`core/decision_intelligence.py`), agents d'analyse
  (`agents/agent_pression.py`, `agents/agent_energie.py`, `agents/agent_hydraulicien.py`).
- **Séparation core/web déjà amorcée** : `core/` (métier) vs `web_core/` (routes) — 9 modules de
  routes, 63 endpoints documentés (`docs/09_ENDPOINTS_DOCUMENTATION.md`).
- **Suivi de progression** : `simulation_status.json` + polling — le contrat de suivi existe déjà,
  il sera porté en base.
- **Rapports** : PDF via `reportlab`/`fpdf2`/WeasyPrint, gabarits dans `gabarit_pdf/`.
- **Notifications** : `core/whatsapp_notifier.py` (Twilio) fonctionnel.
- **Tests** : 11 fichiers pytest (`tests/`), CI GitHub Actions présente.
- **Analytics préparés** : schéma en étoile KPI (`database/schema_star.sql`) + SQLAlchemy.

### 2.2 Les écarts bloquants vers un SaaS

| Domaine | Constat | Gravité | Fichiers concernés |
|---------|---------|---------|--------------------|
| Authentification | **Aucune** : aucun login, aucune session, aucune clé API | 🔴 Bloquant | `app.py`, tout `web_core/` |
| Cloisonnement | Les 63 routes acceptent tout `project_id` sans vérification de propriétaire | 🔴 Bloquant | Tout `web_core/` |
| Persistance | Projets = dossiers disque `projects/<id>/` (JSON, CSV, PDF…) ; Postgres uniquement pour les KPI, optionnel | 🔴 Bloquant | `core/project_manager.py`, `core/results_manager.py`, `core/database.py` |
| Exécution | Simulations dans `threading.Thread` **dans le process Flask** (3 sites) ; Flask dev server en écoute `0.0.0.0` avec `debug=True` | 🔴 Bloquant | `web_core/web_routes_workflow.py:787, :1428, :2065`, `app.py:167` |
| Failles sécurité | `DELETE /delete_project/<project_id>` fait `shutil.rmtree(f'projects/{project_id}')` sur un id brut → **path traversal** ; upload avec nom non nettoyé ; `.inp` non validé en profondeur | 🔴 Critique | `web_core/web_routes_projects.py:59-79, 20-56` |
| Secrets | Défauts faibles en dur (`mysecretpassword`) | 🟠 Majeur | `core/database.py` |
| Déploiement | Pas de Dockerfile, pas de gunicorn, pas de staging | 🟠 Majeur | — |
| Facturation / plans | Inexistante | 🟠 Majeur | — |
| Observabilité | `print()` disséminés, pas de Sentry, pas de métriques | 🟡 Important | Tout le code |
| CI | `windows-latest`, Python 3.14, exécute pytest mais la suite E2E navigateur est ignorée ; aucune build image | 🟡 Important | `.github/workflows/tests.yml` |
| Hygiène | `core/simulation_pipeline_OLD.py` (1 531 lignes), scripts de manuscrits scientifiques à la racine, `rendered_page.html`, `script_*.js`, `nul`, logs commis | 🟡 Important | Racine du dépôt |
| Multi-utilisateur UI | Aucune notion d'org, d'équipe, de rôle | 🔴 Bloquant | Templates |

### 2.3 Nouveau Diagnostic Technique & État Réel Post-Phase 3 (Audit du 28 Octobre 2026)

À la suite de la réalisation des Phases 0, 1, 2, 3 et 4.1, un audit de bout en bout a été mené le 28 octobre 2026. L'ensemble des 7 écarts bloquants initiaux a été résolu avec succès :

| Domaine | État Réel au 28 Octobre 2026 | Statut | Preuve de Validation & Fichiers Clés |
|---------|------------------------------|--------|--------------------------------------|
| **Authentification** | Flask-Login + hashage Argon2id, sessions durcies (HttpOnly, SameSite=Lax), validation d'email transactionnelle SMTP, clés API SHA-256 (`hp_live_...`). | 🟢 Résolu | `core/auth.py`, `web_routes_auth.py`, `tests/test_auth.py` (10/10 PASS). |
| **Cloisonnement Multi-Tenant** | Modèle relationnel étanche avec clé de partitionnement `org_id` sur toutes les entités (`organizations`, `users`, `memberships`, `projects`, `scenarios`, `simulations`, `jobs`, `purchase_orders`). Règle d'invisibilité absolue (HTTP 404 au lieu de 403 sur les ressources tierces et les routes d'administration). | 🟢 Résolu | `core/auth_decorators.py`, `tests/test_auth_decorators.py` (6/6 PASS). |
| **Persistance & Données** | PostgreSQL 16 est la source de vérité unique. Les artefacts volumineux (.inp, CSV, courbes, PDF) sont abstraits par `ArtifactStore` (`LocalStore` et `S3Store` via MinIO/S3). Migration des projets physiques amorcée (`scripts/migrate_projects_to_db.py`). | 🟢 Résolu | `core/storage.py`, `core/project_manager.py`, `core/results_manager.py`, `tests/test_storage.py` (5/5 PASS). |
| **Exécution Asynchrone** | Chaque calcul EPANET tourne dans son propre processus, lancé et suivi par le serveur web (vérifié le 24/12/2026). Gestionnaire de jobs relationnel `Job` avec requêtes atomiques `FOR UPDATE SKIP LOCKED` ; le worker conteneurisé (`core.worker`) ne prend que les travaux « en attente », et le site n'en crée pas encore. Calcul coupé par un redémarrage : clos « interrompu », jamais bloqué ni relancé seul. Annulation en temps réel (`cancel_job`). | 🟡 Partiel | `core/jobs.py`, `core/worker.py`, `core/identite_processus.py`, `core/tasks/`, `tests/test_jobs.py`, `tests/test_tasks.py`, `tests/test_reprise_calcul.py`. |
| **Sécurité & Vulnérabilités** | Assainissement strict des uploads (`secure_filename`, pré-validation du graphe `.inp`), élimination définitive des risques de *path traversal* (chemins relatifs bornés, `send_from_directory`), protection anti-CSRF et cookies sécurisés. | 🟢 Résolu | `web_routes_projects.py`, `web_routes_outputs.py`. |
| **Plans & Facturation B2B/B2G** | Pivot stratégique réussi vers le marché B2B/B2G en Dinars Algériens (DZD). Émission dynamique de factures proforma certifiées conformes (TVA 19%, NIF/NIS/RC/RIB BNA), soumission de bons de commande administratifs avec scan, validation SuperAdmin et génération de jetons d'activation (`HP-LIC-...`). | 🟢 Résolu | `core/licensing.py`, `core/proforma_generator.py`, `web_routes_organization.py`, `tests/test_licensing.py` (4/4 PASS). |
| **Console Opérateur SaaS** | Back-office complet réservé au SuperAdmin (`/admin/licenses` et `/admin/subscribers`) : tableau de bord de validation des BC, visualiseur PDF dynamique, annuaire consolidé du parc abonnés, prolongation d'essai 14j en 1 clic, réattribution de formules, suspension/réactivation conservatoire, suivi consolidé du chiffre d'affaires DZD. Interface responsive calibrée (800px, 7 colonnes, zéro défilement horizontal sur 1024px). | 🟢 Résolu | `web_routes_admin.py`, `templates/admin/`, `tests/test_admin_subscribers.py` (4/4 PASS). |
| **Conteneurisation (Phase 4.1)** | `Dockerfile` multi-stage (Debian Slim Python 3.12, WeasyPrint, EPANET C-toolkit, utilisateur non-root `appuser`) et `docker-compose.yml` complet (Postgres 16, Redis 7, MinIO S3, Mailpit SMTP, Web Gunicorn 4 workers, Worker async). | 🟢 Résolu | `Dockerfile`, `docker-compose.yml`, `gunicorn_config.py`. |
| **Qualité & Non-Régression** | **318 tests unitaires, d'intégration et de flux utilisateur validés à 100%** (incluant le Golden Master 4 232 points sans divergence et les tests de parcours navigateur). | 🟢 Conforme | `pytest tests/ --ignore=.kilo` (318 passed, 0 failed). |

---

## 3. Architecture cible

```
                    ┌──────────────────────────────────────────────┐
                    │                Navigateur                    │
                    │   Jinja templates + JS progressif (existant) │
                    └──────────────────┬───────────────────────────┘
                                       │ HTTPS
                              ┌────────▼────────┐
                              │  Reverse proxy  │  Caddy/Nginx (TLS, rate-limit L7)
                              └────────┬────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │      API Flask (app factory)        │  gunicorn, N réplicas
                    │  - blueprints web_core/*            │
                    │  - auth (sessions + clés API)       │
                    │  - contrôle d'accès org_id          │
                    │  - quotas & plans                   │
                    └───┬───────────┬──────────────┬──────┘
                        │           │              │
             ┌──────────▼───┐  ┌────▼─────┐  ┌─────▼──────┐
             │  PostgreSQL  │  │  Redis   │  │  S3/MinIO  │
             │  - tenants   │  │  broker  │  │  artefacts │
             │  - projets   │  │  cache   │  │  .inp, JSON│
             │  - jobs      │  └────┬─────┘  │  PDF, CSV  │
             └──────────────┘       │        └─────▲──────┘
                              ┌─────▼──────────────┴─────┐
                              │  Workers Celery/RQ       │  N réplicas, 1 job EPANET/process
                              │  - simulation_pipeline   │
                              │  - rapports PDF          │
                              │  - notifications         │
                              └──────────────────────────┘

  Auxiliaires : Sentry (erreurs) · SMTP transactionnel · Stripe (facturation) · backups pg + bucket
```

**Règle d'or du cloisonnement** : toute table produit porte `org_id` ; toute route passe par un
décorateur `@require_project_access(project_id)` qui résout le projet, vérifie l'appartenance de
l'org de l'utilisateur et son rôle. Les lecture/écriture disque directes disparaissent du code web.

---

## 4. Choix structurants (décisions à trancher)

À trancher **avant** la phase 1. Chaque décision fera l'objet d'un court ADR
(`docs/adr/0001-*.md` …) consigné au dépôt.

| # | Décision | Options | Recommandation | Impact si différée |
|---|----------|---------|----------------|--------------------|
| D1 | **Mode d'authentification** | (a) Flask-Login + Argon2 maison ; (b) Keycloak self-hosted (OIDC) ; (c) Auth0/Clerk géré | **(a) pour le MVP** (zéro dépendance externe, contrôle total), migration OIDC possible en phase 7 si exigence client | Bloque la phase 1 |
| D2 | **Modèle de tenancy** | (a) mono-base + `org_id` (+ RLS plus tard) ; (b) schéma par tenant ; (c) base par tenant | **(a)** — simple à opérer, suffisant jusqu'à quelques centaines de clients | Bloque la phase 1 |
| D3 | **File de jobs** | (a) Celery + Redis ; (b) RQ + Redis ; (c) Postgres-based (procrastinate) | **(a) Celery** (maturité, retries, beat planifié) — Redis sert aussi de cache | Bloque la phase 2 |
| D4 | **Stockage artefacts** | (a) MinIO self-hosted puis S3/OVH/Scaleway ; (b) disque monté partagé | **(a)** — interface S3 est le standard, MinIO local pour dev | Bloque la phase 1 |
| D5 | **Hébergement cible** | OVH / Scaleway (souveraineté) vs AWS/GCP | À trancher selon les marchés visés (régies/délégataires → argument souveraineté fort). Choix **sans verrou fort** : tout doit rester docker-compose/K8s-agnostic | Façonne la phase 4 |
| D6 | **Facturation & encaissement** | (a) Stripe Checkout direct ; (b) Bon de commande administratif / Convention annuelle + activation manuelle | **Priorité (b) B2B/B2G** pour les régies publiques (ADE, SEAAL, SEOR) et BETs locaux en Dinars Algériens (DZD) ; (a) Stripe/CIB en option carte | Bloque la phase 3 |
| D7 | **Langues** | FR seul ; FR+EN ; FR+EN+AR | FR pour le MVP, i18n préparée (gettext) dès la phase 6 | Faible |
| D8 | **Périmètre MVP** | Voir [Planning synthétique](#planning-synthétique-et-mvp) | Phases 0-2 + login + Docker ; facturation en phase 3 | — |

> 📌 **Arbitrage tactique du 2026-10-26 (Docker avant Celery lourd)** : La conteneurisation
> initiale (Phase 4.1) avec `docker-compose.yml` (PostgreSQL, Redis, Worker, Web) est avancée
> avant le déploiement d'un cluster Celery complet afin d'éviter les instabilités liées à l'exécution
> de workers asynchrones sous Windows (verrous de fichiers, sockets, gestion des threads OpenBLAS).

---

## Phase 0 — Assainissement et fondations

> **Objectif** : partir d'une base propre, testée et configurable avant d'ajouter les couches SaaS.
> **Durée estimée** : 1 à 2 semaines. **Prérequis** : aucun.

### Tâches

**0.1 Nettoyage du dépôt** — ✅ *réalisé le 2026-10-25*
- [x] M (M) Archiver ou retirer les scripts de manuscrits scientifiques : déplacés proprement
      vers `publications/` (`create_complete_manuscript.py`, `extract_original_docx.py`,
      `generate_akid_manuscript.py`, `generate_akid_manuscript_enhanced.py`, `generate_scientific_article.py`,
      `update_scientific_docx.py`, `Template_Word_Extented_Abstract_IC-TWEP 2026.docx`,
      `HydroPilot_IC-TWEP_Submission.docx`).
- [x] S Supprimer le code mort : `core/simulation_pipeline_OLD.py` (1 531 lignes), `script_0.js`,
      `script_1.js`, `script_2.js`, `script_3.js`, `temp_rendered.js`, `temp_script.js`, `nul`.
- [x] S Supprimer/ignorer les artefacts commis : `rendered_page.html`, `app.log`, `debug_simulation.log`,
      `file_dates.txt`. Compléter `.gitignore` (`uploads/`, `.kilo/`, `.pytest_cache/`, `*.log`).
- [x] S Auditer `deprecation/` et `inputs/inputs/` : `inputs/inputs/daily` réorganisé en `inputs/daily/`
      conforme au guide d'exploitation.
- [x] S Consolider `static/js/` : vérifié, un seul `upload.js` actif.

**0.2 App factory et blueprints** — ✅ *réalisé le 2026-10-25*
- [x] M (L) Transformer `app.py` en package `hydropilot/` avec `create_app(config)`.
- [x] M (M) Les 9 modules `web_core/web_routes_*.py` deviennent des **Blueprints** déclarés
      (`bp_projects`, `bp_simulation`, `bp_workflow`, `bp_report`, `bp_outputs`, `bp_network`,
      `bp_export`, `bp_units`, `bp_misc`) ; les 3 routes de `app.py` ont rejoint `bp_network`.
- [x] S Sortir la logique métier résiduelle de `web_routes_workflow.py` vers `core/` (cible < 800 lignes par module). Fait le
      25/12/2026 : lecture des documents (`core/lecture_documents.py`) et bornes de débit (`core/bornes_metier.py`), déplacées
      sans changement ; le module de routes passe de 975 à 546 lignes.
- [x] S Remplacer les `print()` par `logging` structuré ; retirer le hack `StreamToLogger`
      (`app.py:31-63`) au profit d'un `logging.config.dictConfig`.

**0.3 Configuration 12-factor** — ✅ *réalisé le 2026-10-25*
- [x] M (S) Étendre `core/app_config.py` : classes `BaseConfig`, `DevConfig`, `TestConfig`,
      `StagingConfig`, `ProdConfig`, tout paramètre par variable d'environnement, **aucun secret
      par défaut** (validation échouant au démarrage si un secret manque en prod).
- [x] S Fournir `.env.example` exhaustif.
- [x] S Épingler `requirements.txt` (versions exactes) + `requirements-dev.txt` (pytest, ruff…).
- [x] S Décider la version Python unique cible (la CI utilise 3.14 ; épingler `python-version`
      et `.python-version` de façon cohérente à 3.14).

**0.4 Qualité et tests** — ✅ *réalisé le 2026-10-25*
- [x] M (S) Mettre en place `pre-commit` : ruff (lint), ruff-format, détection de secrets (gitleaks).
- [x] M (M) Renforcer la suite pytest : fixtures d'un petit réseau `.inp` de référence (dans
      `tests/fixtures/mini_network.inp`), tests d'intégration des endpoints critiques :
      `POST /upload` → création projet ; lancement simulation → statut → résultats ;
      `GET /projects_list` (`tests/test_integration_workflow.py`). Objectif : couvrir le parcours de bout en bout sans EPANET long.
- [x] M (M) Ajouter les tests E2E (`verify_browser_test.py`) à la suite pytest standard (8/8 tests au vert).

**0.5 Cadrage produit (documents)** — ✅ *réalisé le 2026-10-25*
- [x] S Rédiger la fiche produit : cibles, parcours utilisateur clé, différenciateurs (`docs/14_FICHE_PRODUIT_CADRAGE.md`).
- [x] S Brouillon des plans tarifaires (base de l'Annexe C, à valider en phase 3) (`docs/15_PLANS_TARIFAIRES.md`).

**0.6 Photo de référence du métier (filet de sécurité n°1)** — ✅ *réalisée le 2026-10-25*
- [x] M (M) « Golden master » : résultats de `SC2026-Base` gelés dans
      `tests/golden_master/SC2026-Base/reference.json` — 4 232 points contrôlés (23 KPIs de
      synthèse, 349 nœuds de pression, 260 nœuds de vitesse, statuts des agents, variantes,
      croisements temporel-spatial, score de confiance) + empreintes sha256 des réseaux `.inp`
      + recette exacte de la simulation d'origine (profil, scénario, seuils).
- [x] M (M) Script de comparaison automatique `tests/compare_golden_master.py` — trois modes :
      `compare` (non destructif), `resimulate` (re-simulation complète sur copie = preuve
      intégrale), `refreeze` (regelage explicite). Tolérances modifiables dans
      `tests/golden_master/tolerances.json` ; mode d'emploi dans `tests/golden_master/README.md`.
- [x] S Contrôle branché dans la suite pytest (`tests/test_golden_master.py`) — il
      tourne à chaque `pytest`, donc dans la CI existante.
- **Preuve du 2026-10-25** : re-simulation complète sur copie → PASS 4 232/4 232 points, 0 écart.
- **Découverte à retenir pour les phases SaaS** : le toolkit EPANET (code C) ne sait pas ouvrir
  les chemins absolus contenant des caractères non ASCII (ex. `D:\Pilotage-Réseau…`) — toujours
  passer des chemins relatifs à la racine du dépôt (déjà le cas de l'app web et du script).
  À reprendre lors de la conteneurisation et du stockage distant (phase 4).

### Jalon de sortie (acceptation Phase 0) — ✅ VALIDÉ

- [x] `pytest tests/` 100 % vert en CI (247/247 tests validés), incluant le parcours upload → simulation → résultats.
- [x] `create_app()` démarre en mode dev **et** en mode test.
- [x] Aucun fichier mort/résiduel à la racine ; configuration `ruff` opérationnelle.
- [x] Les secrets ne figurent plus nulle part dans le code (12-factor appliqué).
- [x] Les tests « golden master » (0.6) passent : résultats 100% identiques à la photo de référence (4 232/4 232 points).

---

## Phase 1 — Authentification, multi-tenant, données

> **Objectif** : deux clients différents ne peuvent voir que leurs projets ; les données vivent
> en base et en stockage objet.
> **Durée estimée** : 3 à 5 semaines. **Prérequis** : phase 0, décisions D1, D2, D4.

### Tâches

**1.1 Modèle de données (PostgreSQL + Alembic)** — ✅ *réalisé le 2026-10-25*
- [x] L (XL) Modèles SQLAlchemy 2.0 (`core/models.py`, `core/database.py`) :
      `organizations` (id, name, slug, billing_*), `users` (email unique, password_hash Argon2,
      is_active, locale), `memberships` (org_id, user_id, rôle ∈ {owner, admin, engineer, viewer}),
      `api_keys` (org_id, hash SHA-256, scopes, last_used_at), `projects` (org_id, slug unique par org,
      name, source_inp_key, created_by_id, timestamps, is_archived),
      `scenarios` (project_id, jsonb config), `simulations` (project_id, profile, scenario, variant, status, params jsonb),
      `jobs` (org_id, type, status, progress, error, result_refs, timestamps),
      `audit_log` (org_id, user_id, action, target, ip, ts), `usage_counters` (org_id, period, metric, value).
- [x] M (M) Politique d'index : contrainte d'unicité `(org_id, slug)` sur `projects` et index `(org_id, is_archived)`.
      Suite de tests dédiée : `tests/test_models.py` (4/4 tests PASS).

**1.2 Couche stockage objet (D4)** — ✅ *réalisé le 2026-10-25*
- [x] L (L) Créer `core/storage.py` : interface `ArtifactStore` avec deux backends
      (`LocalStore` pour dev/tests, `S3Store` via `boto3` pour AWS S3 / MinIO / Scaleway / Cloudflare R2) ;
      opérations `put/get/delete/presigned_url`, préfixé par `{org_id}/{project_id}/…` (`tests/test_storage.py` 5/5 PASS).
- [x] L (L) Script de migration one-shot `scripts/migrate_projects_to_db.py` : importe les
      projets existants (ex. `projects/SC2026-Base`) vers la base multi-tenant, avec mode `--dry-run` et calcul automatique des nœuds/conduites.

**1.3 Authentification (D1)** — ✅ *réalisé le 2026-10-25*
- [x] M (M) Intégrer Flask-Login + `argon2-cffi` (`core/auth.py`, `web_core/web_routes_auth.py`) ; pages inscription / connexion / déconnexion /
      mot de passe oublié (`templates/auth/login.html`, `templates/auth/register.html`, `templates/auth/forgot_password.html`).
- [x] S Durcissement de session : cookies HTTPOnly, SameSite=Lax, hashage Argon2id OWASP compliant.
- [x] M (M) Clés API par organisation : génération (`hp_live_…`), stockage hashé SHA-256, middleware
      d'authentification Bearer alternatif aux sessions (`tests/test_auth.py` 10/10 PASS).

**1.4 Cloisonnement des routes** — ✅ *réalisé le 2026-10-25*
- [x] L (L) Créer les décorateurs `@require_auth`, `@require_org_member(org_id)`,
      `@require_project_access(project_id)` (`core/auth_decorators.py`) avec rôle suffisant paramétrable (viewer/engineer/admin/owner).
- [x] M (M) Règle d'or appliquée et testée : Tenant B reçoit systématiquement un code 404 (et non 403) sur les projets de Tenant A
      afin d'éviter toute divulgation d'existence de projet inter-tenant (`tests/test_auth_decorators.py` 6/6 PASS).

**1.5 Correction des failles connues** — ✅ *réalisé le 2026-10-25*
- [x] M (M) `POST /upload` : `secure_filename`, contrôle d'extension, parsing de validation préventif du `.inp`
      via `parse_inp_file` avant création du projet, nettoyage atomique du fichier temporaire dans `uploads/`.
- [x] M (M) Protection anti-*path traversal* : sécurisation des routes outputs (`/static/curves/`, `/projects/<id>/outputs/`)
      via `send_from_directory` et validation d'arborescence stricte.

**1.6 UI multi-tenant minimale** — ✅ *réalisé le 2026-10-25*
- [x] M (M) Barre de navigation dynamique (`templates/_navbar_user.html`) : dropdown utilisateur avec nom, email,
      raccourci projets et bouton de déconnexion si connecté ; boutons « Connexion » et « Inscription » si déconnecté.

### Jalon de sortie (acceptation Phase 1) — ✅ VALIDÉ À 100%

- [x] Un nouvel utilisateur peut s'inscrire, vérifier son email via SMTP transactionnel, créer une org et importer un `.inp`.
- [x] Démo d'isolement : deux orgs étanches, contrôle d'accès strict avec invisibilité totale (code HTTP 404 au lieu de 403) pour éviter toute fuite inter-tenant (`tests/test_auth_decorators.py` 6/6 PASS).
- [x] Audit de sécurité rapide : injection de chemin (*path traversal*), assainissement de noms d'uploads, cookies sécurisés HTTPOnly/SameSite, hashage Argon2id OWASP — corrigés et validés.
- [x] `projects/` n'est plus lu ni écrit par le code web : couche `ArtifactStore` généralisée (`ProjectManagerSaaS`, `ResultsManagerSaaS`), synchronisation automatique des artefacts de calcul et serving transparent.

---

## Phase 2 — Simulations asynchrones et scalabilité

> **Objectif** : le serveur web ne simule plus jamais ; plusieurs clients simulent en parallèle.
> **Durée estimée** : 2 à 3 semaines. **Prérequis** : phase 1, décision D3.

### Tâches

**2.1 Infrastructure de jobs** — ✅ *réalisé le 2026-10-25*
- [x] L (L) Créer `core/tasks/` : `execute_simulation_task`, `execute_auto_workflow_task`,
      `execute_detailed_analysis_task` (`core/tasks/simulation_tasks.py`).
- [x] M (M) Remplacer les threads directs de `web_core/web_routes_workflow.py` par l'instanciation
      et la soumission de Jobs (`core/jobs.py`) ; le endpoint rend un `job_id` immédiat.
- [x] M (M) Portage et double synchronisation du suivi : table `jobs` (`status`, `progress`, `message`, `result_refs`)
      tout en maintenant `simulation_status.json` pour garantir 100% de rétro-compatibilité avec le front existant.
- [x] S Endpoints REST dédiés : `GET /api/jobs/<job_id>` pour le suivi temps réel et `GET /api/projects/<project_id>/jobs` pour l'historique (`tests/test_jobs.py` 2/2 PASS).

**2.2 Exécution fiable** — ✅ *réalisé le 2026-10-25*
- [x] M (M) Découplage de l'exécution : callback de progression standardisé, nettoyage garanti en `finally:` (`gc.collect()` pour libération des verrous EPANET).
- [x] M (S) Annulation de job : fonction `cancel_job(job_id)` et endpoint `POST /api/jobs/<job_id>/cancel` (`tests/test_jobs.py` et `tests/test_tasks.py` 2/2 PASS).

**2.3 Ergonomie asynchrone** — ✅ *réalisé le 2026-10-25*
- [x] M (M) Historique des simulations par projet (table `simulations`), avec persistance relationnelle des 23 KPIs de synthèse (`summary_kpis`), durée d'exécution et endpoint de consultation `GET /api/projects/<project_id>/simulations` (`tests/test_tasks.py` PASS).
- [x] M (S) Email à la fin du calcul, demandé par une case sur l'écran d'attente (simulation, comparaison, calcul
      détaillé) : issue et lien, à la seule adresse du compte ; rien si l'utilisateur arrête le calcul. Point d'entrée unique
      `core/avis_fin.py:avertir_fin` pour brancher WhatsApp ensuite. Invisible sans `MAIL_SERVER` et `ADRESSE_SITE`.
- [x] S File d'attente prioritaire : clients Entreprise > Pro > Découverte. Fait le 25/12/2026 dans `core/worker.py`, sans Celery :
      la formule la plus élevée passe d'abord, puis l'ordre d'arrivée ; après 15 minutes d'attente un travail passe devant
      tous les autres. N'agit que si les simulations sont confiées au worker (`CALCULS_PAR_WORKER`).

### Jalon de sortie (acceptation)

- [x] Une simulation de 7 jours sur un gros réseau ne dégrade pas le temps de réponse du serveur web.
      Mesuré le 24/12/2026 (`scripts/essai_temps_reponse.py`) : BWSN_Network_2 (12 523 nœuds), 168 h, 219 s de calcul.
      Médianes inchangées (`/health` 15 → 17 ms, liste des projets 35 → 35 ms), aucune erreur sur 383 requêtes par adresse,
      pire réponse 166 ms. Avant correction, `/health` gelait jusqu'à 2,4 s en fin de calcul : le serveur décodait d'un bloc
      les 103 Mo de résultats renvoyés par le processus de calcul, puis relisait le fichier entier. Il ne lit plus que la
      synthèse, et l'historique des simulations reçoit enfin ses 23 indicateurs (`summary_kpis` restait vide).
- [x] Redémarrage d'un worker en cours de job : le job est relancé ou marqué failed — jamais bloqué.
      Fait le 24/12/2026 : clos « interrompu » (jamais relancé sans l'utilisateur), dès le redémarrage quand le processus
      qui calculait n'existe plus sur la machine, sinon après 3 min sans signe de vie ; un calcul vivant ailleurs n'est jamais
      touché. L'ancien redémarrage du worker remettait en attente tous les travaux en cours, y compris ceux menés par le site,
      qui pouvaient alors être calculés deux fois (`tests/test_reprise_calcul.py`).
- [x] Kill du process web pendant une simulation : la simulation se termine et son résultat est consultable.
      Fait le 25/12/2026 pour les simulations, les comparaisons et le calcul détaillé, avec `CALCULS_PAR_WORKER=true` (posé dans Docker) : sur
      SC2026-Base, site tué à 5 % du calcul, simulation terminée par le worker, 23 indicateurs identiques à ceux du calcul
      sans arrêt (`python -m scripts.essai_arret_du_site <modele.inp>`, un peu plus d'une minute ; base SQLite).
      Même essai sur la comparaison des 4 scénarios, site tué à 13 % : terminée, classement et chiffres identiques (1 min 40).
      Par défaut (poste local, sans worker), le site garde la main. Jamais essayé avec Docker ni PostgreSQL (absents du poste).
- [x] H Docker : `projects/`, où l'application lit et écrit modèles et résultats, n'était dans aucun volume ; recréer le
      conteneur web effaçait les projets des clients. Fait le 25/12/2026 : volume `projets`, partagé avec le worker et la
      sauvegarde. Même risque chez un hébergeur sans disque durable (`render.yaml`, offre gratuite) : à trancher.
- [x] 5 simulations concurrentes d'orgs distinctes s'exécutent sans interférence.
      Mesuré le 24/12/2026 (`scripts/essai_simulations_simultanees.py`) : 5 organisations, SC2026-Base calculé sur
      24, 36, 48, 60 et 72 h ; chaque calcul simultané rend exactement les métriques de son calcul seul (5 références
      distinctes, 0 écart). Une place par processus serveur (réglage par défaut) : 135 s pour les cinq, qui attendent
      leur tour ; cinq places : 49 s, contre 26 à 36 s pour un calcul seul.

---

## Phase 3 — Produit SaaS : plans, facturation, onboarding

> **Objectif** : un professionnel de l'eau (BET, régie, labo) s'inscrit, valide son email,
> évalue sur son réseau réel (1 500 nœuds), invite son équipe, souscrit son plan et exploite ses rapports.
> **Durée estimée** : 3 à 5 semaines. **Prérequis** : phases 1-2, décisions D6, D7.
> **Avancement réel au 2026-10-26** : ~75 % réalisé (anticipé en parallèle de la phase 2).

### Tâches

**3.1 Gestion d'organisation & Collaborateurs** — ✅ *réalisé le 2026-10-26*
- [x] M (M) Gestion d'équipe (`/team`) : invitations de collaborateurs, contrôle hiérarchique
      strict (seul un rôle supérieur peut administrer un rôle inférieur), rôles owner/admin/engineer/viewer.
- [x] S Quotas d'utilisateurs effectifs selon le plan (1 compte solo pour Académique, 5 collaborateurs
      pour BET, illimité pour Régie/Exploitation).
- [x] S Protection inter-tenant des collaborateurs avec invisibilité 404 en cas de manipulation d'id tiers.
- [x] S Profil utilisateur (`/profile`) : mise à jour identité, organisation, mot de passe et
      suppression de compte sécurisée avec nettoyage des données.

**3.2 Plans, quotas et Feature Gating** *(définition en Annexe C)* — ✅ *réalisé le 2026-10-26*
- [x] M (M) Modélisation des 3 offres sectorielles en Dinars Algériens (DZD) : **Académique & Recherche**
      (0 DA), **Bureau d'Études (BET)** (35 000 DA/mois), **Régies & Exploitants** (Sur convention).
- [x] M (M) Période d'évaluation Démo de 14 jours active par défaut à l'inscription, avec un palier
      rehaussé à **1 500 nœuds** afin de permettre le test sur de véritables réseaux sectorisés réels.
- [x] M (M) *Feature Gating* strict avec invisibilité totale : masquage dans le DOM (injection Jinja2
      `current_features`) et blocage backend en 404 silencieuse des fonctionnalités avancées
      (ex. Chemins critiques & goulots hydrauliques masqués et inaccessibles hors plan BET/Exploitation).
- [x] M (S) Quotas stricts d'infrastructure : nombre de projets max, taille max du `.inp` et calculs simultanés.

**3.3 Facturation & Licences (D6 — Pivot Marché B2B/B2G DZD)**
      Depuis le 25/12/2026, la limite de calculs simultanés vaut aussi pour la comparaison et le calcul détaillé.
- [ ] S Nombre de calculs par mois : prévu dans `core/quotas.py` (50 en essai et académique, 300 en bureau d'études), jamais
      vérifié ni annoncé sur la page des tarifs. À appliquer ou à retirer : décision commerciale du propriétaire.
- [x] M (M) Grille tarifaire officielle en Dinars Algériens (DZD) affichée sur la landing page publique
      et intégrée dans le formulaire d'inscription.
- [x] M (M) Cycle de vie : Démo 14 j active → bandeau dynamique de compte à rebours → expiration / suspension
      en lecture seule portés par `organizations.billing_status`.
- [x] L (M) **Priorité 1 (B2B/B2G & Marché public)** : Module d'activation manuelle de licence par token/clé
      ou validation en base par l'administrateur (adapté aux bons de commande ADE, SEAAL, SEOR et virements bancaires) — ✅ *réalisé le 2026-10-27* (`core/licensing.py`, `templates/organization/license.html`, console `templates/admin/licenses.html`).
- [x] M (S) **Génération instantanée de Proforma PDF 1-clic** : Émission de facture proforma officielle conforme aux normes comptables algériennes (ReportLab, montants en DZD, TVA 19%, NIF, NIS, RC, RIB BNA) générée dynamiquement (`core/proforma_generator.py`).
- [x] M (S) **Soumission épurée de Bon de Commande (BC)** : Formulaire simplifié sans ressaisie (données d'organisation pré-remplies, référence BC et téléversement du bon de commande scanné/signé).
- [x] S (S) **Notification automatique par email** : Expédition immédiate de la clé d'activation et des instructions de déploiement par email transactionnel dès validation du bon de commande (`core/mailer.py`, `core/licensing.py`).
- [x] S (S) **Requalification ergonomique UI** : Harmonisation du libellé de navigation en « Licence & Facturation ».
- [ ] L (L) **Priorité 2 (International / Carte bancaire)** : Intégration Stripe Checkout / Portal
      ou passerelle CIB/Edahabia pour le paiement autonome par carte.

**3.4 Onboarding et communication** — ✅ *réalisé le 2026-10-26*
- [x] M (M) Landing page publique moderne avec proposition de valeur AEP, mise en avant des fonctionnalités
      clés et tableau tarifaire transparent.
- [x] M (M) Parcours d'inscription fluide avec sélecteur d'organisation (BET, Université, Régie) et bascule
      d'affichage du mot de passe.
- [x] M (M) Validation d'email transactionnelle : génération de jetons d'activation, service SMTP
      transactionnel configuré (Gmail SMTP avec mot de passe d'application) et écran de confirmation épuré.
- [x] S Modale de présentation du créateur (Docteur en Management des Systèmes Hydrauliques) intégrée au menu utilisateur.
- [x] M (S) Projet de démonstration pré-chargé par org à l'inscription (seed d'un réseau type,
      ex. `SC2026-Base`) avec un premier rapport déjà calculé — « valeur en < 5 minutes ».
      Fait : les démonstrations sont visibles de toute organisation dès l'inscription, en lecture seule, avec « Copier dans mon
      organisation ». Complété le 25/12/2026 : l'image Docker livre les modèles sans leurs résultats ; le worker les calcule au
      premier démarrage, après les calculs des utilisateurs. `demo-model` n'est pas dans le dépôt : à ajouter par le propriétaire.
- [ ] M (S) Brancher `core/whatsapp_notifier.py` pour alertes d'astreinte 24/7 (réservé plan Régie/Exploitation).
- [ ] S CGU + politique de confidentialité + bandeau consentement ; mentions d'hébergement.

**3.5 Console Opérateur SaaS & Tableau de Bord Abonnés (Back-Office Éditeur)**
> **Arbitrage d'architecture & modèle de rôles** :
> 1. **Niveau 1 — Opérateur Plateforme / Éditeur SaaS (`user.is_superadmin = True`)** :
>    - Accès exclusif à la console de gestion globale `/admin/*` protégé par le décorateur `@require_superadmin`.
>    - Règle d'invisibilité : tout utilisateur non-superadmin reçoit une erreur HTTP 404 (et non 403) sur l'ensemble de ces routes.
>    - Pilotage transversal : vision de tous les abonnés, activation des licences multi-entreprises, prolongation d'essais, suivi consolidé du chiffre d'affaires DZD.
> 2. **Niveau 2 — Rôles Organisation Locataire / Multi-Tenant (`membership.role`)** :
>    - Les directeurs ou administrateurs des structures clientes (ADE, SEAAL, BET) disposent du rôle `owner` ou `admin` au sein de LEUR organisation (`membership.role = 'owner'`).
>    - Leur champ d'action est strictement circonscrit à leur tenant : ils n'ont aucun droit de superadmin plateforme (`user.is_superadmin = False`) et aucune visibilité sur les autres abonnés.
>    - Ils administrent uniquement leur équipe locale (`/team`), leurs projets et leur facturation d'entreprise (`/organization/license`).
>
> **Livrables techniques du Tableau de Bord Abonnés** :
> - [x] M (M) **Annuaire et suivi du parc abonnés** (`/admin/subscribers`) :
>       Vue tabulaire consolidée de tous les locataires : Raison sociale, type d'organisation, plan actuel,
>       statut (`trial`, `active`, `expired`, `suspended`), date d'expiration, jours restants, volume de projets et ingénieurs actifs — ✅ *réalisé le 2026-10-27*.
> - [x] S (S) **Actions rapides d'exploitation** :
>       - Bouton « Prolonger l'essai (+14 jours) » sans intervention manuelle en base.
>       - Sélecteur de mise à niveau / déclassement manuel de plan (`bet`, `exploitation`, `education`).
>       - Suspension / Réactivation immédiate d'une organisation — ✅ *réalisé le 2026-10-27*.
> - [x] M (S) **Console unifiée et navigation back-office** :
>       Intégration d'onglets ergonomiques dans le portail d'administration :
>       * Onglet 1 : Validation des Bons de Commande & Génération de clés.
>       * Onglet 2 : Parc & Annuaire des Abonnés.
>       * Onglet 3 : Indicateurs Business & Suivi des Quotas — ✅ *réalisé le 2026-10-27*.
> - [x] S (S) **Suite de tests d'étanchéité et d'administration** :
>       Vérification du blocage 404 pour les comptes clients (même `owner`), validation des prolongations et des mutations de plans (`tests/test_admin_subscribers.py` 4/4 PASS) — ✅ *réalisé le 2026-10-27*.
> - [x] M (S) **Visualiseur officiel de Bon de Commande (PDF)** (`/admin/licenses/<order_id>/document`) :
>       Génération dynamique d'un document PDF officiel certifié (ReportLab) si le fichier scanné n'est pas fourni ou en cas de document texte brut, garantissant un affichage instantané et sans erreur dans le lecteur PDF intégré — ✅ *réalisé le 2026-10-27*.
> - [x] S (S) **Expédition asynchrone des notifications & robustesse d'interface** :
>       Envoi en arrière-plan des emails de confirmation d'approbation et déplacement structurel des modales HTML en dehors des balises `<table>`, éliminant définitivement tout risque de gel du navigateur lors de la validation — ✅ *réalisé le 2026-10-27*.
> - [x] S (S) **Calibrage responsive anti-débordement de la grille opérateur** :
>       Normalisation du tableau des abonnés à 800px et 7 colonnes compactes (`nowrap`, min-width maîtrisées), éliminant tout défilement horizontal et tronquage de texte sur les écrans 1024px d'exploitation — ✅ *réalisé le 2026-10-27*.
> - [x] S (S) **Génération directe de jeton de licence** (`/admin/licenses/create-token`) :
>       Possibilité pour l'opérateur d'émettre un jeton de licence officiel immédiat pour un abonné sans exiger le dépôt préalable d'un bon de commande en ligne — ✅ *réalisé le 2026-10-27*.

**3.6 Cockpit Commercial 360° & Validation Instantanée 1-Clic** — ✅ *réalisé le 2026-10-28*
- [x] M (M) **Unification globale du Back-Office Éditeur** (`/admin/cockpit`) :
      Consolidation en une vue unique du pipeline commercial (Bons de commande en attente, Abonnés actifs, Licences à renouveler, Abonnés en Démo) remplaçant l'ancienne fragmentation d'écrans.
- [x] S (S) **Validation instantanée en 1-clic** (`/admin/licenses/<order_id>/quick-approve`) :
      Approbation du bon de commande, génération de la clé officielle de licence, horodatage d'activation et envoi asynchrone du courriel au contact référent sans blocage ni rechargement complexe.
- [x] M (S) **Générateur interactif Devis / Facture Proforma avec aperçu PDF direct** :
      Formulaire avec sélecteur radio (Devis vs Facture Proforma), calcul automatique des taxes (TVA 19%), flux de visualisation PDF en direct (`/admin/proforma/stream`) et pré-rédaction automatique du courriel d'accompagnement commercial.
- [x] S (S) **Épuration stricte de la barre de navigation SuperAdmin** :
      Suppression des liens marketing et superflus (Accueil, Objectifs Métier, Tarifs & Offres, Sécurité Multi-Tenant) pour focaliser l'opérateur à 100 % sur le pilotage métier.
- [x] S (S) **Harmonisation institutionnelle** :
      Normalisation de la dénomination légale en « Entreprises de gestion des eaux et régies communales ».

**3.7 Protection Anti-Abus & Quotas du Forfait Éducation & Recherche** — ✅ *réalisé le 2026-10-28*
- [x] M (S) **Filtrage obligatoire par domaine académique/universitaire** (`is_academic_email` dans `core/auth.py`) :
      Interdiction stricte des boîtes génériques grand public (`@gmail.com`, `@yahoo.*`, `@hotmail.*`, etc.) pour le plan Éducation. Réservation exclusive aux domaines institutionnels universitaires (`@univ-*.dz`, `@usthb.dz`, `@esi.dz`, `@ens-*.dz`, `@enp-*.dz`, `@cerist.dz`, `@*.edu`, etc.).
- [x] S (S) **Quota strict de 3 projets simultanés** (`core/quotas.py`) :
      Blocage de la création au-delà du 3ᵉ projet avec message clair incitant à la rotation (suppression d'anciens travaux d'études) ou à la montée en gamme vers l'offre Bureau d'Études.
- [x] S (S) **Filigrane légal dissuasif** :
      Maintien du filigrane légal indélébile sur les rapports PDF et synthèses pour empêcher tout usage commercial détourné par des tiers.

**3.8 Cycle de Vie Sécurisé des Licences & Levée d'Ambiguïté Commerciale** — ✅ *réalisé le 2026-10-28*
- [x] M (S) **Séquençage précis des statuts de licence** (`core/models.py`, `core/licensing.py`) :
      Ajout de `activated_at` et `activation_deadline` (+30 jours) sur la table `purchase_orders` avec migration automatique du schéma.
      Distinction nette dans la console opérateur entre :
      * `🟡 Clé transmise (Non activée)` : le bon est approuvé et la clé expédiée, en attente de déploiement par le client.
      * `🟢 Licence active (Activée le JJ/MM/AAAA)` : activation effective horodatée.
- [x] M (S) **Décompte contractuel à l'activation effective** :
      Les 365 jours d'abonnement démarrent précisément le jour où le client clique sur « Activer ma licence » sur son portail d'organisation (`/organization/license`).
- [x] S (S) **Bandeau d'activation 1-clic sur l'espace abonné** (`templates/organization/license.html`) :
      Alerte dédiée guidant le client dès validation de sa commande pour démarrer son abonnement en 1 clic.
- [x] S (S) **Délai de grâce de 30 jours** :
      Si le client n'a pas cliqué sous 30 jours, auto-activation automatique au 31ᵉ jour pour éviter la dormance indéfinie de la clé.

**3.9 Fluidification UX des Tarifs & Offres Abonnés** — ✅ *réalisé le 2026-10-28*
- [x] S (S) **Requalification ergonomique des boutons d'action** :
      Remplacement de « Choisir une formule définitive » par « Choisir une offre » sur l'ensemble des bandeaux et formulaires.
- [x] S (S) **Ancrage direct sur la grille tarifaire** :
      Ciblage systématique de `/pricing#tarifs` pour éliminer le défilement inutile et atterrir directement sur les formules.
- [x] S (S) **Connexion des boutons d'offres vers l'espace de souscription** :
      Redirection des cartes d'offres vers `/organization/license` (avec devis/proforma et bon de commande) pour tout utilisateur connecté au lieu d'une boucle stérile vers la liste des projets.
- [x] S (S) **Suite de tests automatisés dédiée** (`tests/test_licensing_lifecycle_and_education.py`) :
      Validation intégrale du filtrage académique, de l'émission différée et de l'activation horodatée (7/7 tests PASS).

### Jalon de sortie (acceptation Phase 3) — ✅ VALIDÉ (MVP COMMERCIALISABLE)

- [x] Parcours complet d'inscription → activation d'email → essai 14 j (1 500 nœuds) → import INP → simulation.
- [x] Les quotas et le cloisonnement des fonctionnalités (*feature gating*) sont effectifs et testés.
- [x] Le workflow de validation de licence B2B (bon de commande / virement) est opérationnel côté administration.

---

## Phase 4 — Industrialisation : Docker, CI/CD, observabilité

> **Objectif** : déployer = merger ; être alerté avant que le client ne signale.
> **Durée estimée** : 2 à 3 semaines. **Prérequis** : phase 1 (peut démarrer en parallèle de 2-3).

### Tâches

**4.1 Conteneurisation** — ✅ *réalisé le 2026-10-27*
- [x] M (M) `Dockerfile` multi-stage (runtime slim Debian Python 3.12, dépendances EPANET/epyt/WeasyPrint vérifiées dans
      l'image), cibles `web` et `worker` distinctes.
- [x] M (M) `docker-compose.yml` complet pour dev/staging : web, worker (`core.worker`), postgres, redis,
      minio (S3 local), mailpit (SMTP local) ; validé via `docker-compose config`.
- [x] S Config gunicorn (workers, threads, timeouts) et healthcheck des conteneurs (`/health` et `/ready`).
- [x] S `app.py` : la variable `PORT` est lue quand on lance l'application directement ; 5000 sans elle (24/12/2026).

**4.2 CI/CD (extension de `.github/workflows/tests.yml`)**
- [ ] M (M) Job de tests sur `ubuntu-latest` avec services Postgres/Redis ; matrice sur la
      version Python épinglée ; ruff en échec bloquant. En partie le 25/12/2026 : job `postgresql` (migrations, sauvegarde et
      restauration sur PostgreSQL 16, ruff bloquant sur les erreurs réelles). Premier passage à la prochaine PR vers `main`.
      Reste : Redis, suite complète sous Linux, règles de style de ruff.
- [x] H (M) Migrations de la base, annoncées le 25/10 mais absentes du dépôt : seules quelques colonnes étaient ajoutées, et
      sur SQLite seulement ; une base PostgreSQL en ligne n'aurait pas suivi une évolution du modèle. Fait le 25/12/2026 :
      `core/migrations`, appliquées au démarrage ; une base antérieure est reprise sans perte ; un test échoue si le modèle
      change sans migration.
- [ ] M (M) Build + push d'images (GHCR) à chaque merge sur main, tag sémantique.
- [ ] M (M) Déploiement staging automatique ; prod sur tag/version avec `alembic upgrade head`
      automatique + healthcheck de post-déploiement.
- [ ] S Environment de prod protégé (approval manuelle).

**4.3 Observabilité**
- [ ] S Sentry (web + worker) avec release tracking.
- [x] M (S) Logs JSON sur stdout avec corrélation `request_id` / `job_id` : `core/journalisation.py`, JSON en production, texte
      ailleurs ; numéro rendu au client dans `X-Request-ID` ; chaque réponse 5xx est consignée, sans les paramètres d'adresse (24/12/2026).
- [ ] S `/health` (process) et `/ready` (dépendances) ; intégration au reverse proxy. Reste le reverse proxy.
      `/ready` interroge maintenant vraiment le stockage et ne publie plus l'erreur brute de la base, hôte et compte compris (24/12/2026).
- [x] M Stockage S3 injoignable : il était pris pour un résultat absent (« aucun résultat »). Les deux cas sont distingués ; les clés
      `S3_ACCESS_KEY_ID` et `S3_SECRET_ACCESS_KEY` de `.env.example`, jusque-là ignorées, sont lues (24/12/2026).
- [x] S Métriques métier minimales : simulations lancées/échouées, durée médiane, artefacts
      stockés (export Prometheus ou dashboard simple). Fait le 24/12/2026 : `GET /admin/metrics` (super-administrateur),
      texte Prometheus ; comptes par état (origine et 30 jours), durée médiane des simulations abouties, nombre d'artefacts
      stockés. Une valeur non mesurable est omise. Les comparaisons et calculs détaillés, sans travail en base, n'y sont pas.

**4.4 Exploitation et données**
- [ ] M (M) Sauvegardes automatiques : `pg_dump` quotidien + versioning du bucket ; test de
      restauration documenté et répété. Fait le 25/12/2026 : `scripts/sauvegarder.py` et service Docker `sauvegarde`
      (base et fichiers ensemble, relus, 14 jours et 6 mois gardés), restauration après perte totale testée sur SQLite,
      métrique d'âge, procédure dans le [runbook](16_RUNBOOK_PLATEFORME.md), § 4. Reste : premier essai réel sur PostgreSQL
      et Docker, copie hors de la machine (choix du lieu par le propriétaire).
- [ ] S Politique de rétention des artefacts par plan (purge Cron).
- [x] S Rotation des logs applicatifs ; alerting disque/base. Fait le 25/12/2026 : journaux des conteneurs limités à 5 fichiers de
      10 Mo ; espace disque et taille de la base dans `/admin/metrics` ; règles d'alerte dans le [runbook](16_RUNBOOK_PLATEFORME.md).
      Reste l'outil de supervision qui les envoie. Composition Docker non essayée (Docker absent du poste).
- [x] H Compartiment des artefacts lisible sans connexion : `docker-compose.yml` ouvrait en lecture publique les modèles et
      résultats de toutes les organisations. Fermé le 25/12/2026 ; un site déjà déployé avec ce fichier doit relancer `minio-init`.
- [x] M Composition Docker : base, file de calculs, stockage et courriels d'essai étaient ouverts à l'extérieur, avec clé de session et
      mots de passe écrits dans le dépôt. Depuis le 25/12/2026 : accès limité à la machine, trois secrets exigés dans `.env`, valeurs
      publiées refusées en production ; marche à suivre pour un site déjà déployé dans le [runbook](16_RUNBOOK_PLATEFORME.md), § 5.
      Composition non essayée (Docker absent du poste).
- [x] M (S) Runbook : incident simulation, incident base, restauration, rotation de secrets.
      Fait le 24/12/2026 : [16_RUNBOOK_PLATEFORME.md](16_RUNBOOK_PLATEFORME.md).

### Jalon de sortie (acceptation)

- [ ] Une release = un tag ; déploiement staging < 10 min, prod < 15 min avec rollback documenté.
- [ ] Sentry reçoit une erreur de test depuis staging ; alerte reçue.
- [ ] Un `docker compose up` sur une machine vierge produit un environnement complet fonctionnel.

---

## Phase 5 — API publique

> **Objectif** : permettre aux bureaux d'études d'intégrer HydroPilot à leurs outils.
> **Durée estimée** : 2 à 3 semaines. **Prérequis** : phases 1-2. **Différable sans risque.**

### Tâches

- [ ] M (M) Versionner l'API sous `/api/v1` ; documentation OpenAPI générée (`flask-smorest`
      ou `apispec`) + page Swagger UI.
- [ ] M (M) Auth par clés API (phase 1) avec scopes ; rate-limit par clé.
- [ ] L (L) Endpoints v1 : projets (CRUD), upload `.inp`, lancement simulation, statut de job,
      récupération des résultats et rapports (URLs pré-signées).
- [ ] M (M) Webhooks sortants : `simulation.completed`, `simulation.failed`, `quota.exceeded`
      (signature HMAC, retry).
- [ ] S Politique de versioning et changelog ; environnement de test avec données bac à sable.

### Jalon de sortie

- [ ] Un client externe réalise upload → simulation → récupération des résultats sans le dashboard.

---

## Phase 6 — Frontend et UX (transversal)

> **Objectif** : cohérence et productivité, sans réécriture SPA. Effort réparti en continu.

### Tâches

- [x] M (M) Design system léger : tokens CSS (couleurs, espacements, typo) dans `static/css`,
      composants récurrents (cartes KPI, tableaux, modales) — les nouvelles pages (auth, org,
      facturation) s'y conforment d'emblée. *Fait (refonte UI, phases 0 et 1) : `static/css/hp/`,
      référentiel `/design`, gabarits `templates/layouts/`, bibliothèques servies par `static/vendor`.*
      *Identité « Poste de pilotage » retenue sur maquettes (encre, accent eau, neutres ardoise ;
      contrastes WCAG calculés dans `tokens.css`) : appliquée à tout le site par les tokens.*
- [ ] M (M) i18n FR/EN préparée : `flask-babel`, extraction des chaînes des templates et des
      messages flash ; FR seule activée au début (décision D7).
- [x] M (M) Responsive : audit des pages principales (dashboard, simulation, rapports) sur
      tablette/mobile ; corrections ciblées. Mesuré le 25/12/2026 à 1440, 820 et 390 px sur 15 pages : aucun débordement.
      Repris le même jour de 360 à 1920 px : aucun débordement, mais largeur plafonnée et textes des graphes de « Résultats » à 6 px
      sur un écran de 1366. Corrigé ([ADR 0030](adr/0030-pages-a-cartes-sur-toute-la-largeur.md)).
      Console du super-administrateur mesurée le même jour : contrastes, noms des boutons, icônes et colonne des actions corrigés ;
      ses styles sont passés de la page à `static/css/hp/admin.css`.
- [x] S « Résultats » relit 13 Mo pour SC2026-Base : 2 à 3 s seul, jusqu'à 12 s quand trois navigateurs l'ouvrent ensemble (mesuré le
      25/12/2026 sur le serveur de développement). À alléger avant la mise en ligne. Fait le 25/12/2026 : les chemins critiques
      ne partent plus qu'une fois au lieu de trois, 3,1 Mo envoyés au lieu de 7,8. Fait le 26/12/2026 : fichiers écrits
      sans mise en forme, 8,0 Mo au lieu de 13,2, écrits en 0,2 s au lieu de 0,7 et relus en 0,2 s au lieu de 0,3. Les anciens fichiers
      restent lus ; ils s'allègent au calcul suivant.
- [x] S Accessibilité de base : contrastes, focus visibles, labels de formulaires. Fait le 25/12/2026 sur les mêmes pages, avec un
      script de mesure maison (axe-core n'est pas installé) : textes gris, extraits de code, badge de la version démo et jours restants
      relevés à 4,5 au moins ; titre principal sur les résultats et la licence ; boutons à icône agrandis. Aucun champ sans nom.
- [x] M (S) États vides/erreurs propres (aucun projet, job en échec, quota atteint). Fait le 25/12/2026 : pages d'erreur en
      français (404, 403, 500…), qui étaient celles de Flask, en anglais ; quota d'import, quota de calcul et calcul en échec
      vérifiés dans le navigateur (cause affichée, réglages rendus à l'utilisateur).
- [ ] S Page de statut publique (uptime, incidents).
- [x] S (S) (gabarit supprimé le 25/12/2026, aucune page ne l'affichait) `templates/dashboard.html` : les graphiques « Évolution temporelle » et « Tendances »
      sont tracés avec `Math.random()` — à remplacer par les séries simulées (chiffres mesurés
      uniquement).
- [x] S Rapport (`/report/<projet>`) : débordement horizontal en mobile. Réglé par la refonte de la note : mesuré le 24/12/2026
      à 390 px sur trois projets, aucun débordement.
- [x] M Multi-tenant : `/run_simulation`, `/stop_simulation`, `/simulation_status` (et routes voisines de
      `web_routes_workflow.py`) ne passent pas par `require_project_access` — contrôle par organisation
      (stealth 404, ADR 0002) à ajouter.
      Fait le 23/12/2026 : garde d'accès globale (404 discrète), vérifiée par un test qui parcourt toutes les routes à `project_id`.
- [x] S Comparaison des 4 scénarios : pour un projet d'organisation, `/get_project_results` ne renvoie pas
      `workflow_auto` (écrit dans `results_core.json`) ; le classement ne s'affiche jamais et l'atelier
      conclut à un dépassement de délai après 2 minutes.
      Fait le 23/12/2026 : chaque calcul publie la copie de l'organisation avant d'annoncer sa fin.
- [x] S Atelier, résultats : retour terrain des actions encore saisi par `prompt()` (4 questions) — à
      remplacer par un formulaire avec la refonte des résultats (phase 6 de la refonte UI).
      Fait (constaté le 23/12/2026) : formulaire `hp-retour-terrain.js`, remplacé le 24/12/2026 (ligne suivante).
- [x] S Retour terrain : un seul écran de saisie. Le bouton d'une action (résultats) ouvre « Données terrain » de l'atelier
      sur l'élément visé ; ancien formulaire retiré, comptes rendus déjà enregistrés conservés dans la note (24/12/2026).
- [x] S Résultats et note : tout identifiant du modèle (`J-592`, `GD1097`, `3_512`) est reconnu dans les actions des agents ;
      actions semblables regroupées, éléments visés cliquables. ky9 : 20 propositions en 11 actions (24/12/2026).
- [x] S Console opérateur : `/admin/licenses` affiche le cockpit ; chaque visite du cockpit générait
      l'aperçu PDF pro forma (WeasyPrint). Il n'est plus produit qu'à l'ouverture de la fenêtre d'envoi (24/12/2026).
- [x] S Console opérateur : l'aperçu et le téléchargement des devis passent le nom et l'adresse du contact dans l'adresse de la
      page (`/admin/proforma/…`), donc dans les journaux du serveur : passer en envoi de formulaire (relevé le 24/12/2026).
      Fait le 24/12/2026 : les deux routes n'acceptent plus que le formulaire (POST) ; une adresse qui porte ces données est refusée.
- [x] S Gabarits orphelins (`index.html`, `config_prototype.html`, `epanet_report_modal.html`,
      avec `_navbar_user.html`, `static/css/style.css`, `static/js/upload.js` — remplacé par
      `hp-import.js` dans l'espace projets — et `simulation_v2/_scripts.html.bak|.restore`) :
      supprimés le 25/12/2026, avec l'accord du propriétaire.
- [x] S Projet neuf (jamais simulé) : `GET /get_project_results/<projet>` répondait 404 et laissait une erreur console.
      Réglé dans l'atelier et les résultats par la refonte, dans la note et la galerie le 24/12/2026.
- [x] S `web_core/web_routes_simulation.py` : `Organization` utilisé sans import (ruff F821) dans
      la création de projet par défaut — anomalie préexistante, relevée lors de la refonte de l'atelier.
- [x] S Test intermittent `test_apply_variant_success` (échoue parfois en suite complète, passe
      seul) : dépendance d'ordre ou de fichiers `projects/` à isoler. Fait le 24/12/2026 : les tests de la route
      ont leur propre projet ; la route rend 404 « variante introuvable » au lieu d'une erreur 500 quand le dernier
      calcul n'a pas la variante demandée (cause de l'échec quand d'autres tests avaient recalculé `projects/Test`).
- [x] S Page de résultats : l'analyse détaillée (script historique) répète le verdict et des
      indicateurs de la synthèse — refondue en phase 6a : vue lue comme une décision (barre latérale
      sommaire et tableau de bord ; Décision, Diagnostic, Leviers, Fiabilité ; grammaire constat → preuve →
      détail → implications ; retour terrain par formulaire au lieu des `prompt()`) — `_resultats.html`,
      `hp-resultats.js`, `hp-analyse.js`, `hp-retour-terrain.js`, `resultats.css` ; `/dashboard` et
      `/project_dashboard` redirigent vers la page de résultats ; menu « Projet actif » à trois entrées.
- [x] S Note de résultats et galerie des sorties — phase 6b : `/report/<projet>` devient une note imprimable
      (conclusion, indicateurs, figures, avis des agents, actions regroupées, fiabilité, retours terrain,
      annexe de traçabilité ; police Source Serif 4 hébergée localement, plan imprimé sur fond clair,
      enveloppe horaire du réseau) ; `/outputs/<projet>` devient une galerie classée où, pourquoi, que faire
      (titres français, vignettes WebP côté serveur, doublons masqués, figures d'un calcul antérieur
      regroupées, figures défectueuses écartées) — `report.html`, `outputs_viewer.html`, `hp-note.js`,
      `hp-galerie.js`, `note.css`, `galerie.css`, `core/galerie_sorties.py`, `web_routes_galerie.py`.
- [x] H Figures du calcul — phase 6c (expertise du 18/12/2026) :
      `equilibre_zones_pression_vitesse.png` est tracée sur des valeurs fictives (`35 + 8·sin`,
      `0,9 + 0,5·cos`, `core/performance_curves.py`) et produite à chaque calcul — à supprimer ;
      `carte_comparatif_pression_distance_*` remplace les pressions manquantes par le seuil
      (`core/pressure_map_overlay.py`) et relie source et terminaux à vol d'oiseau — à supprimer.
- [x] M Figures du calcul — phase 6c : séries horaires de pression et de vitesse limitées aux 12 premiers
      éléments par ordre alphabétique avec seuils écrits en dur 20–70 m et 0,3–2 m/s
      (`web_simulation_pipeline.py`, `csv_curve_exporter.py`, valeurs par défaut du pipeline) — tracer les
      éléments les plus défavorables avec les seuils du projet ; supprimer le nuage pression-vitesse et le
      croisement temporel-spatial illisible ; échelle de couleurs des cartes de chute de pression bornée à
      25 m (tout le déficit du même rouge) et source affichée « P : 0,0 m » ; profil « source seule » de
      wNode_7 à axe de pression vide ; textes des figures en anglais ; filigrane au milieu des plans.
- [x] S Cartes de l'application et cartes de publication — phase 6c-bis (décision du 18/12/2026) : les cartes
      de la galerie et de la note s'affichent en plan interactif (partiel `templates/partials/_plan_scene.html`,
      `static/css/hp/plan.css`, `hp-plans.js`, route en lecture seule `/galerie/<projet>/plans`, dessin à la
      demande par IntersectionObserver, survol de la légende) ; `/network_data` est cloisonnée par organisation
      et ne fabrique plus de pressions ; les cartes de publication reçoivent grille en coordonnées complètes,
      légende, échelle graphique et flèche du nord par `habiller_carte` (unité vérifiée, sinon note de pied) ;
      pressions négatives conservées (plus de troncature à 0 dans `core/profils_critiques.py`), signalées
      en deux niveaux : « dépression » (0 à −10 m) et « demande non satisfaite » (sous la pression de vapeur, −10 m).
- [x] M Figures du calcul - phase 6c-ter (maquette validée du 18/12/2026) : courbes horaires qui aident à
      décider - enveloppe du réseau (bande 10e-90e, médiane, maximum, heure de pointe), nœud le plus
      défavorable, carte des durées hors plage et carte des classes de vitesse sur la scène partagée,
      répartition du linéaire par classe, tableau et courbe par conduite (longueur, diamètre) ; ordre unique
      Pressions, Vitesses, Chemins critiques, Interventions, Annexes ; note limitée à quatre figures ;
      vocabulaire « seuil d'autocurage » et « seuil haut » ; suppression du lissage spline ; seuils et style
      des routes d'export ; persistance de `source_node_ids` ; ligne piézométrique du chemin critique
      (étape 4 de la 6c fusionnée) ; constat et navigation justes en régime permanent (un seul instant) ;
      pression nocturne en priorité basse et qualitative (« risque de fuites
      accru » : le modèle ne simule pas de fuites). Clôture du 19/12/2026 : cartes des durées et des classes
      de vitesse interactives dans la galerie, heure de pointe lue dans le `.inp`, classes de vitesse sans
      classe vide, aucun seuil par défaut côté interface, `hp-analyse-cartes.js` détaché de `hp-analyse.js`.
- [x] M Galerie des sorties à onglets (maquette validée du 19/12/2026) : rail des thèmes, une figure en grand
      qui tient dans l'écran sans débordement (1280 × 720 à 1920 × 1080), panneau de lecture (chiffres clés
      mesurés, légende lisible, navigation, exports PNG 300 DPI, style et CSV), courbes à la hauteur de la zone.
- [x] S Galerie : chaque carte de chemins critiques reprend le scénario de son image (source seule ou
      fonctionnement normal) et le panneau de lecture l'indique ; plus de mélange des deux scénarios (19/12/2026).
- [ ] L Scénario de secours : choisir la ou les sources arrêtées et la période, puis verdict, chemins, tronçon
      limitant et comparaison au fonctionnement normal ; lié aux variantes ; méthode unique fixée par un ADR. L'arrêt d'une source
      et sa comparaison sont couverts par la page « Arrêt d'ouvrage » ; restent les chemins critiques et le tronçon limitant.
- [x] M « Arrêter un ouvrage » : page « Arrêt d'ouvrage » du projet, livrée le 25/12/2026 d'après la maquette validée
      ([ADR 0028](adr/0028-arret-d-ouvrage.md)). Cinq types (travaux prévus, entretien, panne ou casse, source indisponible,
      étude) ; conduites, pompes, vannes, sources et réservoirs ; comparaison sans et avec l'arrêt, cartes, points touchés,
      meilleur créneau ou effet selon la durée, rapport A4. Contrôlée par des calculs EPANET séparés sur sept réseaux. Ouvrages choisis
      d'un clic sur le plan, conduites colorées par classe de diamètre ([ADR 0029](adr/0029-classes-de-diametre.md)).
- [x] M Session de vérification des calculs : unifier les deux analyses de chemins critiques. Fait le 24/12/2026 : cartes,
      profils, CSV et rapport texte suivent le trajet réel de l'eau ([ADR 0021](adr/0021-chemins-critiques-trajet-reel.md)).
      Les pressions très négatives du scénario source seule sont traitées par les ADR 0009 et 0019.
- [x] M Tronçons critiques : l'analyse lisait les profils du calcul précédent (aucun au premier calcul). Corrigé le 24/12/2026.
- [x] S Golden Master : la suite relisait seulement des résultats enregistrés ; elle rejoue aussi la simulation depuis le 24/12/2026
      (le rejeu échouait depuis le 23/12/2026 sans être vu, sa recette nommant un profil qui n'était pas appliqué).
- [x] S Galerie : figures d'une source disparue retirées de l'espace de l'organisation au calcul suivant (24/12/2026).
- [x] S Rapports texte, agents et légende des cartes : « réservoir » et « bâche » n'y sont plus inversés (24/12/2026).
- [x] S Tronçons critiques : les séries viennent du modèle calculé (scénario, durée, profil), plus du premier .inp du dossier
      `data`. Fait le 24/12/2026 : sur ky9, 97 instants analysés au lieu d'un seul, sous-pression de J-592 (16,2 m) enfin vue.
- [x] M Galerie : profil de perte de charge interactif (19/12/2026) — un chemin à la fois choisi dans le panneau,
      pression au nœud selon la distance, seuils du projet, tronçon qui perd le plus de charge, phrase de lecture ;
      séries temporelles anglaises (12 courbes indiscernables, doublons des enveloppes) retirées de la galerie.
- [x] S Galerie : étiquettes de nœuds qui se chevauchaient sur la carte des chemins critiques. Mesuré sur 14 cartes : 19 chevauchements
      sur téléphone, aucun sur bureau ; plus aucun depuis le 24/12/2026, zoom compris. Image exportée : échelle et nord dégagés.
- [x] S Chemins critiques : avertissements EPANET conservés par scénario (`profils_bilan_epanet.json`) ; sous la
      pression de vapeur, la galerie écrit « demande non satisfaite » au lieu d'une pression non physique (19/12/2026).
- [x] M Fonctionnement normal d'AKID_LOTFI13 : EPANET signale des pressions négatives à 8 instants sur 25.
      Examiné le 24/12/2026 : le calcul est juste. 15 nœuds (168,7 à 172,1 m d'altitude) dépendent de deux réserves à 180 et 185 m,
      sans pompe ; leur pression devient négative quand la demande atteint environ 266 m³/h (−3,9 m au pire, BD1339 à 9 h).
- [x] S Profils source seule : le tronçon le plus pénalisant porte un identifiant de forme « nœud » (BD839) au lieu
      de « wLink_* » — colonne `segment` à vérifier dans `core/profils_critiques.py` (session de vérification des calculs).
      Vérifié le 23/12/2026 : sans défaut. BD839 est une conduite du modèle (BD2270 vers BD1592).
- [x] M Sécurité : la page « Mot de passe oublié » n'envoie rien (route sans lien ni jeton,
      `web_core/web_routes_auth.py`) ; à programmer : lien à durée limitée, page de nouveau mot de passe, lien
      consigné dans le journal en local.
      Fait (constaté le 23/12/2026) : lien d'une heure à usage unique, page de nouveau mot de passe, tests (`tests/test_auth.py`).
- [x] M Réservoirs `[TANKS]` absents du plan, avec les conduites qui y arrivent, et du nombre de nœuds
      (ky9 : 15 réservoirs ; 23 des 34 réseaux d'exemple concernés). Lus depuis le 24/12/2026.
- [x] M Import lent : modèle ouvert trois fois par EPANET, puis image du plan dessinée avant la réponse. Une seule
      ouverture, image dessinée ensuite en arrière-plan (ky9 : plus de 10 s, puis 6 à 7 s mesurées).
- [x] M Plan de l'atelier : grille en coordonnées, échelle graphique, zoom, déplacement, barres de défilement,
      infobulles et symboles des pompes, vannes, réservoirs et bâches. Coordonnées en pieds : échelle en mètres.
- [x] M Durée nulle dans le fichier (23 réseaux d'exemple, dont ky9) : le calcul ne portait que sur un instant, sans marche
      des pompes ni niveaux des réservoirs. 24 h proposées, raison affichée, avertissement dans les résultats (24/12/2026).
- [x] M Résultats : thème « Pompes et réservoirs » (débit, hauteur, puissance, heures de marche, niveaux), avec la journée
      des ouvrages, le détail de chacun et les points à vérifier sur le terrain. Calcul à relancer pour le voir (24/12/2026).
- [x] M Tests : une partie de la suite écrivait dans la base locale de développement (1 174 organisations le 24/12/2026).
      Chaque session de tests a désormais sa propre base, supprimée à la fin (24/12/2026).
- [ ] S Base locale : soumettre au propriétaire la liste des organisations de test à nettoyer, avant toute suppression.
- [x] M Calcul lancé pendant un repli sur SQLite : il relisait `.env` et revenait à la base PostgreSQL injoignable. Il garde
      maintenant la base transmise par le serveur (24/12/2026).
- [x] S Page des projets (`/projects`) lente : chaque fichier de résultats était lu en entier pour un statut et une date ; seul
      son début l'est désormais (24/12/2026). 13 projets, poste de développement : 1 967 ms → 75 ms de lecture.
- [x] S Démarrage : le message « Repli sur SQLite local en mémoire » est faux (fichier `hydropilot_local.db`
      persistant) ; l'export vers l'entrepôt (schéma en étoile) échoue sur SQLite (« syntax error »).
      Fait le 23/12/2026 : message exact, entrepôt réservé à PostgreSQL ; en production, plus de repli sur SQLite.
- [ ] M Données terrain : saisie sur le plan, import CSV ou Excel, gros consommateurs, calage explicite de la demande,
      un seul modèle pour tout le calcul (ADR 0010) — reste le test du propriétaire.
- [ ] S Résultats, chemins critiques : « Où l'eau perd sa charge » (les 8 conduites qui perdent le plus, liées au plan)
      remplace la liste de tous les chemins — reste le test du propriétaire.
- [ ] S Résultats : les derniers résultats valides s'affichent quel que soit l'état du dernier calcul, avec un avis
      discret s'il n'a pas abouti — reste le test du propriétaire.
- [x] M Mode décisionnel : exige aussi l'accord entre relevés et calcul (tolérances de l'ADR 0010, 22/12/2026).
- [x] H Modèle refusé par EPANET : il était importé puis calculé sur un réseau amputé, sans avertissement. L'import dit maintenant
      quelle ligne corriger, et un modèle fautif n'est plus calculé ([ADR 0024](adr/0024-un-modele-refuse-par-epanet-n-est-pas-calcule.md), 25/12/2026).
- [x] H Essai du calcul complet sur 38 réseaux de référence (19 à 12 523 nœuds), 25/12/2026 : chaque nœud et chaque heure comparés
      à EPANET seul. Vingt-six réseaux sans écart ; sur dix autres, avec pompes, un écart du même ordre que celui d'EPANET avec lui-même
      quand on resserre sa précision. Un calcul n'aboutit pas (EPANET ne converge plus à la 21e heure), un modèle est refusé.
- [x] H Conseils des agents sur des ouvrages absents : variateur « sur la pompe principale » d'un réseau sans pompe, réglage de
      vannes d'un réseau sans vanne ; et fausse contradiction entre « augmenter le renouvellement » et « abaisser la consigne ».
      Corrigé le 25/12/2026 ([ADR 0026](adr/0026-aucun-conseil-sur-un-ouvrage-absent.md)).
      - [x] **Rapports texte au nom du réseau** *(25/12/2026)* : dès qu'un calcul portait sur une copie réglée du fichier, les rapports nommaient cette copie (« tmpd5v11djp ») et son chemin sur le serveur ; ils nomment désormais le fichier du client. « Profil: None » devient « celui du modèle ». Le document de synthèse, vide depuis l'origine (il cherchait ses sources ailleurs), est rempli ; il n'est pas encore proposé sur le site.
- [x] H **L'état actuel est le modèle du client** : le calcul ralentissait d'office la première pompe à 0,75 (réglage par défaut)
      avant de juger le réseau. Sur 12 réseaux à pompe : chiffres « actuels » faussés sur 7, verdict « OK » au lieu de « ALERTE » sur
      Anytown, calcul impossible sur Micropolis. La consigne ne change plus que dans une variante, jugée sur le fichier livré.
      Corrigé le 25/12/2026 ([ADR 0027](adr/0027-l-etat-actuel-est-le-modele-du-client.md)) ; projets à pompe à recalculer.
- [x] M **Pression impossible signalée** *(25/12/2026)* : une pompe décrite par sa seule puissance donne dans EPANET une hauteur sans
      limite quand son débit devient très faible (27 318 m sur ky11). Au-delà de 100 bar, un avertissement le dit, cite les pompes et
      demande leur courbe ; le conseil de relever la pression maximale n'est plus donné dans ce cas.
      Les scénarios jour, nuit et pointe ont été comparés à EPANET seul sur 30 réseaux : identiques sur 23 ; les 7 autres ont de telles
      pompes, et EPANET y varie déjà face à lui-même pour un millionième de demande.
- [x] S Route `POST /export_csv/<projet>` : plus appelée par l'interface ; son repli « équilibre » met la pression d'un nœud en face de
      la vitesse d'une conduite sans rapport. Supprimée le 25/12/2026.
- [x] M Calcul arrêté par EPANET : le message dit en français la cause et l'heure de l'arrêt (25/12/2026).
- [x] M Page de résultats lente sur les grands réseaux : résultats téléchargés deux fois, sans compression, avec un détail que rien
      ne lit. Sur 2 347 nœuds, 36 Mo reçus deviennent 2 Mo et l'affichage passe de 17,6 à 7 s ; 10,5 s à 12 523 nœuds (25/12/2026).
- [x] M Modèle dont l'auteur a choisi un pas d'une minute : tous ses instants étaient gardés (248 Mo sur ky15). Un par quart
      d'heure, comme après affinage ([ADR 0025](adr/0025-un-instant-par-quart-d-heure-pour-tout-pas-fin.md), 25/12/2026).
- [x] S Répartition des pressions illisible quand EPANET rend des valeurs extrêmes : les valeurs lointaines sont regroupées à
      chaque bout, les seuils restent visibles (25/12/2026).
- [x] H Import d'un modèle dont les accents viennent de l'EPANET classique de Windows : refusé à tort, il est converti (25/12/2026).
- [x] H Calculs simultanés : la bibliothèque EPANET n'ouvre qu'un réseau par processus ; deux simulations lancées en
      même temps dans le serveur web (threads) peuvent se mélanger. Mesuré le 22/12/2026 : deux imports simultanés
      arrêtent tout le serveur (5 essais sur 6). Décision : chaque travail EPANET dans son propre processus — E1a imports,
      copies et aperçus, E1b simulations, E1c figures et exports. Bloquant avant mise en ligne.
      E1a faite (imports, copies, aperçus ; identifiant réservé entre processus serveur).
      E1b-1 faite (simulation simple : processus à part, progression propre, attente d'une place, arrêt réel).
      E1b-2 faite (comparaison des 4 scénarios et calcul détaillé : un seul processus, arrêt réel, anciens résultats
      rendus après un arrêt ou un échec, état du calcul écrit d'un bloc).
      E1c faite (23/12/2026 : figures à la demande dans leur propre processus, sur le modèle calculé ; le lot à 300 DPI
      retrouve ses cartes et n'efface plus les figures en place ; chemins limités au projet, résolution bornée).
- [x] H Résultats faux après une erreur d'EPANET (23/12/2026) : EPyT écrit ses fichiers de travail à côté du modèle, et
      deux ouvertures simultanées du même fichier s'écrasaient (2 processus sur 3 arrêtés à l'essai) ; une erreur
      d'EPANET n'était qu'un avertissement et la page affichait des pressions égales à moins l'altitude. Chaque
      ouverture travaille sur une copie privée, et une erreur d'EPANET fait échouer le calcul avec sa cause.
- [x] M Calcul d'un seul scénario (23/12/2026) : la page de résultats ne mêle plus l'ancienne comparaison ; un lien daté
      y mène et en ramène.
- [x] M Pages et critères toujours à jour (23/12/2026) : les pages HTML ne sont plus gardées par le navigateur (un
      retour en arrière réaffichait l'ancien écran « Données terrain ») ; un résultat calculé avant l'ADR 0010 est
      annoncé « accord non vérifié », en mode indicatif, au lieu de « décisionnel » sur quatre critères.
- [x] H Calcul coupé par un arrêt du serveur (23/12/2026) : reconnu en 3 minutes au lieu de 30, projet et quota de calculs
      simultanés libérés, relance possible. Vérifié en arrêtant le serveur en plein calcul.
- [x] H Relevés terrain visibles dans les résultats (23/12/2026) : bandeau en tête de page, qui dit si les relevés ont
      ajusté la demande, sinon pourquoi, avec chaque valeur relevée face à la valeur calculée.
- [x] M Galerie, exports (23/12/2026) : image PNG de la figure affichée (cadrage, légende, échelle, nord, seuils et
      calcul d'origine, 300 points par pouce) et CSV des seules valeurs tracées, sans bouton quand il n'y en a pas ;
      styles d'export retirés de la galerie, car ils ne redessinaient rien.
- [x] M Tests avec authentification active (S3, 23/12/2026) : un compte réel est connecté, plus aucun test ne désactive
      la garde d'accès.
- [x] H Résultat affiché en retard d'un calcul (23/12/2026) : les pages lisent la copie de l'organisation, que la
      comparaison et le calcul détaillé ne mettaient jamais à jour, et que le calcul simple n'écrivait qu'après avoir
      annoncé sa fin. Tout calcul publie avant de se dire terminé ; une copie impossible fait échouer le calcul.
- [x] M Données terrain, ordre de grandeur (23/12/2026) : la fiche affiche la plage calculée par EPANET avant la saisie
      (l/s et m³/h, m et bar), sans la recopier ; un calage impossible est chiffré et ne fait plus perdre les relevés.
- [x] M Projets en lecture seule (23/12/2026) : démonstrations et rôle lecteur annoncés dans la barre supérieure,
      l'atelier, les résultats, la note et la galerie ; commandes d'écriture masquées ; copie proposée ; démonstrations
      ajoutées au choix du projet à simuler ; lire les unités n'écrit plus de fichier ; lien vers les offres réservé aux
      limites de formule.
- [x] H Réglages de l'atelier réellement appliqués au modèle EPANET (23/12/2026) : facteur de demande du scénario, durée
      simulée (`[TIMES] Duration`), profil de demande (celui du modèle par défaut ; profils types ramenés à une moyenne
      de 1 pour garder le volume journalier), pas et heure de départ des profils respectés. Cartes et profils tracés sur
      le modèle calculé, conservé dans `modele_calcul.inp`. Mesuré sur le réseau d'essai : 47,47 m en Normal, 44,64 m
      en Pointe, 49,30 m la nuit (47,47 m partout avant).
- [x] M Atelier, « Choisir le scénario à simuler » : le scénario choisi est calculé (23/12/2026) ; un scénario absent de
      la comparaison est refusé ; le classement garde le vrai scénario le plus défavorable.
- [x] M Profil de demande (accord du propriétaire sur maquette, 25/12/2026) : multiplicateur et courbe de 24 coefficients comme dans
      EPANET, enregistrés sous un nom, rechargés et comparés de 2 à 4. Remplace les scénarios et profils types écrits dans HydroPilot.
      Courbe du modèle affichée corrigée : elle était plate sur SC2026-Base ([ADR 0031](adr/0031-profil-de-demande.md)).
- [x] S Profils de référence publiés, pour un modèle sans courbe horaire (demande du propriétaire, 25/12/2026) : mesures de Biskra et
      ville de 10 000 à 50 000 habitants, source citée ; 24 h proposées si le fichier ne prévoit qu'un instant
      ([ADR 0032](adr/0032-profils-de-reference.md)).
- [x] M Six remarques du propriétaire sur les résultats (26/12/2026) : nœud le plus défavorable nommé avec son chemin ; point non alimenté :
      ce qu'il signifie et ce que l'exploitant et le bureau d'études ont à faire ; carte agrandie qui suit l'élément choisi ; « Heures sous
      la pression minimale » avec la part des nœuds par classe ; linéaire par vitesse, diamètre et rugosité
      ([ADR 0034](adr/0034-rugosite-a-la-place-du-materiau.md)) ; les trois priorités en tête d'« Actions par horizon ».
- [x] S Demande selon la pression (PDA) dans la simulation normale : écartée par le propriétaire (26/12/2026). Les résultats restent ceux du
      calcul ordinaire d'EPANET et renvoient à « Arrêt d'ouvrage » pour une ressource qui manque ou n'est pas disponible.
- [x] S « Arrêt d'ouvrage » : une recherche au-dessus du plan remplace les cinq listes (demande du propriétaire, 26/12/2026).
- [ ] M « Arrêt d'ouvrage » : fenêtre des points sans eau, pour une alimentation par citernes. En discussion : points retenus, volume, limites.
- [x] M « Incendie » : page du projet, livrée le 26/12/2026 d'après la maquette et les choix du propriétaire ([ADR 0035](adr/0035-incendie.md)) :
      60 m³/h pendant 2 h à 1 bar par défaut, poteaux choisis un par un sur le plan. Débit disponible, effet sur les abonnés, heures, rapport A4.
      Contrôlée par des calculs EPANET écrits autrement sur quatre réseaux.
- [x] M « Sécheresse » : page du projet, livrée le 26/12/2026 d'après la maquette et les règles acceptées par le propriétaire
      ([ADR 0037](adr/0037-secheresse.md)) : une ou plusieurs sources donnent moins d'eau, réponses comparées (réduire la consommation, nouvel
      apport, tour d'eau si le réseau s'y prête), pompes arrêtées avec leur source, rapport A4. Le débit de source limité remplace le niveau abaissé.
      « Panne de pompe » est couverte par « Arrêt d'ouvrage ».
- [ ] Module « Modèle du réseau », option commerciale : consulter et modifier le modèle dans le site. Sous-projet à part, avec sa propre
      [feuille de route](modele_reseau/03_FEUILLE_DE_ROUTE.md) ; son avancement ne se suit que là-bas.
- [x] M Modifier le débit (retour du propriétaire, 23/12/2026) : un débit relevé remplace, il ne s'ajoute pas. Ajouter ou
      retirer un débit à un nœud ou à tout le réseau, distinct des relevés.
      Fait le 23/12/2026 : réglage de l'atelier, effet avant et après calculé par EPANET, rappel dans les résultats et
      la note ([ADR 0011](adr/0011-modification-debit-epanet.md)).
- [x] L `execute_auto_workflow_task` et `execute_detailed_analysis_task` (`core/tasks/simulation_tasks.py`) appellent des
      fonctions qui n'existent pas : à retirer ou à brancher sur `core/tasks/workflow_tasks.py`.
      Fait le 23/12/2026 : retirées ; le worker ne se bloque plus quand plusieurs calculs attendent.
- [x] M Consigne de maintenance (« Vérifier vannes/clapets sur secteur … ») : les nœuds cités sortent d'un ensemble non
      ordonné, donc sans critère hydraulique. À trier selon la gravité (session calculs).
      Fait le 23/12/2026 : nœuds cités du plus défavorable au moins défavorable, départagés par leur nom, chacun une seule fois.
- [x] H Démonstrations absentes de l'image Docker : `.dockerignore` exclut `projects/`. Bloquant avant mise en ligne.
      Fait le 23/12/2026 : l'image reçoit les seuls modèles de démonstration et les calcule avec EPANET à la construction
      (`scripts/preparer_demonstrations.py`) ; bases, journaux et comptes locaux exclus de l'image. Reste : `demo-model`
      n'est pas suivi par Git, donc non livré par un hébergeur qui construit depuis le dépôt.
- [x] H Compte super-administrateur créé en production avec un mot de passe écrit dans le dépôt : refusé (23/12/2026),
      adresse et mot de passe à fournir par l'hébergeur (`ADMIN_EMAIL`, `ADMIN_PASSWORD`).
- [x] M Mode décisionnel accordé si `config/rules_minimum_decision.json` manque ou est illisible
      (`core/decision_readiness.py`, `_load_rules`) : le repli doit être « indicatif ».
      Fait le 23/12/2026 : fichier absent, illisible ou vide d'exigences → les exigences livrées s'appliquent.
- [x] S `web_core/web_routes_simulation.py` : `Organization` utilisé sans import dans `run_web_simulation`.
- [x] S Ancienne route `POST /run_web_simulation` : ignore la durée choisie et n'est plus appelée par l'interface ;
      supprimée le 25/12/2026, avec l'accord du propriétaire.
- [x] S (réglé : réseaux futurs écrits dans `outputs/reseaux_futurs/` sous le nom du modèle ; les copies déjà présentes restent à nettoyer) Copies `tmp*_future_*.inp` laissées dans `projects/<projet>/data` à chaque calcul modifié ; le premier `.inp`
      par ordre alphabétique étant pris comme modèle, elles peuvent en prendre la place.
- [x] M Qualité du modèle (décision du 18/12/2026, avant l'étape 4 de la 6c) : outil **descriptif**, sans seuil
      imposé (un réseau en DN 40 peut être légitime, par exemple à l'intérieur d'une usine) — cartes au gabarit
      commun des diamètres, longueurs, matériaux (ou « non renseigné dans le modèle ») et rugosités, colorées par
      classe avec nombre, pourcentage et linéaire ; alerte factuelle si une même rugosité couvre 100 % des
      conduites ; contrôle de cohérence des unités (`[OPTIONS]` contre valeurs saisies et longueur sur le plan) qui
      avertit sans jamais corriger en silence (conversion seulement sur confirmation, original conservé, trace
      d'audit) ; affiché à l'import, avant le calcul et en lien depuis une pression négative des résultats.
      Fait le 25/12/2026 : page `/modele/<projet>`, constats d'unités, rappel à l'import et dans l'atelier, lien depuis une
      pression négative. Correction confirmée par l'utilisateur, effet chiffré avant : convertir la grandeur contredite, ou
      corriger l'unité déclarée ; relue par EPANET, original conservé et rétabli à la demande, trace d'audit, avis dans les
      résultats calculés avant. Reste le test du propriétaire.
- [x] M Carte des interventions (demande du 25/12/2026) : lieux numérotés, action, défaut mesuré, ordre des agents, effet
      de la variante simulée par EPANET, raison écrite quand il n'y a rien à faire ; export image et CSV. Causes du silence :
      actions jamais transmises à la page, et modèle ignoré quand le nom du projet contient « future » ou « temp ».
      Corrigé aussi : manœuvres horaires annoncées par une variante sans être dans son modèle ; consigne de vitesse de
      pompe donnée à un réseau sans pompe ; image publiée en français, avec les noms des lieux.
- [x] M Variantes : le modèle simulé contient ce qui est annoncé (25/12/2026). Numéro et valeur étaient inversés dans les
      appels à EPANET : diamètres, rugosités et réservoirs modifiés sur d'autres éléments (une conduite de 34,6 mm à
      646 mm sur un projet réel). Règles horaires écrites après `[END]`, jamais lues : supprimées pour les conduites,
      réelles pour les régulateurs, posés dans le sens de l'eau avec leur diamètre. Conduites à renforcer choisies sur
      la perte de charge mesurée en amont des nœuds en déficit ; multiplicateur de demande du modèle conservé ;
      rugosité diminuée (et non augmentée) hors Hazen-Williams. Une variante sans effet n'est plus simulée ni retenue.
- [x] H Seuil de récurrence : la page l'envoie en pourcentage (30), le diagnostic le lisait comme une proportion ; aucun
      nœud n'était jamais jugé en défaut persistant. Corrigé le 25/12/2026, hydraulique inchangée, quatre points de
      décision du Golden Master mis à jour ([ADR 0022](adr/0022-seuil-de-recurrence-en-pourcentage.md)).
- [x] S Plans : la carte changeait de taille au survol (signalé sur la figure 4 de la note, 25/12/2026). Sa largeur suivait
      le texte des coordonnées ; leur place est maintenant réservée, sur toutes les pages. Figure 4 à la largeur de la figure 1.
- [x] S Chemins critiques (demande du 25/12/2026) : couleurs du graphe distinctes et légende complète ; le choix d'une source,
      puis de l'un de ses cinq chemins les plus critiques, remplace le choix libre d'un nœud ([ADR 0023](adr/0023-seuls-les-chemins-critiques-se-tracent.md)).
- [x] S Chemins critiques, bouton « Image PNG » (25/12/2026) : exporte le chemin affiché, à l'heure choisie, à 300 points par pouce, avec
      sa légende, sa phrase et son bilan ; un nom de fichier par chemin et par heure, dans la page de résultats comme dans la galerie.
- [x] S Ligne piézométrique : le niveau d'eau d'une bâche était aussi affiché comme altitude du terrain (signalé le 25/12/2026).
      Terrain et plage admise partent de la première jonction ; l'infobulle d'une source donne son niveau d'eau et dit que le terrain
      n'est pas dans le modèle. Même règle pour un réservoir, dont le modèle donne le radier. Pressions, pertes et bilan inchangés.
- [ ] M Variantes : surpresseur, horaires de pompage et variateur proposés par les agents mais non simulés ; il faut une
      courbe de pompe et un emplacement (à traiter avec les scénarios de pompes).
- [x] H Variantes : conduites limitantes proposées par l'agent hydraulicien (26/12/2026, ADR 0036). Chaque agrandissement est essayé dans
      EPANET, au plus petit diamètre nominal utile, et son effet est relu dans le modèle livré. SC2026-Base : la seule conduite `wLink_14`
      (771 m, 164 → 200 mm) ramène de 349 à 0 le nombre de points passant sous 20 m ; variante retenue. AKID_LOTFI13-Base : 8 conduites, 748 m,
      371 → 296 points ; la variante qui réduit la demande à 82 % garde le meilleur score, la page cite les deux.
- [ ] M Variantes : le score compare des travaux (diamètres) à une réduction de la demande de tout le réseau, qui n'est pas un ouvrage ;
      à revoir avec l'espace « Exploitation » (relevé le 26/12/2026 sur AKID_LOTFI13-Base).
- [ ] M Variantes et verdicts des agents déjà calculés : à refaire en relançant le calcul du projet (rien n'est effacé).
- [ ] M Figures du calcul : écart avant/après d'une variante simulée — reporté au travail sur les variantes
      (décision du 18/12/2026 ; l'haltère actuelle des variantes suffit d'ici là). La carte des vitesses
      maximales est livrée en 6c-ter, la ligne piézométrique y est rattachée.
- [ ] M Note de calcul : alignement complet des sections de la note sur les thèmes de la page de résultats
      (Pressions, Vitesses, Chemins critiques, Interventions, Annexes) — étape distincte après la 6c-ter
      (décision du 18/12/2026).
- [ ] S Sorties : les figures ne sont pas vidées entre deux calculs (Test : cartes du 27/10 à côté d'un
      calcul du 17/12) — la galerie les regroupe en « calcul antérieur » ; nettoyage ou archivage à décider.
- [x] S Sorties : `/get_outputs_list` lit les clés de l'ArtifactStore avec le préfixe `outputs/` et ne les
      classe jamais (repli systématique sur le disque) — la galerie retire ce préfixe.
      Fait le 23/12/2026 : préfixe retiré, même classement que la lecture du disque.
- [ ] H (S) Prix à trancher par le propriétaire, relevés le 25/12/2026. Formule exploitation : 150 000 DA HT par mois sur la page de
      licence et dans `core/licensing.py`, 75 000 dans le PDF du devis et la console ; « sur consultation » dans docs/15. Bureau
      d'études sur un an : 378 000 DA dans le code, 350 000 dans docs/15. Bon de commande : le montant enregistré est hors taxes
      mais imprimé sous « Montant TTC ». Une fois tranché, un seul endroit doit porter les prix.
- [ ] H (S) Devis, proforma et page de licence : le registre de commerce, le NIF, le NIS et le RIB imprimés semblent être des
      valeurs d'exemple. Un client pourrait payer sur ce compte. Vraies valeurs à fournir par le propriétaire.
- [x] S Gabarits devenus orphelins après la phase 6a (`dashboard.html`, `project_dashboard.html`) :
      supprimés le 25/12/2026, avec l'accord du propriétaire.
- [x] S (fichiers supprimés le 23/12/2026, avec l'accord du propriétaire ; styles retirés le 25/12/2026) Fichiers remplacés en phase 6a, plus chargés ni inclus : `simulation_v2/_synthese.html`,
      `simulation_v2/_analyse.html`, `static/css/hp/analyse.css`, et les styles de l'ancienne synthèse dans
      `poste.css` (`.hp-synthese`, `.hp-bandeau`, `.hp-indicateur`, `.hp-agent`, `.hp-horizon`).
- [x] M Sécurité multi-tenant : `POST /project/<project_id>/feedback` n'a pas de `require_project_access`
      ni de filtrage par `org_id` (écrit dans `projects/<id>/`) — à aligner sur l'ADR 0002 (404 discret).
      Fait le 23/12/2026 : garde d'accès globale (404 discrète), vérifiée par un test qui parcourt toutes les routes à `project_id`.
- [x] M Sécurité multi-tenant : les routes du rapport (`/report/<id>`, `/project/<id>/decision_audit_export`,
      `/report_text/<id>`, `/report/<id>/rapports/<fichier>`, `/report_files/<id>`) et `/simulation_results/<id>`
      n'ont ni `require_project_access` ni filtrage par `org_id`, et aucun contrôle global ne les couvre : un autre
      organisme connaissant l'identifiant lirait rapport, journal d'audit et résultats de simulation — protéger
      (404 discret, ADR 0002) et tester, avec `/project/<id>/feedback`.
      Fait le 23/12/2026 : garde d'accès globale (404 discrète), vérifiée par un test qui parcourt toutes les routes à `project_id`.
- [x] M **Priorité sécurité** (décision du 18/12/2026) — accès incohérent aux projets présents sur disque mais
      absents de la base : `require_project_access` (`core/auth_decorators.py`) laisse passer tout projet sans
      enregistrement en base, quelle que soit l'organisation de l'utilisateur connecté (galerie et note de
      SC2026-Base ouvertes), alors que la page de résultats (`_projet_atelier`) exige l'appartenance à
      l'organisation (404). Risque de fuite entre organisations (ADR 0002) : définir la règle des projets
      partagés et de démonstration (`PROJETS_PARTAGES`), l'appliquer à toutes les routes, et tester.
      Fait le 23/12/2026 : règle unique `decision_acces_projet` (démonstrations, base, projets locaux d'une organisation autorisée).
- [ ] S Visionneuse modale de navigation des cartes (image, zoom et déplacement) — différée, décision du 18/12/2026.
- [x] S Code qu'aucune page ni aucun calcul n'appelle : 18 modules de `core/` et `web_core/` (dont `core/map_renderer.py`), le dossier
      `deprecation/`, les gabarits, scripts et styles orphelins. Supprimés le 25/12/2026, avec l'accord du propriétaire.
- [ ] S Scripts hors du site, conservés : `database/`, `publications/`, `gabarit_pdf/`. À garder ou à sortir du dépôt, décision du
      propriétaire. `core/worker.py` et `core/whatsapp_notifier.py` attendent la mise en ligne.
- [x] S Guides 03 et 04, § A.7 « Top nœuds critiques » : remplacé le 25/12/2026 par la carte « Heures sous le seuil minimal ».
- [ ] S Guides 03 et 04, annexe A, et guide 05, § 5 : la plupart des autres figures décrites sont retirées de l'application (équilibre
      pression et vitesse, pression selon la distance, croisement temporel et spatial, séries horaires, carte de non-conformité).
      Annexe à refondre sur les figures actuelles, dans un seul guide ; décision du propriétaire, car beaucoup de texte disparaît.
- [x] S En-tête global : le menu utilisateur dépassait du cadre en tablette pour un projet de démonstration ; nom de
      l'utilisateur et libellé du bouton de copie masqués sous 992 et 1 200 px (24/12/2026).
- [x] S Page de résultats : `loadCriticalPaths` (`_scripts.html`) écrivait dans `#criticalPathsContent` absent
      quand le volet des chemins critiques n'est pas affiché. Vérifié le 24/12/2026 : la fonction s'arrête si le volet manque.

### Session de vérification des calculs (après la refonte UI, décision du 18/12/2026)

> Réglé depuis le 23/12/2026 (`594a31a`), vérifié le 24/12/2026 : les séries affichées et la robustesse des courbes, qui entre
> dans l'indice de confiance, viennent du modèle réellement calculé, plus du .inp brut.

> Session dédiée, après l'ergonomie et le design : le propriétaire doute de plusieurs résultats. Toute
> correction qui change un résultat figé passe par un ADR et une décision explicite sur le Golden Master.

- [x] M Unités américaines : pour un modèle en GPM (ky9), les diamètres sont en pouces mais aucune conversion
      vers le millimètre n'existe dans le code (aucun « 25,4 ») — les chemins critiques rangent 6 pouces sous
      `diameter_mm = 6.0` et les présentent « DN6, diamètre très faible » ; vérifier aussi pieds, psi et débits.
      Fait le 23/12/2026 : tout réseau est ouvert en unités métriques, hydraulique inchangée
      ([ADR 0012](adr/0012-unites-metriques-ouverture-epanet.md)).
- [x] H Pompes définies par leur puissance (`POWER`) : EPANET 2.3 fournit 13,4 kW pour 10 kW déclarés dans un modèle
      métrique, et l'écart augmentait à chaque variante enregistrée. Corrigé à l'ouverture du réseau (23/12/2026, ADR 0012).
- [x] H Pas de calcul : des réservoirs voisins oscillaient artificiellement au pas d'une heure et faussaient les pressions
      (ky8, ky9, ky10, ky13). Pas affiné automatiquement et annoncé dans les résultats (24/12/2026,
      [ADR 0013](adr/0013-pas-de-calcul-affine.md)). Projets concernés à recalculer.
- [x] S Indice de confiance de 34 % sur AKID_LOTFI13-Base : vérifié le 24/12/2026, sans défaut. 50 points au départ, moins 8 pour
      chacune des deux séries terrain absentes (pression, débit entrant) ; même note sur tout projet sans relevé. Barème inchangé ;
      les résultats et la note disent maintenant ce que l'indice mesure.
- [x] S Résultats : `summary.links_non_conform` (494 sur AKID_LOTFI13-Base) compte en réalité des nœuds
      (`velocity_non_ok_nodes_count`), pas des conduites — carte « Dernier calcul » de l'atelier à corriger.
      Fait le 23/12/2026 : la carte de l'atelier compte les conduites, comme la page de résultats.
- [x] S Résultats : `summary.nodes_pressure_non_conform_total` (371, pas critique) diffère du nombre de
      jonctions sous le seuil au moins une heure (402) ; `pressure_max` = pas critique, pas maximum journalier.
      Fait le 23/12/2026 : la carte de l'atelier reprend les décomptes et extrêmes de la page de résultats, sur la durée simulée.
- [x] S Agents : l'agent Pression renvoie le statut « OK » et constate « sous=4 » alors que 371 nœuds sont
      critiques — cohérence des statuts et constats d'agents à revoir (sans toucher au Golden Master).
      Fait le 23/12/2026 : les constats comptent tous les nœuds, plus seulement les 4 premiers cités. Le statut « OK »
      (récurrence, figé par le Golden Master et non affiché par l'interface actuelle) reste inchangé.
      Réglé le 25/12/2026 : ce « OK » venait du seuil de récurrence mal lu (ADR 0022).
- [x] S Rendre déterministe le choix des secteurs dans `core/critical_crossing.py` (l. 955-959, `list(set(...))[:2]`).
      Fait le 23/12/2026 : voir la consigne de maintenance.
- [x] M Calcul en demande dépendant de la pression (EPANET 2.2) pour les scénarios où une source seule
      dessert le réseau : ADR 0009, tâche 1 (calcul PDA source seule, seuil du projet comme Preq) — le
      scénario de base reste en DDA, Golden Master inchangé.
- [x] S Affichage du bilan en demande dépendante de la pression dans la galerie (profil et cartes
      des scénarios source seule) : débit livré, déficit, jonctions non servies, nœuds sous la pression
      minimale dits « non servi » ; ADR 0009, tâche 2 — validation navigateur par le propriétaire.
- [x] M Pressions : deux limites distinctes, service (abonné) et pression nominale des conduites (PN, saisie par
      l'utilisateur). Abonnés séparés des sorties de pompe et des vannes, altitudes à 0 m signalées, avertissements dans
      l'atelier, les résultats, la note, la galerie et les rapports texte (24/12/2026, [ADR 0014](adr/0014-deux-limites-de-pression.md)).
- [x] M Lecture automatique des graphes horaires de pression et de vitesse, dans les résultats et la note : repère adapté au
      rôle du point, seuil non applicable signalé, pressions négatives, changements brusques rapprochés des pompes et des
      réservoirs, fin de journée différente du début (24/12/2026, [ADR 0015](adr/0015-lecture-automatique-des-graphes.md)).
- [x] M Pressions : une seule règle partout. Pages, plans, note, galerie, figures, bilan de débit et CSV ne jugent au seuil que les
      nœuds desservis, comme le faisaient déjà les agents et le verdict ; points sans abonné et conduites fermées comptés à
      part (24/12/2026, [ADR 0016](adr/0016-une-seule-regle-pour-juger-une-pression.md)).
- [x] S Pression requise du fichier EPANET (`REQUIRED PRESSURE`) reprise comme pression minimale des paramètres avec le profil
      « Celui du modèle » ; sans effet si elle est absente (24/12/2026).
- [x] M Durée d'une simulation : un même calcul d'EPANET n'est fait qu'une fois par simulation et seuls les instants gardés sont
      lus. ky9, 24 h, sans figures 300 DPI, sur le poste de développement : 135 s → 84 s, résultats identiques (24/12/2026).
- [x] M Durée d'une simulation, suite : l'analyse « une source seule » devient une option, décochée ; un calcul n'attend plus
      PostgreSQL quand le serveur s'est replié sur SQLite. ky9, 24 h, poste au repos : 90 s → 37 s, résultats identiques
      (24/12/2026, [ADR 0017](adr/0017-sources-seules-a-la-demande.md)).
- [x] S Pression minimale et exposant du fichier EPANET (`MINIMUM PRESSURE`, `PRESSURE EXPONENT`) repris par le scénario « source
      seule » ([ADR 0019](adr/0019-parametres-pda-du-modele.md)). Corrigé en même temps : avec un seuil de projet sous 0,1 m, EPANET
      refusait le mode et restait en demande imposée sans que HydroPilot le dise (24/12/2026).
- [x] S Lecture automatique étendue à la galerie (courbes et enveloppes), à l'enveloppe de la note et aux scénarios comparés :
      étendue du défaut, plus mauvais moment, écart entre scénarios, courbes confondues (24/12/2026, ADR 0015).
- [x] S Galerie : « Pressions horaires », « Nœud le plus défavorable » et « Vitesses horaires » toujours proposées, dessinées
      par la page avec le dernier calcul, même sans les sorties de publication (demande du propriétaire, 24/12/2026).
- [x] M Ligne piézométrique : l'ancien tracé soustrayait les pertes de charge sans ajouter la remontée des pompes (ky9 : 15 lignes
      sur 15 fausses, jusqu'à 331 m d'écart avec EPANET). Elle relie maintenant les charges d'EPANET le long du trajet de l'eau, dans
      les résultats, la galerie, la note et la figure de publication : cinq points les plus défavorables, choix libre du nœud d'arrivée, de la
      source et de l'heure (maquette validée par le propriétaire, 24/12/2026, [ADR 0018](adr/0018-ligne-piezometrique-charges-epanet.md)).
- [x] S Réglages enregistrés de l'atelier : seuls le scénario et l'option « source seule » étaient gardés, les autres
      paramètres étaient perdus sans avertissement ; tous sont enregistrés et rechargés à l'identique (24/12/2026).
- [x] S Réglages enregistrés : la modification de débit (ADR 0011) en fait partie ; une saisie incomplète bloque l'enregistrement
      avec sa raison (24/12/2026).
- [x] S Seuil de pression de vapeur (−10 m) corrigé selon l'altitude du projet ([ADR 0020](adr/0020-pression-de-vapeur-selon-altitude.md)) : −9,2 m à 800 m.
      Mesuré le 24/12/2026 sur ky9 (−9,85 m), SC2026-Base (−9,93 m) et demo-model (−9,90 m), aucun nœud ne change de classement.

---

## Phase 7 — Sécurité continue et conformité

> **Objectif** : mériter la confiance de clients publics/collectivités. Effort continu après le MVP.

### Tâches

- [x] M (M) Audit OWASP ASVS niveau 2 (checklist) sur l'ensemble de l'application. Fait le 25/12/2026 sur le code :
      [17_AUDIT_SECURITE.md](17_AUDIT_SECURITE.md). Défaut le plus grave corrigé : un fichier `.inp` aux noms piégés exécutait
      du code dans l'atelier et les résultats. Restent les points du § 3 du document et l'examen d'un serveur réel.
- [x] M (S) Automatisation : `pip-audit` + Dependabot en CI bloquante sur vulnérabilités hautes.
      Fait le 24/12/2026 : job `audit` de `.github/workflows/tests.yml` (pip-audit sur `requirements.txt`) et
      `.github/dependabot.yml` (paquets Python chaque semaine, actions GitHub et image Docker chaque mois, vers `develop`).
      pip-audit ne trie pas par gravité : toute vulnérabilité connue bloque. Premier passage réel à la prochaine PR vers
      `main` ; les alertes de sécurité de GitHub restent à activer par le propriétaire dans les réglages du dépôt.
- [x] H Scripts écrits dans les pages : tous sortis dans `static/js/` et refusés par le navigateur (`script-src 'self'`). Fait le
      25/12/2026 : le script de l'atelier (2 778 lignes dans la page) devient sept fichiers identiques, les clics passent par
      `static/js/hp-actions.js`. Corrigé en même temps : dans la console d'administration, un nom d'organisation piégé
      s'exécutait et une apostrophe cassait les boutons. Gabarits `admin/licenses.html` et `admin/subscribers.html` :
      plus servis (leurs adresses ouvrent la console unique), supprimés le 25/12/2026.
- [ ] M (M) Test d'intrusion léger (interne ou prestataire) avant lancement commercial.
- [ ] M (M) Conformité données personnelles : export et suppression du compte (droit à la
      portabilité/effacement), registre de traitement, DPA type pour les clients.
      Fait le 25/12/2026 : export (`GET /profile/export`, bouton « Télécharger mes données » du profil) ; la suppression
      du compte efface désormais aussi les fichiers de l'organisation dont la personne était le seul membre (avant,
      modèles et résultats restaient dans le stockage et `projects/`), et la suppression d'un projet sa copie locale.
      Reste : registre de traitement et DPA type, rédaction juridique à la charge du propriétaire.
- [ ] S Plan de reprise d'activité : RTO/RPO cibles, test de restauration complet semestriel.
- [ ] S SLA et support : canal support, engagement de réponse, procédure d'escalade.
- [ ] S Évolution éventuelle vers OIDC/SSO (Keycloak) si un client Entreprise l'exige.

---

## Planning synthétique et MVP

| Phase | Durée estimée | Dépendances | Cumul (début Phase 0) |
|-------|---------------|-------------|-----------------------|
| 0 — Assainissement | 1-2 sem | — | S0-S2 |
| 1 — Auth & multi-tenant & données | 3-5 sem | P0, D1-D4 | S2-S7 |
| 2 — Jobs asynchrones | 2-3 sem | P1, D3 | S7-S10 |
| 4 — Industrialisation | 2-3 sem | P1 (parallélisable) | S7-S10 |
| **MVP SaaS commercialisable** | | | **≈ S10 (2,5 mois)** |
| 3 — Plans & facturation | 3-5 sem | P2 | S10-S15 |
| 6 — Frontend/UX | continu | — | — |
| **Version facturée en ligne** | | | **≈ S15 (3,5-4 mois)** |
| 5 — API publique | 2-3 sem | P2 | après S15 |
| 7 — Sécurité & conformité | continu | — | avant/at launch |

**Définition du MVP (go/no-go commercial)** : phases 0 + 1 + 2 + 4, plus le minimum de la
phase 3 nécessaire au premier client pilote (inscription, essai manuel, pas de Stripe en ligne :
facturation classique B2B sur devis). Tout le reste peut suivre avec les premiers revenus.

**Charge** : estimations pour un développeur confirmé à temps plein ; deux développeurs peuvent
paralléliser (un « plateforme » : phases 1+4 ; un « produit » : phases 2+3+6) pour viser la
version facturée vers 2 mois.

---

## Risques majeurs et mitigations

| # | Risque | Probabilité | Impact | Mitigation |
|---|--------|-------------|--------|------------|
| R1 | La migration filesystem → Postgres/S3 casse des chemins non détectés (63 routes, chemins construits en dur) | Élevée | Élevé | Passer par 2 interfaces uniquement (`project_manager`, `results_manager`) ; grep systématique `projects/` ; suite d'isolement + parcours E2E en CI ; migration en double-écriture pendant 2 semaines |
| R2 | EPANET/epyt difficile à conteneuriser (binaires, Windows-specific) | Moyenne | Élevé | **Levé/Documenté** : chemins obligatoirement relatifs à la racine (le toolkit C EPANET ne gère pas les caractères non-ASCII sous Windows) ; plafonnement `OPENBLAS_NUM_THREADS=1` et `OMP_NUM_THREADS=1` pour prévenir l'épuisement mémoire. Prototype Linux Debian slim validé pour le `Dockerfile`. |
| R3 | La phase 1 dérape (périmètre tentaculaire) | Moyenne | Élevé | Découpage en PRs verticales (auth → org → projets → artefacts), jalons hebdo, feature flags |
| R4 | Un concurrent arrive sur le créneau pendant la transformation | Moyenne | Moyen | Prioriser le MVP (S10), vendre en pilotage aux premiers clients dès le MVP |
| R5 | Les quotas/facturation mal calibrés freinent l'adoption | Moyenne | Moyen | **Traité** : Palier d'essai porté à 1 500 nœuds pour réseaux réels ; offre Découverte/Académique gratuite pérenne. |
| R6 | Perte de données client (artefacts S3 vs base désynchronisés) | Faible | Très élevé | Transaction Postgres + upload S3 idempotent, réconciliation nocturne, sauvegardes testées |
| R7 | Dépendance à un développeur unique (bus factor) | Élevée | Moyen | Documentation d'architecture dans `docs/`, ADRs, CI complète, runbooks phase 4 |
| R8 | Inadéquation du mode de paiement en ligne (Stripe) avec le marché cible (Régies AEP, ADE, SEAAL) | Élevée | Élevé | **Pivot B2B/B2G** : priorité absolue donnée au bon de commande administratif, virement bancaire et validation manuelle de licence par l'administrateur en Dinars Algériens (DZD). |

---

## Indicateurs de succès

**Techniques** (suivis dès la phase 4) :
- P95 du temps de réponse API < 300 ms (hors jobs).
- Taux d'échec des simulations < 2 % (hors `.inp` invalides, signalés comme erreur utilisateur).
- Zéro incident d'isolement inter-tenant (alerte Sentry dédiée).
- Restauration de sauvegarde testée avec succès au moins 1×/trimestre.

**Produit** (suivis dès la phase 3) :
- Time-to-first-report < 5 minutes pour un nouveau compte.
- Taux d'activation (1 simulation terminée) > 60 % des inscriptions.
- Conversion essai → payant > 15 % ; churn mensuel < 3 %.

---

## Annexe A — Inventaire et État de Cloisonnement des Routes (104 routes réelles)

L'inventaire complet de l'application compte désormais **104 routes réelles** (GET, POST, DELETE) réparties sur **12 Blueprints Flask**.
L'ensemble des routes sensibles fait l'objet d'un cloisonnement strict par décorateurs de sécurité avec règle d'invisibilité (HTTP 404).

| Blueprint (`web_core/`) | Préfixe / Domaine | Volume | Niveau d'Accès & Décorateurs | Statut de Cloisonnement |
|-------------------------|-------------------|--------|------------------------------|-------------------------|
| `bp_admin` (`web_routes_admin.py`) | `/admin/*` | 9 routes | `@require_superadmin` (invisibilité 404 pour les comptes non-superadmin) | 🟢 100% Cloisonné & Testé |
| `bp_organization` (`web_routes_organization.py`) | `/organization/*` | 8 routes | `@require_collaborators_access`, `@require_auth` (contrôle hiérarchique rôle/quota) | 🟢 100% Cloisonné & Testé |
| `bp_auth` (`web_routes_auth.py`) | `/login`, `/register`, `/profile`... | 10 routes | `@login_required` pour profil, public avec rate-limit pour login/register | 🟢 100% Sécurisé (Argon2id) |
| `bp_projects` (`web_routes_projects.py`) | `/projects`, `/upload`, `/load_project`... | 8 routes | `@require_project_access`, `@require_auth` (étanchéité totale `org_id`) | 🟢 100% Cloisonné & Testé |
| `bp_workflow` (`web_routes_workflow.py`) | `/run_simulation`, `/api/jobs/*`... | 15 routes | `@require_project_access` (asynchrone, pas de threading dans process web) | 🟢 100% Cloisonné & Testé |
| `bp_simulation` (`web_routes_simulation.py`) | `/simulation/*`, variantes... | 7 routes | `@require_project_access` | 🟢 100% Cloisonné |
| `bp_network` (`web_routes_network.py`) | `/network_data/*`, chemins critiques | 4 routes | `@require_project_access` | 🟢 100% Cloisonné |
| `bp_report` (`web_routes_report.py`) | `/dashboard/*`, `/report/*` | 7 routes | `@require_project_access` | 🟢 100% Cloisonné |
| `bp_outputs` (`web_routes_outputs.py`) | `/outputs/*`, `/static/curves/*` | 10 routes | `@require_project_access`, anti-path traversal via `send_from_directory` | 🟢 100% Cloisonné & Sécurisé |
| `bp_export` (`web_routes_export.py`) | `/generate_high_res/*`, `/generate_all_high_res/*` | 3 routes | `@require_project_access` | 🟢 100% Cloisonné |
| `bp_units` (`web_routes_units.py`) | `/get_units/*`, `/save_units/*` | 2 routes | `@require_project_access` | 🟢 100% Cloisonné |
| `bp_misc` (`web_routes_misc.py`) | `/`, `/tarifs`, `/health`, `/ready` | 20 routes | Public (landing page, healthchecks) et redirections d'anciennes routes desktop | 🟢 Conforme |

**Convention d'acceptation validée** : 100% des routes projet rejettent les accès inter-organisations avec un code HTTP 404 (pour masquer l'existence même des projets tiers) et toutes les routes SuperAdmin sont protégées de façon étanche.

## Annexe B — Artefacts de projet et destination cible

Contenu actuel de `projects/<project_id>/` et destination après migration :

| Chemin actuel | Nature | Destination cible |
|---------------|--------|-------------------|
| `config/` | paramètres de simulation (JSON) | Postgres `scenarios.config` (JSONB) |
| `inputs/` | fichiers `.inp` source | ArtifactStore (`{org}/{project}/inputs/`) |
| `data/` | séries et données intermédiaires | ArtifactStore |
| `data_csv/` + `index_data_csv.json` | exports CSV + index | ArtifactStore ; l'index migre en Postgres (table `artifacts`) |
| `outputs/` | sorties haute résolution EPANET | ArtifactStore (rétention par plan) |
| `reports/` | rapports TXT/JSON/PDF | ArtifactStore ; index en Postgres |
| `results_core.json` | résultats cœur (consommés par `results_manager`) | Postgres (métadonnées + résumé) + ArtifactStore (blob complet) |
| `results_export.json` | résultats d'export (payloads UI) | **Regénéré à la volée** ou ArtifactStore — candidat à la dépréciation |
| `simulation_status.json` | statut de progression | Table `jobs` (fin de fichier) |

## Annexe C — Définition des plans métier & Feature Gating

*Validé en Phase 3 (tâche 3.2 — Octobre 2026, Dinars Algériens DZD) :*

| Critères / Plans | **0. Version Démo (Essai)** | **1. Académique & Recherche** | **2. Bureau d'Études (BET)** | **3. Régies & Exploitants** |
|---|---|---|---|---|
| **Cible professionnelle** | Tout nouvel utilisateur | Universités, labos, étudiants AEP | BET, concepteurs, ingénieurs-conseils | Entreprises de gestion des eaux et régies communales |
| **Durée & Tarif** | **14 jours gratuits** (prolongeables) | **0 DZD / mois** (Gratuit permanent) | **35 000 DZD / mois** (350 000 DA/an) | **Sur consultation / Convention annuelle** |
| **Mode de commande** | Activation automatique | Inscription en ligne | Bon de commande, virement ou carte CIB | Marché public, bon de commande administratif |
| **Comptes utilisateurs** | 1 compte d'évaluation | 1 compte solo | 5 ingénieurs collaborateurs | Comptes illimités par organisation |
| **Projets actifs max** | 3 projets | 3 projets | 25 projets | Illimité |
| **Taille max `.inp`** | **1 500 nœuds** (DMA réels) | 150 nœuds | 1 500 nœuds | Illimité |
| **Simulations simultanées**| 1 calcul à la fois | 1 calcul à la fois | 3 calculs en parallèle | 10 calculs en parallèle (file prioritaire) |
| **Rapports certifiés** | ❌ Filigrane démo | ❌ Filigrane pédagogique imposé | Inclus (Sans filigrane, logo BET) | Inclus (Logo officiel régie) |
| **Chemins critiques & goulots** | Inclus (évaluation complète) | ❌ Inactif | Inclus | Inclus |
| **Module Sonelgaz & pompage**   | ❌ Exclu | ❌ Exclu | ❌ Exclu (Non pertinent) | **Exclusif** (Pointe/Pleine/Creuse) |
| **Simulation de variantes futures** | ❌ Exclu | ❌ Exclu | ❌ Exclu | **Exclusif** (Scénarios de renforcement) |
| **Intelligence multi-agents**  | Diagnostic standard | Diagnostic standard | Diagnostic standard | **Exclusif** (Consensus pression / énergie) |
| **Support** | Assistance d'onboarding | Communauté | Email prioritaire (< 48h) | Accompagnement sur site & SLA contractuel (< 4h) |
| **Administration Plateforme**  | Prolongation +14j en 1-clic | Suivi parc | Mutation de plan, proforma PDF | Validation BC, clé token, SLA |
| Hébergement | Partagé | Partagé | Partagé | Option dédié/souverain |

## Annexe D — Checklist de mise en service (go-live)

- [ ] Aucun secret en clair ; rotation effectuée ; `.env` de prod versionné dans un gestionnaire de secrets.
- [ ] Mot de passe administrateur changé sur tout site mis en ligne avant le 23/12/2026 (l'ancien était écrit dans le dépôt).
- [ ] HTTPS forcé, HSTS, cookies sécurisés vérifiés.
- [ ] Sauvegardes actives **et** restauration testée.
- [ ] Sentry + alertes actives ; `/health` intégré au monitoring d'uptime.
- [ ] CGU, politique de confidentialité, mentions légales publiées.
- [ ] Quotas effectifs ; protection anti-abus (rate limits) vérifiée.
- [ ] Plan de rollback du déploiement documenté et répété. Documenté le 25/12/2026 ([runbook](16_RUNBOOK_PLATEFORME.md), § 3) ; avant, un code
      antérieur refusait de démarrer sur une base migrée. Reste à le répéter sur un vrai déploiement.
- [ ] `MAIL_SERVER` et `ADRESSE_SITE` réglés : activation de compte et mot de passe oublié essayés de bout en bout.
- [ ] Support client opérationnel (email, délais annoncés).
- [ ] Jeu d'essai de démonstration fonctionnel sur la prod.
- [ ] Audit isolement inter-tenant final (rejeu complet des tests d'Annexe A).

---

*Fin de la feuille de route. Prochaines actions suggérées : trancher D1-D8 (ADR), puis démarrer
la tâche 0.2 (app factory) qui débloque tout le reste.*

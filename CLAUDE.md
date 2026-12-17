# CLAUDE.md — HydroPilot SaaS (AEP)

Instructions de travail de **Claude Code** sur ce dépôt (seul agent IA utilisé sur le projet).
Langue de travail : **français** (code, commentaires, commits, docs, réponses).

> **Contexte projet** : [docs/14_FICHE_PRODUIT_CADRAGE.md](docs/14_FICHE_PRODUIT_CADRAGE.md) (produit, personas, parcours) ·
> [docs/13_ROADMAP_SAAS.md](docs/13_ROADMAP_SAAS.md) (état et prochaines étapes, source de vérité de l'avancement) ·
> [docs/15_PLANS_TARIFAIRES.md](docs/15_PLANS_TARIFAIRES.md) · [docs/adr/](docs/adr/) (décisions d'architecture).
> Règles de collaboration d'origine : [.agents/rules/workflow.md](.agents/rules/workflow.md) (reprises ci-dessous, §8 et §9).

## 0. Le projet en 30 secondes

SaaS multi-tenant de pilotage hydraulique et énergétique des réseaux d'eau potable (AEP, Algérie d'abord) :
import d'un modèle EPANET `.inp`, simulation **EPANET** (`epyt`), expertise par 3 agents **déterministes**
(hydraulicien, pression, énergie — règles versionnées, pas de LLM), chemins critiques, variantes, rapports et exports
(CSV, planches 300 DPI, PDF), licences et facturation B2B en DA.
Stack : Flask 3 (Application Factory `hydropilot.create_app`, blueprints `web_core/`) · Flask-Login/Argon2 ·
SQLAlchemy/Alembic · PostgreSQL (repli SQLite `hydropilot_local.db` en dev) · Celery/Redis · S3/MinIO ·
Jinja2 + Bootstrap 5 + Chart.js (JS sans build).

Cartographie rapide : `core/` = calcul, agents, données, licences (**cœur métier**) · `agents/` = agents d'expertise ·
`web_core/` = routes Flask · `templates/` + `static/` = interface · `tests/` = suite pytest + Golden Master.

## 1. Commandes essentielles

| Besoin | Commande (toujours l'interpréteur du venv) |
|---|---|
| Tests complets | `.venv/Scripts/python -m pytest -q --ignore=tests/verify_browser_test.py --ignore=tests/verify_csv_api.py --ignore=tests/verify_trace_gen.py` |
| Golden Master seul | `.venv/Scripts/python -m pytest -q tests/test_golden_master.py` |
| Golden Master (preuve) | `.venv/Scripts/python tests/compare_golden_master.py --project SC2026-Base` |
| Syntaxe JS | `find static -name '*.js' -print0 \| xargs -0 -n1 node --check` |
| Lint | `.venv/Scripts/python -m ruff check core agents web_core hydropilot tests scripts` |
| Serveur silencieux | `.venv/Scripts/python app.py > logs/app_server.log 2>&1 &` |
| Santé | `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5000/health` → `200` |

Le Python système n'a pas les dépendances : ne jamais lancer `python …` hors `.venv`.
Port : **5000** par défaut (`app.py`) ; `$PORT` en production (gunicorn, `Procfile`/`Dockerfile`).

**Règle serveur (sans demander)** : en début de session et avant tout appel HTTP ou test navigateur, vérifier
`/health` sur le port 5000. S'il ne répond pas, ou s'il tourne autrement qu'en mode silencieux (debug/reload actif,
sortie dans une console), le (re)démarrer **en mode silencieux** (commande ci-dessus, en arrière-plan, logs dans
`logs/app_server.log`), puis attendre `/health` → 200. Les serveurs de validation lancés dans un worktree utilisent
un autre port libre et sont arrêtés par leur PID à la fin.

**Règle Docker (sans demander)** : si Docker Desktop est installé et que `docker info` ne répond pas, le démarrer soi-même,
puis attendre que `docker info` réponde, avant toute tâche qui touche au conteneur (`docker compose`, images) ou qui a
besoin de PostgreSQL, Redis ou MinIO. Si Docker n'est **pas installé**, ne pas l'installer : utiliser le repli local
(SQLite, stockage local) et le signaler au propriétaire.

## 2. Livraison (Git) — par branche + PR

- `main` est la branche de livraison (CI GitHub Actions `.github/workflows/tests.yml` sur PR et push vers `main`) :
  pas de push direct sur `main`, passage par PR avec CI verte, historique linéaire.
- `develop` est la branche d'intégration (elle contient tout `main` plus le travail en cours).
- Travail sur une branche `feat|fix|docs|refactor|test|chore|style/<id>-description` créée **depuis `develop`**,
  réintégrée dans `develop` après validation du propriétaire ; `develop` → `main` par PR quand un ensemble est stable.
  Exemple refonte UI : `style/ui-00-fondations`, `style/ui-01-structure`…
- Dès que la suite locale est **100 % verte** et le travail **validé par le propriétaire** (§8) : commit +
  `git push -u origin <branche>`, puis donner le lien
  `https://github.com/Kellouche/Pilotage-R-seau-AEP-Version-WEB/compare/develop...<branche>?expand=1`
  (et `compare/main...develop` pour la livraison).
- Commits **Conventional Commits**, en français, avec la portée et le bilan de tests
  (ex. `style(ui): … — 412 tests verts ; Golden Master PASS`).
- Jamais de `--force`, jamais de push sur `main`, jamais de `--no-verify`.
- Les branches parallèles vivent dans des worktrees `../hydropilot-wt-<id>`.

## 3. Validation obligatoire avant tout commit

1. Suite pytest complète verte (inclut le **Golden Master**) — en cas d'échec : bloquer, diagnostiquer, corriger.
2. `node --check` sur tout `static/**/*.js` modifié.
3. `ruff check` sur les fichiers Python modifiés ; liens vérifiés si du Markdown est touché.
4. **Toute modification visible** (UI, carte, graphiques, formulaires, parcours) : validation navigateur (§4).
5. Mettre à jour la roadmap `docs/13_ROADMAP_SAAS.md` (case cochée) quand une tâche y figure.

## 4. Validation navigateur

1. Serveur actif : `/health` → 200 ; sinon le démarrer en silencieux (§1) **sans demander**. Après toute modification
   backend : **redémarrer** le serveur avant de valider. Jamais de mode debug/reload en validation.
2. Ouvrir `http://127.0.0.1:5000/` avec le navigateur piloté (Playwright MCP ou Claude in Chrome) et dérouler le
   scénario de la zone touchée, en bureau **et** en largeur tablette/mobile.
3. **0 erreur console**. Toute erreur est corrigée ; si impossible dans le périmètre : compte rendu exhaustif
   (erreur, trace, cause, contournement, ligne ajoutée au backlog de la roadmap) — jamais un silence.
4. Puis **test réel du propriétaire** dans son propre navigateur (§8) avant de considérer la tâche close.

Une modification visible non testée dans le navigateur n'est pas validée.

## 5. Invariants non négociables

- **Hydraulique** : les calculs EPANET, les agents et le scoring sont invariants. `tests/test_golden_master.py`
  + `tests/golden_master/SC2026-Base/` = filet de sécurité absolu. Re-baseliner uniquement pour un changement physique
  **volontaire et documenté**, jamais pour faire passer un test.
- **Multi-tenant** : chaque endpoint et chaque requête filtre par `org_id` (ADR 0002). Ressource d'une autre organisation
  ou non souscrite → **404 (stealth 404)**, jamais 403, aucune fuite d'existence.
- **Chiffres mesurés uniquement** dans docs, rapports et UI : pas de valeur figée ou inventée ; l'UI affiche ce que la
  simulation a réellement produit (KPI, verdicts, alertes).
- **Secrets** : jamais lire ni committer `.env`, clés, `*.db`, `uploads/`, `outputs/`, `projects/*/` (données client).

## 6. Conventions de code

- En-tête obligatoire en tête de chaque **nouveau** `.py/.js/.html/.css` et de chaque fichier substantiellement modifié
  (Projet / Auteur `Dr Abdelhakim KELLOUCHE` / Date de création / Date de modification / Objet) ;
  `Date de modification` mise à jour à chaque modification substantielle.
- **600 lignes max** par fichier : au-delà, découpage modulaire (fichiers historiques tolérés, à réduire :
  `simulation_v2/_scripts.html`, `project_dashboard.html`, `web_routes_workflow.py`, `web_simulation_pipeline.py`…).
- Noms de modules, fonctions et variables métier en **français**.
- Windows : `OPENBLAS_NUM_THREADS=1` etc. avant import numpy (déjà dans `app.py`).
- Interface : pas de `<style>` ni de couleurs en dur dans les templates ; tout passe par les tokens du design system
  de `static/css/` (dès qu'il existe) ; chaînes d'interface prêtes pour l'i18n (ADR 0007).

## 7. Documentation

- Les documents numérotés `docs/01`→`15` font foi ; « un fait = un endroit » ; les ADR (`docs/adr/`) sont immuables
  (une décision nouvelle = un nouvel ADR).
- Toute route ajoutée → consignée dans [docs/09_ENDPOINTS_DOCUMENTATION.md](docs/09_ENDPOINTS_DOCUMENTATION.md).

## 8. Collaboration, périmètre et suivi de la mémoire

- **Accord préalable obligatoire** : avant d'écrire du code ou de modifier un fichier, analyser le besoin, exposer les
  options et l'approche retenue avec ses conséquences, puis **attendre le feu vert explicite** du propriétaire.
  Jamais de codage unilatéral.
- **Traçabilité** : chaque modification convenue et testée est committée avec un message clair et descriptif (§2).
- **Tests réels** : toute fonctionnalité est validée par les tests automatisés, puis soumise au test direct du
  propriétaire dans son navigateur réel (aucune simulation abstraite).
- **Délégation** : Claude Code **ne lance jamais lui-même** un agent ou sous-agent pour déléguer ; s'il faut déléguer,
  il rédige un **prompt autonome** que le propriétaire remet à l'agent extérieur, puis relit, valide et pousse le livrable.
  Aucun agent ne livre sans cette relecture.
- **Périmètre strict** : ne jamais aller au-delà de la discussion ouverte. Pas de correction, de refactor, de commit ni de
  push que la demande en cours ne couvre pas ; ce qui est découvert en dehors est signalé (backlog roadmap), pas exécuté.
- **Mémoire** : dès que la fenêtre de contexte atteint **70 %**, le signaler explicitement au propriétaire (pourcentage et
  ce qui reste à faire) avant de poursuivre.

## 9. Rédaction de l'interface (typographie et neutralité)

- **Casse de phrase** : seule la première lettre d'un titre, sous-titre, bouton, champ ou libellé prend une majuscule
  (« Tableau de bord », « Profil de demande »). Jamais de casse anglaise « Title Case ».
- **« et », jamais « & »** dans les phrases et titres (« Tarifs et offres », « Sécurité et confidentialité »).
- Majuscules conservées uniquement pour les noms propres (*Algérie*, *Tlemcen*), sigles officiels (*EPANET*, *BET*, *DA*,
  *DZD*) et noms d'organismes.
- **Neutralité** : ne jamais citer nommément d'entreprise ou de régie réelle (bannir *ADE*, *SEAAL*, *SEOR*, etc.) dans
  les textes de présentation, offres, formulaires et placeholders. Appellation générique : **« Entreprises de gestion des
  eaux et régies communales »**. Exemples neutres : *Régie autonome des eaux*, *direction.technique@regie-eaux.dz*,
  *BC-2026-REGIE-001*.

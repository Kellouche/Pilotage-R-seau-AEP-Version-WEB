# Documentation Complète des Endpoints API - HydroPilot

**Dernière mise à jour :** Avril 2026  
**Total endpoints actifs :** 63 (GET: 45, POST: 17, DELETE: 1)

---

## Introduction

Cette documentation décrit l'ensemble des endpoints API disponibles dans HydroPilot pour la gestion des projets de réseaux d'Alimentation en Eau Potable (AEP).

### Cibles

- **Entreprises délégataires** de gestion de l'eau
- **Régies communales** et intercommunales
- **Collectivités territoriales**
- **Bureaux d'études** en hydraulique urbaine

---

## Endpoints Actifs

### Configuration & Projets (11 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/` | `web_routes_misc.py:16` | Page d'accueil avec formulaire d'upload |
| POST | `/upload` | `web_routes_projects.py:19` | Upload fichier INP et creation projet |
| GET | `/projects` | `web_routes_projects.py:80` | Liste tous les projets (HTML) |
| GET | `/projects_list` | `web_routes_projects.py:119` | Liste tous les projets (JSON) |
| DELETE | `/delete_project/<project_id>` | `web_routes_projects.py:57` | Suppression projet et fichiers associes |
| GET | `/load_project/<project_id>` | `web_routes_projects.py:158` | Chargement resultats projet (JSON) |
| GET | `/get_project_results/<project_id>` | `web_routes_projects.py:172` | Resultats complets du projet (JSON) |
| GET | `/network_data/<project_id>` | `web_routes_network.py:17` | Donnees reseau pour carte (noeuds, liens, coordonnees) |
| GET | `/favicon.ico` | `web_routes_misc.py:12` | Favicon (reponse vide 204) |
| GET | `/get_units/<project_id>` | `web_routes_units.py:17` | Unites lues depuis le fichier INP du projet |
| POST | `/save_units/<project_id>` | `web_routes_units.py:30` | Sauvegarder unites modifiees par l'utilisateur |

### Simulation & Configuration (9 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/simulation` | `web_routes_simulation.py:16` | Page selection projet pour simulation |
| GET | `/simulation/<project_id>` | `web_routes_simulation.py:37` | Page configuration simulation EPANET |
| POST | `/run_simulation` | `web_routes_workflow.py:598` | Lancer simulation EPANET (thread async) |
| POST | `/run_web_simulation` | `web_routes_simulation.py:52` | Lancer simulation web (pipeline desktop) |
| GET | `/simulation_status/<project_id>` | `web_routes_workflow.py:2027` | Statut simulation en cours (progression, message) |
| GET | `/get_simulation_profiles` | `web_routes_simulation.py:90` | Profils disponibles (patterns EPANET) |
| GET | `/get_simulation_scenarios` | `web_routes_simulation.py:129` | Scenarios disponibles (normal, pic, etc.) |
| GET | `/get_time_variations` | `web_routes_simulation.py:164` | Variations temporelles disponibles |
| POST | `/apply_variant` | `web_routes_simulation.py:195` | Appliquer variante hydraulique (fermeture vannes, etc.) |

### Scenarios Personnalises (2 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| POST | `/save_scenario/<project_id>` | `web_routes_projects.py:190` | Sauvegarder scenario personnalise (JSON) |
| GET | `/list_scenarios/<project_id>` | `web_routes_projects.py:245` | Lister scenarios sauvegardes |

### Workflow Automatique Multi-Scenarios (2 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| POST | `/run_auto_workflow` | `web_routes_workflow.py:1078` | Phase 1 : Screening multi-scenarios automatique (4 scenarios) |
| POST | `/run_auto_workflow_continue` | `web_routes_workflow.py:1400` | Phase 2 : Simulation detaillee multi-agents apres confirmation |

### Extraction de Donnees (3 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| POST | `/extract_simulation_document` | `web_routes_workflow.py:753` | Extraire donnees depuis Word/Excel/PDF/TXT/JSON |
| GET | `/get_document_simulation_defaults/<project_id>` | `web_routes_workflow.py:811` | Recuperer seuils extraits du dernier document |
| POST | `/apply_extraction_to_daily_inputs` | `web_routes_workflow.py:852` | Appliquer donnees extraites aux chroniques journalieres |

### Chroniques Journalieres & Bornes Metier (6 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/get_daily_inputs/<project_id>` | `web_routes_workflow.py:980` | Recuperer chroniques pression/debit/demande horaire |
| POST | `/save_daily_inputs/<project_id>` | `web_routes_workflow.py:1035` | Sauvegarder chroniques pression/debit/demande horaire |
| GET | `/get_business_bounds/<project_id>` | `web_routes_workflow.py:830` | Recuperer bornes metier (debit min/max entree) |
| POST | `/save_business_bounds/<project_id>` | `web_routes_workflow.py:839` | Sauvegarder bornes metier |
| GET | `/get_critical_paths_data/<project_id>` | `app.py:104` | Donnees chemins critiques pour carte reseau |
| GET | `/get_critical_paths_list/<project_id>` | `app.py:114` | Liste hierarchisee des chemins critiques |

### Styles d'Export (1 route)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/get_export_styles` | `web_routes_export.py:18` | Liste des styles d'export disponibles (DPI, palette, locale) |

### Cartes & Courbes Haute Resolution (3 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| POST | `/generate_high_res/<project_id>` | `web_routes_export.py:47` | Generer une figure haute resolution avec style choisi (DPI, palette) |
| POST | `/generate_all_high_res/<project_id>` | `web_routes_export.py:313` | Generer toutes les figures haute resolution (300 DPI) |
| POST | `/export_csv/<project_id>` | `web_routes_export.py:119` | Extraire donnees brutes courbes en CSV (telechargement) |

### Outputs & Fichiers (9 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/outputs/<project_id>/<path:filename>` | `web_routes_outputs.py:104` | Servir fichiers outputs du projet |
| GET | `/projects/<project_id>/outputs/<path:filename>` | `web_routes_outputs.py:90` | Servir fichiers outputs (chemin alternatif) |
| GET | `/static/curves/<project_id>/<filename>` | `web_routes_outputs.py:17` | Servir fichiers courbes generes |
| GET | `/get_outputs_list/<project_id>` | `web_routes_outputs.py:116` | Liste JSON des outputs disponibles (cartes, courbes, rapports) |
| GET | `/outputs_viewer/<project_id>` | `web_routes_outputs.py:269` | Page visualiseur interactif des outputs |
| GET | `/download_curves/<project_id>` | `web_routes_outputs.py:32` | Telecharger toutes les courbes (ZIP) |
| GET | `/download_maps/<project_id>` | `web_routes_outputs.py:61` | Telecharger toutes les cartes (ZIP) |
| GET | `/generate_pressure_loss_profiles/<project_id>` | `web_routes_outputs.py:177` | Generer profils de perte de charge (PDC) |
| GET | `/get_pressure_loss_data/<project_id>` | `web_routes_outputs.py:215` | Donnees PDC en JSON |

### Rapports & Tableaux de Bord (7 routes)

| Methode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| GET | `/dashboard/<project_id>` | `web_routes_report.py:11` | Tableau de bord principal projet (HTML) |
| GET | `/project_dashboard/<project_id>` | `web_routes_report.py:27` | Tableau de bord KPI avance |
| GET | `/report/<project_id>` | `web_routes_report.py:35` | Rapport unifie (cartes, courbes, intelligence decisionnelle, feedback) |
| GET | `/report_files/<project_id>` | `web_routes_report.py:345` | Liste rapports TXT (JSON) |
| GET | `/report/<project_id>/rapports/<path:filename>` | `web_routes_report.py:309` | Visualiser rapport TXT en lecture seule |
| GET | `/project/<project_id>/decision_audit_export` | `web_routes_report.py:218` | Telecharger journal d'audit decisionnel (TXT) |
| POST | `/project/<project_id>/feedback` | `web_routes_report.py:196` | Enregistrer retour terrain pour amelioration continue |

---

## Endpoints Desktop (Desactives)

Ces routes existent mais retournent des erreurs 410 (Gone) ou des redirections vers le dashboard web.

| Methode | Endpoint | Source | Statut |
|---------|----------|--------|--------|
| GET | `/desktop_dashboard/<project_id>` | `web_routes_misc.py:21` | Redirige vers `/dashboard/<project_id>` |
| POST | `/run_desktop_analysis` | `web_routes_misc.py:26` | Retourne 410 Gone |
| GET | `/desktop_workflow_dashboard/<project_id>` | `web_routes_misc.py:34` | Redirige vers `/dashboard/<project_id>` |
| POST | `/run_desktop_workflow/<project_id>` | `web_routes_misc.py:39` | Retourne 410 Gone |
| GET | `/get_workflow_status/<project_id>` | `web_routes_misc.py:47` | Retourne 410 Gone |
| GET | `/migration_dashboard/<project_id>` | `web_routes_misc.py:55` | Redirige vers `/dashboard/<project_id>` |

---

## Statistiques

| Categorie | Nombre | % |
|-----------|--------|---|
| **Endpoints actifs** | 57 | 100% |
| Configuration & Projets | 11 | 19% |
| Simulation & Configuration | 9 | 16% |
| Scenarios Personnalises | 2 | 4% |
| Workflow Auto Multi-Scenarios | 2 | 4% |
| Extraction de Donnees | 3 | 5% |
| Chroniques & Bornes | 6 | 11% |
| Styles d'Export | 1 | 2% |
| Cartes & Haute Resolution | 3 | 5% |
| Outputs & Fichiers | 9 | 16% |
| Rapports & Tableaux de Bord | 7 | 12% |
| Desktop (desactives) | 6 | 11% |

---

## Workflow Complet : Upload -> Decision

### Etape 1 : Upload & Creation Projet
```
POST /upload              -> Creation du projet
GET  /load_project        -> Chargement des resultats existants
```

### Etape 2 : Configuration Simulation
```
GET /get_simulation_profiles     -> Choix du profil de demande
GET /get_simulation_scenarios    -> Choix du scenario
GET /get_time_variations         -> Choix de la variation temporelle
POST /save_scenario              -> (Optionnel) Sauvegarder config
```

### Etape 3 : (Optionnel) Extraction Document
```
POST /extract_simulation_document              -> Upload document (PDF/Word/Excel)
GET  /get_document_simulation_defaults         -> Recuperer seuils extraits
POST /apply_extraction_to_daily_inputs         -> Appliquer aux chroniques
GET  /get_daily_inputs                         -> Verifier chroniques
POST /save_daily_inputs                        -> Sauvegarder modifications
```

### Etape 4 : Lancement Simulation
```
POST /run_simulation            -> Simulation EPANET (async)
GET  /simulation_status         -> Suivi progression
```

### Etape 5 : Consultation Resultats
```
GET /dashboard                  -> Tableau de bord
GET /report                     -> Rapport unifie
GET /get_outputs_list           -> Liste des figures
GET /outputs_viewer             -> Visualiseur interactif
```

### Etape 6 : Exports
```
POST /generate_high_res         -> Figure HD avec style choisi
POST /generate_all_high_res     -> Toutes figures HD (300 DPI)
POST /export_csv                -> Donnees brutes en CSV
GET  /download_curves           -> ZIP courbes
GET  /download_maps             -> ZIP cartes
```

### Etape 7 : Feedback & Amelioration Continue
```
POST /project/feedback                      -> Retour terrain
GET  /project/decision_audit_export         -> Journal d'audit
GET  /report/rapports                       -> Consultation rapports
```

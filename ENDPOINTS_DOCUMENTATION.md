# 📋 Documentation Complète des Endpoints

**Dernière mise à jour :** 2026-03-29
**Total endpoints actifs :** 56 (GET: 40, POST: 15, DELETE: 1)

---

## 🎯 Endpoints Actifs

### **Configuration & Projets** (8 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ GET | `/` | `app.py:445` | Page d'accueil avec formulaire d'upload |
| ✅ POST | `/upload` | `app.py:450` | Upload fichier INP et création projet |
| ✅ GET | `/projects` | `app.py:511` | Liste tous les projets (HTML) |
| ✅ DELETE | `/delete_project/<project_id>` | `app.py:488` | Suppression projet et fichiers associés |
| ✅ GET | `/load_project/<project_id>` | `app.py:589` | Chargement résultats projet (JSON) |
| ✅ GET | `/get_project_results/<project_id>` | `app.py:1405` | Résultats complets du projet (JSON) |
| ✅ GET | `/network_data/<project_id>` | `app.py:603` | Données réseau pour carte (nœuds, liens, coordonnées) |
| ✅ GET | `/favicon.ico` | `app.py:412` | Favicon (réponse vide 204) |

### **Simulation & Configuration** (12 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ GET | `/simulation` | `app.py:553` | Page sélection projet pour simulation |
| ✅ GET | `/simulation/<project_id>` | `app.py:575` | Page configuration simulation EPANET |
| ✅ POST | `/run_simulation` | `web_routes_workflow.py:598` | Lancer simulation EPANET (thread async) |
| ✅ POST | `/run_web_simulation` | `app.py:778` | Lancer simulation web (pipeline desktop) |
| ✅ GET | `/simulation_status/<project_id>` | `web_routes_workflow.py:2027` | Statut simulation en cours (progression, message) |
| ✅ GET | `/get_simulation_profiles` | `app.py:819` | Profils disponibles (patterns EPANET) |
| ✅ GET | `/get_simulation_scenarios` | `app.py:859` | Scénarios disponibles (normal, pic, etc.) |
| ✅ GET | `/get_time_variations` | `app.py:895` | Variations temporelles disponibles |
| ✅ POST | `/save_scenario/<project_id>` | `app.py:1449` | Sauvegarder scénario personnalisé (JSON) |
| ✅ GET | `/list_scenarios/<project_id>` | `app.py:1507` | Lister scénarios sauvegardés |
| ✅ POST | `/apply_variant` | `app.py:926` | Appliquer variante hydraulique (fermeture vannes, etc.) |
| ✅ GET | `/get_export_styles` | `app.py:416` | Liste des styles d'export disponibles (DPI, palette, locale) |

### **Workflow Automatique Multi-Scénarios** (2 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ POST | `/run_auto_workflow` | `web_routes_workflow.py:1078` | **Phase 1** : Screening multi-scénarios automatique (4 scénarios) |
| ✅ POST | `/run_auto_workflow_continue` | `web_routes_workflow.py:1400` | **Phase 2** : Simulation détaillée multi-agents après confirmation |

### **Extraction de Données** (3 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ POST | `/extract_simulation_document` | `web_routes_workflow.py:753` | Extraire données depuis Word/Excel/PDF/TXT/JSON |
| ✅ GET | `/get_document_simulation_defaults/<project_id>` | `web_routes_workflow.py:811` | Récupérer seuils extraits du dernier document |
| ✅ POST | `/apply_extraction_to_daily_inputs` | `web_routes_workflow.py:852` | Appliquer données extraites aux chroniques journalières |

### **Chroniques Journalières & Bornes Métier** (5 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ GET | `/get_daily_inputs/<project_id>` | `web_routes_workflow.py:980` | Récupérer chroniques pression/débit/demande horaire |
| ✅ POST | `/save_daily_inputs/<project_id>` | `web_routes_workflow.py:1035` | Sauvegarder chroniques pression/débit/demande horaire |
| ✅ GET | `/get_business_bounds/<project_id>` | `web_routes_workflow.py:830` | Récupérer bornes métier (débit min/max entrée) |
| ✅ POST | `/save_business_bounds/<project_id>` | `web_routes_workflow.py:839` | Sauvegarder bornes métier |
| ✅ GET | `/get_critical_paths_data/<project_id>` | `app.py:353` | Données chemins critiques pour carte réseau |
| ✅ GET | `/get_critical_paths_list/<project_id>` | `app.py:391` | Liste hiérarchisée des chemins critiques |

### **Cartes & Courbes Haute Résolution** (3 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ POST | `/generate_high_res/<project_id>` | `app.py:961` | Générer une figure haute résolution avec style choisi (DPI, palette) |
| ✅ POST | `/generate_all_high_res/<project_id>` | `app.py:1370` | Générer toutes les figures haute résolution (300 DPI) |
| ✅ POST | `/export_csv/<project_id>` | `app.py:1171` | Extraire données brutes courbes en CSV (téléchargement) |

### **Outputs & Fichiers** (9 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ GET | `/outputs/<project_id>/<path:filename>` | `web_routes_outputs.py:104` | Servir fichiers outputs du projet |
| ✅ GET | `/projects/<project_id>/outputs/<path:filename>` | `web_routes_outputs.py:90` | Servir fichiers outputs (chemin alternatif) |
| ✅ GET | `/static/curves/<project_id>/<filename>` | `web_routes_outputs.py:17` | Servir fichiers courbes générés |
| ✅ GET | `/get_outputs_list/<project_id>` | `web_routes_outputs.py:116` | Liste JSON des outputs disponibles (cartes, courbes, rapports) |
| ✅ GET | `/outputs_viewer/<project_id>` | `web_routes_outputs.py:269` | Page visualiseur interactif des outputs |
| ✅ GET | `/download_curves/<project_id>` | `web_routes_outputs.py:32` | Télécharger toutes les courbes (ZIP) |
| ✅ GET | `/download_maps/<project_id>` | `web_routes_outputs.py:61` | Télécharger toutes les cartes (ZIP) |
| ✅ GET | `/generate_pressure_loss_profiles/<project_id>` | `web_routes_outputs.py:177` | Générer profils de perte de charge (PDC) |
| ✅ GET | `/get_pressure_loss_data/<project_id>` | `web_routes_outputs.py:215` | Données PDC en JSON |

### **Rapports & Tableaux de Bord** (7 routes)

| Méthode | Endpoint | Source | Description |
|---------|----------|--------|-------------|
| ✅ GET | `/dashboard/<project_id>` | `web_routes_report.py:11` | Tableau de bord principal projet (HTML) |
| ✅ GET | `/project_dashboard/<project_id>` | `web_routes_report.py:27` | Tableau de bord KPI avancé |
| ✅ GET | `/report/<project_id>` | `web_routes_report.py:35` | Rapport unifié (cartes, courbes, intelligence décisionnelle, feedback) |
| ✅ GET | `/report_files/<project_id>` | `web_routes_report.py:345` | Liste rapports TXT (JSON) |
| ✅ GET | `/report/<project_id>/rapports/<path:filename>` | `web_routes_report.py:309` | Visualiser rapport TXT en lecture seule |
| ✅ GET | `/project/<project_id>/decision_audit_export` | `web_routes_report.py:218` | Télécharger journal d'audit décisionnel (TXT) |
| ✅ POST | `/project/<project_id>/feedback` | `web_routes_report.py:196` | Enregistrer retour terrain pour amélioration continue |

---

## 🚫 Endpoints Desktop (Désactivés)

Ces routes existent dans `app.py` mais retournent des erreurs 410 (Gone) ou des redirections.

| Méthode | Endpoint | Source | Statut |
|---------|----------|--------|--------|
| GET | `/desktop_dashboard/<project_id>` | `app.py:765` | Redirige vers `/dashboard/<project_id>` |
| POST | `/run_desktop_analysis` | `app.py:770` | Retourne 410 Gone |
| GET | `/desktop_workflow_dashboard/<project_id>` | `app.py:1423` | Redirige vers `/dashboard/<project_id>` |
| POST | `/run_desktop_workflow/<project_id>` | `app.py:1428` | Retourne 410 Gone |
| GET | `/get_workflow_status/<project_id>` | `app.py:1436` | Retourne 410 Gone |
| GET | `/migration_dashboard/<project_id>` | `app.py:1444` | Redirige vers `/dashboard/<project_id>` |

---

## ⚠️ Code Mort — Modules Non Enregistrés

Les modules suivants définissent des routes Flask mais **ne sont jamais enregistrés** dans `app.py`. Leurs routes sont du **code mort** (jamais accessibles).

| Module | Routes | Remarque |
|--------|--------|----------|
| `web_core/web_routes_projects.py` | 8 routes | Copies de routes déjà dans `app.py` |
| `web_core/web_routes_simulation.py` | 7 routes | Copies de routes déjà dans `app.py` |
| `web_core/web_routes_network.py` | 1 route | Copie de `/network_data` déjà dans `app.py` |
| `web_core/web_routes_misc.py` | 8 routes | Copies de routes desktop/accueil déjà dans `app.py` |

**Total code mort :** 24 routes dupliquées non enregistrées.

---

## 📊 Statistiques

| Catégorie | Nombre | % |
|-----------|--------|---|
| **Endpoints actifs** | 56 | 100% |
| Configuration & Projets | 8 | 14% |
| Simulation & Configuration | 12 | 21% |
| Workflow Auto Multi-Scénarios | 2 | 4% |
| Extraction de Données | 3 | 5% |
| Chroniques & Bornes | 6 | 11% |
| Cartes & Haute Résolution | 3 | 5% |
| Outputs & Fichiers | 9 | 16% |
| Rapports & Tableaux de Bord | 7 | 13% |
| Desktop (désactivés) | 6 | 11% |
| **Code mort (non enregistré)** | 24 | — |

---

## 🎯 Workflow Complet : Upload → Décision

### Étape 1 : Upload & Création Projet
```
POST /upload          → Création du projet
GET  /load_project    → Chargement des résultats existants
```

### Étape 2 : Configuration Simulation
```
GET /get_simulation_profiles     → Choix du profil de demande
GET /get_simulation_scenarios    → Choix du scénario
GET /get_time_variations         → Choix de la variation temporelle
POST /save_scenario              → (Optionnel) Sauvegarder config
```

### Étape 3 : (Optionnel) Extraction Document
```
POST /extract_simulation_document              → Upload document (PDF/Word/Excel)
GET  /get_document_simulation_defaults         → Récupérer seuils extraits
POST /apply_extraction_to_daily_inputs         → Appliquer aux chroniques
GET  /get_daily_inputs                         → Vérifier chroniques
POST /save_daily_inputs                        → Sauvegarder modifications
```

### Étape 4 : Lancement Simulation
```
POST /run_simulation            → Simulation EPANET (async)
GET  /simulation_status         → Suivi progression
```

### Étape 5 : Consultation Résultats
```
GET /dashboard                  → Tableau de bord
GET /report                     → Rapport unifié
GET /get_outputs_list           → Liste des figures
GET /outputs_viewer             → Visualiseur interactif
```

### Étape 6 : Exports
```
POST /generate_high_res         → Figure HD avec style choisi
POST /generate_all_high_res     → Toutes figures HD (300 DPI)
POST /export_csv                → Données brutes en CSV
GET  /download_curves           → ZIP courbes
GET  /download_maps             → ZIP cartes
```

### Étape 7 : Feedback & Amélioration Continue
```
POST /project/feedback                      → Retour terrain
GET  /project/decision_audit_export         → Journal d'audit
GET  /report/rapports                       → Consultation rapports
```

---

## 🚀 Recommandations

### Priorité Haute
1. **Supprimer les 24 routes mortes** dans `web_routes_projects.py`, `web_routes_simulation.py`, `web_routes_network.py`, `web_routes_misc.py` (code mort, duplications)
2. **Intégrer le workflow auto** (`/run_auto_workflow`) dans le frontend — gain de temps majeur

### Priorité Moyenne
3. **Connecter les bornes métier** (`/get_business_bounds`, `/save_business_bounds`) dans la page Configuration
4. **Connecter le feedback terrain** dans la page Résultats
5. **Connecter les téléchargements groupés** (ZIP courbes/cartes) dans Résultats

### Priorité Basse
6. **Nettoyer les endpoints desktop désactivés** si la migration est définitivement terminée
7. **Connecter le viewer de rapports** (`/report/rapports`) pour lecture rapide sans téléchargement

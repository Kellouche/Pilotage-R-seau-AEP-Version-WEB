# Verdict du Banc de Test Réel des 104 Endpoints HydroPilot SaaS

**Date du test :** `2026-10-28T06:37:01.699923+00:00`  
**Total audité :** `104`  
**Succès (PASS) :** `104` (100.0%)  
**Avertissements (WARN) :** `0`  
**Échecs (FAIL) :** `0`  
**Latence moyenne :** `580.9 ms`  
**Latence P95 :** `363.34 ms`


### 1. Administration SaaS (SuperAdmin) (9 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/admin/licenses` | `superadmin` | `200` | 66.7 ms | ✅ PASS | Console validation BC |
| `GET` | `/admin/licenses/<order_id>/document` | `superadmin` | `200` | 363.34 ms | ✅ PASS | Visualiseur PDF ReportLab |
| `GET` | `/admin/subscribers` | `superadmin` | `200` | 68.16 ms | ✅ PASS | Tableau de bord abonnés |
| `POST` | `/admin/licenses/create-token` | `superadmin` | `302` | 68.6 ms | ✅ PASS | Génération directe clé |
| `POST` | `/admin/subscribers/<org_id>/extend-trial` | `superadmin` | `302` | 45.51 ms | ✅ PASS | Prolongation essai |
| `POST` | `/admin/subscribers/<org_id>/change-plan` | `superadmin` | `302` | 33.34 ms | ✅ PASS | Mutation de formule |
| `POST` | `/admin/subscribers/<org_id>/toggle-status` | `superadmin` | `302` | 33.72 ms | ✅ PASS | Bascule suspension |
| `POST` | `/admin/licenses/<order_id>/reject` | `superadmin` | `302` | 46.8 ms | ✅ PASS | Rejet de bon |
| `POST` | `/admin/licenses/<order_id>/approve` | `superadmin` | `302` | 136.85 ms | ✅ PASS | Approbation BC |

### 2. Organisation & Licences B2B (8 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/organization/collaborators` | `owner_alpha` | `200` | 31.84 ms | ✅ PASS | Gestion d'équipe |
| `POST` | `/organization/collaborators/add` | `owner_alpha` | `302` | 67.52 ms | ✅ PASS | Ajout membre |
| `POST` | `/organization/collaborators/<membership_id>/role` | `owner_alpha` | `302` | 44.72 ms | ✅ PASS | Mise à jour rôle |
| `GET` | `/organization/license` | `owner_alpha` | `200` | 26.35 ms | ✅ PASS | Tableau licence org |
| `GET` | `/organization/license/proforma` | `owner_alpha` | `200` | 19.87 ms | ✅ PASS | Proforma PDF |
| `POST` | `/organization/license/purchase-order` | `owner_alpha` | `302` | 43.2 ms | ✅ PASS | Dépôt bon de commande |
| `POST` | `/organization/license/activate-token` | `owner_alpha` | `302` | 6.23 ms | ✅ PASS | Activation token (test invalidité) |
| `POST` | `/organization/collaborators/<membership_id>/remove` | `owner_alpha` | `302` | 38.04 ms | ✅ PASS | Révocation collaborateur |

### 3. Authentification & Profil (12 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/login` | `anonymous` | `200` | 5.58 ms | ✅ PASS | Page de connexion |
| `GET` | `/register` | `anonymous` | `200` | 8.15 ms | ✅ PASS | Page inscription |
| `GET` | `/forgot_password` | `anonymous` | `200` | 4.26 ms | ✅ PASS | Mot de passe oublié |
| `GET` | `/verify-notice` | `anonymous` | `200` | 5.88 ms | ✅ PASS | Rappel vérification |
| `GET` | `/verify-email` | `anonymous` | `302` | 0.89 ms | ✅ PASS | Validation email |
| `GET` | `/resend-verification` | `anonymous` | `200` | 4.85 ms | ✅ PASS | Réexpédition lien email |
| `GET` | `/api/auth/me` | `owner_alpha` | `200` | 8.24 ms | ✅ PASS | Payload utilisateur connecté |
| `GET` | `/profile` | `owner_alpha` | `200` | 24.63 ms | ✅ PASS | Paramètres du profil |
| `GET` | `/profile/settings` | `owner_alpha` | `200` | 6.83 ms | ✅ PASS | Alias profil settings |
| `GET` | `/logout` | `owner_alpha` | `302` | 1.85 ms | ✅ PASS | Déconnexion |
| `POST` | `/cancel-registration` | `anonymous` | `302` | 0.64 ms | ✅ PASS | Annulation inscription |
| `POST` | `/profile/delete` | `viewer_alpha` | `302` | 2.62 ms | ✅ PASS | Suppression de compte |

### 4. API Asynchrone Jobs (4 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/api/jobs/<job_id>` | `eng_alpha` | `200` | 3.7 ms | ✅ PASS | Polling statut job |
| `GET` | `/api/projects/<project_id>/jobs` | `eng_alpha` | `200` | 2.98 ms | ✅ PASS | Historique jobs du projet |
| `GET` | `/api/projects/<project_id>/simulations` | `eng_alpha` | `200` | 3.54 ms | ✅ PASS | Historique simulations du projet |
| `POST` | `/api/jobs/<job_id>/cancel` | `eng_alpha` | `200` | 63.39 ms | ✅ PASS | Annulation de job |

### 5. Projets & Fichiers INP (9 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/projects` | `eng_alpha` | `200` | 93.38 ms | ✅ PASS | Interface liste des projets |
| `GET` | `/projects_list` | `eng_alpha` | `200` | 67.31 ms | ✅ PASS | API JSON liste projets |
| `GET` | `/load_project/<project_id>` | `eng_alpha` | `200` | 152.24 ms | ✅ PASS | Chargement projet |
| `GET` | `/get_project_results/<project_id>` | `eng_alpha` | `200` | 160.99 ms | ✅ PASS | Résultats complets projet |
| `GET` | `/list_scenarios/<project_id>` | `eng_alpha` | `200` | 4.44 ms | ✅ PASS | Liste scénarios sauvegardés |
| `POST` | `/save_scenario/<project_id>` | `eng_alpha` | `200` | 14.54 ms | ✅ PASS | Sauvegarde scénario |
| `POST` | `/upload` | `eng_alpha` | `200` | 316.73 ms | ✅ PASS | Upload fichier INP |
| `DELETE` | `/delete_project/<project_id>` | `owner_alpha` | `200` | 88.98 ms | ✅ PASS | Suppression projet |
| `GET` | `/load_project/<project_id>` | `owner_beta` | `404` | 5.87 ms | ✅ PASS | Épreuve 404 inter-tenant |

### 6. Configuration Simulation & Variantes (7 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/simulation` | `eng_alpha` | `200` | 15.02 ms | ✅ PASS | Sélecteur projet simulation |
| `GET` | `/simulation/<project_id>` | `eng_alpha` | `200` | 65.18 ms | ✅ PASS | Console configuration simulation |
| `GET` | `/get_simulation_profiles` | `eng_alpha` | `200` | 1.47 ms | ✅ PASS | Profils journaliers |
| `GET` | `/get_simulation_scenarios` | `eng_alpha` | `200` | 0.49 ms | ✅ PASS | Scénarios préconfigurés |
| `GET` | `/get_time_variations` | `eng_alpha` | `200` | 0.4 ms | ✅ PASS | Variations temporelles |
| `POST` | `/apply_variant` | `eng_alpha` | `200` | 267.3 ms | ✅ PASS | Variante hydraulique |
| `POST` | `/run_web_simulation` | `eng_alpha` | `200` | 46470.95 ms | ✅ PASS | Lancement web simulation |

### 7. Workflow Automatique & Chroniques (12 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/simulation_status/<project_id>` | `eng_alpha` | `200` | 1.23 ms | ✅ PASS | Polling progression |
| `GET` | `/get_daily_inputs/<project_id>` | `eng_alpha` | `200` | 12.51 ms | ✅ PASS | Chroniques journalières |
| `POST` | `/save_daily_inputs/<project_id>` | `eng_alpha` | `200` | 2.63 ms | ✅ PASS | Sauvegarde chroniques |
| `GET` | `/get_business_bounds/<project_id>` | `eng_alpha` | `200` | 1.35 ms | ✅ PASS | Bornes métier débits |
| `POST` | `/save_business_bounds/<project_id>` | `eng_alpha` | `200` | 1.61 ms | ✅ PASS | Sauvegarde bornes métier |
| `GET` | `/get_document_simulation_defaults/<project_id>` | `eng_alpha` | `200` | 0.98 ms | ✅ PASS | Seuils extraits |
| `POST` | `/stop_simulation/<project_id>` | `eng_alpha` | `200` | 3.15 ms | ✅ PASS | Arrêt simulation |
| `POST` | `/extract_simulation_document` | `eng_alpha` | `400` | 0.64 ms | ✅ PASS | Extraction document |
| `POST` | `/apply_extraction_to_daily_inputs` | `eng_alpha` | `400` | 1.21 ms | ✅ PASS | Injection chroniques |
| `POST` | `/run_auto_workflow` | `eng_alpha` | `200` | 10.03 ms | ✅ PASS | Screening auto Phase 1 |
| `POST` | `/run_auto_workflow_continue` | `eng_alpha` | `400` | 0.99 ms | ✅ PASS | Workflow auto Phase 2 |
| `POST` | `/run_simulation` | `eng_alpha` | `200` | 111.71 ms | ✅ PASS | Lancement simulation async |

### 8. Cartographie & Chemins Critiques (4 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/network_data/<project_id>` | `eng_alpha` | `200` | 75.52 ms | ✅ PASS | Topologie réseau carte |
| `GET` | `/get_critical_paths_data/<project_id>` | `eng_alpha` | `200` | 317.94 ms | ✅ PASS | Données chemins critiques |
| `GET` | `/get_critical_paths_list/<project_id>` | `eng_alpha` | `200` | 87.82 ms | ✅ PASS | Liste chemins critiques |
| `GET` | `/simulation_results/<project_id>` | `eng_alpha` | `200` | 66.35 ms | ✅ PASS | Résultats cartographiques |

### 9. Rapports & Tableaux de Bord (7 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/dashboard/<project_id>` | `eng_alpha` | `200` | 125.73 ms | ✅ PASS | Dashboard principal |
| `GET` | `/project_dashboard/<project_id>` | `eng_alpha` | `200` | 25.53 ms | ✅ PASS | Tableau KPI avancé |
| `GET` | `/report/<project_id>` | `eng_alpha` | `200` | 160.22 ms | ✅ PASS | Rapport d'audit unifié |
| `GET` | `/report_files/<project_id>` | `eng_alpha` | `200` | 7.43 ms | ✅ PASS | Liste rapports TXT |
| `GET` | `/report_text/<project_id>` | `eng_alpha` | `200` | 34.49 ms | ✅ PASS | Visualiseur texte |
| `GET` | `/project/<project_id>/decision_audit_export` | `eng_alpha` | `200` | 16.58 ms | ✅ PASS | Journal d'audit décisionnel |
| `POST` | `/project/<project_id>/feedback` | `eng_alpha` | `200` | 3.75 ms | ✅ PASS | Feedback utilisateur |

### 10. Exports Haute Résolution & CSV (4 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/get_export_styles` | `eng_alpha` | `200` | 7.91 ms | ✅ PASS | Styles graphiques HD |
| `POST` | `/generate_high_res/<project_id>` | `eng_alpha` | `400` | 0.76 ms | ✅ PASS | Génération planche HD |
| `POST` | `/generate_all_high_res/<project_id>` | `eng_alpha` | `200` | 2056.39 ms | ✅ PASS | Génération toutes planches HD |
| `POST` | `/export_csv/<project_id>` | `eng_alpha` | `200` | 182.13 ms | ✅ PASS | Téléchargement CSV |

### 11. Visualisation & Outputs (13 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/outputs/<project_id>` | `eng_alpha` | `200` | 28.64 ms | ✅ PASS | Visualiseur outputs |
| `GET` | `/outputs_viewer/<project_id>` | `eng_alpha` | `200` | 14.59 ms | ✅ PASS | Alias outputs viewer |
| `GET` | `/get_outputs_list/<project_id>` | `eng_alpha` | `200` | 160.44 ms | ✅ PASS | Index des fichiers outputs |
| `GET` | `/get_data_csv_list/<project_id>` | `eng_alpha` | `200` | 3.67 ms | ✅ PASS | Index fichiers CSV |
| `GET` | `/download_curves/<project_id>` | `eng_alpha` | `200` | 913.64 ms | ✅ PASS | Téléchargement ZIP courbes |
| `GET` | `/download_maps/<project_id>` | `eng_alpha` | `200` | 1114.94 ms | ✅ PASS | Téléchargement ZIP cartes |
| `GET` | `/download_data_csv/<project_id>` | `eng_alpha` | `200` | 252.03 ms | ✅ PASS | Téléchargement ZIP CSV |
| `GET` | `/generate_pressure_loss_profiles/<project_id>` | `eng_alpha` | `200` | 5509.16 ms | ✅ PASS | Génération profils PDC |
| `GET` | `/get_pressure_loss_data/<project_id>` | `eng_alpha` | `200` | 16.8 ms | ✅ PASS | Données PDC JSON |
| `GET` | `/static/curves/<project_id>/<filename>` | `eng_alpha` | `200` | 10.56 ms | ✅ PASS | Distribution fichier courbe |
| `GET` | `/data_csv/<project_id>/<filename>` | `eng_alpha` | `404` | 9.08 ms | ✅ PASS | Distribution fichier CSV |
| `GET` | `/projects/<project_id>/outputs/<path:filename>` | `eng_alpha` | `404` | 9.66 ms | ✅ PASS | Fichier de sortie projet |
| `GET` | `/outputs/<project_id>/<path:filename>` | `eng_alpha` | `404` | 12.41 ms | ✅ PASS | Distribution artefacts outputs |

### 12. Unités, Tarifs & Système (15 routes)

| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |
|:---:|---|:---:|:---:|:---:|:---:|---|
| `GET` | `/get_units/<project_id>` | `eng_alpha` | `200` | 4.6 ms | ✅ PASS | Lecture unités INP |
| `POST` | `/save_units/<project_id>` | `eng_alpha` | `200` | 2.85 ms | ✅ PASS | Sauvegarde unités |
| `GET` | `/` | `anonymous` | `200` | 10.96 ms | ✅ PASS | Landing page vitrine |
| `GET` | `/pricing` | `anonymous` | `302` | 0.55 ms | ✅ PASS | Grille tarifaire |
| `GET` | `/tarifs` | `anonymous` | `302` | 0.53 ms | ✅ PASS | Alias tarifs |
| `GET` | `/health` | `anonymous` | `200` | 0.49 ms | ✅ PASS | Healthcheck conteneur |
| `GET` | `/ready` | `anonymous` | `200` | 2.13 ms | ✅ PASS | Readiness probe |
| `GET` | `/favicon.ico` | `anonymous` | `204` | 0.45 ms | ✅ PASS | Favicon |
| `GET` | `/static/<path:filename>` | `anonymous` | `200` | 1.36 ms | ✅ PASS | Fichier CSS statique |
| `GET` | `/desktop_dashboard/<project_id>` | `eng_alpha` | `302` | 0.61 ms | ✅ PASS | Redirection legacy desktop |
| `GET` | `/desktop_workflow_dashboard/<project_id>` | `eng_alpha` | `302` | 0.59 ms | ✅ PASS | Redirection workflow desktop |
| `GET` | `/migration_dashboard/<project_id>` | `eng_alpha` | `302` | 0.6 ms | ✅ PASS | Redirection migration |
| `POST` | `/run_desktop_analysis` | `eng_alpha` | `410` | 0.59 ms | ✅ PASS | Endpoint obsolète (410 Gone) |
| `POST` | `/run_desktop_workflow/<project_id>` | `eng_alpha` | `410` | 0.58 ms | ✅ PASS | Endpoint obsolète (410 Gone) |
| `GET` | `/get_workflow_status/<project_id>` | `eng_alpha` | `410` | 0.56 ms | ✅ PASS | Endpoint obsolète (410 Gone) |
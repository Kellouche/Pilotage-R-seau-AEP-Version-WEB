# Documentation Complète des Endpoints API — HydroPilot SaaS

**Dernière mise à jour :** 26 décembre 2026  
**Exhaustivité :** `tests/test_documentation_routes.py` échoue si une route manque ici ou n'existe plus  
**Architecture :** Application Factory Flask (`hydropilot.create_app`), Multi-Tenant PostgreSQL, Stockage S3/MinIO, Worker Asynchrone, RBAC et Console Opérateur SaaS.

---

## Introduction

Cette documentation décrit l'ensemble des endpoints disponibles dans l'écosystème **HydroPilot SaaS** pour le pilotage, la simulation, l'optimisation hydraulique des réseaux d'Alimentation en Eau Potable (AEP), ainsi que la gestion multi-tenant, la gouvernance d'équipe, la facturation B2B/B2G et l'administration de plateforme.

### Cibles Utilisateurs & Rôles

- **SuperAdmin Plateforme (`is_superadmin = True`)** : Opérateur SaaS, pilotage du parc abonnés, validation des bons de commande administratifs, génération de clés de licences, métriques consolidées DZD.
- **Direction / Responsable BET (`role = 'owner'` ou `'admin'`)** : Administration de l'organisation locataire (`org_id`), gestion des collaborateurs, souscription aux plans, consultation des factures proforma.
- **Ingénieurs Hydrauliciens (`role = 'engineer'`)** : Import de modèles `.inp`, calculs hydrauliques, analyse des chemins critiques, comparaison de variantes, exports haute résolution.
- **Observateurs / Décideurs (`role = 'viewer'`)** : Consultation des tableaux de bord, rapports d'audit et cartes en lecture seule.

### Règle d’accès aux projets

Toute route non publique exige un acteur authentifié (session ou clé d’API). Pour un `project_id` présent dans l’adresse, un paramètre, un formulaire ou un corps JSON, l’accès est ensuite décidé par `core/acces_projet.py` :

- projet de l’organisation de l’acteur → accès propriétaire (les écritures demandent au moins le rôle `engineer`) ;
- projet de démonstration (`SC2026-Base`, `demo-model`) → lecture seule pour toute organisation ;
- projet uniquement présent sur disque → accessible seulement à l’organisation dont le slug vaut `ORG_PROJETS_LOCAUX` (vide par défaut : refus) ;
- autre organisation ou projet inexistant → **404** identique, sans révéler l’existence du projet.

Les routes à `job_id` suivent la même règle : job d’une autre organisation ou inconnu → 404.

---

## 1. Administration SaaS & Opérateur Plateforme
*Module : `web_core/web_routes_admin.py` (`bp_admin`, préfixe `/admin`)*  
*Protection : `@require_superadmin` — Règle d'invisibilité stricte (HTTP 404 pour les comptes non-superadmin).*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/admin/licenses` | Console de validation des bons de commande, statistiques globales DZD et génération directe |
| GET | `/admin/`, `/admin/cockpit` | Console unique du super-administrateur (commandes, abonnés, licences, devis) |
| POST | `/admin/licenses/<order_id>/approve` | Approbation officielle d'un bon de commande et activation immédiate de licence |
| POST | `/admin/licenses/<order_id>/quick-approve` | Validation en un clic, sans formulaire |
| POST | `/admin/licenses/<order_id>/reject` | Rejet d'un bon de commande avec motif officiel notifié |
| GET | `/admin/licenses/<order_id>/document` | Visualiseur PDF officiel du Bon de Commande (ReportLab à la volée si manquant) |
| POST | `/admin/licenses/create-token` | Génération directe d'un jeton de licence pour une organisation cliente |
| GET | `/admin/metrics` | Métriques métier au format texte de Prometheus : simulations par état (origine et 30 jours), durée médiane des simulations abouties, artefacts stockés ; super-administrateur uniquement |
| POST | `/admin/proforma/stream` | Aperçu du devis ou de la proforma (PDF affiché). Formulaire uniquement : nom, contact et courriel ne passent jamais dans l'adresse |
| POST | `/admin/proforma/generate` | Téléchargement du devis ou de la proforma (PDF en pièce jointe), mêmes champs de formulaire |
| POST | `/admin/proforma/send-email` | Envoi du devis ou de la proforma au client, en pièce jointe |
| GET | `/admin/subscribers` | Annuaire et suivi consolidé du parc d'abonnés (jours restants, projets, ingénieurs) |
| POST | `/admin/subscribers/<org_id>/extend-trial` | Prolongation rapide de la période d'évaluation (+14 jours par défaut) |
| POST | `/admin/subscribers/<org_id>/change-plan` | Mutation manuelle de formule (`bet`, `exploitation`, `education`) et statut |
| POST | `/admin/subscribers/<org_id>/toggle-status` | Suspension conservatoire ou réactivation immédiate d'une organisation |

---

## 2. Organisation, Collaborateurs & Facturation B2B
*Module : `web_core/web_routes_organization.py` (`bp_organization`, préfixe `/organization`)*  
*Protection : `@require_collaborators_access` et `@require_auth`.*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/organization/collaborators` | Annuaire d'équipe et contrôle des quotas de collaborateurs par plan |
| POST | `/organization/collaborators/add` | Ajout d'un membre (invitation ou rattachement avec mot de passe temporaire) |
| POST | `/organization/collaborators/<membership_id>/role` | Mise à jour du rôle RBAC sous contrôle hiérarchique strict |
| POST | `/organization/collaborators/<membership_id>/remove` | Révocation d'un collaborateur (préservation des projets de l'org) |
| GET | `/organization/license` | Tableau de bord de la licence d'organisation, compte à rebours et historique |
| POST | `/organization/license/purchase-order` | Soumission officielle de bon de commande administratif avec fichier scanné |
| GET, POST | `/organization/license/proforma` | Génération et téléchargement instantané d'une facture proforma officielle (PDF) |
| POST | `/organization/license/activate-token` | Activation d'une licence par saisie d'un jeton officiel (`HP-LIC-...`) |

---

## 3. Authentification, Sécurité & Profils
*Module : `web_core/web_routes_auth.py` (`bp_auth`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET, POST | `/login` | Connexion utilisateur sécurisée (Argon2id, cookies HTTPOnly/SameSite) |
| GET, POST | `/register` | Inscription nouvelle organisation avec choix du type de structure et essai 14j |
| GET, POST | `/logout` | Déconnexion et purge de la session |
| GET | `/verify-email` | Validation de l'adresse email par jeton sécurisé |
| GET | `/verify-notice` | Écran de rappel d'email non vérifié |
| GET, POST | `/resend-verification` | Réexpédition de l'email transactionnel d'activation |
| GET, POST | `/forgot_password` | Demande de réinitialisation de mot de passe par email |
| GET, POST | `/reset_password/<token>` | Nouveau mot de passe depuis le lien reçu (une heure, usage unique) |
| GET, POST | `/profile/confirmer-adresse/<jeton>` | Confirmation d'une nouvelle adresse de connexion (24 heures, usage unique) |
| GET, POST | `/profile` | Paramètres du profil utilisateur (nom, organisation, changement mot de passe) |
| GET, POST | `/profile/settings` | Même page que `/profile` |
| GET | `/profile/export` | Téléchargement des données personnelles de l'utilisateur connecté (JSON, sans mot de passe ni clé) |
| POST | `/profile/delete` | Suppression définitive du compte ; seul membre de son organisation : organisation, projets et leurs fichiers (stockage et dossiers locaux) effacés |
| POST | `/cancel-registration` | Annulation d'une inscription en attente |
| GET | `/api/auth/me` | Informations de l'utilisateur connecté (JSON) |

---

## 4. API Asynchrone Jobs & Historique
*Module : `web_core/web_routes_workflow.py` (`bp_workflow`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/api/jobs/<job_id>` | Suivi de progression temps réel d'un job de calcul asynchrone (JSON) |
| POST | `/api/jobs/<job_id>/cancel` | Annulation immédiate d'un job de calcul en cours d'exécution |
| GET, POST | `/simulation/<project_id>/avis-fin` | Email à la fin du calcul en cours, à l'adresse du compte connecté. GET : `en_cours`, `possible`, `demande`. POST `voulu` (booléen) ; 409 si l'envoi est impossible ou le calcul terminé |
| GET | `/api/projects/<project_id>/jobs` | Historique de tous les jobs asynchrones rattachés à un projet |
| GET | `/api/projects/<project_id>/simulations` | Historique des simulations enregistrées avec 23 KPIs de synthèse (JSON) |

---

## 5. Gestion des Projets & Fichiers INP
*Module : `web_core/web_routes_projects.py` (`bp_projects`)*  
*Protection : `@require_project_access` (cloisonnement strict par `org_id`).*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| POST | `/upload` | Téléversement sécurisé de fichier `.inp` EPANET et création de projet SaaS |
| GET | `/projects` | Interface de consultation de la liste des projets de l'organisation (HTML) |
| GET | `/projects_list` | Liste des projets de l'organisation et des démonstrations (clé `demonstrations`) au format JSON |
| POST | `/projets/<project_id>/copier` | Copie du modèle d'une démonstration dans l'organisation active (201 ; `engineer` min ; 404 hors démo ; mêmes quotas que `/upload`) |
| DELETE | `/delete_project/<project_id>` | Archivage / suppression sécurisée d'un projet et de ses artefacts |
| GET | `/load_project/<project_id>` | Chargement des métadonnées et résultats d'un projet (JSON) |
| GET | `/get_project_results/<project_id>` | Résultats consolidés du projet (JSON, compressé si le navigateur l'accepte ; sans le détail nœud par nœud des heures critiques, gardé dans le fichier du projet) |
| POST | `/save_scenario/<project_id>` | Sauvegarde d'un scénario de fonctionnement paramétré |
| GET | `/list_scenarios/<project_id>` | Liste des scénarios enregistrés pour un projet |

---

## 6. Simulation & Paramétrage Hydraulique
*Module : `web_core/web_routes_simulation.py` (`bp_simulation`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/simulation` | Sélecteur de projet pour paramétrage de simulation |
| GET | `/simulation/<project_id>` | Atelier de simulation EPANET : réglages (profil de demande, durée, plages admissibles), plan du réseau coloré par le dernier calcul, lancement. Filtré par organisation (404 sinon) |
| GET | `/simulation/<project_id>/resultats` | Résultats de la dernière simulation, page distincte de l'atelier, lue comme une décision : barre latérale (sommaire et tableau de bord), puis 1. Décision (verdict, confiance, décision du coordinateur), 2. Diagnostic (pressions, vitesses, chemins critiques : constat, plan et histogramme, tableau et courbe, actions liées ; export SVG des plans), 3. Leviers (actions par horizon, les trois priorités en premier, avec retour terrain via `POST /project/<project_id>/feedback`, variantes, thèses des agents), 4. Fiabilité (données terrain, hypothèses et seuils). Filtré par organisation (404 sinon) |
| GET | `/get_simulation_profiles` | Ce que dit le modèle : `demande` (`nom`, `base_m3h`, `courbe` de 24 coefficients, `fixe_m3h` des gros consommateurs mesurés, `motifs`, `calage`), `profils` enregistrés du projet, `references` : profils publiés avec leur source ([ADR 0032](adr/0032-profils-de-reference.md)), durée (`duree_modele_h`, `duree_proposee`) ; `avertissements` : altitudes à 0 m douteuses ; `pression_requise` : `{metres, texte}` lue dans le fichier (`REQUIRED PRESSURE`), `null` si absente |
| POST | `/profils_demande/<project_id>` | Enregistre un profil de demande : `nom`, `multiplicateur` (supérieur à 0, 10 au plus), `courbe` (24 coefficients de 0 à 20, ou `null` pour celles du modèle). Rôle ingénieur ; **400** si une valeur est impossible, si le nom est réservé ou déjà pris ([ADR 0031](adr/0031-profil-de-demande.md)) |
| PUT | `/profils_demande/<project_id>/<identifiant>` | Nouveau nom ou nouvelles valeurs ; ce qui n'est pas envoyé ne change pas. **404** si le profil n'existe plus |
| DELETE | `/profils_demande/<project_id>/<identifiant>` | Supprime le profil ; les calculs déjà faits ne changent pas |
| GET | `/get_time_variations` | Options de durées temporelles de calcul (24h, 48h, 7 jours) |
| POST | `/apply_variant` | Application d'une variante hydraulique (vannes, réhabilitation) |

---

## 7. Moteur de Workflow & Traitement Documentaire
*Module : `web_core/web_routes_workflow.py` (`bp_workflow`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| POST | `/run_simulation` | Lancement de simulation EPANET via job asynchrone ; **409** (`deja_en_cours`) si un calcul récent est déjà marqué en cours pour le projet |
| GET | `/simulation_status/<project_id>` | Statut et progression de la simulation en cours (polling front) ; `resultats_disponibles` (résultats lisibles, quel que soit l'état du calcul) et `resultats_anterieurs` (dernier calcul non abouti) |
| POST | `/stop_simulation/<project_id>` | Arrêt d'urgence de la simulation active du projet |
| POST | `/run_auto_workflow` | Comparaison de 2 à 4 profils de demande (`comparer` : codes, `NORMAL` pour celui du modèle, `P1`… pour les profils enregistrés, `R1`… pour ceux de référence) ; **400** si le choix est impossible ; **409** si un calcul est déjà en cours |
| POST | `/run_auto_workflow_continue` | Calcul détaillé du profil choisi (`selected_scenario`, code du profil, sinon le plus défavorable) ; **400** s'il n'est pas dans la comparaison ; **409** si un calcul est déjà en cours |
| POST | `/extract_simulation_document` | Extraction de données depuis Word, Excel, PDF, TXT ou JSON |
| GET | `/get_document_simulation_defaults/<project_id>` | Récupération des seuils extraits du document |
| GET | `/get_business_bounds/<project_id>` | Bornes métier d'entrée de réseau (débits min/max) |
| POST | `/save_business_bounds/<project_id>` | Sauvegarde des bornes métier d'entrée |

---

## 8. Cartographie, Topologie & Chemins Critiques
*Module : `web_core/web_routes_network.py` (`bp_network`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/network_data/<project_id>` | Données topologiques réseau pour rendu cartographique (nœuds, conduites) ; par conduite, `rugosite` (mm pour Darcy-Weisbach) ; `formule_perte` du modèle ([ADR 0034](adr/0034-rugosite-a-la-place-du-materiau.md)) |
| GET | `/get_critical_paths_data/<project_id>` | Données géométriques des chemins critiques (goulots d'étranglement) |
| GET | `/get_critical_paths_list/<project_id>` | Liste hiérarchisée des branches sous forte perte de charge |
| GET | `/simulation_results/<project_id>` | Distribution spatiale des résultats de simulation |

---

## 9. Rapports d'Audit & Tableaux de Bord
*Module : `web_core/web_routes_report.py` (`bp_report`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/dashboard/<project_id>` | Redirection (302) vers `/simulation/<project_id>/resultats` : tableau de bord fusionné dans la page de résultats |
| GET | `/project_dashboard/<project_id>` | Redirection (302) vers `/simulation/<project_id>/resultats` : tableau de bord avancé fusionné dans la page de résultats |
| GET | `/report/<project_id>` | Note de résultats imprimable (conclusion, indicateurs, figures, agents, actions, fiabilité, retours terrain) |
| GET | `/report_files/<project_id>` | Inventaire des rapports textuels disponibles |
| GET | `/report/<project_id>/rapports/<path:filename>` | Visualisation en ligne d'un rapport textuel |
| GET | `/report_text/<project_id>` | Dernier rapport textuel du projet |
| GET | `/project/<project_id>/decision_audit_export` | Export du journal d'audit décisionnel |
| POST | `/project/<project_id>/feedback` | Collecte des observations et validations terrain (JSON : `action`, `observed_result`, `effectiveness`, `operator`, `notes`) ; plus appelé par l'interface depuis le 24/12/2026 (la saisie passe par `/donnees_terrain`), les comptes rendus déjà enregistrés restent affichés dans la note |

---

## 10. Exports Haute Résolution & Données Brutes
*Module : `web_core/web_routes_export.py` (`bp_export`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/get_export_styles` | Styles graphiques certifiés disponibles (DPI, palettes de couleurs) |
| POST | `/generate_high_res/<project_id>` | Génération à la demande d'une figure dans un style choisi (72 à 600 DPI, processus à part) ; **404** hors du projet, **503** serveur occupé |
| POST | `/generate_all_high_res/<project_id>` | Génération en lot des figures à 300 DPI du dernier calcul (processus à part) ; **409** pendant un calcul, **503** serveur occupé |

---

## 11. Gestion des Sorties & Visualisation
*Module : `web_core/web_routes_outputs.py` (`bp_outputs`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/outputs/<project_id>` | Galerie des sorties graphiques (classement, vignettes, visionneuse, exports) |
| GET | `/outputs_viewer/<project_id>` | Ancienne adresse de la galerie des sorties |
| GET | `/get_outputs_list/<project_id>` | Index structuré des graphiques, cartes et rapports |
| GET | `/static/curves/<project_id>/<filename>` | Distribution sécurisée des courbes de performance |
| GET | `/data_csv/<project_id>/<filename>` | Distribution des fichiers CSV exportés |
| GET | `/get_data_csv_list/<project_id>` | Liste des fichiers de données brutes |
| GET | `/outputs/<project_id>/<path:filename>` | Accès sécurisé aux fichiers de sortie bruts EPANET |
| GET | `/projects/<project_id>/outputs/<path:filename>` | Même fichier, à l'adresse écrite dans les résultats |
| GET | `/download_curves/<project_id>` | Archive ZIP groupée de toutes les courbes temporelles |
| GET | `/download_maps/<project_id>` | Archive ZIP groupée des cartes thématiques |
| GET | `/download_data_csv/<project_id>` | Archive ZIP groupée des exports tabulaires |
| GET | `/generate_pressure_loss_profiles/<project_id>` | Génération des profils de pertes de charge linéaires |
| GET | `/get_pressure_loss_data/<project_id>` | Données numériques des pertes de charge |

### Galerie des sorties
*Module : `web_core/web_routes_galerie.py` (`bp_galerie`) — `require_project_access` (404 discret, ADR 0002)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/galerie/<project_id>/figures` | Figures classées (thèmes, titres français, doublons, figures écartées, calcul antérieur) et documents |
| GET | `/galerie/<project_id>/vignette/<path:chemin>` | Vignette WebP (640 px) d'une figure du dossier des sorties, mise en cache |
| GET | `/galerie/<project_id>/plans` | Données des cartes interactives : profils de chute de pression par source (CSV déjà écrits), bilan des avertissements EPANET par scénario (`bilan_epanet`, `{}` pour un calcul antérieur), réseau futur proposé (variante retenue, `regles` = nombre de règles réellement écrites dans son modèle ; `.inp` confiné au projet ou ArtifactStore de l'organisation, sinon `null`) et seuils du calcul ; lecture seule |

### Qualité du modèle
*Module : `web_core/web_routes_qualite.py` (`bp_qualite`) — `require_project_access` (404 discret, ADR 0002) ; analyse : `core/qualite_modele.py`, lecture seule*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/modele/<project_id>` | Page « Qualité du modèle » : constats, carte et tableau par classe |
| GET | `/modele/<project_id>/qualite` | Diamètres, longueurs, rugosités et matériaux par classe, constats sur les unités, corrections possibles avec leur effet ; `?constats=1` : les constats seuls ; 422 si le fichier est illisible |
| GET | `/arret/<project_id>` | Page « Arrêt d'ouvrage » ([ADR 0028](adr/0028-arret-d-ouvrage.md)) |
| GET | `/arret/<project_id>/ouvrages` | Ouvrages qui peuvent être arrêtés (déjà à l'arrêt dans le modèle : `arrete`), plan du réseau et état de la simulation normale ; 422 si le fichier est illisible |
| GET | `/arret/<project_id>/reference` | État de la simulation normale : `valable`, `perimee` (avec `raison`), `absente` ou `en_cours`, et réglages à lui donner |
| POST | `/arret/<project_id>/comparer` | Comparaison sans et avec l'arrêt, sans rien écrire dans le projet : `type`, `ouvrages`, `debut` (heure d'horloge), `duree` (1 à 24 h), `creneaux` (`auto` : les 24 heures de début si c'est rapide, sinon leur durée estimée) ; 409 sans simulation normale valable, 422 si l'arrêt ne peut pas être calculé |
| POST | `/arret/<project_id>/creneaux` | Le même arrêt commencé aux `heures` demandées (0 à 23), pour des travaux ou un entretien. Calcule par lots d'environ 40 secondes et rend les heures faites ; la page redemande les autres |
| GET | `/incendie/<project_id>` | Page « Incendie » ([ADR 0035](adr/0035-incendie.md)) |
| GET | `/incendie/<project_id>/reseau` | Plan du réseau, points où placer un poteau (`jonctions`), nombre de poteaux admis et état de la simulation normale ; 422 si le fichier est illisible |
| GET | `/incendie/<project_id>/reference` | État de la simulation normale, comme `/arret/<project_id>/reference` |
| POST | `/incendie/<project_id>/verifier` | Débit disponible à chaque poteau et effet d'un incendie, sans rien écrire dans le projet : `poteaux` (30 au plus), `debit` (5 à 500 m³/h), `duree` (1 à 6 h), `pression` à garder (0 à 50 m), à l'heure de plus forte consommation ; 409 sans simulation normale valable, 422 si le calcul est impossible |
| GET | `/secheresse/<project_id>` | Page « Sécheresse » ([ADR 0037](adr/0037-secheresse.md)) |
| GET | `/secheresse/<project_id>/reseau` | Plan du réseau, points où un apport peut arriver (`jonctions`) et état de la simulation normale ; 422 si le fichier est illisible |
| GET | `/secheresse/<project_id>/reference` | État de la simulation normale, comme `/arret/<project_id>/reference` |
| POST | `/secheresse/<project_id>/sources` | Sources qui alimentent le réseau et eau donnée un jour normal, sources fermées, point le mieux relié, tour d'eau possible ou non ; 409 sans simulation normale valable |
| POST | `/secheresse/<project_id>/calculer` | Eau reçue par chaque point, sans rien faire et pour chaque réponse, sans rien écrire dans le projet : `sources`, `manque` (10, 20, 30, 40 ou 50 %), `plafond` (les autres sources ne donnent pas plus qu'un jour normal), `apport` (`null`, ou `point` et `volume` de 1 à 1 000 000 m³ par jour) ; 409 sans simulation normale valable, 422 si le calcul est impossible |
| POST | `/modele/<project_id>/unites` | Correction des unités confirmée (rôle ingénieur) : `mode` = `valeurs`, `unite` (avec `unite`) ou `retablir`, et `empreinte` du fichier montré. Original gardé dans `originaux/`, trace dans le journal d'audit ; 400 si EPANET n'ouvre pas le modèle corrigé, 409 si un calcul est en cours ou si le modèle a changé |

### Données terrain

*Module : `web_core/web_routes_terrain.py` (`bp_terrain`) — `require_project_access` (404 discret, ADR 0002) ; règles : ADR 0010*

| Méthode | Route | Description |
|---|---|---|
| GET | `/donnees_terrain/<project_id>` | Relevés, gros consommateurs, profil horaire, calage et profil du modèle |
| POST | `/donnees_terrain/<project_id>` | Enregistrement (refus complet si une ligne est fausse ; calage impossible : relevés gardés, calage non appliqué, raison dans `calage_refuse`) |
| POST | `/donnees_terrain/<project_id>/apercu` | Relevés face au calcul EPANET et coefficient de calage, sans enregistrer ; `repere` (`element`, `grandeur`) ajoute la série calculée de l'élément ouvert |
| POST | `/modification_debit/<project_id>/apercu` | Effet d'un débit ajouté ou retiré (`modification_debit` : `noeud` ou `null` pour tout le réseau, `debit_ls`), avec les réglages de l'atelier : deux calculs EPANET, sans enregistrer (ADR 0011) |
| POST | `/donnees_terrain/<project_id>/importer` | Lecture d'un fichier CSV ou Excel de relevés, sans enregistrer |

---

## 12. Unités de Mesure & Système
*Modules : `web_core/web_routes_units.py` (`bp_units`) et `web_core/web_routes_misc.py` (`bp_misc`)*

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/get_units/<project_id>` | Unités de mesure hydrauliques détectées dans le fichier `.inp` |
| POST | `/save_units/<project_id>` | Enregistrement des préférences d'unités de l'ingénieur |
| GET | `/` | Page d'accueil publique / Landing page avec présentation de l'offre |
| GET | `/tarifs` (ou `/pricing`) | Grille tarifaire publique en Dinars Algériens (DZD) |
| GET | `/health` | Healthcheck applicatif pour Docker / Kubernetes / reverse proxy |
| GET | `/ready` | Interroge la base de données et le stockage : 200 si les deux répondent, 503 sinon (`unavailable`, sans détail ; l'erreur exacte est dans le journal du serveur) |
| GET | `/favicon.ico` | Favicon officiel |
| GET | `/design` | Référentiel visuel du design system (environnements `development` et `testing` uniquement ; 404 ailleurs) |
| GET | `/desktop_dashboard/<project_id>`, `/desktop_workflow_dashboard/<project_id>`, `/migration_dashboard/<project_id>` | Anciennes adresses : renvoient vers le tableau de bord du projet |
| GET, POST | `/get_workflow_status/<project_id>`, `/run_desktop_workflow/<project_id>`, `/run_desktop_analysis` | Version de bureau retirée : réponse 410 |


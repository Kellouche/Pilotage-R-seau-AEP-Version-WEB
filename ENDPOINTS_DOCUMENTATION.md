# 📋 Documentation Complète des Endpoints

## 🎯 Endpoints Utilisés dans le Frontend

### **Configuration & Projets**
- ✅ `GET /` - Page d'accueil
- ✅ `POST /upload` - Upload fichier INP et création projet
- ✅ `GET /projects` - Liste tous les projets
- ✅ `DELETE /delete_project/<project_id>` - Suppression projet
- ✅ `GET /load_project/<project_id>` - Chargement projet
- ✅ `GET /simulation/<project_id>` - Page simulation
- ✅ `GET /network_data/<project_id>` - Données réseau pour carte

### **Simulation & Workflow**
- ✅ `POST /run_simulation` - Lancer simulation EPANET
- ✅ `GET /simulation_status/<project_id>` - Statut simulation en cours
- ✅ `GET /get_project_results/<project_id>` - Résultats complets
- ✅ `GET /get_simulation_profiles` - Profils disponibles (patterns)
- ✅ `GET /get_simulation_scenarios` - Scénarios disponibles
- ✅ `GET /get_time_variations` - Variations temporelles

### **Extraction de Données (NOUVEAU)**
- ✅ `POST /extract_simulation_document` - Extraire données depuis Word/Excel/PDF/TXT/JSON
- ✅ `GET /get_document_simulation_defaults/<project_id>` - Récupérer seuils extraits
- ✅ `POST /apply_extraction_to_daily_inputs` - Appliquer données extraites aux chroniques

### **Outputs & Rapports**
- ✅ `GET /outputs/<project_id>/<path:filename>` - Servir fichiers outputs
- ✅ `GET /get_outputs_list/<project_id>` - Liste figures disponibles
- ✅ `GET /report_files/<project_id>` - Liste rapports TXT
- ✅ `GET /dashboard/<project_id>` - Tableau de bord projet
- ✅ `GET /report/<project_id>` - Rapport unifié
- ✅ `GET /outputs_viewer/<project_id>` - Visualiseur interactif

---

## 🔍 Endpoints NON Utilisés (Potentiel d'Amélioration)

### **Workflow Automatique Multi-Scénarios**
- ❌ `POST /run_auto_workflow` - **Phase 1**: Screening multi-scénarios sans simulation détaillée
- ❌ `POST /run_auto_workflow_continue` - **Phase 2**: Simulation détaillée après confirmation
  - **Utilité**: Tester automatiquement plusieurs scénarios et choisir le meilleur
  - **Intégration suggérée**: Bouton "Analyse Multi-Scénarios" dans l'onglet Simulation

### **Gestion des Scénarios**
- ❌ `POST /save_scenario/<project_id>` - Sauvegarder scénario personnalisé
- ❌ `GET /list_scenarios/<project_id>` - Lister scénarios sauvegardés
  - **Utilité**: Sauvegarder/charger configurations de simulation
  - **Intégration suggérée**: Dropdown "Charger scénario" dans Configuration

### **Variantes Hydrauliques**
- ❌ `POST /apply_variant` - Appliquer variante hydraulique (fermeture vannes, etc.)
  - **Utilité**: Tester impact de modifications réseau
  - **Intégration suggérée**: Section "Variantes" dans Configuration

### **Bornes Métier**
- ❌ `GET /get_business_bounds/<project_id>` - Récupérer bornes métier
- ❌ `POST /save_business_bounds/<project_id>` - Sauvegarder bornes métier
  - **Utilité**: Définir contraintes métier spécifiques au projet
  - **Intégration suggérée**: Section "Contraintes Métier" dans Configuration

### **Téléchargements**
- ❌ `GET /download_curves/<project_id>` - Télécharger toutes les courbes (ZIP)
- ❌ `GET /download_maps/<project_id>` - Télécharger toutes les cartes (ZIP)
  - **Utilité**: Export groupé des outputs
  - **Intégration suggérée**: Boutons dans l'onglet Résultats

### **Feedback Terrain**
- ❌ `POST /project/<project_id>/feedback` - Enregistrer retour terrain
- ❌ `GET /project/<project_id>/decision_audit_export` - Télécharger journal d'audit TXT
  - **Utilité**: Amélioration continue basée sur retours opérateurs
  - **Intégration suggérée**: Section "Feedback" dans Résultats

### **Rapports Détaillés**
- ❌ `GET /report/<project_id>/rapports/<path:filename>` - Visualiser rapport TXT en lecture seule
  - **Utilité**: Lecture rapide des rapports sans téléchargement
  - **Intégration suggérée**: Clic sur rapport ouvre viewer au lieu de télécharger

### **Endpoints Desktop (Désactivés)**
- 🚫 `GET /desktop_dashboard/<project_id>` - Redirige vers dashboard web
- 🚫 `POST /run_desktop_analysis` - Retourne erreur 410
- 🚫 `POST /run_desktop_workflow/<project_id>` - Retourne erreur 410
- 🚫 `GET /get_workflow_status/<project_id>` - Retourne erreur 410
- 🚫 `GET /desktop_workflow_dashboard/<project_id>` - Redirige vers dashboard web
- 🚫 `GET /migration_dashboard/<project_id>` - Redirige vers dashboard web

---

## 🎯 Workflow Complet: Indicatif → Décisionnel

### **Étape 1: Upload Document**
```javascript
const formData = new FormData();
formData.append('project_id', 'AKID_LOTFI13-Base');
formData.append('document', fileInput.files[0]);

fetch('/extract_simulation_document', {
    method: 'POST',
    body: formData
});
```

### **Étape 2: Application Automatique**
```javascript
fetch('/apply_extraction_to_daily_inputs', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
        project_id: 'AKID_LOTFI13-Base'
    })
});
```

### **Étape 3: Relance Simulation**
```javascript
fetch('/run_simulation', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
        project_id: 'AKID_LOTFI13-Base',
        // ... config
    })
});
```

---

## 📊 Statistiques

- **Total Endpoints**: 45
- **Utilisés dans Frontend**: 20 (44%)
- **Non Utilisés**: 18 (40%)
- **Désactivés (Desktop)**: 7 (16%)

---

## 🚀 Recommandations d'Intégration

### **Priorité Haute**
1. **Workflow Auto Multi-Scénarios** - Gain de temps énorme pour l'opérateur
2. **Gestion Scénarios** - Réutilisation configurations
3. **Téléchargements Groupés** - Export facile des outputs

### **Priorité Moyenne**
4. **Variantes Hydrauliques** - Tests rapides de modifications
5. **Bornes Métier** - Personnalisation par projet
6. **Feedback Terrain** - Amélioration continue

### **Priorité Basse**
7. **Viewer Rapports** - Confort d'utilisation

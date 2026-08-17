# Workflow Desktop Complet - HydroPilot

## Présentation - HydroPilot

**HydroPilot** est une plateforme numérique d'aide à la décision pour l'exploitation des réseaux d'Alimentation en Eau Potable (AEP). Elle permet aux gestionnaires, ingénieurs et décideurs d'optimiser le fonctionnement de leurs infrastructures hydrauliques.

Ce document décrit le workflow complet de l'application, de l'upload du fichier INP jusqu'au tableau de bord final.

### Cibles

- Entreprises délégataires de gestion de l'eau
- Régies communales et intercommunales
- Collectivités territoriales responsables du service AEP
- Bureaux d'études en hydraulique urbaine

---

## Workflow Exact Reproduit

Le système web reproduit maintenant **exactement** le workflow desktop :

### 🔄 Étapes du Workflow Desktop

1. **📁 Upload Fichier INP**
   - Nom du fichier → Nom du projet
   - Création arborescence complète

2. **🗺️ Génération Carte Réseau**
   - Analyse automatique du réseau
   - Création de la carte interactive

3. **⚙️ Fenêtre Paramétrage**
   - Scénarios : Normal, Pointe, Nuit, Crise
   - Configuration complète accessible

4. **🔬 Lancement Simulation**
   - Pipeline desktop complet
   - Agents IA intégrés

5. **📊 Génération Outputs**
   - Cartes du réseau
   - Courbes de performance
   - Rapports détaillés

6. **🎯 Tableau de Bord Final**
   - Visualisation complète des résultats
   - Interface interactive

## 🎯 Accès au Workflow Desktop

### URL Principale
```
http://localhost:5000/desktop_workflow_dashboard/<NOM_PROJET>
```

### Navigation
- **Accueil** → Upload fichier INP
- **Dashboard** → "Workflow Desktop" 
- **Outputs** → Visualisation des fichiers générés

## 📁 Structure Créée

```
projects/<NOM_PROJET>/
├── data/
│   └── <fichier>.inp              # Fichier original
├── outputs/
│   ├── cartes/                     # Cartes réseau
│   ├── courbes/
│   │   └── pression_vitesse/       # Courbes performance
│   ├── rapports/                   # Rapports détaillés
│   ├── logs/                       # Logs simulation
│   └── scenarios/                  # Configurations
├── config/
│   └── simulation_config.json      # Configuration
├── results.json                   # Résultats complets
└── workflow_metadata.json          # Métadonnées workflow
```

## 🔧 Fonctionnalités Disponibles

### Configuration Simulation
- ✅ **Scénarios** : Normal, Pointe, Nuit, Crise
- ✅ **Mode Pompe** : Vitesse variable, Marche/Arrêt
- ✅ **Seuils** : Pression min/max, Vitesse min/max
- ✅ **Consignes** : Valeur de départ, itérations

### Agents IA
- ✅ **Agent Pression** : Analyse des pressions
- ✅ **Agent Vitesse** : Analyse des vitesses
- ✅ **Agent Énergie** : Optimisation énergétique
- ✅ **Agent Hydraulicien** : Variantes A/B/C

### Outputs Générés
- ✅ **Cartes** : Schéma réseau, branches critiques, non-conformités
- ✅ **Courbes** : Pressions, vitesses, séries temporelles
- ✅ **Rapports** : Synthèse, logs, audits hydrauliques

### Visualisations
- ✅ **Carte interactive** : Leaflet avec points critiques
- ✅ **Graphiques** : Chart.js pour pressions/vitesses
- ✅ **Progression** : Workflow en temps réel
- ✅ **Statistiques** : Résumé automatique

## 🎮 Utilisation

### 1. Upload et Création
1. Aller sur `http://localhost:5000/`
2. Uploader un fichier `.inp`
3. Système crée automatiquement le projet

### 2. Lancement Workflow
1. Cliquer sur "Workflow Desktop"
2. Configurer les paramètres si nécessaire
3. Cliquer "Lancer le Workflow Desktop Complet"

### 3. Suivi Progression
- Barre de progression en temps réel
- Étapes mises à jour automatiquement
- Messages d'état détaillés

### 4. Résultats Finaux
- Graphiques de performance
- Cartes du réseau interactives
- Outputs téléchargeables
- Statistiques complètes

## 🔄 Migration Desktop → Web

### Composants Migrés
- **Pipeline** : `core/simulation_pipeline.py`
- **Agents** : `agents/agent_*.py`
- **Profils** : `core/simulation_profiles.py`
- **Interface** : `templates/desktop_workflow_dashboard.html`
- **Workflow** : `web_core/desktop_workflow.py`

### Résultats Identiques
- ✅ Mêmes calculs hydrauliques
- ✅ Mêmes agents IA
- ✅ Mêmes outputs
- ✅ Mêmes visualisations

## 🎉 Migration Terminée !

Le système web reproduit maintenant **parfaitement** le workflow desktop avec :

- **🔄 Workflow complet** en 6 étapes
- **🤖 Agents IA** fonctionnels
- **📊 Outputs automatiques** 
- **🗺️ Cartes interactives**
- **📈 Graphiques temps réel**
- **⚙️ Configuration complète**

**Le workflow desktop est maintenant entièrement disponible dans l'environnement web !** 🚀

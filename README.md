# HydroPilot Web Dashboard

## 🎯 Objectif

Interface web simplifiée pour l'analyse hydraulique des réseaux AEP.

## 📁 Structure du projet

```
HydroPilot-WebDashboard/
├── app.py                    # Application Flask principale
├── requirements.txt            # Dépendances Python
├── core/                     # Modules d'analyse
│   └── analysis_engine.py   # Moteur d'analyse unifié
├── static/                   # Fichiers statiques
│   ├── css/
│   │   └── style.css       # Styles CSS
│   └── js/
│       └── upload.js        # JavaScript frontend
├── templates/                # Templates HTML
│   ├── index.html          # Page d'accueil
│   ├── projects.html       # Liste des projets
│   ├── dashboard.html      # Tableau de bord
│   └── report.html         # Rapport détaillé
├── projects/                 # Analyses sauvegardées
├── README_INSTALLATION.md   # Guide d'installation
└── README_WEBDASHBOARD.md   # Documentation technique
```

## 🚀 Installation

1. **Prérequis** : Python 3.8+
2. **Installation** :
   ```bash
   cd "d:\Pilotage Réseaux AEP-WebDashboard"
   pip install -r requirements.txt
   ```
3. **Lancement** :
   ```bash
   python app.py
   ```
4. **Accès** : http://localhost:5000

## 🎯 Fonctionnalités

### 🏠 Page d'accueil
- Upload drag & drop des fichiers .inp
- 3 modes d'analyse (Quick/Standard/Detailed)
- Accès aux projets existants

### 📊 Tableau de bord
- KPIs en temps réel
- Graphiques interactifs (pressions, vitesses)
- Carte du réseau avec points critiques
- Recommandations opérationnelles

### 📋 Projets existants
- Liste de toutes les analyses
- Statut visuel (OK/ALERTE/CRITIQUE)
- Accès rapide sans re-analyse

### 📄 Rapport unifié
- Résumé exécutif
- Tableaux détaillés
- Recommandations prioritisées
- Export PDF/HTML

## 🔧 Avantages vs version originale

| Aspect | Version CLI | Web Dashboard |
|--------|-------------|---------------|
| **Complexité** | 31+ fichiers | 8 fichiers essentiels |
| **Utilisation** | Ligne de commande | Interface web intuitive |
| **Persistance** | Analyses volatiles | Projets sauvegardés |
| **Accessibilité** | Experts seulement | Tous utilisateurs |
| **Résultats** | 10+ fichiers dispersés | 1 rapport unifié |

## 🎯 Technologies

- **Backend** : Flask 2.3+
- **Frontend** : Bootstrap 5 + JavaScript
- **Visualisation** : Chart.js + Leaflet
- **Analyse** : Modules EPANET Python

---

**Version simplifiée et optimisée pour une expérience utilisateur moderne !** 🚀

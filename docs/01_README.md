# HydroPilot - Plateforme Numérique de Pilotage des Réseaux d'Eau Potable

## 🎯 Présentation du Projet

**HydroPilot** est une plateforme web d'analyse hydraulique destinée à la gestion des réseaux d'Alimentation en Eau Potable (AEP). Elle permet aux gestionnaires, ingénieurs et décideurs d'optimiser le fonctionnement de leurs infrastructures hydrauliques grâce à des simulations avancées et une intelligence décisionnelle multi-agents.

### Objectif Principal

Améliorer la qualité du service public d'eau potable en permettant une gestion plus efficace, transparente et durable des réseaux de distribution.

### Cibles

- **Entreprises délégataires** de gestion de l'eau
- **Régies communales** et intercommunales
- **Collectivités territoriales** responsables du service AEP
- **Bureaux d'études** en hydraulique urbaine

---

## 📁 Structure du Projet

```
D:\Pilotage-Réseau-AEP-Version-WEB-main/
├── app.py                              # Application Flask principale
├── requirements.txt                    # Dépendances Python
├── core/                               # Modules d'analyse hydraulique
│   ├── simulation_pipeline.py          # Pipeline de simulation unifié
│   ├── inp_parser.py                   # Parsing des fichiers INP
│   ├── critical_paths.py               # Analyse des chemins critiques
│   ├── hydraulic_path_analysis.py      # Analyse des conduites limitantes
│   ├── performance_curves.py           # Génération des courbes
│   ├── critical_crossing.py           # Analyse temporel-spatial
│   ├── decision_intelligence.py       # Intelligence décisionnelle
│   ├── decision_readiness.py          # Évaluation de la fiabilité
│   └── network_map.py                  # Génération des cartes
├── web_core/                           # Routes et services web
│   ├── web_routes_projects.py          # Gestion des projets
│   ├── web_routes_simulation.py       # Configuration simulation
│   ├── web_routes_workflow.py          # Workflow automatique
│   ├── web_routes_report.py           # Rapports et dashboards
│   ├── web_routes_outputs.py          # Fichiers de sortie
│   └── web_simulation_pipeline.py     # Pipeline web
├── templates/                           # Templates HTML
│   ├── index.html                      # Page d'accueil
│   ├── projects.html                   # Liste des projets
│   ├── dashboard.html                  # Tableau de bord
│   ├── report.html                     # Rapport détaillé
│   └── simulation_v2.html              # Interface simulation v2
├── static/                             # Fichiers statiques
│   ├── css/style.css                  # Styles CSS
│   └── js/                            # Scripts JavaScript
├── projects/                          # Analyses sauvegardées
├── uploads/                           # Fichiers INP uploadés
├── docs/                              # Documentation
│   ├── README.md                      # Ce fichier
│   ├── CHEMINS_CRITIQUES_ANALYSE.md   # Analyse des chemins critiques
│   ├── METHODOLOGIE_RESULTATS_HYDROPILOT.md # Méthodologie des résultats
│   ├── ENDPOINTS_DOCUMENTATION.md     # Documentation API
│   ├── guides/                        # Guides utilisateur
│   └── MODELE_CHEMIN_CRITIQUE_COMPLET.md # Modèle théorique
└── gabarit_pdf/                       # Génération PDF
```

---

## 🚀 Installation

1. **Prérequis** : Python 3.8+
2. **Installation** :
   ```bash
   cd "D:\Pilotage-Réseau-AEP-Version-WEB-main"
   pip install -r requirements.txt
   ```
3. **Lancement** :
   ```bash
   python app.py
   ```
4. **Accès** : http://localhost:5000

---

## 🎯 Fonctionnalités Principales

### 🏠 Page d'Accueil
- Upload drag & drop des fichiers .inp (format EPANET)
- Création de projet AEP
- Accès aux projets existants

### ⚙️ Configuration de Simulation
- Choix du profil de demande (Domestique, Industriel, etc.)
- Sélection du scénario (Normal, Pic, Crise)
- Variation temporelle (24h, 48h, 7 jours)
- Application de variantes hydrauliques

### 📊 Tableau de Bord
- KPIs en temps réel (pression, vitesse, conformité)
- Graphiques interactifs (courbes temporelles, heatmaps)
- Carte du réseau avec points critiques
- Recommandations opérationnelles

### 🔍 Analyse Avancée
- **Chemins Critiques** : Identification des conduites limitantes
- **Analyse Temporel-Spatial** : Croisement heures critiques / segments critiques
- **Variantes d'Optimisation** : Simulation de scénarios d'amélioration (A/B/C)
- **Intelligence Décisionnelle** : Scoring de confiance, détection de contradictions

### 📄 Rapports
- Résumé exécutif avec verdict global (OK/ALERTE/CRITIQUE)
- Tableaux détaillés par nœud/tronçon
- Recommandations priorisées par horizon temporel
- Export PDF/HTML

---

## 🤖 Système Multi-Agents

HydroPilot utilise trois agents spécialisés pour l'analyse :

| Agent | Rôle | Domaines |
|-------|------|----------|
| **Agent Pression** | Détection sous-pression/surpression | Non-conformités pression |
| **Agent Énergie** | Analyse des vitesses et pertes de charge | Performance hydraulique |
| **Agent Hydraulien** | Synthèse et recommandations techniques | Actions structurelles |

Chaque agent propose des actions traçables avec :
- Horizon temporel (immédiat/court terme/moyen terme)
- Impact attendu
- Seuils déclencheurs

---

## 📈 Indicateurs Clés (KPIs)

| Indicateur | Description | Seuils |
|------------|-------------|--------|
| **KPI Pression** | % nœuds conformes (20-70 m) | ≥85%: OK, 60-85%: ALERTE, <60%: CRITIQUE |
| **KPI Vitesse** | % tronçons conformes (0.3-2.0 m/s) | ≥85%: OK, 60-85%: ALERTE, <60%: CRITIQUE |
| **KPI Global** | Pondération (pression×2 + vitesse)÷3 | ≥85%: OK, 60-85%: ALERTE, <60%: CRITIQUE |
| **Confiance** | Score de fiabilité décisionnelle (0-100) | ≥75: HIGH, ≥50: MEDIUM, <50: LOW |

---

## 🔧 Technologies

- **Backend** : Flask 2.3+ (Python)
- **Frontend** : Bootstrap 5 + JavaScript
- **Simulation** : EPANET / Python-EPANET
- **Visualisation** : Chart.js, Matplotlib, Folium
- **Base de données** : PostgreSQL (optionnel)

---

## 📚 Documentation

- `docs/CHEMINS_CRITIQUES_ANALYSE.md` - Analyse des conduites limitantes
- `docs/METHODOLOGIE_RESULTATS_HYDROPILOT.md` - Méthodologie de calcul
- `docs/ENDPOINTS_DOCUMENTATION.md` - Documentation API
- `docs/guides/GUIDE_EXPLOITATION_UTILISATEURS_A_Z_CORRIGE.md` - Guide utilisateur complet
- `docs/guides/GUIDE_EXPLOITATION_PROGRAMME.md` - Programme d'exploitation
- `docs/MODELE_CHEMIN_CRITIQUE_COMPLET.md` - Modèle théorique du cheminement critique

---

## 🔧 Dépannage

**Port déjà utilisé :**
```bash
# Modifier le port dans app.py
app.run(debug=True, host='0.0.0.0', port=5001)
```

**Erreur d'importation :**
```bash
pip install -r requirements.txt --force-reinstall
```

**Fichier .inp non reconnu :**
- Vérifier l'extension (.inp exactement)
- Vérifier la taille (< 16MB)
- Tester avec un fichier INP valide

---

## 👨‍💻 Auteur

**Dr KELLOUCHE Abdelhakim**  
*Expert en gestion des ressources en eau et modélisation hydraulique*

---

**Version :** 2.0  
**Date :** Avril 2026
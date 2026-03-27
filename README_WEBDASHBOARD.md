# HydroPilot - Tableau de Bord Web

## 🎯 Objectif

Créer une interface web simple pour l'analyse hydraulique des réseaux AEP, remplaçant l'interface CLI complexe par une expérience utilisateur intuitive.

## 📋 Fonctionnalités cibles

### 🏠 Page d'accueil
- Upload du fichier .inp
- Sélection du mode d'analyse
- Lancement de l'analyse avec progression

### 📊 Tableau de bord principal
- Visualisation interactive des problèmes
- Carte du réseau avec points critiques
- Graphiques temporels
- Actions recommandées

### 📋 Rapport unifié
- Export HTML/PDF en 1 clic
- Intégration de tous les résultats
- Partage facile

## 🗂️ Structure du projet

```
HydroPilot-WebDashboard/
├── app.py                 # Application Flask principale
├── static/                # Fichiers statiques
│   ├── css/
│   ├── js/
│   └── images/
├── templates/             # Templates HTML
│   ├── index.html
│   ├── dashboard.html
│   └── report.html
├── core/
│   ├── analysis_engine.py    # Analyse unifiée
│   ├── recommendation_engine.py  # Actions recommandées
│   └── web_interface.py       # Interface web
└── projects/              # Projets analysés
```

## 🚀 Technologies

- **Backend** : Flask (Python)
- **Frontend** : HTML5 + CSS3 + JavaScript
- **Visualisation** : Chart.js + Leaflet (cartes)
- **Export** : WeasyPrint (PDF)

## 📝 Étapes de développement

1. ✅ Copie du projet original
2. ⏳ Création de l'application Flask de base
3. ⏳ Interface d'upload et d'analyse
4. ⏳ Tableau de bord interactif
5. ⏳ Système de recommandations
6. ⏳ Export unifié
7. ⏳ Tests et optimisation

## 🎯 Avantages attendus

- **Simplicité** : 1 interface au lieu de 31 fichiers CLI
- **Intuitivité** : Glisser-déposer + clics
- **Rapidité** : Résultats en temps réel
- **Accessibilité** : Utilisable par non-techniciens

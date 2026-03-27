# HydroPilot Web Dashboard - Installation

## 🚀 Installation rapide

### 1. Prérequis
- Python 3.8+
- pip (gestionnaire de paquets Python)

### 2. Installation des dépendances
```bash
cd "d:\Pilotage Réseaux AEP-WebDashboard"
pip install -r requirements.txt
```

### 3. Lancement du tableau de bord
```bash
python app.py
```

### 4. Accès à l'interface
Ouvrez votre navigateur et allez à : **http://localhost:5000**

## 📋 Utilisation

1. **Upload** : Glissez votre fichier .inp dans la zone d'upload
2. **Analyse** : Choisissez le mode (Standard recommandé) et lancez
3. **Résultats** : Consultez le tableau de bord et les recommandations
4. **Export** : Téléchargez le rapport complet

## 🔧 Dépannage

### Problèmes courants

**Port déjà utilisé :**
```bash
# Changer le port dans app.py (ligne 85)
app.run(debug=True, host='0.0.0.0', port=5001)  # Port 5001
```

**Erreur d'importation :**
```bash
# Réinstaller les dépendances
pip install -r requirements.txt --force-reinstall
```

**Fichier .inp non reconnu :**
- Vérifiez l'extension (.inp exactement)
- Vérifiez la taille (< 16MB)
- Essayez avec un fichier test

### Dépendances manquantes

Si vous rencontrez des erreurs avec les modules EPANET :
```bash
# Installation manuelle de EPYTD
pip install git+https://github.com/USEPA/EPANET.git
```

## 🎯 Fonctionnalités

- ✅ Upload drag & drop
- ✅ Analyse en temps réel
- ✅ Tableau de bord interactif
- ✅ Recommandations personnalisées
- ✅ Export PDF/HTML
- ✅ Visualisation des réseaux

## 📞 Support

En cas de problème :
1. Vérifiez la console pour les messages d'erreur
2. Consultez les logs dans le dossier `projects/`
3. Testez avec un fichier .inp simple

---

**Note** : Cette version web simplifie considérablement l'utilisation de HydroPilot tout en conservant toutes les fonctionnalités d'analyse avancée.

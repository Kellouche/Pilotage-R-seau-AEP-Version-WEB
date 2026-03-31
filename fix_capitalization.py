#!/usr/bin/env python3
"""Apply French typographic capitalization corrections to the Markdown."""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, 'GUIDE_EXPLOITATION_UTILISATEURS_A_Z.md')
DST = os.path.join(BASE, 'GUIDE_EXPLOITATION_UTILISATEURS_A_Z_CORRIGE.md')

with open(SRC, 'r', encoding='utf-8') as f:
    content = f.read()

# All string replacements (old, new)
corrections = [
    # Page de garde / en-tête
    ("## Guide d'Exploitation Utilisateur", "## Guide d'exploitation utilisateur"),
    ("### Documentation Technique et Opérationnelle", "### Documentation technique et opérationnelle"),

    # Sommaire - Partie I
    ("### Partie I - Guide Utilisateur", "### Partie I \u2014 Guide utilisateur"),
    ("### Partie II - Annexe Technique", "### Partie II \u2014 Annexe technique"),

    # Architecture
    ("## Architecture et Pipeline du Projet", "## Architecture et pipeline du projet"),
    ("### Schéma Conceptuel Global", "### Schéma conceptuel global"),
    ("### Pipeline en 7 Phases", "### Pipeline en 7 phases"),

    # Phases
    ("#### Phase 1 — Initialisation et Collecte des Données",
     "#### Phase 1 \u2014 Initialisation et collecte des données"),
    ("#### Phase 2 — Configuration de la Simulation",
     "#### Phase 2 \u2014 Configuration de la simulation"),
    ("#### Phase 3 — Exécution de la Simulation Hydraulique",
     "#### Phase 3 \u2014 Exécution de la simulation hydraulique"),
    ("#### Phase 4 — Analyse Multi-Agents et Intelligence Décisionnelle",
     "#### Phase 4 \u2014 Analyse multi-agents et intelligence décisionnelle"),
    ("#### Phase 5 — Génération des Visualisations",
     "#### Phase 5 \u2014 Génération des visualisations"),
    ("#### Phase 6 — Compilation des Rapports et Persistance KPI",
     "#### Phase 6 \u2014 Compilation des rapports et persistance KPI"),
    ("#### Phase 7 — Présentation et Feedback Terrain",
     "#### Phase 7 \u2014 Présentation et feedback terrain"),

    ("### Tableau Récapitulatif du Pipeline", "### Tableau récapitulatif du pipeline"),

    # Étapes
    ("### Étape D - Comprendre les Courbes et Cartes Générées",
     "### \u00c9tape D \u2014 Comprendre les courbes et cartes générées"),
    ("### Étape E - Lancer la simulation",
     "### \u00c9tape E \u2014 Lancer la simulation"),
    ("### Étape F - Consulter les résultats",
     "### \u00c9tape F \u2014 Consulter les résultats"),
    ("### Étape F - Consolider via le dashboard",
     "### \u00c9tape F bis \u2014 Consolider via le dashboard"),

    # Sous-sections Étape D
    ("#### 1. Profils de Chute de Pression Terminaux",
     "#### 1. Profils de chute de pression terminaux"),
    ("#### 2. Comparatif Pressions par Jonctions (Pression vs Distance)",
     "#### 2. Comparatif pressions par jonctions (pression vs distance)"),
    ("#### 3. Cartes de Branches Critiques",
     "#### 3. Cartes de branches critiques"),
    ("#### 3.1 - Analyse du Cheminement Critique (Pressure & Velocity Biaxial)",
     "#### 3.1 \u2014 Analyse du cheminement critique (pressure & velocity biaxial)"),
    ("#### 4. Autres Courbes Importantes",
     "#### 4. Autres courbes importantes"),
    ("#### Recommandations d'Analyse", "#### Recommandations d'analyse"),

    # Profils et scénarios
    ("#### Profils de Demande Disponibles", "#### Profils de demande disponibles"),
    ("##### ** Profils Domestiques**", "##### **Profils domestiques**"),
    ("##### ** Profils Industriels**", "##### **Profils industriels**"),
    ("##### ** Profils Tertiaires**", "##### **Profils tertiaires**"),
    ("##### **Profils de Référence**", "##### **Profils de référence**"),
    ("##### ** Profils Extraits du Fichier INP**", "##### **Profils extraits du fichier INP**"),

    ("#### Scénarios de Simulation Disponibles", "#### Scénarios de simulation disponibles"),
    ("##### **Scénarios de Référence**", "##### **Scénarios de référence**"),
    ("##### **Scénarios de Routine**", "##### **Scénarios de routine**"),
    ("##### **Scénarios d'Urgence**", "##### **Scénarios d'urgence**"),
    ("##### **Scénarios Saisonniers**", "##### **Scénarios saisonniers**"),
    ("##### **Scénarios de Planification**", "##### **Scénarios de planification**"),

    ("#### Recommandations de Sélection", "#### Recommandations de sélection"),

    # Sections principales
    ("## 5) Système Multi-Agents et Intelligence Décisionnelle",
     "## 5) Syst\u00e8me multi-agents et intelligence d\u00e9cisionnelle"),
    ("### Architecture Multi-Agents", "### Architecture multi-agents"),
    ("### Agent Hydraulicien", "### Agent hydraulicien"),
    ("### Agent Pression", "### Agent pression"),
    ("### Agent \u00c9nergie", "### Agent \u00e9nergie"),
    ("### Coordinateur de Variantes", "### Coordinateur de variantes"),
    ("### Intelligence Décisionnelle", "### Intelligence d\u00e9cisionnelle"),

    ("## 7) Workflow Automatisé Multi-Scénarios",
     "## 7) Workflow automatis\u00e9 multi-sc\u00e9narios"),
    ("### Phase 1 — Screening Multi-Scénarios",
     "### Phase 1 \u2014 Screening multi-sc\u00e9narios"),
    ("### Phase 2 — Simulation Détaillée Multi-Agents",
     "### Phase 2 \u2014 Simulation d\u00e9taill\u00e9e multi-agents"),

    ("## 8) Extraction Documentaire", "## 8) Extraction documentaire"),
    ("## 9) Feedback Terrain et Amélioration Continue",
     "## 9) Feedback terrain et am\u00e9lioration continue"),

    # Annexe
    ("# ANNEXE - Fondements Hydrauliques des Courbes Générées",
     "# Annexe \u2014 Fondements hydrauliques des courbes g\u00e9n\u00e9r\u00e9es"),
    ("## A.1 - Profils de Chute de Pression (Pression vs Temps)",
     "## A.1 \u2014 Profils de chute de pression (pression vs temps)"),
    ("## A.2 - Comparatif Pression vs Distance",
     "## A.2 \u2014 Comparatif pression vs distance"),
    ("## A.3 - Heatmap Non-Conformité Pression (Temps \u00d7 Nœuds)",
     "## A.3 \u2014 Heatmap non-conformit\u00e9 pression (temps \u00d7 n\u0153uds)"),
    ("## A.4 - Équilibre Zones Pression/Vitesse",
     "## A.4 \u2014 \u00c9quilibre zones pression/vitesse"),
    ("## A.5 - Croisement Temporel-Spatial",
     "## A.5 \u2014 Croisement temporel-spatial"),
    ("## A.6 - Séries Temporelles Pression et Vitesse",
     "## A.6 \u2014 S\u00e9ries temporelles pression et vitesse"),
    ("## A.7 - Top Nœuds Critiques",
     "## A.7 \u2014 Top n\u0153uds critiques"),
    ("## A.8 - Synthèse : Tableau Récapitulatif des Courbes",
     "## A.8 \u2014 Synth\u00e8se : tableau r\u00e9capitulatif des courbes"),
    ("## A.9 - Workflow d'Analyse Recommandé",
     "## A.9 \u2014 Workflow d'analyse recommand\u00e9"),

    # Sous-titres dans les annexes
    ("### **Base Théorique**", "### **Base th\u00e9orique**"),
    ("### **Tableau Diagnostic Opérationnel**", "### **Tableau diagnostic op\u00e9rationnel**"),
    ("### **Interprétation Hydraulique**", "### **Interpr\u00e9tation hydraulique**"),
    ("### **Règle Pratique**", "### **R\u00e8gle pratique**"),
    ("### **Valeurs de Référence**", "### **Valeurs de r\u00e9f\u00e9rence**"),
    ("### **Diagnostic Rapide**", "### **Diagnostic rapide**"),
    ("### **Lecture de la Heatmap**", "### **Lecture de la heatmap**"),
    ("### **Priorisation des Interventions**", "### **Priorisation des interventions**"),
    ("### **Zones du Graphique**", "### **Zones du graphique**"),
    ("### **Indicateur de Performance Global**", "### **Indicateur de performance global**"),
    ("### **Utilisation Opérationnelle**", "### **Utilisation op\u00e9rationnelle**"),
    ("### **Interprétation de la Courbe**", "### **Interpr\u00e9tation de la courbe**"),

    ("#### Base Théorique", "#### Base th\u00e9orique"),
    ("#### Interprétation Hydraulique", "#### Interpr\u00e9tation hydraulique"),
    ("#### Règle Pratique", "#### R\u00e8gle pratique"),
    ("#### Lecture de la Heatmap", "#### Lecture de la heatmap"),
    ("#### Priorisation des Interventions", "#### Priorisation des interventions"),
    ("#### Diagnostic Rapide", "#### Diagnostic rapide"),
    ("#### Zones du Graphique", "#### Zones du graphique"),
    ("#### Indicateur de Performance Global", "#### Indicateur de performance global"),
    ("#### Utilisation Opérationnelle", "#### Utilisation op\u00e9rationnelle"),
    ("#### Valeurs de Référence", "#### Valeurs de r\u00e9f\u00e9rence"),
    ("#### Justification Hydraulique", "#### Justification hydraulique"),
    ("#### Justification Computationnelle", "#### Justification computationnelle"),
    ("#### Limites et nuances", "#### Limites et nuances"),
    ("#### Interprétation exhaustive d'une courbe type (une seule courbe de référence)",
     "#### Interpr\u00e9tation exhaustive d\u2019une courbe type (une seule courbe de r\u00e9f\u00e9rence)"),

    ("### **Base du Choix Technique**", "### **Base du choix technique**"),
    ("### **Base du Choix Technique - Critères de Recherche du Chemin Critique**",
     "### **Base du choix technique \u2014 Crit\u00e8res de recherche du chemin critique**"),

    # Fix link targets in TOC (display text corrections)
    ("[Étape D - Comprendre les Courbes et Cartes Générées]",
     "[\u00c9tape D \u2014 Comprendre les courbes et cartes g\u00e9n\u00e9r\u00e9es]"),
    ("[3.1 - Analyse du Cheminement Critique (Pressure &amp; Velocity Biaxial)]",
     "[3.1 \u2014 Analyse du cheminement critique (pressure &amp; velocity biaxial)]"),
    ("[**ANNEXE - Fondements Hydrauliques des Courbes Générées**]",
     "[**Annexe \u2014 Fondements hydrauliques des courbes g\u00e9n\u00e9r\u00e9es**]"),
    ("[A.1 - Profils de Chute de Pression (Pression vs Temps)]",
     "[A.1 \u2014 Profils de chute de pression (pression vs temps)]"),
    ("[A.2 - Comparatif Pression vs Distance]",
     "[A.2 \u2014 Comparatif pression vs distance]"),
    ("[A.3 - Heatmap Non-Conformité Pression (Temps \u00d7 Nœuds)]",
     "[A.3 \u2014 Heatmap non-conformit\u00e9 pression (temps \u00d7 n\u0153uds)]"),
    ("[A.4 - Équilibre Zones Pression/Vitesse]",
     "[A.4 \u2014 \u00c9quilibre zones pression/vitesse]"),
    ("[A.5 - Croisement Temporel-Spatial]",
     "[A.5 \u2014 Croisement temporel-spatial]"),
    ("[A.6 - Séries Temporelles Pression et Vitesse]",
     "[A.6 \u2014 S\u00e9ries temporelles pression et vitesse]"),
    ("[A.7 - Top Nœuds Critiques]",
     "[A.7 \u2014 Top n\u0153uds critiques]"),
    ("[A.8 - Synthèse : Tableau Récapitulatif des Courbes]",
     "[A.8 \u2014 Synth\u00e8se : tableau r\u00e9capitulatif des courbes]"),
    ("[A.9 - Workflow d'Analyse Recommandé]",
     "[A.9 \u2014 Workflow d'analyse recommand\u00e9]"),
]

applied = 0
for old, new in corrections:
    if old in content:
        content = content.replace(old, new)
        applied += 1
    else:
        print(f'  WARNING: not found: {old[:60]}...')

with open(DST, 'w', encoding='utf-8') as f:
    f.write(content)

print(f'\nCorrected Markdown written to: {DST}')
print(f'Total corrections applied: {applied} / {len(corrections)}')

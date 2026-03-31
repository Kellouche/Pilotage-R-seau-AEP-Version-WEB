#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Générateur de schémas professionnels pour le guide HydroPilot.
Remplace les diagrammes ASCII par des PNG de haute qualité.
"""

import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import textwrap

# ============================================================
# CONFIGURATION
# ============================================================

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'gabarit_pdf', 'assets', 'schemas')
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Couleurs
C_PRIMARY = '#1a5276'
C_SECONDARY = '#2980b9'
C_ACCENT = '#e74c3c'
C_SUCCESS = '#27ae60'
C_WARNING = '#e67e22'
C_DARK = '#2c3e50'
C_LIGHT_BG = '#eaf2f8'
C_WHITE = '#ffffff'
C_LIGHT_GRAY = '#f0f2f4'
C_GRAY = '#bdc3c7'

# Styles de boîtes
STYLE_INPUT = dict(facecolor='#d5f5e3', edgecolor='#27ae60', linewidth=1.5)
STYLE_CORE = dict(facecolor='#d6eaf8', edgecolor='#2980b9', linewidth=1.5)
STYLE_OUTPUT = dict(facecolor='#fdebd0', edgecolor='#e67e22', linewidth=1.5)
STYLE_PROCESS = dict(facecolor='#ebf5fb', edgecolor='#1a5276', linewidth=1.5)
STYLE_DECISION = dict(facecolor='#fdedec', edgecolor='#e74c3c', linewidth=1.5)
STYLE_AGENT = dict(facecolor='#f4ecf7', edgecolor='#8e44ad', linewidth=1.5)


def setup_fig(width=14, height=8, dpi=150):
    """Crée une figure matplotlib propre."""
    fig, ax = plt.subplots(figsize=(width, height), dpi=dpi)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_aspect('equal')
    ax.axis('off')
    fig.patch.set_facecolor('white')
    return fig, ax


def draw_box(ax, x, y, w, h, text, style=None, fontsize=8, bold=False,
             ha='center', va='center', text_color=C_DARK):
    """Dessine une boîte avec texte."""
    if style is None:
        style = STYLE_PROCESS
    box = FancyBboxPatch((x - w/2, y - h/2), w, h,
                         boxstyle="round,pad=0.3",
                         **style)
    ax.add_patch(box)
    weight = 'bold' if bold else 'normal'
    ax.text(x, y, text, ha=ha, va=va, fontsize=fontsize,
            fontweight=weight, color=text_color,
            wrap=True, linespacing=1.3)


def draw_arrow(ax, x1, y1, x2, y2, color=C_DARK, style='->', lw=1.2):
    """Dessine une flèche entre deux points."""
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle=style, color=color, lw=lw))


def draw_label(ax, x, y, text, fontsize=7, color=C_DARK, ha='center', style='italic'):
    """Dessine un label de texte simple."""
    ax.text(x, y, text, ha=ha, va='center', fontsize=fontsize,
            color=color, fontstyle=style)


def save(fig, name):
    """Sauvegarde la figure."""
    path = os.path.join(OUTPUT_DIR, name)
    fig.savefig(path, bbox_inches='tight', dpi=150, facecolor='white',
                edgecolor='none', pad_inches=0.3)
    plt.close(fig)
    print(f'  -> {path}')
    return path


# ============================================================
# SCHÉMA 1 : ARCHITECTURE GLOBALE
# ============================================================

def schema_architecture_globale():
    fig, ax = setup_fig(16, 10)
    ax.set_ylim(0, 100)
    ax.set_xlim(0, 140)

    # Titre
    ax.text(70, 97, 'HYDROPILOT — ARCHITECTURE GLOBALE',
            ha='center', va='center', fontsize=12, fontweight='bold',
            color=C_PRIMARY)

    # ENTRÉES
    draw_label(ax, 12, 88, 'ENTRÉES', fontsize=9, color=C_SUCCESS, style='normal')
    inputs = ['Fichier .inp', 'Séries temp.', 'Profil Demande',
              'Scénario Config', 'Document PDF']
    for i, inp in enumerate(inputs):
        draw_box(ax, 12, 80 - i*8, 18, 5.5, inp, STYLE_INPUT, fontsize=7)

    # COEUR
    draw_label(ax, 55, 88, 'COEUR DU SYSTÈME', fontsize=9, color=C_SECONDARY,
               style='normal')
    draw_box(ax, 42, 78, 22, 7, 'EPyT/EPANET\nSimulation hydraulique',
             STYLE_CORE, fontsize=7)
    draw_box(ax, 68, 78, 22, 7, 'Multi-Agents\nHydraulicien | Pression | Énergie',
             STYLE_AGENT, fontsize=7)
    draw_box(ax, 55, 66, 30, 7, 'Coordinateur de Variantes\n1-4 variantes compatibles',
             STYLE_CORE, fontsize=7)

    # INTELLIGENCE
    draw_label(ax, 55, 57, 'INTELLIGENCE DÉCISIONNELLE', fontsize=9,
               color=C_ACCENT, style='normal')
    dec_items = ['Readiness', 'Conférence agents', 'Contradictions',
                 'Actions traçables']
    for i, item in enumerate(dec_items):
        draw_box(ax, 30 + i*18, 50, 15, 5.5, item, STYLE_DECISION, fontsize=6.5)

    # SORTIES
    draw_label(ax, 115, 88, 'SORTIES', fontsize=9, color=C_WARNING, style='normal')
    outputs = ['Cartes NC', 'Courbes P/V', 'Rapports PDF',
               'KPI PostgreSQL', 'Feedback']
    for i, out in enumerate(outputs):
        draw_box(ax, 115, 80 - i*8, 18, 5.5, out, STYLE_OUTPUT, fontsize=7)

    # Flèches principales
    # Entrées -> Coeur
    for y in [80, 72, 64]:
        draw_arrow(ax, 22, y, 30, 78, color=C_SUCCESS, lw=0.8)
    draw_arrow(ax, 22, 56, 55, 66, color=C_SUCCESS, lw=0.8)

    # Coeur interne
    draw_arrow(ax, 53, 74.5, 55, 69.5, color=C_SECONDARY)
    draw_arrow(ax, 55, 62.5, 55, 53, color=C_ACCENT)

    # Sorties
    draw_arrow(ax, 70, 78, 105, 80, color=C_WARNING, lw=0.8)
    draw_arrow(ax, 70, 74, 105, 72, color=C_WARNING, lw=0.8)
    draw_arrow(ax, 55, 47, 115, 56, color=C_ACCENT, lw=0.8)

    save(fig, 'schema_architecture_globale.png')


# ============================================================
# SCHÉMA 2 : PHASE 1 — ENTRÉES
# ============================================================

def schema_phase1_entrees():
    fig, ax = setup_fig(12, 7)

    ax.text(50, 95, 'PHASE 1 — INITIALISATION ET COLLECTE DES DONNÉES',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_label(ax, 25, 85, 'ENTRÉES', fontsize=9, color=C_SUCCESS)
    draw_box(ax, 15, 72, 16, 7, 'Fichier .inp\nEPANET', STYLE_INPUT, fontsize=7)
    draw_box(ax, 38, 72, 16, 7, 'Séries temp.\npression/débit', STYLE_INPUT, fontsize=7)
    draw_box(ax, 61, 72, 16, 7, 'Profil Demande\nDOMESTIQUE...', STYLE_INPUT, fontsize=7)
    draw_box(ax, 84, 72, 16, 7, 'Document PDF\nExtraction', STYLE_INPUT, fontsize=7)

    draw_arrow(ax, 15, 68.5, 50, 58, color=C_SUCCESS)
    draw_arrow(ax, 38, 68.5, 50, 58, color=C_SUCCESS)
    draw_arrow(ax, 61, 68.5, 50, 58, color=C_SUCCESS)
    draw_arrow(ax, 84, 68.5, 50, 58, color=C_SUCCESS)

    draw_box(ax, 50, 50, 30, 8, 'PostgreSQL Star Schema\ndim_projet | dim_calendrier\ndim_scenario | fait_simulation_kpi',
             STYLE_CORE, fontsize=7)

    save(fig, 'schema_phase1_entrees.png')


# ============================================================
# SCHÉMA 3 : PHASE 2 — CONFIGURATION
# ============================================================

def schema_phase2_config():
    fig, ax = setup_fig(12, 7)

    ax.text(50, 95, 'PHASE 2 — CONFIGURATION DE LA SIMULATION',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 20, 78, 20, 8, 'Profil Demande\nDOMESTIQUE\nINDUSTRIEL\nCOMMERCIAL',
             STYLE_INPUT, fontsize=6.5)
    draw_box(ax, 50, 78, 20, 8, 'Scénario\nNORMAL | POINTE\nINCENDIE | NUIT\nETE | HIVER',
             STYLE_INPUT, fontsize=6.5)
    draw_box(ax, 80, 78, 20, 8, 'Seuils\nPmin: 20m\nPmax: 70m\nVmin/Vmax',
             STYLE_INPUT, fontsize=6.5)

    draw_arrow(ax, 20, 74, 50, 65, color=C_SUCCESS)
    draw_arrow(ax, 50, 74, 50, 65, color=C_SUCCESS)
    draw_arrow(ax, 80, 74, 50, 65, color=C_SUCCESS)

    draw_box(ax, 50, 55, 28, 8, 'Évaluation Readiness\n→ DÉCISIONNEL ou INDICATIF',
             STYLE_DECISION, fontsize=7, bold=True)

    save(fig, 'schema_phase2_config.png')


# ============================================================
# SCHÉMA 4 : PHASE 3 — SIMULATION
# ============================================================

def schema_phase3_simulation():
    fig, ax = setup_fig(12, 7)

    ax.text(50, 95, 'PHASE 3 — EXÉCUTION DE LA SIMULATION HYDRAULIQUE',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 25, 78, 20, 8, 'EPyT/EPANET\nMoteur de\nsimulation', STYLE_CORE, fontsize=7)
    draw_box(ax, 60, 78, 28, 8, 'Boucle multi-tours\nTour 1: base | Tour 2: ajusté\nTour 3: optimisé',
             STYLE_PROCESS, fontsize=7)

    draw_arrow(ax, 35, 74, 46, 74, color=C_SECONDARY)

    draw_box(ax, 50, 55, 35, 8, 'Résultats bruts temporels (24h)\nP(t), Q(t), V(t) par nœud/tronçon',
             STYLE_OUTPUT, fontsize=7, bold=True)

    draw_arrow(ax, 50, 70, 50, 59, color=C_SECONDARY)

    save(fig, 'schema_phase3_simulation.png')


# ============================================================
# SCHÉMA 5 : PHASE 4 — MULTI-AGENTS
# ============================================================

def schema_phase4_agents():
    fig, ax = setup_fig(14, 10)
    ax.set_ylim(0, 100)

    ax.text(50, 97, 'PHASE 4 — ANALYSE MULTI-AGENTS ET INTELLIGENCE DÉCISIONNELLE',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    # 3 Agents
    draw_label(ax, 20, 87, 'Agent Hydraulicien', fontsize=8, color='#8e44ad', style='normal')
    draw_box(ax, 20, 77, 22, 8,
             '• Diamètres\n• Rugosité\n• Demande\n• PRV | Réservoirs',
             STYLE_AGENT, fontsize=6.5)

    draw_label(ax, 50, 87, 'Agent Pression', fontsize=8, color='#8e44ad', style='normal')
    draw_box(ax, 50, 77, 22, 8,
             '• Vitesse pompe\n• Programmation\n• Boosters',
             STYLE_AGENT, fontsize=6.5)

    draw_label(ax, 80, 87, 'Agent Énergie', fontsize=8, color='#8e44ad', style='normal')
    draw_box(ax, 80, 77, 22, 8,
             '• VFD\n• Rendement\n• Réduction vitesse',
             STYLE_AGENT, fontsize=6.5)

    draw_arrow(ax, 20, 73, 50, 65, color='#8e44ad')
    draw_arrow(ax, 50, 73, 50, 65, color='#8e44ad')
    draw_arrow(ax, 80, 73, 50, 65, color='#8e44ad')

    draw_box(ax, 50, 58, 28, 7, 'Coordinateur de Variantes\nGreedy knapsack\n1-4 variantes compatibles',
             STYLE_CORE, fontsize=7, bold=True)

    draw_arrow(ax, 50, 54.5, 50, 47, color=C_SECONDARY)

    # Intelligence décisionnelle
    draw_label(ax, 50, 42, 'INTELLIGENCE DÉCISIONNELLE', fontsize=9,
               color=C_ACCENT, style='normal')
    dec = ['Readiness', 'Conférence\nagents', 'Contradictions\ndétectées',
           'Actions\ntraçables', 'Confiance\ndécision']
    for i, d in enumerate(dec):
        draw_box(ax, 15 + i*18, 32, 14, 7, d, STYLE_DECISION, fontsize=6)

    save(fig, 'schema_phase4_agents.png')


# ============================================================
# SCHÉMA 6 : PHASE 5 — VISUALISATIONS
# ============================================================

def schema_phase5_visualisations():
    fig, ax = setup_fig(14, 8)

    ax.text(50, 95, 'PHASE 5 — GÉNÉRATION DES VISUALISATIONS',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_label(ax, 25, 85, 'SCRIPTS / MODULES', fontsize=8, color=C_SECONDARY)
    modules = ['network_map', 'pressure_profiles', 'crossing_visual',
               'high_res_output', 'plot_layout']
    for i, m in enumerate(modules):
        draw_box(ax, 25, 76 - i*7, 22, 5, m, STYLE_CORE, fontsize=6.5)

    draw_label(ax, 75, 85, 'SORTIES GÉNÉRÉES', fontsize=8, color=C_WARNING)
    draw_box(ax, 65, 72, 20, 6, 'cartes/\nnon_conformite\nbranches_critiques',
             STYLE_OUTPUT, fontsize=6)
    draw_box(ax, 65, 60, 20, 6, 'courbes/\npression_vitesse/\nheatmaps',
             STYLE_OUTPUT, fontsize=6)
    draw_box(ax, 65, 48, 20, 6, 'graphiques_300dpi/\nHaute résolution',
             STYLE_OUTPUT, fontsize=6)

    draw_arrow(ax, 36, 76, 55, 72, color=C_SECONDARY, lw=0.8)
    draw_arrow(ax, 36, 69, 55, 60, color=C_SECONDARY, lw=0.8)
    draw_arrow(ax, 36, 62, 55, 48, color=C_SECONDARY, lw=0.8)

    save(fig, 'schema_phase5_visualisations.png')


# ============================================================
# SCHÉMA 7 : PHASE 6 — RAPPORTS & KPI
# ============================================================

def schema_phase6_rapports():
    fig, ax = setup_fig(12, 7)

    ax.text(50, 95, 'PHASE 6 — COMPILATION DES RAPPORTS ET PERSISTANCE KPI',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 25, 78, 22, 8, 'core.synthesis_report\ncore.reporting\nGénération rapports',
             STYLE_CORE, fontsize=7)
    draw_box(ax, 75, 78, 22, 8, 'Rapport texte (.md)\nRapport PDF\n(generate_pdf)',
             STYLE_OUTPUT, fontsize=7)
    draw_arrow(ax, 36, 78, 64, 78, color=C_SECONDARY)

    draw_box(ax, 25, 58, 22, 8, '25 KPIs calculés\nconformity_pct\ncritical_hour\nverdict',
             STYLE_PROCESS, fontsize=6.5)
    draw_box(ax, 75, 58, 22, 8, 'PostgreSQL\nfait_simulation_kpi\nvue_tableau_bord\nPower BI ready',
             STYLE_OUTPUT, fontsize=6.5)
    draw_arrow(ax, 36, 58, 64, 58, color=C_PRIMARY)

    draw_box(ax, 50, 40, 25, 6, 'results.json — payload complet du projet',
             STYLE_PROCESS, fontsize=7)

    save(fig, 'schema_phase6_rapports.png')


# ============================================================
# SCHÉMA 8 : PHASE 7 — INTERFACE
# ============================================================

def schema_phase7_interface():
    fig, ax = setup_fig(12, 8)

    ax.text(50, 95, 'PHASE 7 — PRÉSENTATION ET FEEDBACK TERRAIN',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 20, 78, 18, 7, 'Dashboard KPI\n/project_dashboard\nconformité %',
             STYLE_PROCESS, fontsize=6.5)
    draw_box(ax, 50, 78, 18, 7, 'Rapport unifié\nmaps + curves\nintelligence + feedback',
             STYLE_PROCESS, fontsize=6.5)
    draw_box(ax, 80, 78, 18, 7, 'Outputs viewer\nFichiers bruts\nExport ZIP/CSV',
             STYLE_PROCESS, fontsize=6.5)

    draw_arrow(ax, 50, 74.5, 50, 65, color=C_PRIMARY)

    draw_box(ax, 50, 58, 25, 7, 'Formulaire Feedback Terrain\nActions effectuées\nObservations',
             STYLE_DECISION, fontsize=7)

    draw_arrow(ax, 50, 54.5, 50, 45, color=C_ACCENT)

    draw_box(ax, 50, 40, 28, 6, 'Amélioration continue — Capitalisation\nHistorique | Efficacité | Ajustement seuils',
             STYLE_OUTPUT, fontsize=7, bold=True)

    save(fig, 'schema_phase7_interface.png')


# ============================================================
# SCHÉMA 9 : ALGORITHME CHEMIN CRITIQUE
# ============================================================

def schema_chemin_critique():
    fig, ax = setup_fig(14, 10)
    ax.set_ylim(0, 100)

    ax.text(50, 97, 'ALGORITHME DE RECHERCHE DU CHEMIN CRITIQUE',
            ha='center', fontsize=12, fontweight='bold', color=C_PRIMARY)

    # Étape 1
    draw_label(ax, 50, 92, '1. IDENTIFICATION DES NŒUDS CRITIQUES', fontsize=8,
               color=C_SECONDARY)
    draw_box(ax, 20, 84, 16, 6, 'Réservoir\nSource', STYLE_INPUT, fontsize=7)
    draw_box(ax, 50, 84, 16, 6, 'Réseau\nHydraulique', STYLE_PROCESS, fontsize=7)
    draw_box(ax, 80, 84, 16, 6, 'Nœud Critique\n(P < 20m)', STYLE_DECISION, fontsize=7)
    draw_arrow(ax, 28, 84, 42, 84, color=C_PRIMARY)
    draw_arrow(ax, 58, 84, 72, 84, color=C_PRIMARY)

    # Étape 2
    draw_label(ax, 50, 76, '2. PLUS COURT CHEMIN (Dijkstra)', fontsize=8,
               color=C_SECONDARY)
    nodes = ['Source', 'Node A', 'Node B', 'Node C\n(Critique)']
    for i, n in enumerate(nodes):
        x = 18 + i * 22
        st = STYLE_DECISION if i == 3 else STYLE_PROCESS
        draw_box(ax, x, 68, 14, 6, n, st, fontsize=6.5)
        if i < 3:
            draw_arrow(ax, x + 7, 68, x + 15, 68, color=C_PRIMARY)
            draw_label(ax, x + 11, 72, f'Score{i+1}', fontsize=6, color=C_GRAY)

    draw_label(ax, 82, 62, 'Chemin avec score cumulé maximal', fontsize=7,
               color=C_ACCENT)

    # Étape 3
    draw_label(ax, 50, 56, '3. SCORE DE GOULET (ICC)', fontsize=8, color=C_SECONDARY)
    draw_box(ax, 50, 49, 55, 5,
             'ICC = (J × 0.4) + (Pénalité_DN × 0.3) + (Pénalité_L × 0.2) + (Pénalité_rugosité × 0.1) + Bonus_vitesse',
             STYLE_CORE, fontsize=6.5, bold=True)

    # Étape 4
    draw_label(ax, 50, 42, '4. CLASSIFICATION PAR NIVEAU DE CRITICITÉ', fontsize=8,
               color=C_SECONDARY)
    levels = [
        ('CRITIQUE\nICC > 0.75', '#e74c3c'),
        ('ÉLEVÉ\n0.5 - 0.75', '#e67e22'),
        ('MODÉRÉ\n0.25 - 0.5', '#f1c40f'),
        ('FAIBLE\nICC ≤ 0.25', '#27ae60'),
    ]
    for i, (txt, col) in enumerate(levels):
        x = 18 + i * 22
        box = FancyBboxPatch((x - 9, 33), 18, 7,
                             boxstyle="round,pad=0.3",
                             facecolor=col, edgecolor='white',
                             linewidth=1.5, alpha=0.85)
        ax.add_patch(box)
        ax.text(x, 36.5, txt, ha='center', va='center', fontsize=7,
                fontweight='bold', color='white', linespacing=1.3)

    # Étape 5
    draw_label(ax, 50, 27, '5. VISUALISATION BIAXIALE (PRESSION + VITESSE)',
               fontsize=8, color=C_SECONDARY)
    # Graphique simplifié
    from matplotlib.patches import Rectangle
    bg = Rectangle((12, 6), 76, 18, facecolor=C_LIGHT_BG, edgecolor=C_GRAY,
                   linewidth=0.5)
    ax.add_patch(bg)
    # Axes
    ax.plot([18, 18], [8, 21], color=C_SECONDARY, linewidth=1.5)
    ax.plot([18, 82], [8, 8], color=C_DARK, linewidth=1)
    ax.plot([82, 82], [8, 21], color=C_ACCENT, linewidth=1.5)
    # Courbe pression
    px = [22, 30, 38, 46, 54, 62, 70, 78]
    py = [20, 19, 17.5, 15, 13, 11.5, 10, 9.5]
    ax.plot(px, py, color=C_SECONDARY, linewidth=2, label='Pression (mCE)')
    # Courbe vitesse
    vy = [10, 11, 13, 15, 14, 12, 11, 10]
    ax.plot(px, vy, color=C_ACCENT, linewidth=2, linestyle='--', label='Vitesse (m/s)')
    # Seuils
    ax.axhline(y=11, color=C_SUCCESS, linewidth=0.8, linestyle=':')
    ax.text(83, 11, 'Pmin', fontsize=6, color=C_SUCCESS)
    ax.text(15, 20, 'P', fontsize=7, color=C_SECONDARY, fontweight='bold')
    ax.text(83, 20, 'V', fontsize=7, color=C_ACCENT, fontweight='bold')
    ax.text(15, 8.5, '0', fontsize=6, color=C_GRAY)
    ax.text(50, 5, 'Distance depuis la source (km)', fontsize=6, color=C_GRAY,
            ha='center')

    save(fig, 'schema_chemin_critique.png')


# ============================================================
# SCHÉMA 10 : FLUX MULTI-AGENTS
# ============================================================

def schema_flux_agents():
    fig, ax = setup_fig(12, 5)

    ax.text(50, 93, 'FLUX MULTI-AGENTS',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    steps = ['Simulation\nEPANET', 'Diagnostic\npersistant', 'Propositions\n3 agents',
             'Variantes\ncoordonnées']
    for i, s in enumerate(steps):
        x = 15 + i * 24
        st = STYLE_AGENT if i == 2 else (STYLE_OUTPUT if i == 3 else STYLE_PROCESS)
        draw_box(ax, x, 68, 18, 10, s, st, fontsize=7, bold=True)
        if i < 3:
            draw_arrow(ax, x + 9, 68, x + 15, 68, color=C_PRIMARY)

    # Tours
    draw_label(ax, 50, 52, 'Boucle multi-tours :', fontsize=8, color=C_SECONDARY)
    tours = ['Tour 1: base', 'Tour 2: ajusté', 'Tour 3: optimisé', '→ Meilleur tour']
    for i, t in enumerate(tours):
        x = 15 + i * 22
        st = STYLE_OUTPUT if i == 3 else STYLE_PROCESS
        draw_box(ax, x, 42, 17, 6, t, st, fontsize=6.5)
        if i < 3:
            draw_arrow(ax, x + 8.5, 42, x + 13, 42, color=C_GRAY)

    save(fig, 'schema_flux_agents.png')


# ============================================================
# SCHÉMA 11 : WORKFLOW AUTOMATIQUE
# ============================================================

def schema_workflow_auto():
    fig, ax = setup_fig(12, 6)

    ax.text(50, 95, 'WORKFLOW AUTOMATIQUE — PHASE 1 : SCREENING',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    scenarios = ['NORMAL ×1.0', 'POINTE ×1.5', 'ETE ×1.4', 'NUIT ×0.5']
    for i, s in enumerate(scenarios):
        x = 18 + i * 20
        draw_box(ax, x, 78, 16, 7, s, STYLE_INPUT, fontsize=7)
        draw_arrow(ax, x, 74.5, 50, 65, color=C_SUCCESS, lw=0.8)

    draw_box(ax, 50, 55, 30, 8, 'Classement par criticité\nScénarios triés par niveau',
             STYLE_PROCESS, fontsize=7, bold=True)

    draw_arrow(ax, 50, 51, 50, 43, color=C_ACCENT)

    draw_box(ax, 50, 37, 28, 7, 'Sélection du scénario\nle plus critique',
             STYLE_DECISION, fontsize=7, bold=True)

    save(fig, 'schema_workflow_auto.png')


# ============================================================
# SCHÉMA 12 : EXTRACTION DOCUMENTAIRE
# ============================================================

def schema_extraction_doc():
    fig, ax = setup_fig(12, 6)

    ax.text(50, 95, 'EXTRACTION DOCUMENTAIRE',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 18, 75, 18, 8, 'PDF / Word / Excel\nDocuments terrain',
             STYLE_INPUT, fontsize=7)
    draw_arrow(ax, 27, 75, 42, 75, color=C_SUCCESS)

    draw_box(ax, 50, 75, 18, 8, 'Extraction regex\n• Pressions\n• Débits\n• Vitesses',
             STYLE_PROCESS, fontsize=6.5)
    draw_arrow(ax, 59, 75, 72, 75, color=C_PRIMARY)

    draw_box(ax, 82, 75, 18, 8, 'Données structurées\n• Seuils pression\n• Débits\n• Profils',
             STYLE_OUTPUT, fontsize=6.5)

    draw_arrow(ax, 82, 71, 50, 58, color=C_PRIMARY)

    draw_box(ax, 50, 50, 28, 7, 'Application aux daily inputs CSV\nMise à jour du projet',
             STYLE_CORE, fontsize=7, bold=True)

    save(fig, 'schema_extraction_doc.png')


# ============================================================
# SCHÉMA 13 : BOUCLE FEEDBACK
# ============================================================

def schema_feedback():
    fig, ax = setup_fig(12, 7)

    ax.text(50, 95, 'BOUCLE FEEDBACK TERRAIN',
            ha='center', fontsize=11, fontweight='bold', color=C_PRIMARY)

    draw_box(ax, 18, 78, 18, 7, 'Recommandations\nHydroPilot', STYLE_CORE, fontsize=7)
    draw_arrow(ax, 27, 78, 42, 78, color=C_PRIMARY)

    draw_box(ax, 50, 78, 18, 7, 'Actions terrain\nréalisées', STYLE_PROCESS, fontsize=7)
    draw_arrow(ax, 59, 78, 72, 78, color=C_PRIMARY)

    draw_box(ax, 82, 78, 18, 7, 'Feedback\nopérateur', STYLE_DECISION, fontsize=7)

    # Boucle retour
    draw_arrow(ax, 82, 74.5, 82, 60, color=C_ACCENT, lw=1.5)
    draw_arrow(ax, 82, 60, 18, 60, color=C_ACCENT, lw=1.5)
    draw_arrow(ax, 18, 60, 18, 74.5, color=C_ACCENT, lw=1.5)
    draw_label(ax, 50, 57, 'Comparaison\nrecommandations vs réalisations', fontsize=7,
               color=C_ACCENT)

    draw_box(ax, 50, 42, 35, 8,
             'Capitalisation\nHistorique des actions | Efficacité | Ajustement seuils\nAmélioration des recommandations agents',
             STYLE_OUTPUT, fontsize=7, bold=True)

    draw_arrow(ax, 50, 50, 50, 46, color=C_WARNING)

    save(fig, 'schema_feedback.png')


# ============================================================
# EXÉCUTION
# ============================================================

if __name__ == '__main__':
    print('Génération des schémas PNG...\n')
    schema_architecture_globale()
    schema_phase1_entrees()
    schema_phase2_config()
    schema_phase3_simulation()
    schema_phase4_agents()
    schema_phase5_visualisations()
    schema_phase6_rapports()
    schema_phase7_interface()
    schema_chemin_critique()
    schema_flux_agents()
    schema_workflow_auto()
    schema_extraction_doc()
    schema_feedback()
    print(f'\nTerminé. {13} schémas générés dans {OUTPUT_DIR}')

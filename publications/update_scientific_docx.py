"""
HydroPilot Scientific Article - Update Existing Document
Integrates new indicators and figures into the existing document.
"""

import os
from pathlib import Path
from datetime import datetime

try:
    from docx import Document
    from docx.shared import Inches, Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
except ImportError:
    print("python-docx not available")
    exit(1)

INPUT_FILE = Path("HydroPilot_IC-TWEP_Submission.docx")
OUTPUT_DIR = Path("projects/scientific_article")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def update_scientific_document():
    """Update existing document with new content."""
    
    if not INPUT_FILE.exists():
        print(f"Fichier source non trouvé: {INPUT_FILE}")
        return None
    
    print(f"lecture du document existant: {INPUT_FILE}")
    
    doc = Document(str(INPUT_FILE))
    
    add_new_indicators_section(doc)
    
    add_new_figures_section(doc)
    
    add_reproducibility_section(doc)
    
    add_version_notes(doc)
    
    output_path = OUTPUT_DIR / "HydroPilot_IC-TWEP_Submission_updated.docx"
    doc.save(str(output_path))
    
    create_supporting_files()
    
    print(f"Document mis à jour: {output_path}")
    return output_path

def add_new_indicators_section(doc):
    """Add new indicators section to document."""
    
    heading = doc.add_heading('Indicateurs HydroPilot', level=1)
    
    doc.add_heading('1. Indicateurs de Non-Conformité', level=2)
    
    table = doc.add_table(rows=5, cols=4)
    table.style = 'Table Grid'
    
    header_cells = table.rows[0].cells
    header_cells[0].text = 'Indicateur'
    header_cells[1].text = 'Unité'
    header_cells[2].text = 'Seuils'
    header_cells[3].text = 'Description'
    
    indicators = [
        ('Taux non-conformité pression', '%', '[20-70] m', 
         'Pourcentage du temps hors seuils de pression'),
        ('Taux non-conformité vitesse', '%', '[0.3-2.0] m/s',
         'Pourcentage du temps hors seuils de vitesse'),
        ('Récurrence pression', 'heures', '>3h', 
         'Heures critiques avec récurrence sous-pression'),
        ('Vitesse hotspots', 'count', '>0', 
         'Segments à vitesse persistante hors normes'),
    ]
    
    for i, (name, unit, threshold, desc) in enumerate(indicators):
        row_cells = table.rows[i+1].cells
        row_cells[0].text = name
        row_cells[1].text = unit
        row_cells[2].text = threshold
        row_cells[3].text = desc
    
    doc.add_heading('2. Indicateurs de Performance', level=2)
    
    perf_table = doc.add_table(rows=4, cols=3)
    perf_table.style = 'Table Grid'
    
    perf_header = perf_table.rows[0].cells
    perf_header[0].text = 'KPI'
    perf_header[1].text = 'Description'
    perf_header[2].text = 'Formule'
    
    perf_indicators = [
        ('Disponibilité', 'Pourcentage conformité', '(steps_valid/steps_total)*100'),
        ('Fiabilité', 'Persistance anomalies', 'persistent_under_nodes_count'),
        ('Capacité', 'Marge alimentation', 'inlet_demand_multiplier'),
    ]
    
    for i, (kpi, desc, formula) in enumerate(perf_indicators):
        row_cells = perf_table.rows[i+1].cells
        row_cells[0].text = kpi
        row_cells[1].text = desc
        row_cells[2].text = formula
    
    doc.add_heading('3. Indicateurs de Gestion des Eaux', level=2)
    
    doc.add_paragraph("""
    Les indicateurs de gestion des eaux permettent de comprendre l'impact des variations 
    climatiques ou des interventions sur le réseau:
    
    • Niveaux de remplissage: Pression aux nœuds terminaux (m)
    • Débits: Débit dans chaque tronçon (m3/h)
    • Temps de rétention: Temps de séjour dans le réseau (heures)
    """)
    
    doc.add_heading('4. Indicateurs de Sécurité', level=2)
    
    doc.add_paragraph("""
    Les indicateurs de sécurité identifient les zones à risque:
    
    • Risque débordement: Probabilité dépassement capacités (score)
    • Risque sécheresse: Probabilité défaillance approvisionnement (score)
    • Risque stagnation:Segments à faible vitesse (score)
    """)

def add_new_figures_section(doc):
    """Add figures specification section."""
    
    doc.add_heading('Spécifications des Figures', level=1)
    
    figures = [
        ('Fig. 1', 'Série temporelle pression', 'PNG', 
         'projects/<id>/outputs/courbes/pression_vitesse/pressure_time_series.png',
         'Temps (h)', 'Pression (m)', 'J1-J12, seuils 20m/70m'),
        
        ('Fig. 2', 'Série temporelle vitesse', 'PNG',
         'projects/<id>/outputs/courbes/pression_vitesse/velocity_time_series.png',
         'Temps (h)', 'Vitesse (m/s)', 'P1-P12, seuils 0.3/2.0 m/s'),
        
        ('Fig. 3', 'Carte distribution pressions', 'PNG',
         'projects/<id>/outputs/cartes/non_conformites.png',
         'X (m)', 'Y (m)', 'Vert=conforme, Rouge=non-conforme'),
        
        ('Fig. 4', 'Branches critiques', 'PNG',
         'projects/<id>/outputs/cartes/branches_critiques_ensemble.png',
         'Segment', 'Score criticité', 'Top 5 par zone'),
        
        ('Fig. 5', 'Heatmap croisement', 'PNG',
         'projects/<id>/outputs/courbes/pression_vitesse/croisement_temporel_spatial.png',
         'Heure', 'Segment', 'Matrice criticité'),
        
        ('Fig. 6', 'Comparatif variantes', 'PNG',
         'projects/<id>/outputs/courbes/comparatif_variantes.png',
         'Variante', 'Gain %', 'Avant/Après'),
    ]
    
    for num, title, fmt, path, x_label, y_label, legend in figures:
        doc.add_paragraph(f"{num}: {title}")
        doc.add_paragraph(f"  Format: {fmt}")
        doc.add_paragraph(f"  Source: {path}")
        doc.add_paragraph(f"  Axes: X={x_label}, Y={y_label}")
        doc.add_paragraph(f"  Légende: {legend}")

def add_reproducibility_section(doc):
    """Add reproducibility section."""
    
    doc.add_heading('Guide de Reproductibilité', level=1)
    
    doc.add_paragraph("""
    Pour reproduire les analyses HydroPilot, suivre les étapes suivantes:
    """)
    
    steps = [
        ("1. Prérequis", "Python 3.10+, PostgreSQL 14+, EPANET 2.0+"),
        ("2. Installation", "pip install -r requirements.txt"),
        ("3. Préparation données", "Placer fichier .inp dans dossier uploads/"),
        ("4. Exécution simulation", "python -m core.simulation_pipeline --inp <fichier.inp>"),
        ("5. Génération rapports", "python scripts/generate_pdf_reports.py"),
    ]
    
    for step, desc in steps:
        doc.add_paragraph(f"{step}: {desc}")
    
    doc.add_paragraph("")
    doc.add_paragraph("Chemins des figures générées:")
    doc.add_paragraph("  - Séries temporelles: projects/<id>/outputs/courbes/pression_vitesse/")
    doc.add_paragraph("  - Cartes réseau: projects/<id>/outputs/cartes/")
    doc.add_paragraph("  - Rapports: projects/<id>/reports/")

def add_version_notes(doc):
    """Add version notes section."""
    
    doc.add_heading('Notes de Version', level=1)
    
    doc.add_paragraph(f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    doc.add_paragraph("")
    doc.add_paragraph("Nouveautés de cette version:")
    doc.add_paragraph("  • Ajout des indicateurs de non-conformité pression/vitesse")
    doc.add_paragraph("  • Ajout des KPIs de performance (disponibilité, fiabilité, capacité)")
    doc.add_paragraph("  • Ajout des indicateurs de gestion des eaux")
    doc.add_paragraph("  • Ajout des indicateurs de sécurité")
    doc.add_paragraph("  • Spécifications complètes des figures")
    doc.add_paragraph("  • Guide de reproductibilité")

def create_supporting_files():
    """Create supporting documentation files."""
    
    files = {
        'indicators_reference.md': """# Référence des Indicateurs HydroPilot

## Indicateurs de Non-Conformité

### Pression
- Seuils: min=20m, max=70m
- Source: agent_pression.py:evaluer_reseau_pression_temporelle
- Métriques: under_count, over_count, rate_pct, severity

### Vitesse  
- Seuils: min=0.3 m/s, max=2.0 m/s
- Source: agent_pression.py
- Métriques: low_count, high_count, rate_pct

## Indicateurs de Performance

### Disponibilité
- Formula: (steps_valid / steps_total) * 100
- Source: core/simulation_pipeline.py:kpis.service

### Fiabilité
- Métriques: persistent_under_nodes_count, persistent_over_nodes_count
- Source: core/simulation_pipeline.py:kpis.hydraulique

### Capacité
- Métriques: inlet_demand_multiplier, inlet_flow_bounds
- Source: core/simulation_pipeline.py

## Indicateurs de Gestion des Eaux

- Niveaux remplissage: Pression nœuds terminaux (m)
- Débits: Flow rates par tronçon (m3/h)
- Temps rétention: Hydraulic residence time (h)

## Indicateurs de Sécurité

- Risque débordement: critical_hours, critical_segments
- Risque sécheresse: under_pressure_ratio, persistent_under
- Risque stagnation: low_velocity_segments
""",
        
        'figures_metadata.json': """{
  "figures": [
    {
      "id": "fig_pressure_timeseries",
      "name": "Série temporelle des pressions",
      "format": "PNG",
      "source": "web_simulation_pipeline.py:_generate_time_series_curves",
      "path": "projects/<id>/outputs/courbes/pression_vitesse/pressure_time_series.png",
      "axes": {"x": "Temps (h)", "y": "Pression (m)"},
      "legend": ["Nœuds J1-J12", "Seuil min 20m", "Seuil max 70m"]
    },
    {
      "id": "fig_velocity_timeseries",
      "name": "Série temporelle des vitesses",
      "format": "PNG",
      "source": "web_simulation_pipeline.py:_generate_time_series_curves",
      "path": "projects/<id>/outputs/courbes/pression_vitesse/velocity_time_series.png",
      "axes": {"x": "Temps (h)", "y": "Vitesse (m/s)"},
      "legend": ["Tronçons P1-P12", "Seuil min 0.3 m/s", "Seuil max 2.0 m/s"]
    },
    {
      "id": "fig_pressure_map",
      "name": "Carte de distribution des pressions",
      "format": "PNG",
      "source": "network_map.py:export_non_conformity_map",
      "path": "projects/<id>/outputs/cartes/non_conformites.png"
    },
    {
      "id": "fig_critical_segments",
      "name": "Carte des branches critiques",
      "format": "PNG",
      "source": "visualize_branches_critiques.py:create_map",
      "path": "projects/<id>/outputs/cartes/branches_critiques_ensemble.png"
    },
    {
      "id": "fig_heatmap_crossing",
      "name": "Heatmap de croisement temporel-spatial",
      "format": "PNG",
      "source": "crossing_visualization.py:generate_temporal_spatial_crossing_chart",
      "path": "projects/<id>/outputs/courbes/pression_vitesse/croisement_temporel_spatial.png"
    }
  ]
}""",
        
        'agents_contributions.md': """# Contribution des Agents HydroPilot

## Agent Pression
- Responsable: Diagnostic des anomalies de pression
- Fonctions: evaluer_reseau_pression_temporelle, diagnostiquer_persistance_pression
- Indicateurs: under_count, over_count, rate_pct, recurrence

## Agent Énergie
- Responsable: Analyse de la consommation énergétique et pilotage des pompes
- Fonctions: diagnostiquer_persistance_energie
- Indicateurs: consumption, efficiency, oscillation

## Agent Hydraulicien
- Responsable: Identification des chemins critiques et variantes
- Fonctions: propose_hydraulic_variants, analyze_critical_hydraulic_paths
- Indicateurs: critical_segments, pressure_gain, velocity_gain

## Coordinateur
- Responsable: Orchestration et prise de décision finale
- Fonctions: run_dialogue, select_best_round, build_agent_conference
- Indicateurs: decision_confidence, traceable_actions
"""
    }
    
    for filename, content in files.items():
        file_path = OUTPUT_DIR / filename
        file_path.write_text(content, encoding='utf-8')
        print(f"Créé: {file_path}")

if __name__ == "__main__":
    result = update_scientific_document()
    if result:
        print(f"Opération terminée avec succès!")
        print(f"Fichier généré: {result}")
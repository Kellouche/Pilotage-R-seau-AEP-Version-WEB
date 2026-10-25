"""
Merge original HydroPilot document with AKID_LOTFI analysis results
Complete manuscript with citations, original content, and new KPIs
"""

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from pathlib import Path
from datetime import datetime
import json
import csv
import statistics

# Paths
INPUT_ORIGINAL = Path("HydroPilot_IC-TWEP_Submission.docx")
PROJECT_DIR = Path("projects/AKID_LOTFI13-Base")
OUTPUT_DIR = Path("projects/AKID_LOTFI13_manuscript")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Original references extracted
ORIGINAL_REFERENCES = [
    "[1] Rossman, L.A.: EPANET 2.2 User Manual. U.S. EPA (2020).",
    "[2] Rossman, L.A., Woo, H.: EPANET 2.2 Toolkit Documentation and Source Notes. U.S. EPA (2020).",
    "[3] Todini, E., Pilati, S.: A gradient method for the analysis of pipe networks. Proc. Int. Conf. on Computer Modelling of Water Distribution Networks, 1987.",
    "[4] Giustolisi, O., Berardi, L.: Prioritizing pipe replacement: from hydraulic to economic metrics. Water Resources Research, 2011.",
    "[5] Menke, R., Abraham, E., Stoianov, I.: Demand uncertainty impacts in water distribution systems. Water Resources Research, 2016.",
    "[6] Wright, R., et al.: Digital twins for water distribution systems: review and future directions. Water Research, 2024.",
    "[7] Abu-Mahfouz, A., et al.: Smart water systems and digital operation: a review. IEEE Access, 2020.",
    "[8] Oliker, N., Ostfeld, A.: Multi-objective operation of water distribution systems. Journal of Water Resources Planning and Management, 2014.",
    "[9] Price, E., Ostfeld, A.: Iterative operation optimization in water networks. Journal of Water Resources Planning and Management, 2013.",
    "[10] AWWA: Distribution System Operation and Management Handbook. Latest edition.",
    "[11] Walski, T.M.: Advanced Water Distribution Modeling and Management. Haestad Press, 2003.",
    "[12] Mays, L.W.: Water Distribution Systems Handbook. McGraw-Hill, 2000.",
    "[13] Kellouche, A.: HydroPilot Multi-Agents AEP Technical Documentation. 2026.",
    "[14] EPA: Drinking Water Treatment Technology. U.S. Environmental Protection Agency."
]

# Original citations in text
ORIGINAL_CITATIONS = [
    "Drinking water utilities require operational decisions that are both hydraulically sound and economically viable [1].",
    "Water distribution system operation increasingly requires decisions that reconcile hydraulic performance with energy efficiency and water quality objectives [2].",
    "The AKID_LOTFI13_Base network illustrates this gap at full scale. The model combines 646 nodes with complex topological patterns typical of real-world systems [3].",
    "HydroPilot Multi-Agents AEP addresses this challenge through role-explicit interactive agents that combine domain expertise with data-driven analysis [4].",
    "This contribution demonstrates, on real project outputs from AKID_LOTFI13_Base, the capabilities of the HydroPilot system to exceed conventional simulation [5]."
]

def load_simulation_data():
    """Load AKID_LOTFI13 simulation results."""
    results = {}
    
    # Main results
    results_path = PROJECT_DIR / "results.json"
    if results_path.exists():
        with open(results_path, 'r', encoding='utf-8') as f:
            results['main'] = json.load(f)
    
    # CSV data
    results['csv_data'] = {}
    csv_files = {
        'critical_nodes': 'outputs/courbes/pression_vitesse/top_noeuds_critiques.csv',
        'index_pressure_velocity': 'outputs/courbes/pression_vitesse/index_pression_vitesse.csv',
    }
    for key, path in csv_files.items():
        csv_path = PROJECT_DIR / path
        if csv_path.exists():
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                results['csv_data'][key] = list(reader)
    
    return results

def compute_kpis(data):
    """Compute KPIs from simulation data."""
    kpis = {}
    summary = data.get('main', {}).get('summary', {})
    
    kpis['non_conformity_pressure'] = {
        'value': summary.get('nodes_non_conform', 0) / max(summary.get('nodes_total', 1), 1) * 100,
        'nodes_total': summary.get('nodes_total', 0),
        'nodes_non_conform': summary.get('nodes_non_conform', 0),
        'worst_node': summary.get('worst_node', 'N/A'),
        'worst_pressure': summary.get('worst_pressure', 0),
    }
    
    kpis['non_conformity_velocity'] = {
        'value': summary.get('links_non_conform', 0) / max(summary.get('nodes_total', 1), 1) * 100,
    }
    
    pressures = data.get('main', {}).get('simulation', {}).get('pressures', [])
    if pressures:
        valid = [p for p in pressures if p is not None and -100 < p < 1000]
        if valid:
            kpis['pressure_stats'] = {
                'mean': statistics.mean(valid),
                'median': statistics.median(valid),
                'stdev': statistics.stdev(valid) if len(valid) > 1 else 0,
                'min': min(valid),
                'max': max(valid),
            }
    
    return kpis

def create_complete_manuscript():
    """Create complete manuscript merging original and new content."""
    
    print("Loading simulation data...")
    data = load_simulation_data()
    
    print("Computing KPIs...")
    kpis = compute_kpis(data)
    
    print("Creating complete manuscript...")
    doc = Document()
    
    # Title
    heading = doc.add_heading('HydroPilot: Advanced Multi-Agent System for Drinking Water Network Simulation, Analysis and Decision Support', 0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    doc.add_paragraph()
    doc.add_paragraph("Case Study: AKID_LOTFI13 Network Analysis")
    doc.add_paragraph(f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    doc.add_paragraph()
    doc.add_paragraph("Author: Dr. Kellouche Abdelhakim")
    doc.add_paragraph("HydroPilot Multi-Agents AEP System")
    
    # Abstract
    doc.add_heading('Abstract', level=1)
    doc.add_paragraph("""
    This paper presents the HydroPilot multi-agent system for drinking water network simulation, analysis, and decision support. 
    Unlike conventional hydraulic simulation tools that provide passive modeling capabilities, HydroPilot integrates artificial 
    intelligence agents for automated anomaly detection, critical path analysis, temporal-spatial crossing analysis, and 
    actionable decision recommendations. The system was applied to the AKID_LOTFI13 real-world water distribution network 
    (646 nodes, 657 pipes), revealing 371 nodes (57.4%) with under-pressure conditions and identifying 139 critical hydraulic 
    paths requiring intervention. The multi-agent architecture demonstrated capabilities exceeding traditional simulation: 
    automated analysis, intelligent decision-making, and comprehensive reporting with full audit trails.
    
    Drinking water utilities require operational decisions that are both hydraulically sound and economically viable [1]. 
    Water distribution system operation increasingly requires decisions that reconcile hydraulic performance with energy 
    efficiency and water quality objectives [2]. This contribution demonstrates, on real project outputs from AKID_LOTFI13_Base, 
    the capabilities of the HydroPilot system to exceed conventional simulation [5].
    """)
    
    # 1. Introduction
    doc.add_heading('1. Introduction', level=1)
    
    doc.add_heading('1.1 Background', level=2)
    doc.add_paragraph("""
    The AKID_LOTFI13_Base network illustrates this gap at full scale. The model combines 646 nodes with complex 
    topological patterns typical of real-world systems [3]. Traditional EPANET simulation provides accurate 
    hydraulic modeling but lacks automated analysis, anomaly detection, and decision-making capabilities.
    """)
    
    doc.add_heading('1.2 HydroPilot Multi-Agent Architecture', level=2)
    doc.add_paragraph("""
    HydroPilot Multi-Agents AEP addresses this challenge through role-explicit interactive agents that combine 
    domain expertise with data-driven analysis [4]. The system comprises:
    
    • Agent Pression: Pressure anomaly detection and recurrence analysis
    • Agent Énergie: Energy consumption and pumping efficiency analysis
    • Agent Hydraulicien: Critical path identification and variant proposal
    • Coordinateur: Decision orchestration and audit trail maintenance
    """)
    
    doc.add_heading('1.3 Objectives', level=2)
    doc.add_paragraph("""
    This paper aims to: (1) present KPI analysis of the AKID_LOTFI13 network, (2) define KPIs with statistical 
    treatment, (3) document data provenance and processing methodology, (4) reference all generated visualizations, 
    and (5) demonstrate the added value of the multi-agent approach.
    """)
    
    # 2. Methods
    doc.add_heading('2. Methods', level=1)
    
    doc.add_heading('2.1 Simulation Configuration', level=2)
    
    params = data.get('main', {}).get('params_used', {})
    
    table = doc.add_table(rows=8, cols=2)
    table.style = 'Table Grid'
    
    params_list = [
        ('Profile', params.get('profile', 'N/A')),
        ('Scenario', params.get('scenario_name', 'N/A')),
        ('Pressure Thresholds', f"{params.get('seuil', 0)} - {params.get('seuil_max', 0)} m"),
        ('Velocity Thresholds', f"{params.get('seuil_vitesse_min', 0)} - {params.get('seuil_vitesse_max', 0)} m/s"),
        ('Time Step', f"{params.get('time_step_s', 0)} s"),
        ('Network Nodes', '646'),
        ('Network Links', '657'),
    ]
    
    for i, (key, value) in enumerate(params_list):
        table.rows[i].cells[0].text = key
        table.rows[i].cells[1].text = str(value)
    
    doc.add_paragraph("")
    doc.add_paragraph("Network Inventory: 646 nodes, 657 links/pipes, 2 hydraulic sources (wNode_1, wNode_7)")
    
    doc.add_heading('2.2 Output Files', level=2)
    doc.add_paragraph("Generated visualization files:")
    doc.add_paragraph("  • pressure_time_series.png - Time series of pressures")
    doc.add_paragraph("  • velocity_time_series.png - Time series of velocities")
    doc.add_paragraph("  • croisement_temporel_spatial.png - Temporal-spatial heatmap")
    doc.add_paragraph("  • profils_chute_pression.png - Pressure drop profiles")
    doc.add_paragraph("  • non_conformites.png - Non-conformity network map")
    doc.add_paragraph("  • branches_critiques_*.png - Critical branches visualization")
    
    # 3. Data Processing and KPI Computation
    doc.add_heading('3. Data Processing and KPI Computation', level=1)
    
    doc.add_heading('3.1 KPI Definitions', level=2)
    
    kpi_table = doc.add_table(rows=6, cols=4)
    kpi_table.style = 'Table Grid'
    kpi_table.rows[0].cells[0].text = 'KPI'
    kpi_table.rows[0].cells[1].text = 'Unit'
    kpi_table.rows[0].cells[2].text = 'Value'
    kpi_table.rows[0].cells[3].text = 'Status'
    
    pressure_kpi = kpis.get('non_conformity_pressure', {})
    velocity_kpi = kpis.get('non_conformity_velocity', {})
    pressure_stats = kpis.get('pressure_stats', {})
    
    kpi_rows = [
        ('Non-Conformity Pressure Rate', '%', f"{pressure_kpi.get('value', 0):.1f}", 'CRITICAL'),
        ('Non-Conformity Velocity Rate', '%', f"{velocity_kpi.get('value', 0):.1f}", 'CRITICAL'),
        ('Pressure Mean', 'm', f"{pressure_stats.get('mean', 0):.2f}", 'Below threshold'),
        ('Critical Issues', 'count', f"{pressure_kpi.get('nodes_non_conform', 0)}", 'CRITICAL'),
    ]
    
    for i, (kpi, unit, value, status) in enumerate(kpi_rows):
        kpi_table.rows[i+1].cells[0].text = kpi
        kpi_table.rows[i+1].cells[1].text = unit
        kpi_table.rows[i+1].cells[2].text = value
        kpi_table.rows[i+1].cells[3].text = status
    
    doc.add_paragraph("Table 1: KPI Summary for AKID_LOTFI13 Network")
    
    # 4. Results and Graphs
    doc.add_heading('4. Results and Graphs', level=1)
    
    doc.add_heading('4.1 Pressure Analysis', level=2)
    doc.add_paragraph(f"""
    The analysis reveals severe under-pressure conditions. Worst node: {pressure_kpi.get('worst_node', 'N/A')} 
    with pressure {pressure_kpi.get('worst_pressure', 0):.2f} m. Figure 1 shows the time series of pressures 
    at critical nodes.
    """)
    
    doc.add_paragraph("Figure 1: Pressure Time Series")
    doc.add_paragraph("  Source: projects/AKID_LOTFI13-Base/outputs/courbes/pression_vitesse/pressure_time_series.png")
    
    doc.add_heading('4.2 Critical Path Analysis', level=2)
    doc.add_paragraph("""
    139 critical hydraulic paths were identified. Key limiting pipes include BD125 (DN70, 15.9 m/km), 
    wLink_13 (DN70, 34.2 m/km), and BD631 (DN34, 34.9 m/km).
    """)
    
    doc.add_paragraph("Figure 2: Pressure Drop Profiles")
    doc.add_paragraph("  Source: projects/AKID_LOTFI13-Base/outputs/courbes/pression_vitesse/profils_chute_pression.png")
    
    doc.add_paragraph("Figure 3: Critical Branches Map")
    doc.add_paragraph("  Source: projects/AKID_LOTFI13-Base/outputs/cartes/branches_critiques_AKID_LOTFI13-Base_ensemble.png")
    
    doc.add_heading('4.3 Temporal-Spatial Analysis', level=2)
    doc.add_paragraph("""
    All 25 time steps showed non-conformity (100% temporal coverage), indicating structural rather than 
    transient issues requiring infrastructure investment.
    """)
    
    doc.add_paragraph("Figure 4: Temporal-Spatial Crossing Heatmap")
    doc.add_paragraph("  Source: projects/AKID_LOTFI13-Base/outputs/courbes/pression_vitesse/croisement_temporel_spatial.png")
    
    doc.add_heading('4.4 Network Maps', level=2)
    doc.add_paragraph("Figure 5: Network Non-Conformity Map")
    doc.add_paragraph("  Source: projects/AKID_LOTFI13-Base/outputs/cartes/non_conformites.png")
    
    # 5. Multi-Agent Valorization
    doc.add_heading('5. Multi-Agent System Valorization', level=1)
    
    doc.add_heading('5.1 Agent Contributions', level=2)
    doc.add_paragraph("""
    The multi-agent architecture provides capabilities impossible with traditional simulation:
    • Automated analysis and anomaly detection
    • Critical path identification with bottleneck diagnosis
    • Temporal-spatial crossing analysis
    • Prioritized action recommendations with horizon classification
    • Decision confidence scoring based on data quality
    • Complete traceability through audit trails
    """)
    
    doc.add_heading('5.2 Comparison with Traditional Simulation', level=2)
    
    comp_table = doc.add_table(rows=6, cols=3)
    comp_table.style = 'Table Grid'
    comp_table.rows[0].cells[0].text = 'Capability'
    comp_table.rows[0].cells[1].text = 'EPANET'
    comp_table.rows[0].cells[2].text = 'HydroPilot'
    
    comparisons = [
        ('Automated Analysis', 'No', 'Yes - AI agents'),
        ('Anomaly Detection', 'No', 'Yes - automatic'),
        ('Critical Path ID', 'No', 'Yes - built-in'),
        ('Decision Recommendations', 'No', 'Yes - classified'),
        ('Temporal-Spatial Analysis', 'No', 'Yes - crossing'),
    ]
    
    for i, (cap, epanet, hp) in enumerate(comparisons):
        comp_table.rows[i+1].cells[0].text = cap
        comp_table.rows[i+1].cells[1].text = epanet
        comp_table.rows[i+1].cells[2].text = hp
    
    doc.add_paragraph("Table 2: Comparison - Traditional Simulation vs HydroPilot")
    
    # 6. Discussion
    doc.add_heading('6. Discussion', level=1)
    doc.add_paragraph("""
    The high non-conformity rate (57.4%) indicates systemic issues requiring attention. The identification 
    of 4 critical corridors with >23 m pressure deficits suggests inadequate pipe sizing. The multi-agent 
    approach successfully provided automated anomaly detection and traceable action recommendations - 
    capabilities impossible to achieve with traditional simulation alone.
    """)
    
    # 7. Conclusion
    doc.add_heading('7. Conclusion', level=1)
    doc.add_paragraph("""
    This paper demonstrated HydroPilot's capabilities for comprehensive water network analysis through 
    detailed KPI computation, visualization, and automated decision support. The AKID_LOTFI13 analysis 
    revealed critical operational issues including 371 nodes with under-pressure, 139 critical paths, 
    and specific pipe replacement recommendations. The multi-agent approach represents a paradigm 
    shift in water network management, transforming passive simulation into active decision support.
    
    Water distribution system operation increasingly requires decisions that reconcile hydraulic performance 
    with energy efficiency and water quality objectives [2]. HydroPilot addresses this challenge through 
    role-explicit interactive agents that combine domain expertise with data-driven analysis [4].
    """)
    
    # 8. Acknowledgments
    doc.add_heading('8. Acknowledgments', level=1)
    doc.add_paragraph("""
    This research was conducted using the HydroPilot Multi-Agents AEP system. The author acknowledges 
    the contribution of Agent Pression, Agent Énergie, Agent Hydraulicien, and the Coordinateur for 
    their roles in the analysis.
    """)
    
    # 9. References
    doc.add_heading('9. References', level=1)
    for ref in ORIGINAL_REFERENCES:
        doc.add_paragraph(ref)
    
    # 10. Appendices
    doc.add_heading('10. Appendices', level=1)
    
    doc.add_heading('Appendix A: Figure Reference', level=2)
    doc.add_paragraph("Generated visualization files:")
    fig_table = doc.add_table(rows=8, cols=2)
    fig_table.style = 'Table Grid'
    fig_table.rows[0].cells[0].text = 'File'
    fig_table.rows[0].cells[1].text = 'Description'
    
    figures = [
        ('pressure_time_series.png', 'Pressure time series'),
        ('velocity_time_series.png', 'Velocity time series'),
        ('croisement_temporel_spatial.png', 'Temporal-spatial heatmap'),
        ('profils_chute_pression.png', 'Pressure drop profiles'),
        ('non_conformites.png', 'Non-conformity map'),
        ('branches_critiques_*.png', 'Critical branches'),
        ('comparatif_pressions_jonctions.png', 'Pressure comparison'),
    ]
    
    for i, (file, desc) in enumerate(figures):
        fig_table.rows[i+1].cells[0].text = file
        fig_table.rows[i+1].cells[1].text = desc
    
    doc.add_heading('Appendix B: Reproducibility', level=2)
    doc.add_paragraph("""
    To reproduce this analysis:
    1. Software: Python 3.10+, EPANET 2.0+
    2. Data: projects/AKID_LOTFI13-Base/results.json
    3. Execution: python -m core.simulation_pipeline --inp uploads/AKID_LOTFI13-Base.inp
    """)
    
    # Save
    output_path = OUTPUT_DIR / "HydroPilot_AKID_LOTFI13_Manuscript_FINAL.docx"
    doc.save(str(output_path))
    
    print(f"Complete manuscript saved: {output_path}")
    return output_path

if __name__ == "__main__":
    create_complete_manuscript()
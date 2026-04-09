# Reproducibility Package - AKID_LOTFI13 Analysis

## Quick Start

### Prerequisites
- Python 3.10+
- pip install -r requirements.txt

### Run Analysis
```bash
python generate_akid_manuscript.py
```

### Output Files
- HydroPilot_AKID_LOTFI13_Manuscript.docx
- kpi_data.json

## Data Sources
- Main results: projects/AKID_LOTFI13-Base/results.json
- Decision report: projects/AKID_LOTFI13-Base/reports/rapports/decision_report_2026-03-31.txt
- CSV outputs: projects/AKID_LOTFI13-Base/outputs/courbes/pression_vitesse/

## KPI Computation
See compute_kpis() function in generate_akid_manuscript.py

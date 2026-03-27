#!/usr/bin/env python3
"""
Test script to generate all available graphs using CSV data.
"""

import sys
import csv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

PROJECT_ID = "AKID_LOTFI13-Base"
project_dir = Path(f"projects/{PROJECT_ID}")
output_dir = Path(f"projects/Test/outputs")
(output_dir / "cartes").mkdir(parents=True, exist_ok=True)
(output_dir / "courbes").mkdir(parents=True, exist_ok=True)

print(f"=== Generating Test Graphs ===")
print(f"Project: {PROJECT_ID}")
print(f"Output: {output_dir}")

# Find INP file
inp_files = list((project_dir / "data").glob("*.inp"))
if not inp_files:
    print("ERROR: No INP file!")
    sys.exit(1)
inp_path = str(inp_files[0])

# ==============================================================================
# 1. NON-CONFORMITY MAP from pressure CSV
# ==============================================================================
print("\n[1] Non-Conformity Map...")
try:
    from core.network_map import export_non_conformity_map
    
    pressure_csv = project_dir / "outputs" / "courbes" / "pression_vitesse" / "pressure_time_series.csv"
    nodes_data = []
    if pressure_csv.exists():
        with open(pressure_csv, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    node = row.get('node', row.get('Node', ''))
                    pressure = float(row.get('min', row.get('Pressure', 0)))
                    if pressure > 0:
                        rate = max(0, (20 - pressure) / 20 * 100) if pressure < 20 else 0
                        nodes_data.append({'node': node, 'rate_pct': rate})
                except:
                    pass
    
    if nodes_data:
        nc_output = output_dir / "cartes" / "non_conformite_map.png"
        export_non_conformity_map(inp_path, nodes_data[:100], str(nc_output))
        print(f"    Generated: {nc_output.name}")
    else:
        print("    Skipped: No pressure data")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 2. PRESSURE DROP MAPS from profils CSV
# ==============================================================================
print("\n[2] Pressure Drop Maps...")
try:
    from core.pressure_map_overlay import export_pressure_drop_map
    
    # Read source-specific profiles
    for source_file in (project_dir / "outputs" / "courbes" / "pression_vitesse").glob("profils_chute_pression_source_*.csv"):
        source_name = source_file.stem.replace("profils_chute_pression_source_", "")
        
        nodes = []
        with open(source_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                node = row.get('noeud') or row.get('node')
                if node:
                    nodes.append(node)
        
        if nodes:
            out_path = output_dir / "cartes" / f"pression_chute_{source_name}.png"
            try:
                export_pressure_drop_map(inp_path, source_name, nodes[:15], str(out_path), 20.0, 70.0)
                print(f"    Generated: {out_path.name}")
            except Exception as e:
                print(f"    Error {source_name}: {e}")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 3. PRESSURE DISTANCE MAPS
# ==============================================================================
print("\n[3] Pressure Distance Maps...")
try:
    from core.pressure_map_overlay import export_pressure_distance_map
    
    for source_file in (project_dir / "outputs" / "courbes" / "pression_vitesse").glob("profils_chute_pression_source_*.csv"):
        source_name = source_file.stem.replace("profils_chute_pression_source_", "")
        
        nodes = [source_name]
        with open(source_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                node = row.get('noeud') or row.get('node')
                if node and node not in nodes:
                    nodes.append(node)
        
        if len(nodes) > 1:
            out_path = output_dir / "cartes" / f"pression_distance_{source_name}.png"
            try:
                export_pressure_distance_map(inp_path, nodes[:20], str(out_path), 20.0, 70.0)
                print(f"    Generated: {out_path.name}")
            except Exception as e:
                print(f"    Error: {e}")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 4. CRITICAL PATH BIAXIAL from branches_critiques
# ==============================================================================
print("\n[4] Critical Path Biaxial...")
try:
    from core.pressure_map_overlay import export_critical_path_biaxial
    
    # Parse branches_critiques files for node sequences
    branches_files = list((project_dir / "outputs" / "cartes").glob("branches_critiques_*_source_*.txt"))
    
    for i, branch_file in enumerate(branches_files[:2]):
        # Parse to extract node sequences
        nodes = []
        with open(branch_file, 'r') as f:
            for line in f:
                line = line.strip()
                # Look for pattern "Noeud: XYZ" or just node names
                if ':' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        node = parts[-1].strip()
                        if node and len(node) < 20:
                            nodes.append(node)
        
        if nodes:
            out_path = output_dir / "cartes" / f"chemin_critique_{i}.png"
            try:
                export_critical_path_biaxial(inp_path, nodes[:20], str(out_path), 20.0, 70.0, 0.3, 2.0)
                print(f"    Generated: {out_path.name}")
            except Exception as e:
                print(f"    Warning: {e}")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 5. PERFORMANCE CURVES
# ==============================================================================
print("\n[5] Performance Curves...")
try:
    from core.performance_curves import export_pressure_velocity_curves
    
    out_path = output_dir / "courbes" / "performance_pompe.png"
    export_pressure_velocity_curves(inp_path, output_dir=str(output_dir / "courbes"))
    print(f"    Generated: performance curves")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 6. CROSSING VISUALIZATIONS from results.json
# ==============================================================================
print("\n[6] Crossing Visualizations...")
try:
    from core.crossing_visualization import generate_temporal_spatial_crossing_chart, generate_crossing_heatmap
    
    import json
    results_file = project_dir / "results.json"
    if results_file.exists():
        with open(results_file, 'r') as f:
            results = json.load(f)
        
        crossing = results.get('crossing_analysis', {})
        ts_data = crossing.get('temporal_spatial_crossing', {})
        
        if ts_data and ts_data.get('crossing_results'):
            out1 = output_dir / "courbes" / "croisement_temporel_spatial.png"
            generate_temporal_spatial_crossing_chart(ts_data, str(out1))
            print(f"    Generated: {out1.name}")
            
            out2 = output_dir / "courbes" / "croisement_heatmap.png"
            generate_crossing_heatmap(ts_data, str(out2))
            print(f"    Generated: {out2.name}")
        else:
            print("    Skipped: No crossing data in results")
    else:
        print("    Skipped: No results.json")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# 7. Copy existing graphs from original project (ALL files)
# ==============================================================================
print("\n[7] Copying existing graphs...")
try:
    original_courbes_dir = project_dir / "outputs" / "courbes" / "pression_vitesse"
    original_cartes_dir = project_dir / "outputs" / "cartes"
    
    copied = 0
    
    # Copy all PNG files from courbes/pression_vitesse/
    if original_courbes_dir.exists():
        for f in original_courbes_dir.glob("*.png"):
            dest = output_dir / "courbes" / f.name
            if not dest.exists():
                import shutil
                shutil.copy2(f, dest)
                copied += 1
    
    # Copy all PNG files from cartes/
    if original_cartes_dir.exists():
        for f in original_cartes_dir.glob("*.png"):
            dest = output_dir / "cartes" / f.name
            if not dest.exists():
                import shutil
                shutil.copy2(f, dest)
                copied += 1
    
    print(f"    Copied: {copied} files")
except Exception as e:
    print(f"    Error: {e}")

# ==============================================================================
# SUMMARY
# ==============================================================================
print("\n=== Summary ===")
print(f"Output directory: {output_dir}")

for category in ['cartes', 'courbes']:
    cat_dir = output_dir / category
    files = list(cat_dir.glob("*")) if cat_dir.exists() else []
    print(f"\n{category}/ ({len(files)} files):")
    for f in files:
        size_kb = f.stat().st_size / 1024
        print(f"  {f.name} ({size_kb:.0f} KB)")
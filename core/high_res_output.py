"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Graphiques haute résolution (matrice de suivi, classeur Excel, export 300 DPI).
        L'habillage et la signature en pied passent par core.plot_layout.habiller_figure.
"""

import os
import shutil
import csv
import re
import time
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib as mpl
import numpy as np
from matplotlib.ticker import AutoMinorLocator

from core.plot_layout import formater_nombre, habiller_figure, sauvegarder_figure
from core.series_horaires import (
    selectionner_conduites_defavorables,
    selectionner_noeuds_defavorables,
    seuils_projet,
    style_serie,
)

def set_default_dpi():
    """Set the default DPI for matplotlib figures."""
    matplotlib.rcParams['figure.dpi'] = _get_effective_dpi()

# === OPTIMISATION PERFORMANCES GRAPHiques 300 DPI ===
DPI_HIGH_RES = 300
DEFAULT_OUTPUT_DIR = "graphiques_300_dpi"
PREVIEW_MODE = os.environ.get('PREVIEW_MODE', '').lower() in {'1', 'true', 'yes'}
PREVIEW_DPI = 72
ENABLE_MEMORY_CLEANUP = True

def _get_effective_dpi() -> int:
    return PREVIEW_DPI if PREVIEW_MODE else DPI_HIGH_RES

def _cleanup_memory():
    if ENABLE_MEMORY_CLEANUP:
        plt.close('all')
        import gc
        gc.collect()

PROFESSIONAL_COLORS = [
    "#1e40af", "#0d9488", "#6366f1", "#0891b2",
    "#8b5cf6", "#14b8a6", "#64748b", "#1f2937",
]

try:
    from openpyxl import Workbook
    OPENXLSX_AVAILABLE = True
except ImportError:
    OPENXLSX_AVAILABLE = False

class GraphicsRegistry:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized: return
        self._initialized = True
        self.reset()

    def reset(self, project_id: str = "", output_dir: Path = None):
        self._registry = []
        self._curves_data = {}
        self._workbook = Workbook() if OPENXLSX_AVAILABLE else None
        if self._workbook and self._workbook.active.title == "Sheet":
            self._workbook.active.title = "Index"
        self._sheet_name_map = {}
        self._sheet_names_used = set()
        self._project_id = project_id
        self._output_dir = output_dir
        self._trace_data: Dict[str, Dict[str, Any]] = {}

    def _sanitize_sheet_name(self, name: str) -> str:
        cleaned = re.sub(r"[\[\]\:\*\?/\\]", "-", str(name or "").strip()).replace("'", "")
        return cleaned[:31] if cleaned else "courbe"

    def _unique_sheet_name(self, base: str) -> str:
        candidate = self._sanitize_sheet_name(base)
        if candidate not in self._sheet_names_used: return candidate
        idx = 1
        while True:
            suffix = f"_{idx}"
            cand = f"{self._sanitize_sheet_name(base)[:31-len(suffix)]}{suffix}"
            if cand not in self._sheet_names_used: return cand
            idx += 1

    def register_graphic(self, nom_identifiant: str, type_graphique: str, is_courbe: bool,
                         x_data: List = None, y_data: List = None, labels: List[str] = None,
                         metadata: Dict = None, source_ids: List[str] = None, source_type: str = None):
        feuille_nom = ""
        if is_courbe:
            if nom_identifiant not in self._sheet_name_map:
                feuille_nom = self._unique_sheet_name(nom_identifiant)
                self._sheet_name_map[nom_identifiant] = feuille_nom
                self._sheet_names_used.add(feuille_nom)
            else:
                feuille_nom = self._sheet_name_map[nom_identifiant]

        self._registry.append({
            "nom_identifiant": nom_identifiant,
            "type": type_graphique,
            "boolean_courbe": is_courbe,
            "feuille_donnees": feuille_nom,
            "filename": f"{nom_identifiant}.png"
        })
        
        # Trace pour export CSV dynamique
        self._trace_data[nom_identifiant] = {
            "source_type": source_type,
            "source_ids": source_ids,
            "labels": labels or [],
            "metadata": metadata or {}
        }

        if self._workbook and is_courbe and x_data is not None and y_data is not None:
            ws = self._workbook.create_sheet(title=feuille_nom) if feuille_nom not in self._workbook.sheetnames else self._workbook[feuille_nom]
            ws.append([f"Graphic: {nom_identifiant}"])
            ws.append(["X"] + (labels if labels else ["Y"]))
            y_series = y_data if isinstance(y_data[0], list) else [y_data]
            for i in range(len(x_data)):
                row = [x_data[i]]
                for s in y_series: row.append(s[i] if i < len(s) else None)
                ws.append(row)

    def save_trace(self, output_dir: Path):
        trace_file = output_dir / "graph_trace.json"
        with open(trace_file, "w", encoding="utf-8") as f:
            json.dump(self._trace_data, f, indent=2, ensure_ascii=False)

    def get_workbook(self): return self._workbook
    def get_count(self): return len(self._registry)
    def get_courbes_count(self): return sum(1 for r in self._registry if r["boolean_courbe"])
    def get_cartes_count(self): return sum(1 for r in self._registry if r["type"] == "carte")

def get_registry() -> GraphicsRegistry: return GraphicsRegistry()

def _clean_directory(directory: Path):
    if directory.exists(): shutil.rmtree(directory)
    directory.mkdir(parents=True, exist_ok=True)

def _sorted_unique_xy(x, y):
    x_arr, y_arr = np.asarray(x), np.asarray(y)
    mask = np.isfinite(x_arr) & np.isfinite(y_arr)
    x_arr, y_arr = x_arr[mask], y_arr[mask]
    if x_arr.size == 0: return x_arr, y_arr
    order = np.argsort(x_arr)
    return x_arr[order], y_arr[order]

def _generate_high_res_curve(output_dir, filename, title, x_data, y_data, labels, x_label="X", y_label="Y", horizontal_lines=None, style=None):
    effective_dpi = _get_effective_dpi()
    fig, ax = plt.subplots(figsize=(8, 6), dpi=effective_dpi)
    
    x_arr = np.asarray(x_data)
    y_list = y_data if isinstance(y_data[0], list) else [y_data]
    
    for i, (series, label) in enumerate(zip(y_list, labels)):
        xs, ys = _sorted_unique_xy(x_arr, series)
        couleur, style_trait = style_serie(i)
        ax.plot(xs, ys, label=label, color=couleur, ls=style_trait, lw=2,
                marker='o' if len(xs) <= 48 else None, ms=3)
    
    if horizontal_lines:
        for line in horizontal_lines:
            ax.axhline(y=line['value'], color=line.get('color', 'red'), ls=line.get('style', '--'), label=line.get('label'))
            
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.legend(fontsize=8, loc='best')
    ax.grid(True, alpha=0.3)
    habiller_figure(fig, title)
    if style:
        from core.export_apply import apply_style
        apply_style(fig, ax, style=style)

    out_path = output_dir / f"{filename}.png"
    sauvegarder_figure(fig, out_path, dpi=effective_dpi)
    plt.close(fig)
    _cleanup_memory()
    return str(out_path)

def _regenerate_maps_from_sources(project_id, base_output_dir, output_dir, config):
    # Mock/Minimal implementation for map regeneration
    return []

def generate_high_res_outputs(project_id: str, sim_snapshot: dict, base_output_dir: str, config_overrides: dict = None) -> Dict[str, Any]:
    logger = mpl.logging.getLogger(__name__)
    config = config_overrides or {}
    inp_path = config.get("inp_path")
    note_unites = ""
    if inp_path and Path(inp_path).exists():
        from core.inp_parser import unites_modele
        _, unites_us = unites_modele(inp_path)
        if unites_us:
            note_unites = "Unités du modèle : US (pieds, psi) — valeurs non converties"
    output_dir = Path(base_output_dir) / "graphiques_300_dpi"
    _clean_directory(output_dir)
    
    registry = get_registry()
    registry.reset(project_id, output_dir)
    
    generated_files = []
    
    # 1. Séries temporelles
    ts_p = sim_snapshot.get("node_pressure_ts", {})
    ts_v = sim_snapshot.get("link_velocity_ts", {})
    time_hours = sim_snapshot.get("time_hours", [])
    
    seuils = seuils_projet(config.get("params_used") or config)
    sources = list(sim_snapshot.get("source_node_ids", []) or [])

    if ts_p:
        nodes = selectionner_noeuds_defavorables(ts_p, exclure=sources)
        y_data = [ts_p[n] for n in nodes]
        lignes_p = []
        if seuils.get("pression_min") is not None:
            lignes_p.append({"value": seuils["pression_min"], "color": "#d62728", "style": "--",
                             "label": f"Seuil minimal ({formater_nombre(seuils['pression_min'])} m)"})
        if seuils.get("pression_max") is not None:
            lignes_p.append({"value": seuils["pression_max"], "color": "#2ca02c", "style": "--",
                             "label": f"Seuil maximal ({formater_nombre(seuils['pression_max'])} m)"})
        registry.register_graphic("pressure_time_series", "courbe", True, time_hours, y_data, nodes, source_ids=nodes, source_type="node_pressure_ts")
        generated_files.append(_generate_high_res_curve(
            output_dir, "pressure_time_series", "Pressions horaires aux jonctions les plus défavorables" + (" · " + note_unites if note_unites else ""),
            time_hours, y_data, nodes, "Temps (h)", "Pression (m)",
            horizontal_lines=lignes_p or None,
        ))

    if ts_v:
        links = selectionner_conduites_defavorables(ts_v)
        y_data = [[abs(v) for v in ts_v[l]] for l in links]
        lignes_v = []
        if seuils.get("vitesse_min") is not None:
            lignes_v.append({"value": seuils["vitesse_min"], "color": "#d97706", "style": "--",
                             "label": f"Seuil bas ({formater_nombre(seuils['vitesse_min'], 2)} m/s)"})
        if seuils.get("vitesse_max") is not None:
            lignes_v.append({"value": seuils["vitesse_max"], "color": "#dc2626", "style": "--",
                             "label": f"Seuil haut ({formater_nombre(seuils['vitesse_max'], 2)} m/s)"})
        registry.register_graphic("velocity_time_series", "courbe", True, time_hours, y_data, links, source_ids=links, source_type="link_velocity_ts")
        generated_files.append(_generate_high_res_curve(
            output_dir, "velocity_time_series", "Vitesses horaires dans les conduites les plus défavorables" + (" · " + note_unites if note_unites else ""),
            time_hours, y_data, links, "Temps (h)", "Vitesse (m/s)",
            horizontal_lines=lignes_v or None,
        ))

    # 2. Statistiques
    p_stats = sim_snapshot.get("node_pressure_stats", {})
    if p_stats:
        nodes = sorted(p_stats.keys())[:15]
        s_avg = [p_stats[n]['avg'] for n in nodes]
        registry.register_graphic("statistiques_pression", "courbe", True, list(range(len(nodes))), [s_avg], ["Moyenne"], source_ids=nodes, source_type="node_pressure_stats")
        generated_files.append(_generate_high_res_curve(output_dir, "statistiques_pression", "Statistiques de pression par nœud", list(range(len(nodes))), [s_avg], ["Moyenne"], "Nœud", "Pression (m)"))

    # 3. Ligne piézométrique du chemin critique (publication)
    try:
        from core.figures_piezometrie import cotes_et_sources, choisir_chemin, figure_piezometrie
        chemins = sim_snapshot.get("critical_paths_analysis") or {}
        if chemins and inp_path and Path(inp_path).exists():
            cotes, reservoirs, baches = cotes_et_sources(inp_path)
            chemin = choisir_chemin(chemins, cotes, seuils.get("pression_min") or 0.0)
            if chemin:
                generated_files.append(figure_piezometrie(
                    chemin, cotes, reservoirs, baches, seuils,
                    output_dir / "ligne_piezometrique_chemin_critique.png",
                    note_unites=note_unites,
                ))
    except Exception:
        pass

    # 4. Excel & Trace
    if registry.get_workbook():
        excel_path = output_dir / "Courbes.xlsx"
        registry.get_workbook().save(excel_path)
        generated_files.append(str(excel_path))
    
    registry.save_trace(output_dir)
    
    return {
        "output_dir": str(output_dir),
        "generated_files": generated_files,
        "registry_count": registry.get_count()
    }

def is_high_res_enabled(config: dict) -> bool:
    if not config or not isinstance(config, dict):
        return False
    return bool(config.get('genererGraphiquesHauteResolution', False))

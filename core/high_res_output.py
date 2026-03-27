"""
Gestion centralisée des graphiques haute résolution pour publications scientifiques.
Matrice de suivi + Excel + Export 300 DPI automatisé.
"""

import os
import shutil
import csv
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
import json
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib as mpl
import numpy as np
from matplotlib.ticker import AutoMinorLocator


def _smooth_curve(y: list, window: int = 5) -> list:
    """Lisse une courbe en utilisant une moyenne mobile."""
    if len(y) <= window:
        return y
    kernel = np.ones(window) / window
    padded = np.concatenate([np.full(window-1, y[0]), y, np.full(window-1, y[-1])])
    smoothed = np.convolve(padded, kernel, mode='valid')
    return smoothed.tolist()

try:
    import openpyxl
    from openpyxl import Workbook
    from openpyxl.utils.dataframe import dataframe_to_rows
    OPENXLSX_AVAILABLE = True
except ImportError:
    OPENXLSX_AVAILABLE = False


DPI_HIGH_RES = 300
DEFAULT_OUTPUT_DIR = "graphiques_300_dpi"

DEFAULT_CHART_DPI = 300
DEFAULT_MAP_DPI = 300

# === OPTIMISATION PERFORMANCES GRAPHiques 300 DPI ===
# Ces paramètres contrôlent la génération des graphiques haute résolution
# pour éviter les ralentissements et crashes mémoire

# Mode preview: si True, utilise DPI réduit pour tests rapides
PREVIEW_MODE = os.environ.get('PREVIEW_MODE', '').lower() in {'1', 'true', 'yes'}
PREVIEW_DPI = 72  # DPI réduit pour le mode preview

# Limite du nombre de noeuds/liaisons à traiter par graphique
MAX_NODES_PER_GRAPH = 20  # Limite nodes pour éviter surcharge mémoire
MAX_LINKS_PER_GRAPH = 20  # Limite liens pour éviter surcharge mémoire
MAX_CSV_PROFILES = 5      # Limite profils CSV à traiter

# Timeout pour éviter le blocage sur un graphique problématique
CHART_TIMEOUT_SECONDS = 30

# Nettoyage mémoire между chaque graphique
ENABLE_MEMORY_CLEANUP = True

def _get_effective_dpi() -> int:
    """Retourne le DPI effectif basé sur le mode preview."""
    if PREVIEW_MODE:
        return PREVIEW_DPI
    return DPI_HIGH_RES


def _cleanup_memory():
    """Nettoie la mémoire matplotlib après chaque graphique pour éviter les fuites."""
    if ENABLE_MEMORY_CLEANUP:
        try:
            plt.close('all')
        except Exception:
            pass
        try:
            import gc
            gc.collect()
        except Exception:
            pass


# === FIN OPTIMISATION ===

PROFESSIONAL_COLORS = [
    "#1e40af",  # Bleu foncé professionnel
    "#0d9488",  # Teal
    "#6366f1",  # Indigo
    "#0891b2",  # Cyan
    "#8b5cf6",  # Violet
    "#14b8a6",  # Teal clair
    "#64748b",  # Gris professionnel
    "#1f2937",  # Gris foncé
]


class GraphicsRegistry:
    """Registre centralisé de tous les graphiques produits par la simulation."""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._registry: List[Dict[str, Any]] = []
        self._curves_data: Dict[str, Dict[str, Any]] = {}
        self._workbook: Optional[Workbook] = None
        self._sheet_name_map: Dict[str, str] = {}
        self._sheet_names_used: set = set()
        self._project_id: str = ""
        self._output_dir: Path = None
    
    def reset(self, project_id: str = "", output_dir: Path = None):
        """Réinitialise le registre pour une nouvelle simulation."""
        self._registry = []
        self._curves_data = {}
        self._workbook = None
        self._sheet_name_map = {}
        self._sheet_names_used = set()
        self._project_id = project_id
        self._output_dir = output_dir
        if OPENXLSX_AVAILABLE:
            self._workbook = Workbook()
            if self._workbook.active.title == "Sheet":
                self._workbook.active.title = "Index"
    
    def _sanitize_sheet_name(self, name: str) -> str:
        cleaned = re.sub(r"[\[\]\:\*\?/\\]", "-", str(name or "").strip())
        cleaned = cleaned.replace("'", "")
        cleaned = cleaned.strip()
        return cleaned[:31] if cleaned else "courbe"

    def _unique_sheet_name(self, base: str) -> str:
        candidate = self._sanitize_sheet_name(base)
        if candidate not in self._sheet_names_used:
            return candidate
        idx = 1
        while True:
            suffix = f"_{idx}"
            max_len = max(1, 31 - len(suffix))
            candidate = f"{self._sanitize_sheet_name(base)[:max_len]}{suffix}"
            if candidate not in self._sheet_names_used:
                return candidate
            idx += 1

    def register_graphic(
        self,
        nom_identifiant: str,
        type_graphique: str,
        is_courbe: bool,
        x_data: Optional[List] = None,
        y_data: Optional[List] = None,
        labels: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Enregistre un graphique dans la matrice et met à jour le classeur Excel.
        """
        name_mapping = {
            "pressure_time_series": "pressure_time_series",
            "velocity_time_series": "velocity_time_series",
            "comparatif_pressions_jonctions": "comparatif_pressions",
        }
        feuille_nom = ""
        if is_courbe:
            if nom_identifiant in self._sheet_name_map:
                feuille_nom = self._sheet_name_map[nom_identifiant]
            else:
                if nom_identifiant in name_mapping:
                    base_name = name_mapping[nom_identifiant]
                else:
                    base_name = nom_identifiant
                feuille_nom = self._unique_sheet_name(base_name)
                self._sheet_name_map[nom_identifiant] = feuille_nom
                self._sheet_names_used.add(feuille_nom)
        
        entry = {
            "nom_identifiant": nom_identifiant,
            "type": type_graphique,
            "boolean_courbe": is_courbe,
            "feuille_donnees": feuille_nom if is_courbe else "",
        }
        self._registry.append(entry)

        if self._workbook and is_courbe and x_data is not None and y_data is not None:
            if not isinstance(y_data, list) or len(y_data) == 0:
                return
            if feuille_nom not in self._workbook.sheetnames:
                ws = self._workbook.create_sheet(title=feuille_nom)
            else:
                ws = self._workbook[feuille_nom]

            if ws.max_row > 0:
                ws.delete_rows(1, ws.max_row)

            description = metadata.get("description", "Courbe generee automatiquement") if metadata else "Courbe generee automatiquement"
            ws.append([f"Courbe: {nom_identifiant}"])
            ws.append([f"Description: {description}"])
            ws.append([])


            header = ["X"] + (labels if labels else ["Y"])
            ws.append(header)
            
            # Assurer que y_data est une liste de listes
            y_series_list = y_data if isinstance(y_data[0], list) else [y_data]

            num_series = len(y_series_list)
            max_len = len(x_data)

            for i in range(max_len):
                row = [x_data[i]]
                for j in range(num_series):
                    if i < len(y_series_list[j]):
                        row.append(y_series_list[j][i])
                    else:
                        row.append(None) # Remplir avec du vide si une série est plus courte
                ws.append(row)

            self._curves_data[feuille_nom] = {
                "description": description,
                "x": x_data,
                "y": y_data,
                "labels": labels or [],
                "metadata": metadata or {}
            }
    
    def get_registry(self) -> List[Dict[str, Any]]:
        """Retourne la matrice complète."""
        return self._registry
    
    def get_curves_data(self) -> Dict[str, Dict[str, Any]]:
        """Retourne les données des courbes."""
        return self._curves_data
    
    def get_workbook(self) -> Optional[Workbook]:
        """Retourne le classeur Excel."""
        return self._workbook
    
    def get_count(self) -> int:
        """Retourne le nombre de graphiques enregistrés."""
        return len(self._registry)
    
    def get_courbes_count(self) -> int:
        """Retourne le nombre de courbes."""
        return sum(1 for r in self._registry if r.get("boolean_courbe", False))
    
    def get_cartes_count(self) -> int:
        """Retourne le nombre de cartes."""
        return sum(1 for r in self._registry if r.get("type") == "carte")


def set_default_dpi():
    """Configure matplotlib pour utiliser 300 DPI par défaut pour toutes les figures."""
    mpl.rcParams['figure.dpi'] = DEFAULT_CHART_DPI
    mpl.rcParams['savefig.dpi'] = DEFAULT_CHART_DPI
    mpl.rcParams['svg.fonttype'] = 'none'


def get_registry() -> GraphicsRegistry:
    """Retourne l'instance singleton du registre."""
    return GraphicsRegistry()


def _clean_directory(directory: Path) -> None:
    """Vide récursivement le contenu d'un répertoire."""
    try:
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        raise RuntimeError(f"Échec création répertoire {directory}: {e}")


def _sorted_unique_xy(x_arr: np.ndarray, y_arr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Trie les données X/Y et fusionne les doublons de X par moyenne."""
    if x_arr.size == 0 or y_arr.size == 0:
        return x_arr, y_arr

    mask = np.isfinite(x_arr) & np.isfinite(y_arr)
    x_arr = x_arr[mask]
    y_arr = y_arr[mask]
    if x_arr.size == 0 or y_arr.size == 0:
        return x_arr, y_arr

    order = np.argsort(x_arr)
    x_sorted = x_arr[order]
    y_sorted = y_arr[order]

    if x_sorted.size > 1 and np.any(np.diff(x_sorted) == 0):
        unique_x, inverse = np.unique(x_sorted, return_inverse=True)
        y_acc = np.zeros_like(unique_x, dtype=np.float64)
        counts = np.zeros_like(unique_x, dtype=np.float64)
        for idx, val in zip(inverse, y_sorted):
            y_acc[idx] += val
            counts[idx] += 1.0
        y_sorted = y_acc / np.maximum(counts, 1.0)
        x_sorted = unique_x

    return x_sorted, y_sorted


def _smooth_spline_xy(x, y, smoothing=1.0) -> Tuple[np.ndarray, np.ndarray]:
    """Lisse une courbe avec spline en gardant X trié et sans extrapolation excessive."""
    try:
        from scipy.interpolate import UnivariateSpline
        x_arr = np.asarray(x, dtype=np.float64)
        y_arr = np.asarray(y, dtype=np.float64)
        x_arr, y_arr = _sorted_unique_xy(x_arr, y_arr)

        if len(x_arr) < 4 or len(y_arr) < 4:
            return x_arr, y_arr

        y_min = np.min(y_arr)
        y_max = np.max(y_arr)
        y_range = y_max - y_min if y_max > y_min else 1.0

        spline = UnivariateSpline(x_arr, y_arr, s=smoothing * len(x_arr))
        y_smooth = spline(x_arr)

        bound_min = y_min - 0.1 * y_range
        bound_max = y_max + 0.1 * y_range
        y_smooth = np.clip(y_smooth, bound_min, bound_max)

        return x_arr, y_smooth
    except Exception:
        x_arr = np.asarray(x, dtype=np.float64)
        y_arr = np.asarray(y, dtype=np.float64)
        return _sorted_unique_xy(x_arr, y_arr)


def _load_profile_points_from_csv(csv_path: Path, source_id: str):
    """Charge un CSV de profils et renvoie terminaux + points ordonnés."""
    terminals = []
    target_choice = None
    points = []
    try:
        with csv_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = [r for r in reader]
    except Exception:
        return terminals, target_choice, points

    if not rows:
        return terminals, target_choice, points

    src_text = str(source_id).strip()
    rows = [r for r in rows if str(r.get("source", "")).strip() == src_text] or rows

    terminals = [str(r.get("cible", "")).strip() for r in rows if str(r.get("cible", "")).strip()]
    terminals = list(dict.fromkeys(terminals))

    best_score = None
    if terminals:
        for tgt in terminals:
            subset = [r for r in rows if str(r.get("cible", "")).strip() == tgt]
            values = []
            for r in subset:
                try:
                    values.append(abs(float(r.get("chute_pression_m", 0.0))))
                except Exception:
                    continue
            score = max(values) if values else 0.0
            if best_score is None or score > best_score:
                best_score = score
                target_choice = tgt
        if target_choice:
            rows = [r for r in rows if str(r.get("cible", "")).strip() == target_choice]

    cleaned = []
    for r in rows:
        node_id = str(r.get("noeud") or r.get("segment") or "").strip()
        if not node_id:
            continue
        try:
            dist_km = float(r.get("distance_km", 0.0))
            press_m = float(r.get("pression_m", 0.0))
        except Exception:
            continue
        if not math.isfinite(dist_km) or not math.isfinite(press_m):
            continue
        cleaned.append((node_id, dist_km, press_m))

    if cleaned:
        cleaned.sort(key=lambda x: x[1])
        unique = []
        for node_id, dist_km, press_m in cleaned:
            if not unique or abs(dist_km - unique[-1][1]) > 1e-9:
                unique.append((node_id, dist_km, press_m))
            else:
                unique[-1] = (node_id, dist_km, press_m)
        points = [{"node": n, "distance_km": d, "pressure_m": p} for n, d, p in unique]

    return terminals, target_choice, points


def _load_profile_groups_from_csv(csv_path: Path, source_id: str) -> Dict[str, List[Dict[str, Any]]]:
    """Retourne un dictionnaire cible -> points (distance_km, pression_m, noeud)."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    try:
        with csv_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = [r for r in reader]
    except Exception:
        return groups

    if not rows:
        return groups

    src_text = str(source_id).strip()
    rows = [r for r in rows if str(r.get("source", "")).strip() == src_text] or rows

    def _to_float(val, default=0.0):
        try:
            return float(val)
        except Exception:
            return float(default)

    for r in rows:
        cible = str(r.get("cible", "")).strip()
        node_id = str(r.get("noeud") or r.get("segment") or "").strip()
        if not cible or not node_id:
            continue
        dist_km = _to_float(r.get("distance_km", 0.0))
        press_m = _to_float(r.get("pression_m", 0.0))
        if not math.isfinite(dist_km) or not math.isfinite(press_m):
            continue
        groups.setdefault(cible, []).append(
            {"node": node_id, "distance_km": dist_km, "pressure_m": press_m}
        )

    # Trier et dédupliquer par distance
    for cible, pts in list(groups.items()):
        pts.sort(key=lambda x: float(x["distance_km"]))
        unique = []
        for p in pts:
            if not unique or abs(p["distance_km"] - unique[-1]["distance_km"]) > 1e-9:
                unique.append(p)
            else:
                unique[-1] = p
        groups[cible] = unique

    return groups


def _load_project_results(project_path: Path) -> Optional[Dict[str, Any]]:
    results_path = project_path / "results.json"
    if not results_path.exists():
        return None
    try:
        with results_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _resolve_inp_path(project_path: Path, results: Optional[Dict[str, Any]]) -> Optional[Path]:
    if results:
        inp_path = (
            results.get("project_info", {}).get("inp_path")
            or results.get("desktop_result", {}).get("network")
        )
        if inp_path:
            cand = Path(str(inp_path))
            if cand.exists():
                return cand
            # cas où le chemin est relatif au projet
            cand = project_path / str(inp_path)
            if cand.exists():
                return cand
    data_dir = project_path / "data"
    if data_dir.exists():
        inp_files = sorted(data_dir.glob("*.inp"))
        if inp_files:
            return inp_files[0]
    return None


def _regenerate_maps_from_sources(
    project_id: str,
    base_output_dir: str,
    output_dir: Path,
    config_overrides: dict = None,
) -> List[str]:
    generated = []
    project_path = Path(base_output_dir).parent
    results = _load_project_results(project_path)
    inp_path = _resolve_inp_path(project_path, results)
    if not inp_path or not inp_path.exists():
        return generated

    config = dict(config_overrides or {})
    params_used = dict((results or {}).get("params_used", {}) or {})

    pressure_min = float(config.get("pressureMin", params_used.get("seuil", 20.0) or 20.0))
    pressure_max = float(config.get("pressureMax", params_used.get("seuil_max", 70.0) or 70.0))

    scenario_name = (
        (results or {}).get("simulation_metadata", {}).get("scenario")
        or (results or {}).get("desktop_result", {}).get("scenario_name")
        or params_used.get("scenario_name")
    )

    map_metadata = {
        "datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scenario": scenario_name or "",
        "seuil_min": f"{pressure_min:.1f}",
        "seuil_max": f"{pressure_max:.1f}",
    }

    cartes_dir = project_path / "outputs" / "cartes"
    if not cartes_dir.exists():
        return generated

    try:
        from core.network_map import export_non_conformity_map, export_recommended_map
        from core.pressure_map_overlay import export_pressure_drop_map, export_pressure_distance_map
        from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
    except Exception:
        return generated

    if (cartes_dir / "schema_reseau_initial.png").exists():
        out_path = output_dir / "schema_reseau_initial.png"
        try:
            export_non_conformity_map(
                inp_path=str(inp_path),
                node_non_conformity=[],
                output_path=str(out_path),
                title="Initial network layout",
                metadata={"datetime": map_metadata["datetime"]},
                show_non_conformity_scale=False,
                uniform_junction_color="#4f9bbd",
                add_title=False,
                add_cartouche=False,
                add_branding_header_map=False,
            )
            generated.append(str(out_path))
        except Exception:
            pass

    final_analysis = (results or {}).get("desktop_result", {}).get("final_analysis", {}) or {}
    node_non_conf = list(final_analysis.get("node_non_conformity", []) or [])
    if (cartes_dir / "non_conformites.png").exists():
        out_path = output_dir / "non_conformites.png"
        try:
            export_non_conformity_map(
                inp_path=str(inp_path),
                node_non_conformity=node_non_conf,
                output_path=str(out_path),
                title="Current map - pressure non-compliance (24h simulation)",
                metadata=map_metadata,
                add_title=False,
                add_cartouche=False,
                add_branding_header_map=False,
            )
            generated.append(str(out_path))
        except Exception:
            pass

    if (cartes_dir / "recommandations.png").exists():
        out_path = output_dir / "recommandations.png"
        pressure_diag = (results or {}).get("desktop_result", {}).get("pressure_diag", {}) or {}
        agent_recs = (
            (results or {}).get("desktop_result", {}).get("agent_conference", {}) or {}
        ).get("map_recommendations", [])
        try:
            export_recommended_map(
                inp_path=str(inp_path),
                node_non_conformity=node_non_conf,
                pressure_diag=pressure_diag,
                asset_info={},
                agent_recommendations=agent_recs,
                output_path=str(out_path),
                title="Target map with recommendations",
                metadata=map_metadata,
                add_title=False,
                add_cartouche=False,
                add_branding_header_map=False,
            )
            generated.append(str(out_path))
        except Exception:
            pass

    # Cartes branches critiques (re-génération complète)
    if list(cartes_dir.glob("branches_critiques_*.png")):
        try:
            create_critical_profiles_map(
                project_path=project_path,
                output_dir=output_dir,
                top_per_zone=5,
                scenario_name=scenario_name,
                add_title=False,
                add_branding=False,
            )
            for png in output_dir.glob("branches_critiques_*.png"):
                generated.append(str(png))
        except Exception:
            pass

    # Cartes profils chute/comparatif pression-distance depuis CSV
    curves_csv_dir = Path(base_output_dir) / "courbes" / "pression_vitesse"
    if curves_csv_dir.exists():
        for csv_file in curves_csv_dir.glob("profils_chute_pression_source_*.csv"):
            source_id = csv_file.stem.replace("profils_chute_pression_source_", "")
            terminals, target_choice, profile_points = _load_profile_points_from_csv(csv_file, source_id)
            if not terminals:
                continue

            try:
                out_map = output_dir / f"carte_profils_chute_pression_{source_id}.png"
                export_pressure_drop_map(
                    inp_path=str(inp_path),
                    source_node=source_id,
                    target_nodes=terminals[:10],
                    output_path=str(out_map),
                    pressure_min=pressure_min,
                    pressure_max=pressure_max,
                    scenario_name=scenario_name,
                    add_title=False,
                    add_branding=False,
                )
                generated.append(str(out_map))
            except Exception:
                pass

            try:
                ordered_path = [p.get("node") for p in profile_points if p.get("node")]
                if ordered_path:
                    if ordered_path[0] != source_id:
                        ordered_path.insert(0, source_id)
                    if target_choice and ordered_path[-1] != target_choice:
                        ordered_path.append(target_choice)
                else:
                    ordered_path = [source_id] + terminals[:15]

                out_map2 = output_dir / f"carte_comparatif_pression_distance_{source_id}.png"
                try:
                    export_pressure_distance_map(
                        inp_path=str(inp_path),
                        path_nodes=ordered_path,
                        output_path=str(out_map2),
                        pressure_min=pressure_min,
                        pressure_max=pressure_max,
                        scenario_name=scenario_name,
                        add_title=False,
                        add_branding=False,
                    )
                    generated.append(str(out_map2))
                except Exception as e:
                    print(f"  [WARN] Erreur carte comparatif {source_id}: {e}")
            except Exception:
                pass

            # Analyse pression/distance par branche critique
            try:
                groups = _load_profile_groups_from_csv(csv_file, source_id)
                for cible, points in groups.items():
                    if not points:
                        continue
                    ordered_path = [p.get("node") for p in points if p.get("node")]
                    if ordered_path:
                        if ordered_path[0] != source_id:
                            ordered_path.insert(0, source_id)
                        if ordered_path[-1] != cible:
                            ordered_path.append(cible)
                    else:
                        ordered_path = [source_id, cible]
                    out_map_c = output_dir / f"carte_comparatif_pression_distance_{source_id}_{_safe_slug(cible)}.png"
                    try:
                        export_pressure_distance_map(
                            inp_path=str(inp_path),
                            path_nodes=ordered_path,
                            output_path=str(out_map_c),
                            pressure_min=pressure_min,
                            pressure_max=pressure_max,
                            scenario_name=scenario_name,
                            add_title=False,
                            add_branding=False,
                        )
                        generated.append(str(out_map_c))
                    except Exception as e:
                        print(f"  [WARN] Erreur carte comparatif {source_id}_{cible}: {e}")
            except Exception:
                pass
    
    return generated


def _generate_high_res_curve(
    output_dir: Path,
    filename: str,
    title: str,
    x_data: List,
    y_data: List,
    labels: List[str],
    x_label: str = "X",
    y_label: str = "Y",
    horizontal_lines: List[Dict] = None,
    x_min: float = None,
    x_max: float = None,
    include_legend: bool = True,
    curve_colors: List = None,
    smooth: bool = True,
    style: Dict[str, Any] = None,
    style_name: str = None,
) -> str:
    """Génère une courbe haute résolution avec rendu haute qualité.

    La figure est TOUJOURS créée avec tous les éléments (en-tête, titre,
    pied de page, branding) à des positions fixes. Le style contrôle
    uniquement leur visibilité via set_visible().
    """
    # ── Résolution et style ─────────────────────────────────────────────
    effective_dpi = _get_effective_dpi()
    if style:
        from core.export_apply import apply_style
        effective_dpi = style.get("image_quality", {}).get("dpi", effective_dpi)
        fonts = style.get("fonts", {})
        layout = style.get("layout", {})
        quality = style.get("image_quality", {})
        scheme = style.get("color_scheme", {})
        title_size = fonts.get("title_size", 12)
        title_weight = fonts.get("title_weight", "bold")
        label_size = fonts.get("label_size", 10)
        tick_size = fonts.get("tick_size", 9)
        legend_size = fonts.get("legend_size", 8)
        grid_alpha = layout.get("grid_alpha", 0.3)
        grid_ls = layout.get("grid_linestyle", "-")
        grid_lw = layout.get("grid_linewidth", 0.5)
        spine_color = layout.get("spine_color", "#64748b")
        spine_lw = layout.get("axes_linewidth", 1.0)
        line_colors = scheme.get("colors", PROFESSIONAL_COLORS)
        save_dpi = quality.get("dpi", effective_dpi)
        save_facecolor = quality.get("facecolor", "white")
        save_bbox = quality.get("bbox_inches", "tight")
        save_pad = quality.get("pad_inches", 0.02)
        show_header = layout.get("show_header", True)
        show_title = layout.get("show_title", True)
        show_footer = layout.get("show_footer", True)
        show_branding = layout.get("show_branding", True)
    else:
        mpl.rcParams['font.family'] = 'DejaVu Sans'
        title_size = 12
        title_weight = 'bold'
        label_size = 10
        tick_size = 9
        legend_size = 8
        grid_alpha = 0.3
        grid_ls = '-'
        grid_lw = 0.5
        spine_color = '#64748b'
        spine_lw = 1.0
        line_colors = PROFESSIONAL_COLORS
        save_dpi = effective_dpi
        save_facecolor = 'white'
        save_bbox = 'tight'
        save_pad = 0.02
        show_header = True
        show_title = True
        show_footer = True
        show_branding = True

    # ── Création figure avec layout flexible ────────────────────────────
    from core.plot_layout import create_flexible_figure
    from core.branding import add_branding_header
    
    # Mapper le style vers un profil HydroPilot GridSpec (STANDARD, ARTICLE, THESE, MINIMAL)
    profile = "STANDARD"
    if style_name and style_name.upper() in ["STANDARD", "ARTICLE", "THESE", "MINIMAL"]:
        profile = style_name.upper()
    elif style:
        layout = style.get("layout", {})
        sh = layout.get("show_header", True)
        sf = layout.get("show_footer", True)
        sl = layout.get("show_legend", True)
        
        if not sh and not sf and not sl:
            profile = "MINIMAL"
        elif not sh and not sf and sl:
            profile = "ARTICLE"
        elif not sh and sf and sl:
            profile = "THESE"
        elif sh and sf and sl:
            profile = "STANDARD"

    axes_dict = create_flexible_figure(profile=profile, figsize=(8, 6), dpi=save_dpi)
    fig = axes_dict["fig"]
    ax = axes_dict["map"] # Zone graphique principale
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")
    ax_leg = axes_dict.get("legend")

    # Positionner les éléments structurels
    if ax_head:
        ax_head.text(0.02, 0.5, "HydroPilot - Analyse Hydraulique",
                     fontsize=7, color='#888888', ha='left', va='center', style='italic', transform=ax_head.transAxes)
        # Le titre est maintenant géré dans l'axe ou au-dessus du graphique
        ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', 
                     fontsize=title_size, fontweight=title_weight, transform=ax_head.transAxes)
    else:
        ax.set_title(title, fontsize=title_size, fontweight=title_weight, pad=10)

    if ax_foot:
        from datetime import datetime
        footer_str = f"Généré le {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        ax_foot.text(0.01, 0.5, footer_str, fontsize=6, color='#aaaaaa', ha='left', va='center', transform=ax_foot.transAxes)
        add_branding_header(fig, ax=ax_foot)
    else:
        if show_branding:
            add_branding_header(fig, ax)

    # ── Tracé des courbes ───────────────────────────────────────────────
    colors = line_colors
    if curve_colors:
        colors = curve_colors

    markers = ['o', 's', '^', 'D', 'v', '<', '>', 'p', 'h', '*']
    
    x_arr = np.asarray(x_data, dtype=np.float64)
    
    for i, (y_series, label) in enumerate(zip(y_data, labels)):
        color = colors[i % len(colors)]
        y_series = list(y_series)
        y_arr = np.asarray(y_series, dtype=np.float64)
        
        if smooth and len(y_series) > 5:
            x_plot, y_plot = _smooth_spline_xy(x_arr, y_arr, smoothing=1.0)
        else:
            x_plot, y_plot = _sorted_unique_xy(x_arr, y_arr)

        plot_len = min(len(x_plot), len(y_plot))

        ax.plot(x_plot[:plot_len], y_plot[:plot_len],
                color=color, linewidth=2.2, alpha=0.9, label=label,
                marker=markers[i % len(markers)], markersize=4, markevery=5,
                markeredgecolor='white', markeredgewidth=0.5)
    
    if horizontal_lines:
        for line_conf in horizontal_lines:
            ax.axhline(
                y=line_conf.get('value', 0),
                color=line_conf.get('color', '#666'),
                linestyle=line_conf.get('style', '--'),
                lw=1.2,
                label=line_conf.get('label', ''),
                alpha=0.7
            )

    # ── Axes, grille, spines ────────────────────────────────────────────
    ax.set_xlabel(x_label, fontsize=label_size, fontweight='normal', labelpad=6)
    ax.set_ylabel(y_label, fontsize=label_size, fontweight='normal', labelpad=6)
    ax.tick_params(axis='both', labelsize=tick_size)

    ax.grid(True, which='major', alpha=grid_alpha, linestyle=grid_ls, linewidth=grid_lw)
    ax.xaxis.set_minor_locator(AutoMinorLocator())
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.grid(True, which='minor', alpha=grid_alpha * 0.5, linestyle=grid_ls, linewidth=grid_lw * 0.6)
    ax.set_axisbelow(True)
    
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_linewidth(spine_lw)
    ax.spines['bottom'].set_linewidth(spine_lw)
    ax.spines['left'].set_color(spine_color)
    ax.spines['bottom'].set_color(spine_color)
    
    if x_min is not None and x_max is not None:
        ax.set_xlim(x_min, x_max)
    
    if include_legend and labels:
        if ax_leg:
            ax_leg.axis("off")
            ncol = 1 if len(labels) <= 4 else (2 if len(labels) <= 8 else 3)
            ax_leg.legend(
                loc='center',
                ncol=ncol,
                frameon=True,
                framealpha=0.95,
                edgecolor='#94a3b8',
                fontsize=legend_size,
            )
        else:
            ax.legend(loc='upper right', fontsize=legend_size)
    
    # ── Marges et sauvegarde ────────────────────────────────────────────
    output_path = output_dir / f"{filename}.png"
    fig.savefig(output_path, dpi=save_dpi, bbox_inches='tight',
                pad_inches=save_pad, facecolor=save_facecolor, edgecolor='none')
    plt.close(fig)

    _cleanup_memory()
    
    return str(output_path)


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(text or "").strip())
    cleaned = cleaned.strip("_")
    return cleaned or "segment"


def _generate_profile_curve(
    output_dir: Path,
    filename: str,
    x_data: List[float],
    y_data: List[float],
    x_label: str = "Distance (km)",
    y_label: str = "Chute de pression (m)",
    smooth: bool = True,
    label: Optional[str] = None,
) -> str:
    """Génère un profil de chute de pression (courbe + symboles) sans titre."""
    effective_dpi = _get_effective_dpi()
    fig, ax = plt.subplots(figsize=(6, 4), dpi=effective_dpi)
    mpl.rcParams['font.family'] = 'DejaVu Sans'

    x_arr = np.asarray(x_data, dtype=np.float64)
    y_arr = np.asarray(y_data, dtype=np.float64)
    x_arr, y_arr = _sorted_unique_xy(x_arr, y_arr)
    if len(x_arr) > 5 and smooth:
        x_smooth, y_smooth = _smooth_spline_xy(x_arr, y_arr, smoothing=1.0)
    else:
        x_smooth, y_smooth = x_arr, y_arr

    color = PROFESSIONAL_COLORS[0]
    ax.plot(
        x_smooth,
        y_smooth,
        color=color,
        linewidth=2.0,
        alpha=0.9,
        label=label if label else None,
    )
    ax.scatter(
        x_arr,
        y_arr,
        color=color,
        s=30,
        alpha=0.85,
        edgecolors='white',
        linewidth=0.8,
        zorder=5,
    )

    ax.set_xlabel(x_label, fontsize=10, fontweight='normal', labelpad=6)
    ax.set_ylabel(y_label, fontsize=10, fontweight='normal', labelpad=6)
    ax.tick_params(axis='both', labelsize=9)

    ax.grid(True, which='major', alpha=0.3, linestyle='-', linewidth=0.5)
    ax.xaxis.set_minor_locator(AutoMinorLocator())
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.grid(True, which='minor', alpha=0.15, linestyle='-', linewidth=0.3)
    ax.set_axisbelow(True)

    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_linewidth(1.0)
    ax.spines['bottom'].set_linewidth(1.0)
    ax.spines['left'].set_color('#64748b')
    ax.spines['bottom'].set_color('#64748b')

    if label:
        legend = ax.legend(
            loc='upper left',
            bbox_to_anchor=(0.02, 0.98),
            ncol=1,
            frameon=True,
            framealpha=0.95,
            edgecolor='#94a3b8',
            fontsize=8,
            title_fontsize=8,
        )
        legend.get_frame().set_linewidth(0.8)

    plt.tight_layout()
    plt.subplots_adjust(left=0.10, right=0.95, top=0.92 if label else 0.95, bottom=0.18)
    output_path = output_dir / f"{filename}.png"
    fig.savefig(output_path, dpi=effective_dpi, bbox_inches='tight', pad_inches=0.02, facecolor='white')
    plt.close(fig)
    _cleanup_memory()
    return str(output_path)


def _generate_profile_curves_from_csv(
    csv_file: Path,
    output_dir: Path,
    registry: GraphicsRegistry,
    generated_files: List[str],
    top_per_zone: int = 5,
) -> None:
    """Génère un profil par segment (cible) sans assembler toutes les courbes."""
    rows = []
    try:
        with csv_file.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = [r for r in reader]
    except Exception:
        return

    if not rows:
        return

    MAX_PROFILES_PER_SOURCE = 5
    
    # Regrouper par source ET par cible
    by_source: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for r in rows:
        source = str(r.get("source", "")).strip()
        cible = str(r.get("cible", "")).strip()
        if not source or not cible:
            continue
        by_source.setdefault(source, {}).setdefault(cible, []).append(r)

    def _to_float(val, default=0.0):
        try:
            return float(val)
        except Exception:
            return float(default)

    # Pour chaque source, sélectionner les 5 cibles avec la plus grande chute de pression
    for source, cibles_dict in by_source.items():
        ranked = []
        for cible, group_rows in cibles_dict.items():
            drops = [_to_float(r.get("chute_pression_m", 0.0)) for r in group_rows]
            max_drop = max(drops) if drops else 0.0
            ranked.append((cible, max_drop))
        ranked.sort(key=lambda x: x[1], reverse=True)
        selected_cibles = {c for c, _ in ranked[:MAX_PROFILES_PER_SOURCE]}

        for cible, group_rows in cibles_dict.items():
            if cible not in selected_cibles:
                continue
            group_rows = [r for r in group_rows if r.get("distance_km") is not None and r.get("chute_pression_m") is not None]
            if not group_rows:
                continue

            group_rows.sort(key=lambda r: _to_float(r.get("distance_km", 0.0)))
            x_vals = [_to_float(r.get("distance_km", 0.0)) for r in group_rows]
            y_vals = [_to_float(r.get("pression_m", 0.0)) for r in group_rows]

            if not x_vals or not y_vals or len(x_vals) < 2:
                continue

            fname = f"{csv_file.stem}_{_safe_slug(source)}_{_safe_slug(cible)}"

        registry.register_graphic(
            nom_identifiant=fname,
            type_graphique="courbe",
            is_courbe=True,
            x_data=x_vals,
            y_data=[y_vals],
            labels=[cible],
            metadata={
                "description": f"Profil chute pression source {source} vers {cible}",
                "x_label": "Distance (km)",
                "y_label": "Chute de pression (m)",
                "source_csv": str(csv_file.name),
            },
        )

        png_path = _generate_profile_curve(
            output_dir=output_dir,
            filename=fname,
            x_data=x_vals,
            y_data=y_vals,
            x_label="Distance (km)",
            y_label="Chute de pression (m)",
            smooth=True,
            label=cible,
        )
        generated_files.append(png_path)

import logging
import sys

logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.FileHandler('debug_simulation.log'),
    ]
)
logger = logging.getLogger(__name__)

def generate_high_res_outputs(
    project_id: str,
    sim_snapshot: dict,
    base_output_dir: str,
    config_overrides: dict = None,
) -> Dict[str, Any]:
    """
    Génère les graphiques haute résolution et le classeur Excel.
    Phase post-simulation : nettoyr + regénérer tous les graphiques.
    """
    logger.debug("🔹 DÉBUT generate_high_res_outputs")
    config = config_overrides or {}
    t0 = time.perf_counter()
    _timings: List[Tuple[str, float]] = []
    _last = t0

    def _mark(stage: str):
        nonlocal _last
        now = time.perf_counter()
        _timings.append((stage, now - _last))
        _last = now
    
    pressure_min = config.get('pressureMin', config.get('seuil', 20.0))
    pressure_max = config.get('pressureMax', config.get('seuil_max', 70.0))
    velocity_min = config.get('velocityMin', config.get('seuil_vitesse_min', 0.3))
    velocity_max = config.get('velocityMax', config.get('seuil_vitesse_max', 2.0))
    
    critical_paths_analysis = sim_snapshot.get("critical_paths_analysis", {})
    inp_path = config.get("inp_path", "")
    
    output_dir = Path(base_output_dir) / "graphiques_300_dpi"
    
    logger.debug("📁 Préparation graphiques_300_dpi (nettoyage)...")
    _clean_directory(output_dir)
    _mark("init_clean")
    
    generated_files = []
    excel_curves_data = {}
    
    registry = get_registry()
    registry.reset(project_id, output_dir)
    _mark("registry_reset")
    
    node_pressure_ts = sim_snapshot.get("node_pressure_ts", {})
    link_velocity_ts = sim_snapshot.get("link_velocity_ts", {})
    time_hours = sim_snapshot.get("time_hours", [])
    
    if not time_hours:
        time_hours = list(range(100))
    
    if node_pressure_ts:
        selected_pressure_nodes = sorted(node_pressure_ts.keys())[:12]
        y_pressure_data = []
        x_length = 0
        for node_id in selected_pressure_nodes:
            series = node_pressure_ts.get(node_id, [])
            y_pressure_data.append([float(v) for v in series])
            x_length = max(x_length, len(series))
        
        if x_length == 0:
            x_length = len(time_hours) if time_hours else 100
        if time_hours and len(time_hours) >= x_length:
            x_data_pressure = list(time_hours[:x_length])
        else:
            x_data_pressure = list(range(x_length))
        
        registry.register_graphic(
            nom_identifiant="pressure_time_series",
            type_graphique="courbe",
            is_courbe=True,
            x_data=x_data_pressure,
            y_data=y_pressure_data,
            labels=selected_pressure_nodes,
            metadata={
                "description": f"Série temporelle de pression pour {len(selected_pressure_nodes)} jonctions. Seuil min: {pressure_min}m, Seuil max: {pressure_max}m",
                "x_label": "Temps (h)",
                "y_label": "Pression (m)",
                "seuil_min": pressure_min,
                "seuil_max": pressure_max
            }
        )
        
        pressure_png_path = _generate_high_res_curve(
            output_dir=output_dir,
            filename="pressure_time_series",
            title="Pressure vs Time",
            x_data=x_data_pressure,
            y_data=y_pressure_data,
            labels=selected_pressure_nodes,
            x_label="Time (h)",
            y_label="Pressure (m)",
            horizontal_lines=[
                {"value": pressure_min, "color": "#d62728", "style": "--", "label": f"Min threshold {pressure_min}m"},
                {"value": pressure_max, "color": "#2ca02c", "style": "--", "label": f"Max threshold {pressure_max}m"},
            ],
        )
        generated_files.append(pressure_png_path)
        _mark("curve_pressure_time_series")
    
    if link_velocity_ts:
        selected_velocity_links = sorted(link_velocity_ts.keys())[:12]
        y_velocity_data = []
        x_length_v = 0
        for link_id in selected_velocity_links:
            series = [abs(float(v)) for v in link_velocity_ts.get(link_id, [])]
            y_velocity_data.append(series)
            x_length_v = max(x_length_v, len(series))
        
        if x_length_v == 0:
            x_length_v = len(time_hours) if time_hours else 100
        if time_hours and len(time_hours) >= x_length_v:
            x_data_velocity = list(time_hours[:x_length_v])
        else:
            x_data_velocity = list(range(x_length_v))
        
        registry.register_graphic(
            nom_identifiant="velocity_time_series",
            type_graphique="courbe",
            is_courbe=True,
            x_data=x_data_velocity,
            y_data=y_velocity_data,
            labels=selected_velocity_links,
            metadata={
                "description": f"Série temporelle de vitesse pour {len(selected_velocity_links)} tronçons",
                "x_label": "Temps (h)",
                "y_label": "Vitesse (m/s)",
                "limite_basse": velocity_min,
                "limite_haute": velocity_max
            }
        )
        
        velocity_png_path = _generate_high_res_curve(
            output_dir=output_dir,
            filename="velocity_time_series",
            title="Velocity vs Time",
            x_data=x_data_velocity,
            y_data=y_velocity_data,
            labels=selected_velocity_links,
            x_label="Time (h)",
            y_label="Velocity (m/s)",
            horizontal_lines=[
                {"value": velocity_min, "color": "#d97706", "style": "--", "label": f"Lower limit {velocity_min}m/s"},
                {"value": velocity_max, "color": "#dc2626", "style": "--", "label": f"Upper limit {velocity_max}m/s"},
            ],
        )
        generated_files.append(velocity_png_path)
        _mark("curve_velocity_time_series")
    
    # Générer les graphiques chemin_critique_biaxial si données disponibles
    # DÉSACTIVÉ TEMPORAIREMENT pour diagnostic - à réactiver une fois debugué
    print(f"  [DEBUG] critical_paths_analysis disponible: {bool(critical_paths_analysis)} (désactivé temporairement)")
    print(f"  [DEBUG] inp_path: {inp_path}")
    if critical_paths_analysis and inp_path and Path(inp_path).exists():
        print("  [INFO] Génération graphiques chemins critiques (DÉSACTIVÉ TEMPORAIREMENT)")
        # TODO: réactiver une fois debugué
        # try:
        #     ...code existant...
        # except ...
    
    # Générer les graphiques chemin_critique_biaxial si données disponibles
    print(f"  [DEBUG] === DIAGNOSTIC CHEMINS CRITIQUES ===")
    print(f"  [DEBUG] critical_paths_analysis présent: {critical_paths_analysis is not None}")
    print(f"  [DEBUG] type: {type(critical_paths_analysis)}")
    if isinstance(critical_paths_analysis, dict):
        print(f"  [DEBUG] nombre d'entrées: {len(critical_paths_analysis)}")
        if critical_paths_analysis:
            first_key = next(iter(critical_paths_analysis))
            print(f"  [DEBUG] première clé: {first_key}")
            print(f"  [DEBUG] première valeur: {critical_paths_analysis[first_key]}")
    print(f"  [DEBUG] inp_path: {inp_path}")
    print(f"  [DEBUG] inp_path exists: {bool(inp_path and Path(inp_path).exists()) if inp_path else False}")
    print(f"  [DEBUG] ===============================")
    
    if critical_paths_analysis and inp_path and Path(inp_path).exists():
        logger.debug("🚀 Début génération graphiques chemins critiques")
        logger.debug(f"   critical_paths_analysis keys: {list(critical_paths_analysis.keys())}")
        logger.debug(f"   inp_path: {inp_path}")
        try:
            from core.pressure_map_overlay import export_critical_path_biaxial
            
            for idx, (target_node, path_data) in enumerate(critical_paths_analysis.items()):
                source = path_data.get("source")
                segments = path_data.get("segments", [])
                
                if not source or not segments:
                    logger.debug(f"    ⏭ Skip {target_node} - pas de source/segments")
                    continue
                
                # Construire le chemin de nœuds
                path_nodes = [source]
                for seg in segments:
                    node_to = seg.get("node_to")
                    if node_to and node_to not in path_nodes:
                        path_nodes.append(node_to)
                
                if len(path_nodes) < 2:
                    logger.debug(f"    ⏭ Skip {target_node} - moins de 2 nœuds")
                    continue
                
                # Générer graphique clean (sans titre, sans branding, zoom)
                clean_path = output_dir / f"chemin_critique_biaxial_{target_node}.png"
                logger.debug(f"    🎯 Génère {target_node} ({len(path_nodes)} nœuds)...")
                logger.debug(f"       path_nodes: {path_nodes}")
                try:
                    logger.debug("   ▶ Appel export_critical_path_biaxial...")
                    export_critical_path_biaxial(
                        inp_path=inp_path,
                        path_nodes=path_nodes,
                        output_path=str(clean_path),
                        pressure_min=pressure_min,
                        pressure_max=pressure_max,
                        velocity_min=velocity_min,
                        velocity_max=velocity_max,
                        zoom_out=True,
                        dpi=_get_effective_dpi(),
                        clean_mode=True,
                    )
                    generated_files.append(str(clean_path))
                    logger.debug(f"    ✅ {clean_path.name}")
                except Exception as e:
                    logger.debug(f"    ❌ {target_node}: {e}")
            
            _mark("critical_paths_biaxial")
        except Exception as e:
            print(f"  [WARN] Génération graphiques chemins critiques échouée: {e}")
    
    pressure_node_ids = sim_snapshot.get("pressure_node_ids", [])
    pressures = sim_snapshot.get("pressures", [])
    if pressure_node_ids and pressures:
        sorted_pressure = sorted(zip(pressure_node_ids, pressures), key=lambda x: x[1])
        nodes_for_chart = [n for n, p in sorted_pressure[:15]]
        pressures_for_chart = [p for n, p in sorted_pressure[:15]]
        
        registry.register_graphic(
            nom_identifiant="comparatif_pressions_jonctions",
            type_graphique="courbe",
            is_courbe=True,
            x_data=list(range(len(nodes_for_chart))),
            y_data=[pressures_for_chart],
            labels=["Pressure (m)"],
            metadata={
                "description": f"Pressure comparative for {len(nodes_for_chart)} lowest pressure junctions",
                "x_label": "Junction",
                "y_label": "Pressure (m)"
            }
        )
        
        pressure_bar_png_path = _generate_high_res_curve(
            output_dir=output_dir,
            filename="comparatif_pressions_jonctions",
            title="Pressure Comparative - Junctions",
            x_data=list(range(len(nodes_for_chart))),
            y_data=[pressures_for_chart],
            labels=["Pressure (m)"],
            x_label="Junction",
            y_label="Pressure (m)",
            x_min=0,
            x_max=len(nodes_for_chart),
            horizontal_lines=[
                {"value": pressure_min, "color": "#d62728", "style": "--", "label": f"Min threshold {pressure_min}m"},
                {"value": pressure_max, "color": "#2ca02c", "style": "--", "label": f"Max threshold {pressure_max}m"},
            ],
            include_legend=True,
        )
        generated_files.append(pressure_bar_png_path)
        _mark("curve_comparatif_pressions")
    
    velocity_link_ids = sim_snapshot.get("velocity_link_ids", [])
    velocities = sim_snapshot.get("velocities", [])
    if velocity_link_ids and velocities:
        sorted_velocity = sorted(zip(velocity_link_ids, velocities), key=lambda x: x[1], reverse=True)
        links_for_chart = [l for l, v in sorted_velocity[:15]]
        velocities_for_chart = [v for l, v in sorted_velocity[:15]]
        
        registry.register_graphic(
            nom_identifiant="comparatif_vitesses_troncons",
            type_graphique="courbe",
            is_courbe=True,
            x_data=list(range(len(links_for_chart))),
            y_data=[velocities_for_chart],
            labels=["Velocity (m/s)"],
            metadata={
                "description": f"Velocity comparative for {len(links_for_chart)} highest velocity links",
                "x_label": "Link",
                "y_label": "Velocity (m/s)"
            }
        )
        
        velocity_bar_png_path = _generate_high_res_curve(
            output_dir=output_dir,
            filename="comparatif_vitesses_troncons",
            title="Velocity Comparative - Links",
            x_data=list(range(len(links_for_chart))),
            y_data=[velocities_for_chart],
            labels=["Velocity (m/s)"],
            x_label="Link",
            y_label="Velocity (m/s)",
            x_min=0,
            x_max=len(links_for_chart),
            horizontal_lines=[
                {"value": velocity_min, "color": "#d97706", "style": "--", "label": f"Lower limit {velocity_min}m/s"},
                {"value": velocity_max, "color": "#dc2626", "style": "--", "label": f"Upper limit {velocity_max}m/s"},
            ],
            include_legend=True,
        )
        generated_files.append(velocity_bar_png_path)
        _mark("curve_comparatif_vitesses")
        
        excel_curves_data["Velocity_Comparative_Links"] = {
            "description": f"Velocity comparative for {len(links_for_chart)} links",
            "x": list(range(len(links_for_chart))),
            "y": velocities_for_chart,
        }
    
    node_pressure_stats = sim_snapshot.get("node_pressure_stats", {})
    if node_pressure_stats:
        stats_x = []
        stats_min = []
        stats_max = []
        stats_avg = []
        
        for node_id, stats in sorted(node_pressure_stats.items())[:15]:
            stats_x.append(node_id)
            stats_min.append(stats.get('min', 0))
            stats_max.append(stats.get('max', 0))
            stats_avg.append(stats.get('avg', 0))
        
        if stats_x:
            registry.register_graphic(
                nom_identifiant="statistiques_pression",
                type_graphique="courbe",
                is_courbe=True,
                x_data=list(range(len(stats_x))),
                y_data=[stats_avg, stats_min, stats_max],
                labels=["Moyenne", "Min", "Max"],
                metadata={
                    "description": f"Pressure statistics (min, max, average) for {len(stats_x)} junctions",
                    "x_label": "Junction",
                    "y_label": "Pressure (m)"
                }
            )
            
            pressure_stats_png_path = _generate_high_res_curve(
                output_dir=output_dir,
                filename="statistiques_pression",
                title="Pressure Statistics",
                x_data=list(range(len(stats_x))),
                y_data=[stats_avg, stats_min, stats_max],
                labels=["Average", "Min", "Max"],
                x_label="Junction",
                y_label="Pressure (m)",
                horizontal_lines=[
                    {"value": pressure_min, "color": "#d62728", "style": "--", "label": f"Min threshold {pressure_min}m"},
                    {"value": pressure_max, "color": "#2ca02c", "style": "--", "label": f"Max threshold {pressure_max}m"},
                ],
            )
            generated_files.append(pressure_stats_png_path)
            _mark("curve_stats_pression")
            
            excel_curves_data["Pressure_Statistics"] = {
                "description": f"Pressure statistics for {len(stats_x)} junctions",
                "x": list(range(len(stats_x))),
                "y": stats_avg,
            }
    
    link_velocity_stats = sim_snapshot.get("link_velocity_stats", {})
    if link_velocity_stats:
        vstats_x = []
        vstats_min = []
        vstats_max = []
        vstats_avg = []
        
        for link_id, stats in sorted(link_velocity_stats.items())[:15]:
            vstats_x.append(link_id)
            vstats_min.append(stats.get('min', 0))
            vstats_max.append(stats.get('max', 0))
            vstats_avg.append(stats.get('avg', 0))
        
        if vstats_x:
            registry.register_graphic(
                nom_identifiant="statistiques_vitesse",
                type_graphique="courbe",
                is_courbe=True,
                x_data=list(range(len(vstats_x))),
                y_data=[vstats_avg, vstats_min, vstats_max],
                labels=["Average", "Min", "Max"],
                metadata={
                    "description": f"Velocity statistics (min, max, average) for {len(vstats_x)} links",
                    "x_label": "Link",
                    "y_label": "Velocity (m/s)"
                }
            )
            
            velocity_stats_png_path = _generate_high_res_curve(
                output_dir=output_dir,
                filename="statistiques_vitesse",
                title="Velocity Statistics",
                x_data=list(range(len(vstats_x))),
                y_data=[vstats_avg, vstats_min, vstats_max],
                labels=["Average", "Min", "Max"],
                x_label="Link",
                y_label="Velocity (m/s)",
                horizontal_lines=[
                    {"value": velocity_min, "color": "#d97706", "style": "--", "label": f"Lower limit {velocity_min}m/s"},
                    {"value": velocity_max, "color": "#dc2626", "style": "--", "label": f"Upper limit {velocity_max}m/s"},
                ],
            )
            generated_files.append(velocity_stats_png_path)
            _mark("curve_stats_vitesse")
            
            excel_curves_data["Velocity_Statistics"] = {
                "description": f"Velocity statistics for {len(vstats_x)} links",
                "x": list(range(len(vstats_x))),
                "y": vstats_avg,
            }
    
    excel_path = None
    excel_alias = None
    if registry.get_workbook():
        excel_path = output_dir / "Courbes.xlsx"
    
    base_path = Path(base_output_dir)
    
    try:
        from PIL import Image
        HAS_PIL = True
    except ImportError:
        HAS_PIL = False
        print("  [WARN] Pillow not available, copying files without re-encoding")
    
    curves_csv_dir = base_path / "courbes" / "pression_vitesse"
    if curves_csv_dir.exists():
        for csv_file in curves_csv_dir.glob("*.csv"):
            if csv_file.stem in ['index_pression_vitesse', 'profils_chute_pression_resume']:
                continue
            if "profils_chute_pression" in csv_file.stem:
                _generate_profile_curves_from_csv(
                    csv_file=csv_file,
                    output_dir=output_dir,
                    registry=registry,
                    generated_files=generated_files,
                )
                _mark(f"profiles_csv:{csv_file.stem}")
                continue
            try:
                import pandas as pd
                df = pd.read_csv(csv_file)
                if df is None or df.empty or len(df.columns) == 0:
                    _mark(f"csv_empty:{csv_file.stem}")
                    continue
                x_col = None
                y_col = None
                for col in df.columns:
                    col_lower = col.lower()
                    if 'distance' in col_lower:
                        x_col = col
                    elif 'pressure' in col_lower or 'drop' in col_lower or 'pression' in col_lower or 'chute' in col_lower:
                        y_col = col
                if x_col is None:
                    x_col = df.columns[0]
                if y_col is None:
                    y_col = df.columns[1] if len(df.columns) > 1 else df.columns[0]
                
                # Conversion explicite en numérique pour éviter les problèmes de type
                x_data = pd.to_numeric(df[x_col], errors='coerce').fillna(0).tolist()
                y_data = pd.to_numeric(df[y_col], errors='coerce').fillna(0).tolist()
                
                # Filtrer les valeurs NaN ou aberrantes
                x_data = [float(v) if not (v is None or (isinstance(v, float) and (v != v))) else 0 for v in x_data]
                y_data = [float(v) if not (v is None or (isinstance(v, float) and (v != v))) else 0 for v in y_data]
                
                registry.register_graphic(
                    nom_identifiant=csv_file.stem,
                    type_graphique="courbe",
                    is_courbe=True,
                    x_data=x_data,
                    y_data=[y_data],
                    labels=[str(y_col)],
                    metadata={
                        "description": f"Données extraites de {csv_file.name}",
                        "x_label": str(x_col),
                        "y_label": str(y_col),
                        "source_csv": str(csv_file.name)
                    }
                )
                
                try:
                    png_path = _generate_high_res_curve(
                        output_dir=output_dir,
                        filename=csv_file.stem,
                        title="",
                        x_data=x_data,
                        y_data=[y_data],
                        labels=[str(y_col)],
                        x_label=str(x_col),
                        y_label=str(y_col),
                        smooth=True,
                    )
                    generated_files.append(png_path)
                except Exception as e:
                    print(f"  [WARN] Could not generate PNG from CSV {csv_file.name}: {e}")
            except Exception as e:
                print(f"  [WARN] Could not read CSV {csv_file.name}: {e}")
            _mark(f"csv_generic:{csv_file.stem}")

    # Régénération des cartes à partir des sources (INP + résultats + CSV)
    regenerated_maps = _regenerate_maps_from_sources(
        project_id=project_id,
        base_output_dir=base_output_dir,
        output_dir=output_dir,
        config_overrides=config_overrides or {},
    )
    if regenerated_maps:
        generated_files.extend(regenerated_maps)
    _mark("maps_regenerated")
    
    for category in ['cartes', 'courbes']:
        category_path = base_path / category
        if category_path.exists():
            for png_file in category_path.rglob('*.png'):
                if category == 'courbes' and png_file.stem.startswith("profils_chute_pression"):
                    continue
                if png_file.name.endswith('_improved.png'):
                    continue
                
                nom_id = png_file.stem
                is_courbe = category == 'courbes'
                
                dest_path = output_dir / png_file.name
                dest_path_str = str(dest_path)
                
                # Ne pas écraser les PNG regénérés avec le nouveau rendu haute qualité
                if dest_path.exists() and dest_path_str in generated_files:
                    registry.register_graphic(
                        nom_identifiant=nom_id,
                        type_graphique=category[:-1],
                        is_courbe=is_courbe
                    )
                    continue
                
                registry.register_graphic(
                    nom_identifiant=nom_id,
                    type_graphique=category[:-1],
                    is_courbe=is_courbe
                )
                
                try:
                    import shutil
                    if HAS_PIL:
                        effective_dpi = _get_effective_dpi()
                        try:
                            with Image.open(png_file) as img:
                                img.save(dest_path, format="PNG", dpi=(effective_dpi, effective_dpi))
                        except Exception:
                            shutil.copy2(png_file, dest_path)
                    else:
                        shutil.copy2(png_file, dest_path)
                    generated_files.append(dest_path_str)
                except Exception as e:
                    print(f"  [WARN] Could not process {png_file.name}: {e}")
        _mark(f"copy_existing_{category}")
    
    if registry.get_workbook() and excel_path:
        wb = registry.get_workbook()
        if "Index" in wb.sheetnames and len(wb.sheetnames) > 1:
            del wb["Index"]
        wb.save(excel_path)
        generated_files.append(str(excel_path))
        _mark("excel_save")

    total = time.perf_counter() - t0
    print("  [INFO] Chrono haute résolution (s):")
    for stage, elapsed in _timings:
        print(f"    - {stage}: {elapsed:.2f}")
    print(f"    - total: {total:.2f}")
    print(f"  [INFO] Total fichiers dans graphiques_300_dpi: {len(generated_files)}")
    print(f"  [INFO] Matrice: {registry.get_count()} graphiques ({registry.get_courbes_count()} courbes, {registry.get_cartes_count()} cartes)")
    
    return {
        "output_dir": str(output_dir),
        "generated_files": generated_files,
        "excel_path": str(excel_path) if excel_path else "",
        "files_count": len(generated_files),
        "registry_count": registry.get_count(),
        "courbes_count": registry.get_courbes_count(),
        "cartes_count": registry.get_cartes_count(),
    }


def is_high_res_enabled(config_overrides: dict) -> bool:
    """Vérifie si la génération haute résolution est activée."""
    if config_overrides is None:
        return False
    return bool(config_overrides.get('genererGraphiquesHauteResolution', False))

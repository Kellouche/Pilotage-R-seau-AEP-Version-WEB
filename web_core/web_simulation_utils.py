"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de simulation EPANET pour l'interface Web (chargement, exécution, snapshots).
"""

import math
from pathlib import Path
import pandas as pd
from core.app_config import build_parser
from core.simulation_profiles import apply_profile
from core.epanet_interface import charger_reseau, lancer_simulation
from core.network_inventory import as_list

# Callback global pour la progression de la simulation
_progress_callback = None

def set_progress_callback(callback):
    """Configure le callback de progression pour la simulation web."""
    global _progress_callback
    _progress_callback = callback

def update_progress(progress: int, message: str):
    """Met à jour la progression de la simulation si un callback est configuré."""
    global _progress_callback
    if _progress_callback:
        try:
            _progress_callback(progress, message)
        except Exception:
            pass

_OVERRIDES_MAP = {
    "seuil_min": "seuil",
    "pressureMin": "seuil",
    "pressureMax": "seuil_max",
    "velocityMin": "seuil_vitesse_min",
    "velocityMax": "seuil_vitesse_max",
    "consigneStart": "speed_start",
    "consigne_start": "speed_start",
    "maxRounds": "max_rounds",
    "timeStep": "time_step_s",
    "pumpMode": "mode_pompe",
    "skipCourbes": "skip_courbes",
    "skipAuditHydraulique": "skip_audit_hydraulique",
    "consoleCompact": "console_compact",
    "genererGraphiquesHauteResolution": "generer_graphiques_haute_resolution",
    "skipDbWrite": "skip_db_write",
    "skip_db_write": "skip_db_write",
    "skipPdfReports": "skip_pdf_reports",
    "skip_pdf_reports": "skip_pdf_reports",
    "skipPressureProfiles": "skip_pressure_profiles",
    "skip_pressure_profiles": "skip_pressure_profiles",
    "generateOutputsOnDemand": "generate_outputs_on_demand",
    "generate_outputs_on_demand": "generate_outputs_on_demand",
}

def _to_float(value, default):
    try:
        return float(value)
    except Exception:
        return float(default)

def _to_int(value, default):
    try:
        return int(value)
    except Exception:
        return int(default)

def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "on"}

def _load_profile_data(csv_file: Path, source_id: str):
    """Charge un CSV de profils et renvoie terminaux + points ordonnés pour une courbe propre."""
    try:
        df = pd.read_csv(csv_file)
    except Exception:
        return [], None, []

    if df is None or df.empty:
        return [], None, []

    src_text = str(source_id)
    if "source" in df.columns:
        df = df[df["source"].astype(str).str.strip() == src_text]
        if df.empty:
            return [], None, []

    if "distance_km" in df.columns:
        df["distance_km"] = pd.to_numeric(df["distance_km"], errors="coerce")
    if "pression_m" in df.columns:
        df["pression_m"] = pd.to_numeric(df["pression_m"], errors="coerce")
    if "chute_pression_m" in df.columns:
        df["chute_pression_m"] = pd.to_numeric(df["chute_pression_m"], errors="coerce")

    terminals = []
    if "cible" in df.columns:
        terminals = [str(x) for x in df["cible"].dropna().unique().tolist()]

    target_choice = None
    if "cible" in df.columns:
        best_score = None
        for tgt, grp in df.groupby("cible"):
            if "chute_pression_m" in grp.columns:
                score = grp["chute_pression_m"].abs().max()
            elif "distance_km" in grp.columns:
                score = grp["distance_km"].max()
            else:
                score = len(grp)
            if best_score is None or (score is not None and score > best_score):
                best_score = score
                target_choice = str(tgt)

        if target_choice is not None:
            df = df[df["cible"].astype(str) == target_choice]

    if "distance_km" in df.columns and "pression_m" in df.columns:
        df = df.dropna(subset=["distance_km", "pression_m"])
        df = df.sort_values("distance_km")
        if not df.empty:
            df = df.drop_duplicates(subset=["distance_km"], keep="last")

    points = []
    for _, row in df.iterrows():
        node_id = str(row.get("noeud") or row.get("segment") or "").strip()
        if not node_id:
            continue
        try:
            dist_km = float(row.get("distance_km", 0.0))
            press_m = float(row.get("pression_m", 0.0))
        except Exception:
            continue
        if not math.isfinite(dist_km) or not math.isfinite(press_m):
            continue
        points.append({"node": node_id, "distance_km": dist_km, "pressure_m": press_m})

    return terminals, target_choice, points

def _build_args(project_id, inp_path, scenario, config_overrides):
    """Construit les arguments de simulation à partir de la configuration web."""
    parser = build_parser()
    args = parser.parse_args([])

    project_dir = str(Path("projects") / project_id)
    args.project = project_dir
    args.inp = inp_path
    args.scenario_name = scenario
    args.no_console_output = True
    args.console_compact = True
    # Options web-only
    if not hasattr(args, "skip_pdf_reports"):
        args.skip_pdf_reports = True
    if not hasattr(args, "skip_pressure_profiles"):
        args.skip_pressure_profiles = True
    if not hasattr(args, "generate_outputs_on_demand"):
        args.generate_outputs_on_demand = True

    reports_dir = Path(project_dir) / "reports"
    outputs_dir = Path(project_dir) / "outputs"
    args.log_technique = str(reports_dir / "logs" / "technique.log")
    args.log_exploitation = str(reports_dir / "logs" / "exploitation.log")
    args.rapport_decision = str(reports_dir / "rapports" / "decision_report.txt")
    args.rapport_listing_non_conformites = str(reports_dir / "rapports" / "non_conformites_listing.txt")
    args.rapport_audit_hydraulique = str(reports_dir / "rapports" / "audit_hydraulique.txt")
    args.carte_reseau = str(outputs_dir / "cartes" / "non_conformites.png")
    args.carte_reseau_futur = str(outputs_dir / "cartes" / "recommandations.png")
    args.courbes_dir = str(outputs_dir / "courbes" / "pression_vitesse")

    normalized = {}
    for key, value in dict(config_overrides or {}).items():
        normalized[_OVERRIDES_MAP.get(key, key)] = value

    numeric_fields = {
        "seuil": float, "seuil_max": float, "seuil_vitesse_min": float,
        "seuil_vitesse_max": float, "speed_start": float, "speed_min": float,
        "speed_max": float, "speed_step": float, "time_step_s": float,
        "max_rounds": int, "etat_start": int, "seuil_recurrence_pression": float,
        "seuil_recurrence_energie": float, "seuil_recurrence_vitesse": float,
        "seuil_listing_non_conformites": float,
    }
    bool_fields = {
        "skip_courbes", "skip_audit_hydraulique", "console_compact",
        "generer_listing_non_conformites", "generer_graphiques_haute_resolution",
        "skip_db_write", "skip_pdf_reports", "skip_pressure_profiles",
        "generate_outputs_on_demand",
    }
    enum_fields = {
        "mode_pompe": {"speed", "onoff"},
        "comparatif_scope": {"all", "demand-only"},
    }

    if getattr(args, "profile", None):
        args = apply_profile(args, args.profile)

    for key, value in normalized.items():
        if not hasattr(args, key):
            continue
        if key in bool_fields:
            setattr(args, key, _to_bool(value))
            continue
        if key in numeric_fields:
            caster = numeric_fields[key]
            if caster is int:
                setattr(args, key, _to_int(value, getattr(args, key)))
            else:
                setattr(args, key, _to_float(value, getattr(args, key)))
            continue
        if key in enum_fields:
            text = str(value).strip().lower()
            if text in enum_fields[key]:
                setattr(args, key, text)
            continue
        setattr(args, key, value)
    
    if getattr(args, "generate_outputs_on_demand", True):
        args.skip_courbes = True

    return args

def _compute_stats(values):
    """Calcule min, max et moyenne pour une liste de valeurs."""
    cleaned = [float(v) for v in (values or []) if v is not None]
    if not cleaned:
        return {"min": 0.0, "max": 0.0, "avg": 0.0}
    return {
        "min": float(min(cleaned)),
        "max": float(max(cleaned)),
        "avg": float(sum(cleaned) / len(cleaned)),
    }

def _build_node_velocity_stats(wn, velocity_ts):
    """Construit les statistiques de vitesse pour chaque nœud à partir des liens adjacents."""
    node_ids = as_list(wn.getNodeNameID())
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    pipe_ids = set(as_list(wn.getLinkPipeNameID()))

    adjacency = {node_id: [] for node_id in node_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        n1 = node_ids[from_idx]
        n2 = node_ids[to_idx]
        adjacency[n1].append(link_id)
        adjacency[n2].append(link_id)

    stats_map = {}
    for node_id in node_ids:
        links = adjacency.get(node_id, [])
        pipe_links = [lid for lid in links if lid in pipe_ids]
        candidates = pipe_links if pipe_links else links
        best_link = None
        best_mean = -1.0
        for link_id in candidates:
            series = velocity_ts.get(link_id, [])
            vals = [abs(float(v)) for v in series if float(v) == float(v) and math.isfinite(float(v))]
            if not vals:
                continue
            mean_v = sum(vals) / len(vals)
            if mean_v > best_mean:
                best_mean = mean_v
                best_link = link_id
        if best_link:
            stats_map[node_id] = _compute_stats(velocity_ts.get(best_link, []))
    return stats_map

def _safe_epanet_snapshot(inp_path, existing_sim_result=None):
    """Récupère un snapshot de simulation EPANET pour le payload web."""
    import time
    from pathlib import Path
    
    if existing_sim_result is not None:
        final_analysis = existing_sim_result.get("final_analysis", {}) or {}
        node_pressure_ts = final_analysis.get("node_pressure_ts", {}) or {}
        link_velocity_ts = final_analysis.get("link_velocity_ts", {}) or {}
        time_hours = final_analysis.get("time_hours", []) or []

        if not node_pressure_ts:
            crossing = existing_sim_result.get("crossing_analysis", {}) or {}
            pressure_data = crossing.get("pressure_data", {}) if crossing.get("pressure_data_loaded") else {}
            node_pressure_ts = pressure_data.get("pressures", {}) or {}
            if not time_hours:
                time_hours = pressure_data.get("time_hours", []) or []

        node_velocity_ts = {}
        if not link_velocity_ts:
            crossing = existing_sim_result.get("crossing_analysis", {}) or {}
            velocity_data = crossing.get("velocity_data", {}) if crossing.get("velocity_data_loaded") else {}
            node_velocity_ts = velocity_data.get("velocities", {}) or {}
            if not time_hours:
                time_hours = velocity_data.get("time_hours", []) or []

        if node_pressure_ts or link_velocity_ts or node_velocity_ts:
            node_pressure = {nid: s[-1] for nid, s in node_pressure_ts.items() if s}
            link_velocity = {lid: s[-1] for lid, s in link_velocity_ts.items() if s}
            node_velocity = {nid: s[-1] for nid, s in node_velocity_ts.items() if s}
            
            node_pressure_stats = {nid: _compute_stats(s) for nid, s in node_pressure_ts.items() if s}
            link_velocity_stats = {lid: _compute_stats(s) for lid, s in link_velocity_ts.items() if s}
            node_velocity_stats = {nid: _compute_stats(s) for nid, s in node_velocity_ts.items() if s}

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure.values()),
                "velocities": list(link_velocity.values()) or list(node_velocity.values()),
                "pressure_node_ids": list(node_pressure.keys()),
                "velocity_link_ids": list(link_velocity.keys()),
                "time_hours": time_hours or list(range(24)),
                "warnings": final_analysis.get("warnings", []),
                "node_pressure_stats": node_pressure_stats,
                "link_velocity_stats": link_velocity_stats,
                "node_velocity_stats": node_velocity_stats,
                "node_pressure_ts": node_pressure_ts,
                "link_velocity_ts": link_velocity_ts,
                "report_path": existing_sim_result.get("report_path", ""),
            }
    
    try:
        wn = charger_reseau(inp_path)
        try:
            inp_path_obj = Path(inp_path)
            output_dir = inp_path_obj.parent / "outputs" / "logs"
            output_dir.mkdir(parents=True, exist_ok=True)
            report_path = str(output_dir / "epanet_simulation.rpt")
            
            sim = lancer_simulation(wn, report_output_path=report_path)
            node_pressure_dict = (sim.get("node", {}) or {}).get("pressure", {}) or {}
            node_pressure_ts_dict = (sim.get("node", {}) or {}).get("pressure_ts", {}) or {}
            link_velocity_dict = (sim.get("link", {}) or {}).get("velocity", {}) or {}
            link_velocity_ts_dict = (sim.get("link", {}) or {}).get("velocity_ts", {}) or {}
            
            node_pressure_stats_dict = {nid: _compute_stats(s) for nid, s in node_pressure_ts_dict.items()}
            link_velocity_stats_dict = {lid: _compute_stats(s) for lid, s in link_velocity_ts_dict.items()}
            node_velocity_stats_dict = _build_node_velocity_stats(wn, link_velocity_ts_dict)

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure_dict.values()),
                "velocities": list(link_velocity_dict.values()),
                "pressure_node_ids": list(node_pressure_dict.keys()),
                "velocity_link_ids": list(link_velocity_dict.keys()),
                "time_hours": list((sim.get("time", {}) or {}).get("hours", []) or []),
                "warnings": list(sim.get("warnings", []) or []),
                "node_pressure_stats": node_pressure_stats_dict,
                "link_velocity_stats": link_velocity_stats_dict,
                "node_velocity_stats": node_velocity_stats_dict,
                "node_pressure_ts": node_pressure_ts_dict,
                "link_velocity_ts": link_velocity_ts_dict,
                "report_path": sim.get("report_path", ""),
            }
        finally:
            wn.unload()
    except Exception:
        return {
            "network": Path(inp_path).name, "pressures": [], "velocities": [],
            "time_hours": [], "warnings": [], "node_pressure_stats": {},
            "link_velocity_stats": {}, "node_velocity_stats": {},
            "node_pressure_ts": {}, "link_velocity_ts": {},
        }

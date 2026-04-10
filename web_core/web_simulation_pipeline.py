"""
Pipeline Web aligne sur le pipeline Desktop multi-agents.
"""

from datetime import datetime
from pathlib import Path
import json
import os
import math

import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from core.app_config import build_parser
from core.simulation_pipeline import execute_simulation
from core.simulation_profiles import apply_profile
from core.epanet_interface import charger_reseau, lancer_simulation
from core.network_inventory import as_list
from core.epanet_patterns import build_simulation_metadata
from core.decision_intelligence import (
    build_curve_robustness_metrics,
    build_decision_confidence,
)
from core.branding import add_branding_header
from core.plot_layout import create_standard_figure, apply_standard_layout, move_legend_to_axis, tighten_axes
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
from core.high_res_output import generate_high_res_outputs, is_high_res_enabled
from core.pressure_map_overlay import export_pressure_drop_map, export_pressure_distance_map
from core.performance_curves import export_pressure_velocity_curves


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
    parser = build_parser()
    args = parser.parse_args([])

    project_dir = str(Path("projects") / project_id)
    args.project = project_dir
    args.inp = inp_path
    args.scenario_name = scenario
    args.no_console_output = True
    args.console_compact = True
    # Options web-only (peuvent venir des overrides JSON)
    if not hasattr(args, "skip_pdf_reports"):
        args.skip_pdf_reports = True
    if not hasattr(args, "skip_pressure_profiles"):
        args.skip_pressure_profiles = True
    if not hasattr(args, "generate_outputs_on_demand"):
        args.generate_outputs_on_demand = True  # Par défaut, générer outputs à la demande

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
        "seuil": float,
        "seuil_max": float,
        "seuil_vitesse_min": float,
        "seuil_vitesse_max": float,
        "speed_start": float,
        "speed_min": float,
        "speed_max": float,
        "speed_step": float,
        "time_step_s": float,
        "max_rounds": int,
        "etat_start": int,
        "seuil_recurrence_pression": float,
        "seuil_recurrence_energie": float,
        "seuil_recurrence_vitesse": float,
        "seuil_listing_non_conformites": float,
    }
    bool_fields = {
        "skip_courbes",
        "skip_audit_hydraulique",
        "console_compact",
        "generer_listing_non_conformites",
        "generer_graphiques_haute_resolution",
        "skip_db_write",
        "skip_pdf_reports",
        "skip_pressure_profiles",
        "generate_outputs_on_demand",
    }
    enum_fields = {
        "mode_pompe": {"speed", "onoff"},
        "comparatif_scope": {"all", "demand-only"},
    }

    # Appliquer le preset de profil (normal/pointe/nuit/...) avant exécution,
    # puis laisser les overrides spécifiques faire foi s'ils sont fournis.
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
    
    # Force skip_courbes when generate_outputs_on_demand is True (MUST be after config overrides)
    if getattr(args, "generate_outputs_on_demand", True):
        args.skip_courbes = True

    return args


def _compute_stats(values):
    cleaned = [float(v) for v in (values or []) if v is not None]
    if not cleaned:
        return {"min": 0.0, "max": 0.0, "avg": 0.0}
    return {
        "min": float(min(cleaned)),
        "max": float(max(cleaned)),
        "avg": float(sum(cleaned) / len(cleaned)),
    }


def _build_node_velocity_stats(wn, velocity_ts):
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
    """Get EPANET simulation snapshot for web payload."""
    import time
    from pathlib import Path
    t0 = time.time()
    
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
            node_pressure = (sim.get("node", {}) or {}).get("pressure", {}) or {}
            node_pressure_ts = (sim.get("node", {}) or {}).get("pressure_ts", {}) or {}
            link_velocity = (sim.get("link", {}) or {}).get("velocity", {}) or {}
            link_velocity_ts = (sim.get("link", {}) or {}).get("velocity_ts", {}) or {}
            
            node_pressure_stats = {nid: _compute_stats(s) for nid, s in node_pressure_ts.items()}
            link_velocity_stats = {lid: _compute_stats(s) for lid, s in link_velocity_ts.items()}
            node_velocity_stats = _build_node_velocity_stats(wn, link_velocity_ts)

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure.values()),
                "velocities": list(link_velocity.values()),
                "pressure_node_ids": list(node_pressure.keys()),
                "velocity_link_ids": list(link_velocity.keys()),
                "time_hours": list((sim.get("time", {}) or {}).get("hours", []) or []),
                "warnings": list(sim.get("warnings", []) or []),
                "node_pressure_stats": node_pressure_stats,
                "link_velocity_stats": link_velocity_stats,
                "node_velocity_stats": node_velocity_stats,
                "node_pressure_ts": node_pressure_ts,
                "link_velocity_ts": link_velocity_ts,
                "report_path": sim.get("report_path", ""),
            }
        finally:
            wn.unload()
    except Exception:
        return {
            "network": Path(inp_path).name,
            "pressures": [],
            "velocities": [],
            "time_hours": [],
            "warnings": [],
            "node_pressure_stats": {},
            "link_velocity_stats": {},
            "node_velocity_stats": {},
            "node_pressure_ts": {},
            "link_velocity_ts": {},
        }


def _generate_time_series_curves(project_id: str, sim_snapshot: dict, inp_path: str = None, config_overrides: dict = None, scenario: str = None) -> dict:
    """Génère les 14 courbes thématiques en utilisant le moteur de performance centralisé."""
    output_dir = Path("projects") / project_id / "outputs" / "courbes" / "pression_vitesse"
    output_dir.mkdir(parents=True, exist_ok=True)

    if not inp_path:
        pressure_png = output_dir / "pressure_time_series.png"
        velocity_png = output_dir / "velocity_time_series.png"
        return {
            "pressure_time_series": str(pressure_png),
            "velocity_time_series": str(velocity_png),
            "pressure_created": pressure_png.exists(),
            "velocity_created": velocity_png.exists(),
        }

    try:
        results = export_pressure_velocity_curves(
            inp_path=str(inp_path),
            scenario_name=scenario,
            seuil_min=(config_overrides or {}).get("seuil"),
            seuil_max=(config_overrides or {}).get("seuil_max"),
            seuil_vitesse_min=(config_overrides or {}).get("velocityMin"),
            seuil_vitesse_max=(config_overrides or {}).get("velocityMax"),
            output_dir=str(output_dir),
        )
        results["pressure_time_series"] = str(output_dir / "pressure_time_series.png")
        results["velocity_time_series"] = str(output_dir / "velocity_time_series.png")
        return results
    except Exception as e:
        print(f"[ERROR] _generate_time_series_curves failed: {e}")
        return {"error": str(e)}


def _build_simulation_metadata(inp_path: str, scenario: str) -> dict:
    """Construit les métadonnées de simulation pour les rapports."""
    try:
        from core.epanet_patterns import get_available_scenarios, build_simulation_metadata as _build_meta
        pattern_id = "BASE"
        time_variation = "24h"
        scenario_upper = (scenario or "BASE").upper()
        
        scenarios = get_available_scenarios()
        scenario_id = scenario_upper if scenario_upper in scenarios else "BASE"
        return _build_meta(pattern_id, scenario_id, time_variation, inp_path)
    except Exception as e:
        return {
            "pattern": {"id": "BASE", "description": "Non disponible", "error": str(e)},
            "scenario": {"id": scenario or "BASE", "description": "Non disponible"},
            "time_variation": {"id": "24h", "label": "24 heures", "hours": 24},
            "constraints": {"pressure_min": 20.0, "pressure_max": 70.0},
            "warnings": ["Métadonnées non disponibles"],
        }


def _to_web_path(raw_path) -> str:
    if not raw_path:
        return ""
    text = str(raw_path).strip().replace("\\", "/")
    if text.upper() in {"N/A", "NONE"}:
        return ""
    if "/projects/" in text:
        idx = text.find("/projects/")
        text = text[idx:]
    if text.startswith("/"):
        return text
    return f"/{text}"


def _build_web_payload(project_id, inp_path, scenario, desktop_result, config_overrides=None, generate_on_demand=True):
    import time
    t0 = time.time()
    now_iso = datetime.now().isoformat()
    
    final_analysis = dict(desktop_result.get("final_analysis", {}) or {})
    pressure_diag = dict(desktop_result.get("pressure_diag", {}) or {})
    energy_diag = dict(desktop_result.get("energy_diag", {}) or {})
    kpis = dict(desktop_result.get("kpis", {}) or {})
    service = dict(kpis.get("service", {}) or {})
    hydraulique = dict(kpis.get("hydraulique", {}) or {})
    crossing = dict(desktop_result.get("crossing_analysis", {}) or {})
    decision_readiness = dict(desktop_result.get("decision_data_readiness", {}) or {})
    decision_contradictions = dict(desktop_result.get("decision_contradictions", {}) or {})
    traceable_actions = list(desktop_result.get("traceable_actions", []) or [])
    actions_by_horizon = dict(desktop_result.get("actions_by_horizon", {}) or {})
    pumping_context = dict(desktop_result.get("pumping_context", {}) or {})
    params_used = dict(desktop_result.get("params_used", {}) or {})
    inlet_flow_context = dict(pumping_context.get("inlet_flow_context", {}) or {})
    inlet_bounds = (inlet_flow_context.get("bounds", {}) or {}).get("global", {})
    
    overall = str(service.get("verdict_global", desktop_result.get("verdict", "INCONNU"))).upper()
    if overall == "NON_OK": overall = "ALERTE"
    
    sim_snapshot = _safe_epanet_snapshot(inp_path, existing_sim_result=desktop_result)
    curve_robustness = build_curve_robustness_metrics(sim_snapshot)
    decision_confidence = build_decision_confidence(
        readiness=decision_readiness,
        contradiction_summary=decision_contradictions,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        curve_robustness=curve_robustness,
    )
    
    pressure_stats = sim_snapshot.get("node_pressure_stats", {})
    velocity_stats = sim_snapshot.get("node_velocity_stats", {})
    pressure_fallback = _compute_stats(sim_snapshot.get("pressures", []))
    velocity_fallback = _compute_stats(sim_snapshot.get("velocities", []))

    def _as_float(v, default=0.0):
        try: return float(v)
        except: return float(default)

    def _is_pressure_non_conform(item):
        if not isinstance(item, dict): return False
        return any(_as_float(item.get(k, 0)) > 0 for k in ["under_count", "over_count", "rate_pct"])

    def _is_velocity_non_conform(item):
        if not isinstance(item, dict): return False
        return any(_as_float(item.get(k, 0)) > 0 for k in ["low_count", "high_count", "rate_pct"])

    node_non_conf_raw = list(final_analysis.get("node_non_conformity", []) or [])
    vel_non_conf_raw = list(final_analysis.get("node_velocity_non_conformity", []) or [])
    node_non_conf = [item for item in node_non_conf_raw if _is_pressure_non_conform(item)]
    vel_non_conf = [item for item in vel_non_conf_raw if _is_velocity_non_conform(item)]
    
    under_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("under_count")) > 0])
    over_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("over_count")) > 0])
    pressure_non_conform_nodes = len(node_non_conf)
    
    critical_pressure_values = {}
    for row in (list(final_analysis.get("under", []) or []) + list(final_analysis.get("over", []) or [])):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
            
    total_nodes_p = len(pressure_stats) or 1
    under_pressure_ratio = under_pressure_nodes / total_nodes_p
    is_pressure_critical = under_pressure_ratio > 0.10 or under_pressure_nodes > 50
    persistent_under = int(hydraulique.get("persistent_under_nodes_count", 0) or 0)
    critical_issues = max(under_pressure_nodes, persistent_under) if is_pressure_critical else persistent_under
    
    pressure_status = "CRITIQUE" if critical_issues > 0 else ("ALERTE" if over_pressure_nodes > 0 else "OK")
    velocity_non_conform_ratio = len(vel_non_conf) / total_nodes_p
    velocity_status = "CRITIQUE" if (velocity_non_conform_ratio > 0.25 or len(vel_non_conf) > 150) else ("ALERTE" if vel_non_conf else "OK")
    
    sev = {"OK": 0, "ALERTE": 1, "CRITIQUE": 2}
    overall_val = max(sev.get(overall, 0), sev.get(pressure_status, 0), sev.get(velocity_status, 0))
    overall = ["OK", "ALERTE", "CRITIQUE"][overall_val]

    performance_nodes = []
    for item in node_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = pressure_stats.get(node_id, pressure_fallback)
        p_min, p_max = stats.get("min", 0.0), stats.get("max", 0.0)
        p_crit = critical_pressure_values.get(node_id)
        if p_crit is not None:
            if _as_float(item.get("under_count")) > 0: p_min = min(p_min, p_crit)
            if _as_float(item.get("over_count")) > 0: p_max = max(p_max, p_crit)
        
        steps = _as_float(item.get("steps") or item.get("steps_total"))
        performance_nodes.append({
            "node": node_id,
            "pressure_under_pct": (_as_float(item.get("under_count")) / steps * 100) if steps else 0,
            "pressure_over_pct": (_as_float(item.get("over_count")) / steps * 100) if steps else 0,
            "pressure_min": p_min, "pressure_max": p_max, "pressure_avg": stats.get("avg", 0.0),
            "pressure_steps": steps
        })

    velocity_nodes = []
    for item in vel_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = velocity_stats.get(node_id, velocity_fallback)
        steps = _as_float(item.get("steps") or item.get("steps_total"))
        velocity_nodes.append({
            "node": node_id,
            "avg_velocity": stats.get("avg", 0.0),
            "min_velocity": stats.get("min", 0.0),
            "max_velocity": stats.get("max", 0.0),
            "low_pct": (_as_float(item.get("low_count")) / steps * 100) if steps else 0,
            "high_pct": (_as_float(item.get("high_count")) / steps * 100) if steps else 0,
            "velocity_steps": steps
        })

    technical_actions = list(desktop_result.get("agent_actions_technique", []) or [])
    operations_actions = list(desktop_result.get("agent_actions_exploitation", []) or [])
    recommendations = []
    for action in traceable_actions[:10]:
        recommendations.append({
            "type": action.get("type", "multi_agents"),
            "priority": "high" if action.get("horizon") == "immediat_0_24h" else "medium",
            "title": "Action traçable", "description": str(action.get("action", "")),
            "actions": [str(action.get("expected_impact", ""))],
            "traceability": action
        })

    crossing_payload = {}
    tsc = crossing.get("temporal_spatial_crossing", {})
    if tsc:
        crossing_payload = {"temporal_spatial_crossing": tsc}

    project_dir = Path("projects") / project_id
    cartes_dir = project_dir / "outputs" / "cartes"
    ensemble_png = cartes_dir / f"branches_critiques_{project_id}_ensemble.png"
    
    if not generate_on_demand:
        try:
            create_critical_profiles_map(project_path=project_dir, output_dir=cartes_dir, top_per_zone=5, scenario_name=str(scenario or "").upper())
        except: pass

    source_map_entries = []
    for source_png in sorted(cartes_dir.glob(f"branches_critiques_{project_id}_source_*.png")):
        source_suffix = source_png.stem.replace(f"branches_critiques_{project_id}_source_", "")
        source_map_entries.append({
            "source": source_suffix, "label": f"Source {source_suffix}", "url": _to_web_path(source_png.as_posix())
        })
    
    ensemble_web = _to_web_path(ensemble_png.as_posix()) if ensemble_png.exists() else ""
    branches_web = _to_web_path(desktop_result.get("map_branches", ""))
    if not ensemble_web: ensemble_web = branches_web

    payload = {
        "project_info": {"name": project_id, "inp_path": inp_path, "scenario": scenario, "timestamp": now_iso},
        "params_used": params_used,
        "summary": {
            "overall_status": overall, "pressure_status": pressure_status, "velocity_status": velocity_status,
            "critical_issues": critical_issues, "warnings": len(vel_non_conf) + over_pressure_nodes,
            "nodes_total": total_nodes_p, "nodes_non_conform": under_pressure_nodes,
            "worst_node": str(final_analysis.get("min_node", "N/A")),
            "worst_pressure": round(_as_float(final_analysis.get("min_p")), 2)
        },
        "analysis": {"performance": {"nodes": performance_nodes}, "velocity": velocity_nodes, "crossing": crossing_payload},
        "recommendations": recommendations,
        "decision_intelligence": {
            "confidence": decision_confidence, "curve_robustness": curve_robustness, "traceable_actions": traceable_actions,
            "actions_by_horizon": actions_by_horizon, "critical_paths_analysis": desktop_result.get("critical_paths_analysis")
        },
        "outputs": {
            "maps": {"current": desktop_result.get("map_current"), "future": desktop_result.get("map_future"), "branches": branches_web},
            "tech_log": desktop_result.get("tech_log"), "exploit_log": desktop_result.get("exploit_log")
        },
        "simulation": sim_snapshot,
        "workflow_auto": {
            "maps": {
                "future_map": _to_web_path(desktop_result.get("map_future", "")),
                "critical_branches_map": branches_web,
                "critical_branches_map_ensemble": ensemble_web,
                "critical_branches_source_maps": source_map_entries,
                "selected_visual_map": _to_web_path(desktop_result.get("map_future", "")) or ensemble_web,
            }
        }
    }

    generated_curves = _generate_time_series_curves(project_id, sim_snapshot, inp_path=inp_path, config_overrides=config_overrides, scenario=scenario)
    payload["outputs"]["generated_time_series_curves"] = generated_curves

    if not generate_on_demand:
        try:
            from web_core.performance_curves_web import generate_pressure_heatmap
            payload["outputs"]["pressure_heatmap"] = generate_pressure_heatmap(sim_snapshot, str(project_dir))
        except: pass

    if not generate_on_demand:
        from core.csv_curve_exporter import export_all_curves_from_simulation
        try:
            csv_files = export_all_curves_from_simulation(
                project_path=str(project_dir), sim_snapshot=sim_snapshot, scenario=str(scenario or "sim"),
                pressure_min=_as_float((config_overrides or {}).get("seuil", 20)),
                pressure_max=_as_float((config_overrides or {}).get("seuil_max", 70)),
                velocity_min=_as_float((config_overrides or {}).get("velocityMin", 0.3)),
                velocity_max=_as_float((config_overrides or {}).get("velocityMax", 2.0))
            )
            payload["outputs"]["data_csv"] = {"folder": f"projects/{project_id}/data_csv", "files": csv_files}
        except: pass

    return payload


class WebSimulationPipeline:
    def __init__(self, project_id, inp_path):
        self.project_id = project_id
        self.inp_path = inp_path
        self.project_path = Path("projects") / project_id

    def run_web_simulation(self, scenario="normal", config_overrides=None):
        from core.high_res_output import set_default_dpi
        set_default_dpi()
        config_overrides = config_overrides or {}
        generate_on_demand = config_overrides.get('generate_outputs_on_demand', True)
        
        update_progress(15, "Exécution de la simulation EPANET...")
        args = _build_args(self.project_id, self.inp_path, scenario, config_overrides)
        
        def sim_progress_callback(p, m):
            if p <= 20: progress = int(p)
            elif p <= 45: progress = int(20 + ((p - 20) / 25) * 30)
            else: progress = int(50 + ((p - 45) / 55) * 50)
            update_progress(max(0, min(100, progress)), m)
        
        desktop_result = execute_simulation(args, progress_cb=sim_progress_callback)
        update_progress(55, "Post-traitement des résultats...")
        
        payload = _build_web_payload(self.project_id, self.inp_path, scenario, desktop_result, config_overrides, generate_on_demand)
        self.project_path.mkdir(parents=True, exist_ok=True)
        (self.project_path / "outputs").mkdir(parents=True, exist_ok=True)
        
        if not generate_on_demand:
            if is_high_res_enabled(config_overrides):
                update_progress(60, "Génération des graphiques haute résolution...")
                try:
                    generate_high_res_outputs(project_id=self.project_id, sim_snapshot=payload.get("simulation", {}), base_output_dir=str(self.project_path / "outputs"), config_overrides=config_overrides)
                except: pass
            
            update_progress(70, "Génération des rapports...")
            try:
                from scripts.generate_pdf_reports import process_project_outputs
                process_project_outputs(self.project_path)
            except: pass

        results_path = self.project_path / "results.json"
        with results_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        
        update_progress(100, "Simulation terminée avec succès!")
        return payload


def run_web_simulation(project_id, inp_path, scenario="normal", config_overrides=None):
    pipeline = WebSimulationPipeline(project_id, inp_path)
    return pipeline.run_web_simulation(scenario=scenario, config_overrides=config_overrides)

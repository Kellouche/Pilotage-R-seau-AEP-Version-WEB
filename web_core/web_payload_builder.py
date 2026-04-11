"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Construction du payload JSON pour l'interface Web HydroPilot.
"""

from datetime import datetime
from pathlib import Path
from web_core.web_simulation_utils import _compute_stats, _safe_epanet_snapshot
from core.decision_intelligence import (
    build_curve_robustness_metrics,
    build_decision_confidence,
)
from core.performance_curves import export_pressure_velocity_curves
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map

def _to_web_path(raw_path) -> str:
    """Convertit un chemin local en chemin relatif pour le serveur web."""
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

def _generate_time_series_curves(project_id: str, sim_snapshot: dict, inp_path: str = None, config_overrides: dict = None, scenario: str = None) -> dict:
    """Génère les courbes thématiques en utilisant le moteur de performance centralisé."""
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

def _build_web_payload(project_id, inp_path, scenario, desktop_result, config_overrides=None, generate_on_demand=True):
    """Construit le payload JSON complet pour le frontend web."""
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
    params_used = dict(desktop_result.get("params", {}) or {})
    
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

    node_non_conf_raw = list(final_analysis.get("node_non_conformity", []) or [])
    vel_non_conf_raw = list(final_analysis.get("node_velocity_non_conformity", []) or [])
    node_non_conf = [item for item in node_non_conf_raw if _is_pressure_non_conform(item)]
    vel_non_conf = [item for item in vel_non_conf_raw if any(_as_float(item.get(k, 0)) > 0 for k in ["low_count", "high_count", "rate_pct"])]
    
    under_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("under_count")) > 0])
    over_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("over_count")) > 0])
    
    critical_pressure_values = {}
    for row in (list(final_analysis.get("under", []) or []) + list(final_analysis.get("over", []) or [])):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
    
    if pressure_stats:
        total_nodes_p = len(pressure_stats)
    elif node_non_conf_raw:
        all_nodes_in_analysis = set()
        for item in node_non_conf_raw:
            all_nodes_in_analysis.add(str(item.get("node", "")))
        total_nodes_p = len(all_nodes_in_analysis)
    else:
        total_nodes_p = 1
    is_pressure_critical = (under_pressure_nodes / total_nodes_p) > 0.10 or under_pressure_nodes > 50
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
            "nodes_pressure_non_conform_total": under_pressure_nodes,
            "links_non_conform": len(vel_non_conf),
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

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
    """Get EPANET simulation snapshot for web payload.
    
    If existing_sim_result is provided (from execute_simulation), reuse it instead of
    running a second EPANET simulation.
    """
    import time
    from pathlib import Path
    t0 = time.time()
    
    # If we already have simulation results from execute_simulation, use final_analysis
    if existing_sim_result is not None:
        print(f"[DEBUG] _safe_epanet_snapshot: reusing existing simulation results")
        print(f"[DEBUG] _safe_epanet_snapshot: available keys = {list(existing_sim_result.keys())}")
        
        # Get final_analysis which contains the best round data
        final_analysis = existing_sim_result.get("final_analysis", {}) or {}
        # Try to reuse time series from final_analysis; otherwise fall back to crossing_analysis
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

        if not node_pressure_ts and not link_velocity_ts and not node_velocity_ts:
            print(f"[DEBUG] _safe_epanet_snapshot: no reusable time series, falling back to EPANET run")
        else:
            node_pressure = {}
            for node_id, series in node_pressure_ts.items():
                if series:
                    node_pressure[node_id] = series[-1]

            link_velocity = {}
            for link_id, series in link_velocity_ts.items():
                if series:
                    link_velocity[link_id] = series[-1]

            node_velocity = {}
            for node_id, series in node_velocity_ts.items():
                if series:
                    node_velocity[node_id] = series[-1]

            if not time_hours:
                time_hours = list(range(24))

            node_pressure_stats = {
                node_id: _compute_stats(series)
                for node_id, series in node_pressure_ts.items() if series
            }
            link_velocity_stats = {
                link_id: _compute_stats(series)
                for link_id, series in link_velocity_ts.items() if series
            }
            node_velocity_stats = {
                node_id: _compute_stats(series)
                for node_id, series in node_velocity_ts.items() if series
            }

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure.values()),
                "velocities": list(link_velocity.values()) or list(node_velocity.values()),
                "pressure_node_ids": list(node_pressure.keys()),
                "velocity_link_ids": list(link_velocity.keys()),
                "time_hours": time_hours,
                "warnings": final_analysis.get("warnings", []),
                "node_pressure_stats": node_pressure_stats,
                "link_velocity_stats": link_velocity_stats,
                "node_velocity_stats": node_velocity_stats,
                "node_pressure_ts": node_pressure_ts,
                "link_velocity_ts": link_velocity_ts,
                "report_path": existing_sim_result.get("report_path", ""),
            }
    
    # Fallback: run EPANET simulation if no existing results
    try:
        print(f"[DEBUG] _safe_epanet_snapshot: loading network at {time.time()-t0:.2f}s")
        wn = charger_reseau(inp_path)
        try:
            # Generate EPANET report
            inp_path_obj = Path(inp_path)
            if inp_path_obj.parent.name.lower() == "data":
                project_root = inp_path_obj.parent.parent
                output_dir = project_root / "outputs" / "logs"
            else:
                output_dir = inp_path_obj.parent / "outputs" / "logs"
            output_dir.mkdir(parents=True, exist_ok=True)
            report_path = str(output_dir / "epanet_simulation.rpt")
            print(f"[DEBUG] EPANET report path: {report_path}")
            
            print(f"[DEBUG] _safe_epanet_snapshot: starting simulation at {time.time()-t0:.2f}s")
            sim = lancer_simulation(wn, report_output_path=report_path)
            print(f"[DEBUG] _safe_epanet_snapshot: simulation done at {time.time()-t0:.2f}s")
            
            if sim.get("report_path"):
                print(f"[DEBUG] EPANET report generated: {sim.get('report_path')}")
            else:
                print("[DEBUG] EPANET report NOT generated")

            node_pressure = (sim.get("node", {}) or {}).get("pressure", {}) or {}
            node_pressure_ts = (sim.get("node", {}) or {}).get("pressure_ts", {}) or {}
            link_velocity = (sim.get("link", {}) or {}).get("velocity", {}) or {}
            link_velocity_ts = (sim.get("link", {}) or {}).get("velocity_ts", {}) or {}
            pressure_node_ids = list(node_pressure.keys())
            velocity_link_ids = list(link_velocity.keys())

            node_pressure_stats = {
                node_id: _compute_stats(series)
                for node_id, series in node_pressure_ts.items()
            }
            link_velocity_stats = {
                link_id: _compute_stats(series)
                for link_id, series in link_velocity_ts.items()
            }
            node_velocity_stats = _build_node_velocity_stats(wn, link_velocity_ts)

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure.values()),
                "velocities": list(link_velocity.values()),
                "pressure_node_ids": pressure_node_ids,
                "velocity_link_ids": velocity_link_ids,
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


def _generate_time_series_curves(project_id: str, sim_snapshot: dict) -> dict:
    """Génère localement les courbes temporelles pression/vitesse inspirées du desktop."""
    output_dir = Path("projects") / project_id / "outputs" / "courbes" / "pression_vitesse"
    output_dir.mkdir(parents=True, exist_ok=True)

    pressure_png = output_dir / "pressure_time_series.png"
    velocity_png = output_dir / "velocity_time_series.png"

    pressure_ts = dict(sim_snapshot.get("node_pressure_ts", {}) or {})
    velocity_ts = dict(sim_snapshot.get("link_velocity_ts", {}) or {})
    time_hours = [float(v) for v in list(sim_snapshot.get("time_hours", []) or [])]


    # Pressure
    if pressure_ts:
        fig_p, ax_p, ax_leg_p = create_standard_figure(has_legend=True)
        selected_nodes = sorted(pressure_ts.keys())[:12]
        for node_id in selected_nodes:
            series = [float(v) for v in pressure_ts.get(node_id, [])]
            if not series:
                continue
            if len(time_hours) == len(series):
                t = list(time_hours)
            else:
                t = [float(i) for i in range(len(series))]
            ax_p.plot(t, series, lw=1.15, alpha=0.92, label=node_id)
        ax_p.axhline(20.0, color="#d62728", ls="--", lw=1.0, label="Min pressure limit 20.0 m")
        ax_p.axhline(70.0, color="#2ca02c", ls="--", lw=1.0, label="Max pressure limit 70.0 m")
        ax_p.set_title("Pressure time series by junction", fontsize=16, fontweight="bold")
        ax_p.set_xlabel("Simulation time (h)", fontsize=13)
        ax_p.set_ylabel("Pressure (m)", fontsize=13)
        ax_p.tick_params(axis="both", labelsize=11)
        ax_p.grid(True, linestyle="--", alpha=0.25)
        tighten_axes(ax_p)
        move_legend_to_axis(ax_p, ax_leg_p, loc="upper left", fontsize=11)
        add_branding_header(fig_p)
        apply_standard_layout(fig_p)
        fig_p.savefig(pressure_png, dpi=300)
        plt.close(fig_p)

    # Velocity
    if velocity_ts:
        fig_v, ax_v, ax_leg_v = create_standard_figure(has_legend=True)
        selected_links = sorted(velocity_ts.keys())[:12]
        for link_id in selected_links:
            series = [abs(float(v)) for v in velocity_ts.get(link_id, [])]
            if not series:
                continue
            if len(time_hours) == len(series):
                t = list(time_hours)
            else:
                t = [float(i) for i in range(len(series))]
            ax_v.plot(t, series, lw=1.15, alpha=0.92, label=link_id)
        ax_v.axhline(0.3, color="#d97706", ls="--", lw=1.0, label="Low velocity limit 0.3 m/s")
        ax_v.axhline(2.0, color="#dc2626", ls="--", lw=1.0, label="High velocity limit 2.0 m/s")
        ax_v.set_title("Velocity time series (representative pipes)", fontsize=16, fontweight="bold")
        ax_v.set_xlabel("Simulation time (h)", fontsize=13)
        ax_v.set_ylabel("Velocity (m/s)", fontsize=13)
        ax_v.tick_params(axis="both", labelsize=11)
        ax_v.grid(True, linestyle="--", alpha=0.25)
        tighten_axes(ax_v)
        move_legend_to_axis(ax_v, ax_leg_v, loc="upper left", fontsize=11)
        add_branding_header(fig_v)
        apply_standard_layout(fig_v)
        fig_v.savefig(velocity_png, dpi=300)
        plt.close(fig_v)

    return {
        "pressure_time_series": str(pressure_png),
        "velocity_time_series": str(velocity_png),
        "pressure_created": pressure_png.exists(),
        "velocity_created": velocity_png.exists(),
    }


def _build_simulation_metadata(inp_path: str, scenario: str) -> dict:
    """Construit les métadonnées de simulation pour les rapports."""
    try:
        # Valeurs par défaut
        pattern_id = "BASE"
        time_variation = "24h"
        
        # Mapper le scénario vers les IDs appropriés
        scenario_upper = scenario.upper() if scenario else "BASE"
        
        from core.epanet_patterns import (
            get_available_patterns,
            get_available_scenarios,
            get_time_variations,
            get_default_time_variation,
            build_simulation_metadata as _build_meta,
        )
        
        # Vérifier si le scénario existe
        scenarios = get_available_scenarios()
        if scenario_upper in scenarios:
            scenario_id = scenario_upper
        else:
            scenario_id = "BASE"
        
        # Construire les métadonnées complètes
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
    config = dict(config_overrides or {}) if config_overrides else {}
    final_analysis = dict(desktop_result.get("final_analysis", {}) or {})
    pressure_diag = dict(desktop_result.get("pressure_diag", {}) or {})
    energy_diag = dict(desktop_result.get("energy_diag", {}) or {})
    kpis = dict(desktop_result.get("kpis", {}) or {})
    service = dict(kpis.get("service", {}) or {})
    hydraulique = dict(kpis.get("hydraulique", {}) or {})
    vitesse_risque = dict(kpis.get("vitesse_risque", {}) or {})
    crossing = dict(desktop_result.get("crossing_analysis", {}) or {})
    decision_readiness = dict(desktop_result.get("decision_data_readiness", {}) or {})
    decision_contradictions = dict(desktop_result.get("decision_contradictions", {}) or {})
    decision_confidence = dict(desktop_result.get("decision_confidence", {}) or {})
    traceable_actions = list(desktop_result.get("traceable_actions", []) or [])
    actions_by_horizon = dict(desktop_result.get("actions_by_horizon", {}) or {})
    pumping_context = dict(desktop_result.get("pumping_context", {}) or {})
    params_used = dict(desktop_result.get("params_used", {}) or {})
    inlet_flow_context = dict(pumping_context.get("inlet_flow_context", {}) or {})
    inlet_bounds = dict((inlet_flow_context.get("bounds", {}) or {}).get("global", {}) or {})

    overall = str(service.get("verdict_global", desktop_result.get("verdict", "INCONNU"))).upper()
    if overall == "NON_OK":
        overall = "ALERTE"
    
    print(f"[DEBUG] _build_web_payload: calling _safe_epanet_snapshot at {time.time()-t0:.2f}s")
    sim_snapshot = _safe_epanet_snapshot(inp_path, existing_sim_result=desktop_result)
    print(f"[DEBUG] _build_web_payload: snapshot done at {time.time()-t0:.2f}s")
    
    print(f"[DEBUG] _build_web_payload: calling build_curve_robustness_metrics at {time.time()-t0:.2f}s")
    curve_robustness = build_curve_robustness_metrics(sim_snapshot)
    print(f"[DEBUG] _build_web_payload: curve_robustness done at {time.time()-t0:.2f}s")
    
    print(f"[DEBUG] _build_web_payload: calling build_decision_confidence at {time.time()-t0:.2f}s")
    decision_confidence = build_decision_confidence(
        readiness=decision_readiness,
        contradiction_summary=decision_contradictions,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        curve_robustness=curve_robustness,
    )
    print(f"[DEBUG] _build_web_payload: decision_confidence done at {time.time()-t0:.2f}s")
    pressure_stats = sim_snapshot.get("node_pressure_stats", {}) or {}
    velocity_stats = sim_snapshot.get("node_velocity_stats", {}) or {}
    pressure_fallback = _compute_stats(sim_snapshot.get("pressures", []))
    velocity_fallback = _compute_stats(sim_snapshot.get("velocities", []))

    def _as_float(v, default=0.0):
        try:
            return float(v)
        except Exception:
            return float(default)

    def _is_pressure_non_conform(item):
        if not isinstance(item, dict):
            return False
        under_count = _as_float(item.get("under_count", 0.0), 0.0)
        over_count = _as_float(item.get("over_count", 0.0), 0.0)
        rate_pct = _as_float(item.get("rate_pct", 0.0), 0.0)
        return (under_count > 0.0) or (over_count > 0.0) or (rate_pct > 0.0)

    def _is_velocity_non_conform(item):
        if not isinstance(item, dict):
            return False
        low_count = _as_float(item.get("low_count", 0.0), 0.0)
        high_count = _as_float(item.get("high_count", 0.0), 0.0)
        rate_pct = _as_float(item.get("rate_pct", 0.0), 0.0)
        return (low_count > 0.0) or (high_count > 0.0) or (rate_pct > 0.0)

    node_non_conf_raw = list(final_analysis.get("node_non_conformity", []) or [])
    vel_non_conf_raw = list(final_analysis.get("node_velocity_non_conformity", []) or [])
    node_non_conf = [item for item in node_non_conf_raw if _is_pressure_non_conform(item)]
    vel_non_conf = [item for item in vel_non_conf_raw if _is_velocity_non_conform(item)]
    under_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("under_count", 0.0), 0.0) > 0.0])
    over_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("over_count", 0.0), 0.0) > 0.0])
    pressure_non_conform_nodes = len(node_non_conf)
    critical_pressure_values = {}
    for row in list(final_analysis.get("under", []) or []):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
    for row in list(final_analysis.get("over", []) or []):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
    
    # Classification améliorée : critique si sous-pression > 10% des nœuds
    total_nodes = len(pressure_stats) if pressure_stats else under_pressure_nodes
    under_pressure_ratio = under_pressure_nodes / max(total_nodes, 1)
    
    # Seuil critique : > 10% des nœuds en sous-pression OU > 50 nœuds sous-pression
    is_pressure_critical = under_pressure_ratio > 0.10 or under_pressure_nodes > 50
    
    persistent_under_nodes = int(hydraulique.get("persistent_under_nodes_count", 0) or 0)
    critical_issues = max(under_pressure_nodes, persistent_under_nodes) if is_pressure_critical else persistent_under_nodes
    warnings_count = max(len(vel_non_conf), over_pressure_nodes)

    # Statuts hydrauliques séparés, puis verdict global par sévérité max
    total_nodes = max(len(pressure_stats) if pressure_stats else len(node_non_conf), 1)
    velocity_non_conform_nodes = len(vel_non_conf)
    velocity_non_conform_ratio = velocity_non_conform_nodes / total_nodes

    if critical_issues > 0:
        pressure_status = "CRITIQUE"
    elif over_pressure_nodes > 0:
        pressure_status = "ALERTE"
    else:
        pressure_status = "OK"

    if velocity_non_conform_ratio > 0.25 or velocity_non_conform_nodes > 150:
        velocity_status = "CRITIQUE"
    elif velocity_non_conform_nodes > 0:
        velocity_status = "ALERTE"
    else:
        velocity_status = "OK"

    severity = {"OK": 0, "ALERTE": 1, "CRITIQUE": 2}
    reverse_severity = {0: "OK", 1: "ALERTE", 2: "CRITIQUE"}
    overall = reverse_severity.get(
        max(
            severity.get(str(overall).upper(), 0),
            severity.get(pressure_status, 0),
            severity.get(velocity_status, 0),
        ),
        "INCONNU",
    )
    performance_nodes = []
    for item in node_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = pressure_stats.get(node_id, pressure_fallback)
        p_critical = critical_pressure_values.get(node_id)
        pressure_min = stats.get("min", 0.0)
        pressure_max = stats.get("max", 0.0)
        pressure_avg = stats.get("avg", 0.0)
        if p_critical is not None:
            p_crit = float(p_critical)
            under_count = float(item.get("under_count", 0) or 0.0)
            over_count = float(item.get("over_count", 0) or 0.0)
            if under_count > 0 and p_crit < pressure_min:
                pressure_min = p_crit
            if over_count > 0 and p_crit > pressure_max:
                pressure_max = p_crit
        steps = float(item.get("steps") or item.get("steps_total") or 0.0)
        under_count = float(item.get("under_count", 0) or 0.0)
        over_count = float(item.get("over_count", 0) or 0.0)
        if steps:
            under_pct = (under_count / steps) * 100.0
            over_pct = (over_count / steps) * 100.0
        else:
            under_pct = float(item.get("rate_pct", 0.0) or 0.0)
            over_pct = 0.0
        performance_nodes.append(
            {
                "node": node_id,
                "pressure_under_pct": under_pct,
                "pressure_over_pct": over_pct,
                "pressure_min": pressure_min,
                "pressure_max": pressure_max,
                "pressure_avg": pressure_avg,
                "pressure_steps": steps,
            }
        )

    velocity_nodes = []
    for item in vel_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = velocity_stats.get(node_id, velocity_fallback)
        steps = float(item.get("steps") or item.get("steps_total") or 0.0)
        low_count = float(item.get("low_count", 0) or 0.0)
        high_count = float(item.get("high_count", 0) or 0.0)
        if steps:
            low_pct = (low_count / steps) * 100.0
            high_pct = (high_count / steps) * 100.0
        else:
            low_pct = 0.0
            high_pct = 0.0
        velocity_nodes.append(
            {
                "node": node_id,
                "avg_velocity": stats.get("avg", 0.0),
                "min_velocity": stats.get("min", 0.0),
                "max_velocity": stats.get("max", 0.0),
                "low_count": int(low_count),
                "high_count": int(high_count),
                "low_pct": low_pct,
                "high_pct": high_pct,
                "velocity_steps": steps,
            }
        )

    conference = dict(desktop_result.get("agent_conference", {}) or {})
    technical_actions = list(desktop_result.get("agent_actions_technique", []) or [])
    operations_actions = list(desktop_result.get("agent_actions_exploitation", []) or [])
    variants = list(desktop_result.get("future_variants", []) or [])

    recommendations = []
    for action in traceable_actions[:10]:
        recommendations.append(
            {
                "type": str(action.get("type", "multi_agents")),
                "priority": "high" if action.get("horizon") == "immediat_0_24h" else "medium",
                "title": "Action traçable",
                "description": str(action.get("action", "")),
                "actions": [str(action.get("expected_impact", ""))],
                "traceability": {
                    "agent": action.get("agent_source", "Coordinateur"),
                    "horizon": action.get("horizon", "court_terme_1_7j"),
                    "trigger_threshold": action.get("trigger_threshold", "N/A"),
                    "evidence": list(action.get("evidence", []) or []),
                },
            }
        )
    if not recommendations:
        for action in technical_actions[:5]:
            recommendations.append(
                {
                    "type": "technique",
                    "priority": "high",
                    "title": "Action technique",
                    "description": str(action),
                    "actions": [str(action)],
                }
            )
        for action in operations_actions[:5]:
            recommendations.append(
                {
                    "type": "exploitation",
                    "priority": "medium",
                    "title": "Consigne exploitation",
                    "description": str(action),
                    "actions": [str(action)],
                }
            )

    crossing_payload = {}
    if crossing:
        # Utiliser directement temporal_spatial_crossing si disponible
        tsc = crossing.get("temporal_spatial_crossing", {})
        if tsc:
            crossing_results = list(tsc.get("crossing_results", []) or [])
            critical_segments = int(tsc.get("critical_segments", 0) or 0)
            localized = 0
            for row in crossing_results:
                if not isinstance(row, dict):
                    continue
                segment_id = str(row.get("segment_id", row.get("segment", row.get("target", ""))) or "").strip().upper()
                if segment_id and segment_id not in {"GLOBAL", "N/A", "NA", "NONE"}:
                    localized += 1
            if critical_segments <= 0 and crossing_results:
                critical_segments = localized if localized > 0 else 1
            crossing_payload = {
                "temporal_spatial_crossing": {
                    "critical_hours": tsc.get("critical_hours", 0),
                    "critical_segments": critical_segments,
                    "critical_segments_localized": localized,
                    "has_only_global_crossings": bool(crossing_results) and (localized == 0),
                    "crossing_results": crossing_results,
                }
            }
        else:
            # Fallback ancien format
            crossing_payload = {
                "temporal_spatial_crossing": {
                    "critical_hours": len(list(crossing.get("critical_hours", []) or [])),
                    "critical_segments": len(list((crossing.get("crossing_data", {}) or {}).get("critical_branches", []) or [])),
                    "crossing_results": list((crossing.get("crossing_data", {}) or {}).get("critical_branches", []) or []),
                }
            }

    print(f"[DEBUG] _build_web_payload: crossing processing done at {time.time()-t0:.2f}s")

    project_dir = Path("projects") / project_id
    cartes_dir = project_dir / "outputs" / "cartes"
    ensemble_png = cartes_dir / f"branches_critiques_{project_id}_ensemble.png"
    
    # Skip heavy map generation if generate_on_demand=True
    if not generate_on_demand:
        print(f"[DEBUG] _build_web_payload: calling create_critical_profiles_map at {time.time()-t0:.2f}s")
        try:
            create_critical_profiles_map(
                project_path=project_dir,
                output_dir=cartes_dir,
                top_per_zone=5,
                scenario_name=str(scenario or "").upper() or None,
            )
        except Exception:
            pass
        print(f"[DEBUG] _build_web_payload: create_critical_profiles_map done at {time.time()-t0:.2f}s")
    else:
        print(f"[DEBUG] _build_web_payload: skipping create_critical_profiles_map (generate_on_demand=True)")

    print(f"[DEBUG] _build_web_payload: globbing source maps at {time.time()-t0:.2f}s")
    source_map_entries = []
    for source_png in sorted(cartes_dir.glob(f"branches_critiques_{project_id}_source_*.png")):
        source_suffix = source_png.stem.replace(f"branches_critiques_{project_id}_source_", "")
        source_map_entries.append(
            {
                "source": source_suffix,
                "label": f"Source {source_suffix.replace('_', ' ')}",
                "url": _to_web_path(source_png.as_posix()),
            }
        )
    print(f"[DEBUG] _build_web_payload: glob done at {time.time()-t0:.2f}s")
    ensemble_web = _to_web_path(ensemble_png.as_posix()) if ensemble_png.exists() else ""
    branches_web = _to_web_path(desktop_result.get("map_branches", ""))
    if not ensemble_web:
        ensemble_web = branches_web

    payload = {
        "project_info": {
            "name": project_id,
            "inp_path": inp_path,
            "mode": "web_aligned_desktop",
            "timestamp": now_iso,
            "scenario": scenario,
            "inp_mtime": os.path.getmtime(inp_path) if inp_path and os.path.exists(inp_path) else None,
        },
        "params_used": params_used,
        "workflow": {
            "status": "completed",
            "engine": "core.simulation_pipeline.execute_simulation",
            "multi_agents": True,
            "readiness_gate": {
                "status": decision_readiness.get("status", "indicatif_uniquement"),
                "missing_inputs": list(decision_readiness.get("missing_inputs", []) or []),
                "can_run": decision_readiness.get("status") != "indicatif_uniquement",
            },
        },
        "summary": {
            "overall_status": overall,
            "pressure_status": pressure_status,
            "velocity_status": velocity_status,
            "critical_issues": critical_issues,
            "warnings": warnings_count,
            "nodes_total": len(pressure_stats) if pressure_stats else len(node_non_conf),
            "nodes_non_conform": under_pressure_nodes,
            "nodes_over_pressure": over_pressure_nodes,
            "nodes_pressure_non_conform_total": pressure_non_conform_nodes,
            "links_non_conform": len(vel_non_conf),
            "worst_node": str(final_analysis.get("min_node") or (performance_nodes[0].get("node", "N/A") if performance_nodes else "N/A")),
            "worst_pressure": round(float(final_analysis.get("min_p", performance_nodes[0].get("pressure_min", 0) if performance_nodes else 0) or 0), 2),
            "worst_pressure_under_pct": round(performance_nodes[0].get("pressure_under_pct", 0), 1) if performance_nodes else 0,
            "pressure_min": round(float(final_analysis.get("min_p", min([p.get("pressure_min", float('inf')) for p in performance_nodes]) if performance_nodes else 0) or 0), 2),
            "pressure_max": round(float(final_analysis.get("max_p", max([p.get("pressure_max", 0) for p in performance_nodes]) if performance_nodes else 0) or 0), 2),
            "pumping_mode": pumping_context.get("mode", "inconnu"),
            "pumping_missing_inputs": list(pumping_context.get("missing_inputs", []) or []),
            "inlet_demand_multiplier": params_used.get("inlet_demand_multiplier", 1.0),
            "inlet_flow_bounds_min_m3_h": inlet_bounds.get("min_m3_h"),
            "inlet_flow_bounds_max_m3_h": inlet_bounds.get("max_m3_h"),
            "inlet_flow_values_used": inlet_flow_context.get("used_count", 0),
            "inlet_flow_values_valid": inlet_flow_context.get("valid_count", 0),
            "inlet_flow_values_rejected": inlet_flow_context.get("rejected_out_of_bounds", 0),
        },
        "simulation_metadata": _build_simulation_metadata(inp_path, scenario),
        "simulation": {
            "pressures": [p.get("pressure_avg", 0) for p in performance_nodes] if performance_nodes else [],
            "velocities": [v.get("avg_velocity", 0) for v in velocity_nodes] if velocity_nodes else [],
        },
        "analysis": {
            "performance": {"nodes": performance_nodes},
            "velocity": velocity_nodes,
            "crossing": crossing_payload,
        },
        "agents": {
            "pressure": {
                "status": "ALERTE" if pressure_diag.get("recurrence") else "OK",
                "critical_nodes": critical_issues,
                "analysis": str((conference.get("coordinator_decision") or "")).strip(),
            },
            "energy": {
                "status": "ALERTE" if energy_diag.get("recurrence") else "OK",
                "analysis": "Oscillation détectée" if energy_diag.get("oscillation") else "Pilotage stable",
            },
            "hydraulic": {
                "status": "ALERTE" if bool(crossing_payload.get("temporal_spatial_crossing", {}).get("crossing_results")) else "OK",
                "analysis": str((desktop_result.get("crossing_analysis", {}) or {}).get("summary", "") or "Analyse hydraulique croisée disponible"),
            },
        },
        "variants": {
            "variants": variants,
            "selected": ((kpis.get("comparatif_futur", {}) or {}).get("selected_variant")),
            "coordinator": desktop_result.get("coordinator", {}),
        },
        "kpis": kpis,
        "kpi": kpis,
        "recommendations": recommendations,
        "decision_intelligence": {
            "confidence": decision_confidence,
            "contradictions": decision_contradictions,
            "curve_robustness": curve_robustness,
            "traceable_actions": traceable_actions,
            "actions_by_horizon": actions_by_horizon,
            "decision_audit_log": desktop_result.get("decision_audit_log", "N/A"),
            "critical_paths_analysis": desktop_result.get("critical_paths_analysis"),
        },
        "visualizations": {
            "pressure_chart": {
                "nodes": [x.get("node", "N/A") for x in performance_nodes[:20]],
                "pressures": [x.get("pressure_under_pct", 0.0) for x in performance_nodes[:20]],
                "thresholds": [0.0, 100.0],
            },
            "velocity_chart": {
                "nodes": [x.get("node", "N/A") for x in velocity_nodes[:20]],
                "velocities": [x.get("high_count", 0) for x in velocity_nodes[:20]],
                "thresholds": [0, 1],
            },
        },
        "outputs": {
            "maps": {
                "current": desktop_result.get("map_current", "N/A"),
                "future": desktop_result.get("map_future", "N/A"),
                "branches": desktop_result.get("map_branches", "N/A"),
            },
            "curves_dir": desktop_result.get("curves_dir", "N/A"),
            "decision_report": desktop_result.get("decision_report", "N/A"),
            "tech_log": desktop_result.get("tech_log", "N/A"),
            "exploit_log": desktop_result.get("exploit_log", "N/A"),
            "synthesis_report": desktop_result.get("synthesis_report", "N/A"),
            "audit_report": desktop_result.get("audit_report", "N/A"),
            "decision_audit_log": desktop_result.get("decision_audit_log", "N/A"),
        },
        "simulation": sim_snapshot,
        "desktop_result": desktop_result,
        "workflow_auto": {
            "enabled": False,
            "maps": {
                "future_map": _to_web_path(desktop_result.get("map_future", "")),
                "critical_branches_map": branches_web,
                "critical_branches_map_ensemble": ensemble_web,
                "critical_branches_source_maps": source_map_entries,
                "selected_visual_map": _to_web_path(desktop_result.get("map_future", "")) or ensemble_web,
            },
        },
    }

    generated_curves = _generate_time_series_curves(project_id, sim_snapshot)
    payload["outputs"]["generated_time_series_curves"] = generated_curves

    # Skip heatmap if generate_on_demand=True
    if not generate_on_demand:
        print(f"[DEBUG] _build_web_payload: calling generate_pressure_heatmap at {time.time()-t0:.2f}s")
        try:
            from web_core.performance_curves_web import generate_pressure_heatmap
            heatmap_result = generate_pressure_heatmap(sim_snapshot, str(Path("projects") / project_id))
            payload["outputs"]["pressure_heatmap"] = heatmap_result
        except Exception as e:
            payload["outputs"]["pressure_heatmap"] = {"heatmap": "error", "error": str(e)}
        print(f"[DEBUG] _build_web_payload: heatmap done at {time.time()-t0:.2f}s")
    else:
        print(f"[DEBUG] _build_web_payload: skipping heatmap (generate_on_demand=True)")

    # ---------------------------------------------------------------------------
    # Export données brutes CSV (data_csv/) — reproductibles sous Excel
    # ---------------------------------------------------------------------------
    # Skip CSV export if generate_on_demand=True
    if not generate_on_demand:
        from core.csv_curve_exporter import export_all_curves_from_simulation
        _crossing_results = []
        _tsc = (desktop_result.get("crossing_analysis") or {}).get("temporal_spatial_crossing") or {}
        if _tsc:
            _crossing_results = list(_tsc.get("crossing_results") or [])
        _scenario_name = str(scenario or "sim")
        _p_min = float((config_overrides or {}).get("seuil", (config_overrides or {}).get("pressureMin", 20.0)) or 20.0)
        _p_max = float((config_overrides or {}).get("seuil_max", (config_overrides or {}).get("pressureMax", 70.0)) or 70.0)
        _v_min = float((config_overrides or {}).get("velocityMin", 0.3) or 0.3)
        _v_max = float((config_overrides or {}).get("velocityMax", 2.0) or 2.0)
        
        _extra_profiles = []
        _courbes_dir = Path("projects") / project_id / "outputs" / "courbes" / "pression_vitesse"
        if _courbes_dir.exists():
            _profile_csvs = [
                _courbes_dir / "profils_chute_pression_ensemble.csv",
                _courbes_dir / "profils_chute_pression_source_wNode_1.csv",
                _courbes_dir / "profils_chute_pression_source_wNode_7.csv",
            ]
            for _csv_path in _profile_csvs:
                if _csv_path.exists():
                    try:
                        import csv
                        with _csv_path.open("r", encoding="utf-8") as _f:
                            _reader = csv.DictReader(_f)
                            _rows = []
                            for _row in _reader:
                                _rows.append({
                                    "noeud": _row.get("noeud", ""),
                                    "segment": _row.get("segment", ""),
                                    "distance_km": float(_row.get("distance_km", 0)),
                                    "pression_m": float(_row.get("pression_m", 0)),
                                    "chute_pression_m": float(_row.get("chute_pression_m", 0)),
                                })
                            if _rows:
                                _source = _csv_path.stem.replace("profils_chute_pression_", "").replace("source_", "source_")
                                _extra_profiles.append({
                                    "source": _csv_path.stem.split("_")[-1] if "source_" in _csv_path.stem else "ensemble",
                                    "target": _rows[-1].get("noeud", "") if _rows else "",
                                    "rows": _rows,
                                })
                    except Exception as _profile_err:
                        print(f"[DEBUG] Erreur lecture profil {_csv_path.name}: {_profile_err}")
        
        try:
            _csv_files = export_all_curves_from_simulation(
                project_path=str(Path("projects") / project_id),
                sim_snapshot=sim_snapshot,
                scenario=_scenario_name,
                pressure_min=_p_min,
                pressure_max=_p_max,
                velocity_min=_v_min,
                velocity_max=_v_max,
                crossing_results=_crossing_results if _crossing_results else None,
                extra_profiles=_extra_profiles if _extra_profiles else None,
            )
            payload["outputs"]["data_csv"] = {
                "folder": f"projects/{project_id}/data_csv",
                "files": _csv_files,
                "count": sum(1 for k in _csv_files if not k.endswith("_error")),
            }
            print(f"[DEBUG] _build_web_payload: CSV export done at {time.time()-t0:.2f}s")
        except Exception as _csv_err:
            payload["outputs"]["data_csv"] = {"error": str(_csv_err)}

    if generate_on_demand:
        print(f"[DEBUG] _build_web_payload: skipping CSV export (generate_on_demand=True)")
        payload["outputs"]["data_csv"] = {"skipped": True}

    print(f"[DEBUG] _build_web_payload: ALL DONE at {time.time()-t0:.2f}s")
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
        
        if generate_on_demand:
            update_progress(15, "Exécution de la simulation EPANET...")
        else:
            update_progress(15, "Exécution de la simulation EPANET et génération des outputs...")
        
        args = _build_args(self.project_id, self.inp_path, scenario, config_overrides)
        if not getattr(args, "skip_db_write", False):
            try:
                from core.database import get_db_engine
                engine = get_db_engine()
                if engine is None:
                    setattr(args, "skip_db_write", True)
                else:
                    try:
                        engine.dispose()
                    except Exception:
                        pass
            except Exception:
                setattr(args, "skip_db_write", True)
        setattr(
            args,
            "use_document_daily_inputs",
            bool((dict(config_overrides or {})).get("use_document_daily_inputs", False)),
        )
        
        def sim_progress_callback(progress_pct, message):
            """Callback pour la progression de la simulation."""
            # Filter out heavy output generation messages from core simulation
            filtered_messages = [
                "Génération des courbes de performance",
                "Génération de la carte du réseau",
                "Analyse des chemins hydrauliques",
                "Génération du rapport d'audit",
                "Écriture des fichiers de sortie",
                "Extraction des séries temporelles",
                "Analyse des nœuds",
                "Analyse des liens",
            ]
            if any(msg in message for msg in filtered_messages):
                return  # Skip these messages
            
            # Filter out iteration messages that come during crossing analysis (not the main rounds)
            # The main iterations are 20-45%, crossing analysis uses similar messages
            if ("Round" in message or "Itération" in message or "Iteration" in message) and progress_pct > 45:
                return
            
            # Mapping 0-100 from core simulation to 0-100 for web (no 35+ offset, just pass through)
            # Core progress: 5-20 (network load), 20-45 (rounds), 45-100 (indicators + outputs)
            # We map this to 0-100 by removing the 35+ offset that was incorrectly applied
            if progress_pct <= 20:
                progress = int(progress_pct * 1.0)  # 0-20%
            elif progress_pct <= 45:
                progress = int(20 + ((progress_pct - 20) / 25) * 30)  # 20-50%
            else:
                progress = int(50 + ((progress_pct - 45) / 55) * 50)  # 50-100%
            
            # Clamp to 0-100
            progress = max(0, min(100, progress))
            update_progress(progress, message)
        
        desktop_result = execute_simulation(args, progress_cb=sim_progress_callback)
        
        # Mise à jour progression: Post-traitement
        update_progress(55, "Post-traitement des résultats...")
        
        import time
        t0 = time.time()
        
        config_for_payload = dict(config_overrides or {}) if config_overrides else {}
        print(f"[DEBUG] _build_web_payload starts at {time.time()-t0:.2f}s")
        payload = _build_web_payload(self.project_id, self.inp_path, scenario, desktop_result, config_for_payload, generate_on_demand)
        print(f"[DEBUG] _build_web_payload done at {time.time()-t0:.2f}s")

        self.project_path.mkdir(parents=True, exist_ok=True)
        
        output_dir = self.project_path / "outputs"
        output_dir.mkdir(parents=True, exist_ok=True)
        base_output_dir = str(output_dir)
        sim_snapshot = payload.get("simulation", {})
        
        # Ajouter inp_path à config_overrides pour les graphiques chemins critiques
        config_with_inp = dict(config_overrides or {})
        config_with_inp["inp_path"] = str(self.inp_path)
        
        # Ajouter critical_paths_analysis à sim_snapshot pour high_res_output
        sim_snapshot["critical_paths_analysis"] = desktop_result.get("critical_paths_analysis", {})
        print(f"[DEBUG] post-process setup done at {time.time()-t0:.2f}s")
        
        # Générer les outputs uniquement si pas en mode "on-demand"
        if not generate_on_demand:
            # Mise à jour progression: Graphiques haute résolution
            if is_high_res_enabled(config_overrides):
                update_progress(60, "Génération des graphiques haute résolution...")
                try:
                    high_res_results = generate_high_res_outputs(
                        project_id=self.project_id,
                        sim_snapshot=sim_snapshot,
                        base_output_dir=base_output_dir,
                        config_overrides=config_with_inp,
                    )
                    payload["outputs"]["high_res_output"] = high_res_results
                except Exception as e:
                    pass
            else:
                update_progress(60, "Graphiques haute résolution désactivés.")
            # Mise à jour progression: Rapports et graphiques
            if getattr(args, "skip_pdf_reports", False):
                update_progress(70, "Rapports et graphiques désactivés.")
            else:
                update_progress(70, "Génération des rapports et profils graphiques...")
            
            # Générer les profils de chute de pression critiques
            try:
                from scripts.generate_pdf_reports import process_project_outputs
                pdf_results = process_project_outputs(
                    self.project_path,
                    skip_profiles=getattr(args, "skip_pressure_profiles", False),
                )
                payload["outputs"]["pdf_reports"] = pdf_results
            except Exception as e:
                pass

        # Générer les outputs uniquement si pas en mode "on-demand"
        if not generate_on_demand:
            # Mise à jour progression: Cartes de pression
            update_progress(80, "Génération des cartes de pression...")

            # Sauvegarde de secours au cas où un payload partiel écraserait les résultats complets
            payload_guard = payload

            # Générer les cartes de profils de chute de pression (UNIQUEMENT carte 1/2 pour l'instant)
            try:
                from core.pressure_map_overlay import export_pressure_drop_map
                
                output_dir_maps = self.project_path / "outputs" / "cartes"
                output_dir_maps.mkdir(parents=True, exist_ok=True)
                
                courbes_dir = self.project_path / "outputs" / "courbes" / "pression_vitesse"
                total_sources = 0
                
                if courbes_dir.exists():
                    sources_data = {}
                    for csv_file in courbes_dir.glob("profils_chute_pression_source_*.csv"):
                        source_name = csv_file.stem.replace("profils_chute_pression_source_", "")
                        terminals, target_choice, profile_points = _load_profile_data(csv_file, source_name)
                        if terminals:
                            sources_data[source_name] = {
                                "terminals": terminals[:10],
                                "target_choice": target_choice,
                            }
                            total_sources += 1
                    
                    for idx, (source_id, source_payload) in enumerate(sources_data.items()):
                        terminals = source_payload.get("terminals", [])
                        if not terminals:
                            continue
                        
                        try:
                            map_path1 = output_dir_maps / f"carte_profils_chute_pression_{source_id}.png"
                            export_pressure_drop_map(
                                inp_path=str(self.inp_path),
                                source_node=source_id,
                                target_nodes=terminals,
                                output_path=str(map_path1),
                                pressure_min=config_overrides.get('seuil', 20.0) if config_overrides else 20.0,
                                pressure_max=config_overrides.get('seuil_max', 70.0) if config_overrides else 70.0,
                                scenario_name=scenario,
                                add_title=False,
                            )
                        except Exception as ex:
                            pass
                        
                        try:
                            ordered_path = [source_id] + terminals[:15]
                            map_path2 = output_dir_maps / f"carte_comparatif_pression_distance_{source_id}.png"
                            export_pressure_distance_map(
                                inp_path=str(self.inp_path),
                                path_nodes=ordered_path,
                                output_path=str(map_path2),
                                pressure_min=config_overrides.get('seuil', 20.0) if config_overrides else 20.0,
                                pressure_max=config_overrides.get('seuil_max', 70.0) if config_overrides else 70.0,
                                scenario_name=scenario,
                                add_title=False,
                            )
                        except Exception as ex:
                            pass
                        
                        card_progress = 80
                        if total_sources > 1:
                            card_progress = 80 + int((idx + 1) / total_sources * 10)
                        update_progress(card_progress, f"Carte profils pour {source_id}")
                        
                        update_progress(85, "Finalisation en cours...")
                        
            except Exception as e:
                pass

            # Générer graphique de croisement temporel-spatial (s'il n'y a pas d'erreur critique)
            try:
                from core.crossing_visualization import generate_temporal_spatial_crossing_chart
                
                crossing_data = desktop_result.get("crossing_analysis", {})
                ts_crossing = crossing_data.get("temporal_spatial_crossing", {}) if crossing_data else {}
                
                if ts_crossing and ts_crossing.get("crossing_results"):
                    output_dir_courbes = self.project_path / "outputs" / "courbes" / "pression_vitesse"
                    output_dir_courbes.mkdir(parents=True, exist_ok=True)
                    
                    crossing_chart_path = output_dir_courbes / "croisement_temporel_spatial.png"
                    result = generate_temporal_spatial_crossing_chart(
                        ts_crossing,
                        str(crossing_chart_path)
                    )
            except Exception as e:
                pass

        # Mise à jour progression: Finalisation
        update_progress(90, "Finalisation des résultats...")
        
        results_path = self.project_path / "results.json"
        if not (isinstance(payload, dict) and payload.get("summary") and payload.get("project_info")):
            # Éviter d'écraser des résultats complets avec un payload partiel
            partial_path = self.project_path / "results_partial.json"
            with partial_path.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            print("  [WARNING] Payload incomplet détecté: écriture dans results_partial.json (results.json conservé).")
        else:
            with results_path.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        
        update_progress(100, "Simulation terminée avec succès!")
        
        return payload


def run_web_simulation(project_id, inp_path, scenario="normal", config_overrides=None):
    pipeline = WebSimulationPipeline(project_id, inp_path)
    return pipeline.run_web_simulation(scenario=scenario, config_overrides=config_overrides)

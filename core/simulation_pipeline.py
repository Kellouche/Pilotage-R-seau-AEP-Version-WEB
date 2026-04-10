"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 07/04/2026
Date de modification : 10/04/2026
Descriptif        : Pipeline principal d'exécution des simulations hydrauliques et analyses multi-agents.
"""

from __future__ import annotations
from datetime import datetime
from pathlib import Path
import json
import time
import re

from agents.agent_energie import diagnostiquer_persistance_energie
from agents.agent_hydraulicien import propose_hydraulic_variants
from agents.agent_pression import diagnostiquer_persistance_pression
from core.cli_output import print_configuration, print_decision, print_element_listing, print_rounds_journal
from core.agent_conference import build_agent_conference, enrich_conference_with_graphs
from core.epanet_interface import charger_reseau
from core.future_network import build_future_inp
from core.hydraulic_audit import run_hydraulic_audit, write_hydraulic_audit_report
from core.network_inventory import asset_summary, list_elements_lines, resolve_ids
from core.decision_readiness import evaluate_data_readiness
from core.decision_intelligence import build_decision_confidence, build_traceable_actions, detect_agent_contradictions, write_decision_audit_log
from core.network_map import export_non_conformity_map, export_recommended_map
from core.orchestrator import run_dialogue, select_best_round
from core.performance_curves import export_pressure_velocity_curves
from core.pressure_map_overlay import export_pressure_drop_map, export_pressure_distance_map
from core.reporting import actions_exploitation, actions_techniques, append_actions_log, append_decision_report, dated_report_path, write_non_conformity_listing_report
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
from core.velocity_hotspots import velocity_hotspots
from core.synthesis_report import generate_synthesis_from_project
from core.critical_crossing import run_critical_crossing_analysis
from core.hydraulic_path_analysis import analyze_critical_hydraulic_paths, format_critical_paths_summary
from core.simulation_utils import (
    _progress, _non_conformity_kpis, _future_variant_path, _load_document_keyword_flags,
    _compute_inlet_flow_context, _compute_hydraulic_demand_multiplier, _build_pumping_context,
    _write_kpis_to_database, _reset_project_outputs, _merge_actions
)

def execute_simulation(args, progress_cb=None):
    """Exécute le cycle complet de simulation : optimisation, analyse d'impact et recommandations multi-agents."""
    scena_n = str(getattr(args, "scenario_name", "") or "").strip() or str(getattr(args, "profile", "") or "").strip() or "non_precise"
    _reset_project_outputs(getattr(args, "project", None))
    _progress(progress_cb, 5, "Initialisation du réseau hydraulique...")
    run_dt = datetime.now()
    t_log, e_log, d_rep, l_rep, a_rep = [dated_report_path(p, run_dt) for p in [args.log_technique, args.log_exploitation, args.rapport_decision, args.rapport_listing_non_conformites, args.rapport_audit_hydraulique]]
    
    wn = charger_reseau(args.inp)
    try:
        assets = asset_summary(wn)
        assets["has_external_pumping"] = bool(_load_document_keyword_flags(getattr(args, "project", None)).get("pompage"))
        assets["inlet_flow_context"] = _compute_inlet_flow_context(getattr(args, "project", None), bool(getattr(args, "use_document_daily_inputs", False)))
        assets["inlet_demand_multiplier"] = _compute_hydraulic_demand_multiplier(wn, getattr(args, "project", None), assets["inlet_flow_context"], bool(getattr(args, "use_document_daily_inputs", False)))
        p_id, n_id, _, _, comps = resolve_ids(wn, args.pump_id, args.node_id)
        if args.list_elements:
            print_element_listing(list_elements_lines(comps))
            return {"network": Path(args.inp).name, "verdict": "LISTE_ELEMENTS", "procedure": False}
    finally: wn.unload()

    if not args.no_console_output: print_configuration(args, p_id, n_id)
    _progress(progress_cb, 20, "Cycle d'optimisation de la pompe...")
    cons_s = float(args.speed_start) if args.mode_pompe == "speed" else (1 if args.etat_start >= 1 else 0)
    rounds = run_dialogue(args.inp, p_id, n_id, args.mode_pompe, args.seuil, args.seuil_max, cons_s, args.speed_min, args.speed_max, args.speed_step, args.max_rounds, args.seuil_vitesse_min, args.seuil_vitesse_max, args.time_step_s, float(assets.get("inlet_demand_multiplier", 1.0)), progress_cb)
    if not args.no_console_output: print_rounds_journal(rounds, args.mode_pompe, n_id, args.console_compact)

    _progress(progress_cb, 45, "Analyse transversale des performances...")
    final = select_best_round(rounds, args.seuil, args.seuil_max)
    f_anal = final["analysis"]
    p_diag = diagnostiquer_persistance_pression(rounds, args.seuil_recurrence_pression)
    e_diag = diagnostiquer_persistance_energie(rounds, args.mode_pompe, args.seuil_recurrence_energie, args.seuil_recurrence_vitesse)
    v_hot = velocity_hotspots(args.inp, p_id, args.mode_pompe, final["consigne"], args.seuil_vitesse_min, args.seuil_vitesse_max, 6, args.time_step_s)
    readi = evaluate_data_readiness(getattr(args, "project", None), args.inp)
    p_ctx = _build_pumping_context(args, assets, readi)

    # Analyse croisée spatio-temporelle
    cross = None; p_dir = getattr(args, "project", None)
    if p_dir:
        has_p = (bool(assets.get("has_pump", False)) and bool(args.pump_id)) or bool(assets.get("has_external_pumping", False))
        cross = run_critical_crossing_analysis(p_dir, args.seuil, args.seuil_max, args.seuil_vitesse_min, args.seuil_vitesse_max, has_p, args.mode_pompe, True, 3.0)
        if not args.skip_courbes and cross and cross.get("temporal_spatial_crossing"):
            from core.crossing_visualization import generate_temporal_spatial_crossing_chart
            out_pv = Path(p_dir) / "outputs" / "courbes" / "pression_vitesse"; out_pv.mkdir(parents=True, exist_ok=True)
            try: generate_temporal_spatial_crossing_chart(cross["temporal_spatial_crossing"], str(out_pv / "croisement_temporel_spatial.png"))
            except: pass

    conf = build_agent_conference(f_anal, p_diag, e_diag, v_hot, args.mode_pompe, assets, comps, args.seuil, args.seuil_max, readi, cross)
    proc_d = bool(p_diag.get("recurrence") or e_diag.get("recurrence"))
    f_act_t = _merge_actions(actions_techniques(f_anal, final["warnings"], args.mode_pompe, p_diag, e_diag, assets), conf.get("technical_actions", []))
    f_act_e = _merge_actions(actions_exploitation(f_anal, final["warnings"], final["consigne"], args.mode_pompe, args.seuil, args.seuil_max), conf.get("operations_actions", []))
    contra = detect_agent_contradictions(f_act_t, f_act_e, conf.get("coordinator_decision", ""))
    t_acts = build_traceable_actions(f_act_t + f_act_e, conf.get("theses", []), "multi_agents")
    acts_h = {"immediat_0_24h": [x for x in t_acts if x.get("horizon")=="immediat_0_24h"], "court_terme_1_7j": [x for x in t_acts if x.get("horizon")=="court_terme_1_7j"], "structurel_plus_7j": [x for x in t_acts if x.get("horizon")=="structurel_plus_7j"]}
    confi = build_decision_confidence(readi, contra, p_diag, e_diag, {"min_points_per_series": int(f_anal.get("steps_valid", 0))})
    
    # Consigne finale textuelle
    cons_f = "N/A"
    if (assets.get("pump_count", 0) or 0) > 0 or bool(assets.get("has_external_pumping")):
        cons_f = "MARCHE" if args.mode_pompe == "onoff" and int(final["consigne"]) >= 1 else ("ARRÊT" if args.mode_pompe == "onoff" else f"{float(final['consigne']):.2f}")
    
    pk_curr, vk_curr = _non_conformity_kpis(f_anal.get("node_non_conformity", [])), _non_conformity_kpis(f_anal.get("node_velocity_non_conformity", []))

    # Simulation des variantes futures
    f_inp, f_fin, f_ana, f_b_acts, f_vars, a_v_ass = None, None, None, [], [], []
    if p_dir:
        f_base = Path(p_dir) / "data"
        try:
            from core.variant_coordinator import collect_all_proposals, build_variants, coordinator_report
            props = collect_all_proposals(f_anal, p_diag, e_diag, assets, p_ctx["has_pump_in_model"] or p_ctx["has_external_pumping"], args.mode_pompe, readi)
            v_defs = build_variants(props, 4)
            a_v_ass.append(coordinator_report(v_defs, props))
        except: v_defs = propose_hydraulic_variants(f_anal, p_diag, assets, args.mode_pompe, readi)[0]
        
        for i, v in enumerate(v_defs, 1):
            _progress(progress_cb, 52+i*2, f"Simulation variante: {v.get('label','V'+str(i))}...")
            v_inp = _future_variant_path(str(f_base / f"{Path(args.inp).stem}_future.inp"), v.get("key", f"v{i}"), ".inp")
            try:
                fb = build_future_inp(args.inp, v_inp, p_id, args.mode_pompe, final["consigne"], p_diag, args.seuil, args.seuil_max, pk_curr["mean_rate"], v.get("key"), f_anal.get("withdrawal_peaks", []), v.get("design", {}))
                v_rds = run_dialogue(v_inp, p_id, n_id, args.mode_pompe, args.seuil, args.seuil_max, fb.get("applied_consigne", final["consigne"]), args.speed_min, args.speed_max, args.speed_step, args.max_rounds, args.seuil_vitesse_min, args.seuil_vitesse_max, args.time_step_s, progress_cb=progress_cb)
                if not v_rds: continue
                v_f = select_best_round(v_rds, args.seuil, args.seuil_max); v_a = v_f.get("analysis", {})
                p_k, v_k = _non_conformity_kpis(v_a.get("node_non_conformity", [])), _non_conformity_kpis(v_a.get("node_velocity_non_conformity", []))
                f_vars.append({"key": v.get("key"), "label": v.get("label"), "inp_path": v_inp, "final": v_f, "analysis": v_a, "actions": list(fb.get("actions", [])), "pressure_kpi": p_k, "velocity_kpi": v_k, "score": 2.0*p_k["mean_rate"]+0.35*v_k["mean_rate"]})
            except: pass
        if f_vars:
            best = min(f_vars, key=lambda x: x["score"]); f_inp, f_fin, f_ana, f_b_acts = best["inp_path"], best["final"], best["analysis"], best["actions"]
            for v in f_vars:
                gp, gv = pk_curr["mean_rate"]-v["pressure_kpi"]["mean_rate"], vk_curr["mean_rate"]-v["velocity_kpi"]["mean_rate"]
                a_v_ass.append(f"Variant {v['label']}: {'Amélioration' if gp+0.5*gv>0.05 else 'Stabilité/Dégradation'} (P:{gp:+.1f}, V:{gv:+.1f})")
                if v["inp_path"] != f_inp: Path(v["inp_path"]).unlink(missing_ok=True)
            f_act_t = _merge_actions(f_act_t, f_b_acts)

    _progress(progress_cb, 60, "Exportation des cartographies...")
    m_meta = {"datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "scenario": scena_n, "mode_pompe": args.mode_pompe, "consigne": cons_f, "seuil_min": f"{args.seuil:.1f}", "seuil_max": f"{args.seuil_max:.1f}", "seuil_vitesse_min": f"{args.seuil_vitesse_min:.2f}", "seuil_vitesse_max": f"{args.seuil_vitesse_max:.2f}", "steps_valid": f_anal.get("steps_valid"), "steps_total": f_anal.get("steps_total")}
    m_path = export_non_conformity_map(args.inp, f_anal.get("node_non_conformity", []), args.carte_reseau, "Carte actuelle - Non-conformités pression (24h)", m_meta)
    m_f_path = export_recommended_map(f_inp, f_ana.get("node_non_conformity", []), p_diag, assets, conf.get("map_recommendations", []), args.carte_reseau_futur, f"Carte cible - {f_fin.get('label','Variante recommandée')}", m_meta) if f_inp else None

    # Courbes et analyses avancées
    c_sum, c_b_path = None, None; out_d = None
    if not args.skip_courbes:
        _progress(progress_cb, 75, "Génération des graphiques de performance...")
        c_sum = export_pressure_velocity_curves(args.inp, p_id, args.mode_pompe, final["consigne"], scena_n, args.seuil, args.seuil_max, args.seuil_vitesse_min, args.seuil_vitesse_max, args.courbes_dir, args.comparatif_scope, args.time_step_s)
        try:
            p_root = Path(args.inp).resolve().parent.parent; out_d = p_root / "outputs"
            if create_critical_profiles_map(p_root, out_d / "cartes", 5, scena_n): c_b_path = str(out_d / "cartes" / f"branches_critiques_{p_root.name}.png")
        except: pass

    # Chemins hydrauliques
    c_paths = None
    try:
        _progress(progress_cb, 78, "Identification des conduites limitantes...")
        c_nodes = [n if isinstance(n, str) else n.get("node") for n in (p_diag.get("persistent_under_nodes", [])[:10] or [x.get("node") for x in f_anal.get("node_non_conformity", [])][:10])]
        wn_t = charger_reseau(args.inp)
        try: srcs = [str(x) for x in wn_t.getNodeReservoirNameID()]
        finally: wn_t.unload()
        if c_nodes and srcs:
            p_data = cross.get("pressure_data", {}) if cross else {}
            c_paths = analyze_critical_hydraulic_paths(args.inp, p_data.get("pressures", {}), cross.get("head_data", {}).get("heads") if cross else None, c_nodes, srcs, p_data.get("time_hours", []), cross.get("velocity_data", {}).get("velocities") if cross else None, True)
            if c_paths and out_d:
                with (out_d / "rapports" / "chemins_critiques_analyse.txt").open("w", encoding="utf-8") as f: f.write("\n".join(format_critical_paths_summary(c_paths)))
    except: pass

    conf = enrich_conference_with_graphs(conf, f_anal, v_hot, c_sum)
    a_path = write_hydraulic_audit_report(a_rep, run_hydraulic_audit(args.inp, time_step_s=args.time_step_s)) if not args.skip_audit_hydraulique else None

    _progress(progress_cb, 92, "Finalisation des rapports et audit décisionnel...")
    d_aud_p = write_decision_audit_log(p_dir or "", {"timestamp": run_dt.isoformat(), "scenario": scena_n, "confidence": confi, "readiness": readi, "contradictions": contra, "actions_h": acts_h, "traceable": t_acts, "coordinator": conf.get("coordinator_decision", "")})
    append_actions_log(t_log, "Actions Techniques", final["round"], f_anal["verdict"], f_act_t, conf.get("coordinator_decision"), conf.get("transcript", []), scena_n)
    append_actions_log(e_log, "Actions Exploitation", final["round"], f_anal["verdict"], f_act_e, conf.get("coordinator_decision"), conf.get("transcript", []), scena_n)
    
    rep_p = {"profile": getattr(args, "profile", "N/A"), "scenario_name": scena_n, "mode_pompe": args.mode_pompe, "time_step_s": float(args.time_step_s or 0), "seuil": float(args.seuil), "seuil_max": float(args.seuil_max), "seuil_vitesse_min": float(args.seuil_vitesse_min), "seuil_vitesse_max": float(args.seuil_vitesse_max)}
    comp_f = {"pressure": {"current": pk_curr, "future": _non_conformity_kpis((f_ana or {}).get("node_non_conformity", [])), "gain_mean_pct": pk_curr["mean_rate"] - _non_conformity_kpis((f_ana or {}).get("node_non_conformity", [])).get("mean_rate", 0)}, "has_gain": bool(f_ana), "selected_variant": best.get("label") if f_vars else "N/A"} if f_ana else None
    
    append_decision_report(d_rep, {"inp": args.inp, "scenario_name": scena_n, "verdict": f_anal["verdict"], "consigne": cons_f, "node_focus": n_id, "under": format_nodes(f_anal["under"]), "over": format_nodes(f_anal["over"]), "map_current": m_path, "map_future": m_f_path, "compare_future": comp_f, "procedure": proc_d, "transcript": conf.get("transcript", []), "theses": conf.get("theses", []), "actions_t": f_act_t, "actions_e": f_act_e, "confidence": confi, "audit_log": d_aud_p, "params": rep_p})
    if getattr(args, "generer_listing_non_conformites", False): write_non_conformity_listing_report(l_rep, {"inp": args.inp, "node_non_conformity": f_anal.get("node_non_conformity", []), "node_velocity_non_conformity": f_anal.get("node_velocity_non_conformity", []), "params": rep_p}, float(getattr(args, "seuil_listing_non_conformites", 20.0)))

    if not args.no_console_output: print_decision(final, f_anal, cons_f, f_act_t, f_act_e, t_log, e_log, d_rep, m_path, m_f_path, (c_sum or {}).get("output_dir"), audit_report_path=a_path, procedure_declenchee=proc_d, decision_data_readiness=readi, scenario_name=scena_n, compact=args.console_compact)
    
    syn_p = generate_synthesis_from_project(p_dir, run_dt.strftime("%Y-%m-%d")) if p_dir else None
    
    res = {"network": Path(args.inp).name, "scenario_name": scena_n, "verdict": f_anal.get("verdict_global", f_anal["verdict"]), "consigne": cons_f, "procedure": proc_d, "decision_report": d_rep, "tech_log": t_log, "exploit_log": e_log, "synthesis": syn_p, "map_current": m_path, "map_future": m_f_path or "N/A", "audit": a_path or "N/A", "kpis": {"service": {"steps_total": int(f_anal.get("steps_total", 0)), "pressure_conformity_pct": 100.0*(1.0-float(f_anal.get("steps_non_ok", 0))/max(1, float(f_anal.get("steps_valid", 1))))}, "hydraulique": {"worst_p_m": float(f_anal.get("min_p", 0))}, "vitesse": {"non_ok_nodes": len([x for x in f_anal.get("node_velocity_non_conformity", []) if (x.get("non_ok_count",0)>0)])}}, "params": rep_p, "final_analysis": f_anal, "pressure_diag": p_diag, "energy_diag": e_diag}
    
    if not getattr(args, "skip_db_write", False): _write_kpis_to_database(res, args, run_dt)
    _progress(progress_cb, 100, "Simulation achevée."); return res

from datetime import datetime
from pathlib import Path
import json
import csv
import shutil
import pandas as pd

from agents.agent_energie import diagnostiquer_persistance_energie
from agents.agent_hydraulicien import propose_hydraulic_variants
from agents.agent_pression import diagnostiquer_persistance_pression
from core.cli_output import (
    format_nodes,
    print_configuration,
    print_decision,
    print_element_listing,
    print_rounds_journal,
)
from core.agent_conference import build_agent_conference, enrich_conference_with_graphs
from core.epanet_interface import charger_reseau
from core.future_network import build_future_inp
from core.hydraulic_audit import run_hydraulic_audit, write_hydraulic_audit_report
from core.network_inventory import asset_summary, list_elements_lines, resolve_ids
from core.decision_readiness import evaluate_data_readiness
from core.decision_intelligence import (
    build_decision_confidence,
    build_traceable_actions,
    detect_agent_contradictions,
    write_decision_audit_log,
)
from core.network_map import export_non_conformity_map, export_recommended_map
from core.orchestrator import run_dialogue, select_best_round
from core.performance_curves import export_pressure_velocity_curves
from core.pressure_map_overlay import export_pressure_drop_map, export_pressure_distance_map
from core.reporting import (
    actions_exploitation,
    actions_techniques,
    append_actions_log,
    append_decision_report,
    dated_report_path,
    write_non_conformity_listing_report,
)
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
from core.velocity_hotspots import velocity_hotspots
from core.synthesis_report import generate_synthesis_from_project
from core.critical_crossing import run_critical_crossing_analysis
from core.hydraulic_path_analysis import analyze_critical_hydraulic_paths, format_critical_paths_summary


def _progress(progress_cb, pct, msg):
    if progress_cb:
        progress_cb(float(pct), str(msg))


def _non_conformity_kpis(items):
    rows = [x for x in (items or []) if int(x.get("steps", 0) or 0) > 0]
    if not rows:
        return {
            "max_node": "N/A",
            "max_rate": 0.0,
            "min_node": "N/A",
            "min_rate": 0.0,
            "mean_rate": 0.0,
        }
    ranked = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)), reverse=True)
    min_ranked = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)))
    mean_rate = sum(float(x.get("rate_pct", 0.0)) for x in rows) / len(rows)
    return {
        "max_node": str(ranked[0].get("node", "N/A")),
        "max_rate": float(ranked[0].get("rate_pct", 0.0)),
        "min_node": str(min_ranked[0].get("node", "N/A")),
        "min_rate": float(min_ranked[0].get("rate_pct", 0.0)),
        "mean_rate": float(mean_rate),
    }


def _future_variant_path(base_path, variant_key, ext=None):
    p = Path(str(base_path))
    suffix = ext if ext is not None else (p.suffix or "")
    stem = p.stem
    return str(p.with_name(f"{stem}_{variant_key}{suffix}"))


def _load_document_keyword_flags(project_dir):
    try:
        if not project_dir:
            return {}
        latest = Path(project_dir) / "inputs" / "extracted" / "document_insights_latest.json"
        if not latest.exists():
            return {}
        payload = json.loads(latest.read_text(encoding="utf-8"))
        insights = dict(payload.get("insights", {}) or {})
        return dict(insights.get("keyword_flags", {}) or {})
    except Exception:
        return {}


def _safe_float(value, default=None):
    try:
        return float(str(value).strip().replace(",", "."))
    except Exception:
        return default


def _load_inlet_flow_bounds(project_dir):
    default_bounds = {
        "global": {"min_m3_h": 0.0, "max_m3_h": 1e6},
        "by_point_id": {},
        "source": "default",
    }
    try:
        if not project_dir:
            return dict(default_bounds)
        cfg_path = Path(project_dir) / "inputs" / "config" / "business_bounds.json"
        if not cfg_path.exists():
            return dict(default_bounds)
        payload = json.loads(cfg_path.read_text(encoding="utf-8"))
        root = dict(payload.get("inlet_flow_bounds", {}) or {})
        global_bounds = dict(root.get("global", {}) or {})
        by_point = dict(root.get("by_point_id", {}) or {})
        mn = _safe_float(global_bounds.get("min_m3_h"), default=0.0)
        mx = _safe_float(global_bounds.get("max_m3_h"), default=1e6)
        if mn is None:
            mn = 0.0
        if mx is None:
            mx = 1e6
        if mx <= mn:
            mx = mn + 1.0
        return {
            "global": {"min_m3_h": float(mn), "max_m3_h": float(mx)},
            "by_point_id": by_point,
            "source": str(cfg_path),
        }
    except Exception:
        return dict(default_bounds)


def _bounds_for_point(bounds_cfg, point_id):
    out = dict((bounds_cfg or {}).get("global", {}) or {})
    by_point = dict((bounds_cfg or {}).get("by_point_id", {}) or {})
    local = dict(by_point.get(str(point_id or ""), {}) or {})
    if local:
        mn = _safe_float(local.get("min_m3_h"), default=out.get("min_m3_h"))
        mx = _safe_float(local.get("max_m3_h"), default=out.get("max_m3_h"))
        if mn is not None:
            out["min_m3_h"] = float(mn)
        if mx is not None:
            out["max_m3_h"] = float(mx)
    return out


def _compute_inlet_flow_context(project_dir, include_document_sources=False):
    try:
        if not project_dir:
            return {"avg_m3_h": None, "used_count": 0, "valid_count": 0, "rejected_out_of_bounds": 0, "bounds": _load_inlet_flow_bounds(project_dir)}
        flow_path = Path(project_dir) / "inputs" / "daily" / "inlet_flow_timeseries.csv"
        if not flow_path.exists():
            return {"avg_m3_h": None, "used_count": 0, "valid_count": 0, "rejected_out_of_bounds": 0, "bounds": _load_inlet_flow_bounds(project_dir)}
        bounds_cfg = _load_inlet_flow_bounds(project_dir)
        values = []
        valid_count = 0
        rejected = 0
        with flow_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                quality = str((row or {}).get("qualite", "")).strip().lower()
                if quality not in {"ok", "valide", "validé", "admis", "approved"}:
                    continue
                source = str((row or {}).get("source", "")).strip().lower()
                if (not include_document_sources) and source == "document_extraction_auto":
                    continue
                valid_count += 1
                val = _safe_float((row or {}).get("debit_m3_h"), default=None)
                if val is None:
                    continue
                point_id = str((row or {}).get("point_id", "")).strip()
                b = _bounds_for_point(bounds_cfg, point_id)
                mn = float(b.get("min_m3_h", 0.0) or 0.0)
                mx = float(b.get("max_m3_h", 1e6) or 1e6)
                if mn <= val <= mx:
                    values.append(val)
                else:
                    rejected += 1
        avg = (sum(values) / len(values)) if values else None
        return {
            "avg_m3_h": avg,
            "used_count": len(values),
            "valid_count": valid_count,
            "rejected_out_of_bounds": rejected,
            "bounds": bounds_cfg,
        }
    except Exception:
        return {"avg_m3_h": None, "used_count": 0, "valid_count": 0, "rejected_out_of_bounds": 0, "bounds": _load_inlet_flow_bounds(project_dir)}


def _estimate_base_demand_m3_h(wn_probe):
    try:
        base_demands = wn_probe.getNodeBaseDemands()
        if isinstance(base_demands, dict) and base_demands:
            first_key = next(iter(base_demands.keys()))
            vec = list(base_demands[first_key])
        else:
            vec = list(base_demands or [])
        vals = []
        for v in vec:
            fv = _safe_float(v, default=None)
            if fv is None:
                continue
            if abs(fv) > 1e-12:
                vals.append(abs(fv))
        if not vals:
            return None
        base_sum = sum(vals)
        if base_sum <= 100:
            return base_sum * 3.6
        return base_sum
    except Exception:
        return None


def _compute_hydraulic_demand_multiplier(wn_probe, project_dir, inlet_flow_context=None, include_document_sources=False):
    measured_inlet_m3_h = (inlet_flow_context or {}).get("avg_m3_h")
    if measured_inlet_m3_h is None:
        measured_inlet_m3_h = (
            _compute_inlet_flow_context(project_dir, include_document_sources=include_document_sources) or {}
        ).get("avg_m3_h")
    base_demand_m3_h = _estimate_base_demand_m3_h(wn_probe)
    if measured_inlet_m3_h is None or base_demand_m3_h is None or base_demand_m3_h <= 1e-6:
        return 1.0
    raw = measured_inlet_m3_h / base_demand_m3_h
    return max(0.10, min(3.00, float(raw)))


def _inp_has_curves(inp_path):
    try:
        p = Path(inp_path)
        if not p.exists():
            return False
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        in_curves = False
        count = 0
        for raw in lines:
            s = str(raw).strip()
            if not s:
                continue
            if s.startswith("["):
                in_curves = s.upper().startswith("[CURVES]")
                continue
            if in_curves and not s.startswith(";"):
                count += 1
        return count > 0
    except Exception:
        return False


def _build_pumping_context(args, assets, readiness):
    checks = dict((readiness or {}).get("checks", {}) or {})
    inlet_ok = bool(dict(checks.get("inlet_flow_timeseries", {}) or {}).get("ok"))
    has_pump_in_model = bool((assets or {}).get("has_pump", False))
    has_external_pumping = bool((assets or {}).get("has_external_pumping", False))
    has_any_pumping = has_pump_in_model or has_external_pumping
    pump_curve_available = _inp_has_curves(getattr(args, "inp", None)) if has_pump_in_model else False
    if not has_any_pumping:
        mode = "gravitaire"
    elif has_pump_in_model:
        mode = "pompage_modele_inp"
    else:
        mode = "pompage_documente_hors_modele"
    missing = []
    if has_any_pumping and not inlet_ok:
        missing.append("inlet_flow_timeseries")
    if has_pump_in_model and not pump_curve_available:
        missing.append("pump_curve_or_characteristic")
    return {
        "mode": mode,
        "has_pump_in_model": has_pump_in_model,
        "has_external_pumping": has_external_pumping,
        "inlet_flow_available": inlet_ok,
        "pump_curve_available": pump_curve_available,
        "missing_inputs": missing,
        "inlet_flow_context": dict((assets or {}).get("inlet_flow_context", {}) or {}),
    }


def _write_kpis_to_database(result_data, args, run_dt):
    """
    Écrit les KPIs dans le schéma en étoile PostgreSQL avec gestion d'erreurs complète.
    """
    from core.database import get_db_engine
    from core.database_star_helpers import (
        DatabaseStarError,
        test_database_connection,
        get_or_create_calendrier,
        get_or_create_projet,
        get_or_create_scenario,
        get_verdict_id,
        insert_detail_pression,
        insert_detail_vitesse,
        insert_variantes
    )
    from sqlalchemy import text
    
    print("\n" + "="*80)
    print("📊 ENREGISTREMENT DES KPIs EN BASE DE DONNÉES")
    print("="*80)
    
    try:
        # 1. Obtenir le moteur de base de données
        print("\n[1/8] Connexion à la base de données PostgreSQL...")
        engine = get_db_engine()
        
        if engine is None:
            print("❌ ERREUR CRITIQUE: Impossible de se connecter à la base de données")
            print("   Vérifiez les paramètres dans core/database.py:")
            print("   - Serveur: localhost:5440")
            print("   - Base: postgres")
            print("   - Utilisateur: postgres")
            print("   - Mot de passe: mysecretpassword")
            return
        
        # 2. Tester la connexion et vérifier le schéma
        print("\n[2/8] Vérification du schéma en étoile...")
        success, message = test_database_connection(engine)
        if not success:
            print("❌ ERREUR: Le schéma en étoile n'est pas initialisé")
            print("   Exécutez le script: database/schema_star.sql")
            print("   Commande: psql -U postgres -d postgres -f database/schema_star.sql")
            return
        
        # 3. Extraire les informations du projet
        print("\n[3/8] Extraction des informations du projet...")
        project_name = "unknown_project"
        if getattr(args, "project", None):
            project_name = Path(getattr(args, "project")).name
        print(f"   Projet: {project_name}")
        
        # 4. Insérer/récupérer les dimensions
        print("\n[4/8] Gestion des dimensions...")
        id_date = get_or_create_calendrier(engine, run_dt)
        id_projet = get_or_create_projet(engine, project_name, result_data)
        
        scenario_name = result_data.get("scenario_name", "default")
        id_scenario = get_or_create_scenario(engine, scenario_name, args)
        
        verdict = result_data.get("verdict", "OK")
        id_verdict = get_verdict_id(engine, verdict)
        
        # 5. Préparer les KPIs de la table de faits
        print("\n[5/8] Préparation des KPIs pour la table de faits...")
        kpis = result_data.get("kpis", {})
        service = kpis.get("service", {})
        hydraulique = kpis.get("hydraulique", {})
        vitesse = kpis.get("vitesse_risque", {})
        comparatif = kpis.get("comparatif_futur", {})
        
        fait_data = {
            'id_projet': id_projet,
            'id_date': id_date,
            'id_scenario': id_scenario,
            'id_verdict': id_verdict,
            'simulation_timestamp': run_dt,
            
            # Service
            'service_steps_total': service.get('steps_total'),
            'service_steps_valid': service.get('steps_valid'),
            'service_steps_non_ok': service.get('steps_non_ok'),
            'service_pressure_conformity_pct': service.get('pressure_conformity_pct'),
            'service_verdict_global': service.get('verdict_global'),
            'service_critical_hour_h': service.get('critical_hour_h'),
            
            # Hydraulique
            'hydraulique_node_under_count_critical_step': hydraulique.get('node_under_count_critical_step'),
            'hydraulique_node_over_count_critical_step': hydraulique.get('node_over_count_critical_step'),
            'hydraulique_worst_pressure_node': hydraulique.get('worst_pressure_node'),
            'hydraulique_worst_pressure_m': hydraulique.get('worst_pressure_m'),
            'hydraulique_pressure_recurrence_ratio_pct': hydraulique.get('pressure_recurrence_ratio_pct'),
            'hydraulique_persistent_under_nodes_count': hydraulique.get('persistent_under_nodes_count'),
            'hydraulique_persistent_over_nodes_count': hydraulique.get('persistent_over_nodes_count'),
            
            # Vitesse
            'vitesse_risque_velocity_non_ok_nodes_count': vitesse.get('velocity_non_ok_nodes_count'),
            'vitesse_risque_velocity_steps_non_ok': vitesse.get('velocity_steps_non_ok'),
            'vitesse_risque_persistent_low_velocity_nodes_count': vitesse.get('persistent_low_velocity_nodes_count'),
            'vitesse_risque_persistent_high_velocity_nodes_count': vitesse.get('persistent_high_velocity_nodes_count'),
            'vitesse_risque_procedure_declenchee': vitesse.get('procedure_declenchee'),
            
            # Comparatif futur (si disponible)
            'comparatif_futur_pressure_gain_max_pct': comparatif.get('pressure', {}).get('gain_max_pct') if comparatif else None,
            'comparatif_futur_pressure_gain_min_pct': comparatif.get('pressure', {}).get('gain_min_pct') if comparatif else None,
            'comparatif_futur_pressure_gain_mean_pct': comparatif.get('pressure', {}).get('gain_mean_pct') if comparatif else None,
            'comparatif_futur_velocity_gain_max_pct': comparatif.get('velocity', {}).get('gain_max_pct') if comparatif else None,
            'comparatif_futur_velocity_gain_min_pct': comparatif.get('velocity', {}).get('gain_min_pct') if comparatif else None,
            'comparatif_futur_velocity_gain_mean_pct': comparatif.get('velocity', {}).get('gain_mean_pct') if comparatif else None,
            'comparatif_futur_has_gain': comparatif.get('has_gain') if comparatif else None,
        }
        
        print(f"   KPIs Service: {len([k for k,v in fait_data.items() if k.startswith('service_') and v is not None])} indicateurs")
        print(f"   KPIs Hydraulique: {len([k for k,v in fait_data.items() if k.startswith('hydraulique_') and v is not None])} indicateurs")
        print(f"   KPIs Vitesse: {len([k for k,v in fait_data.items() if k.startswith('vitesse_') and v is not None])} indicateurs")
        
        # 6. Insérer dans la table de faits
        print("\n[6/8] Insertion dans la table de faits...")
        df_fait = pd.DataFrame([fait_data])
        df_fait.to_sql('fait_simulation_kpi', engine, if_exists='append', index=False)
        
        # Récupérer l'ID de la simulation insérée
        with engine.connect() as conn:
            result = conn.execute(text("SELECT currval('fait_simulation_kpi_id_simulation_seq')"))
            id_simulation_result = result.scalar()
            id_simulation = int(id_simulation_result) if id_simulation_result is not None else 0
        
        print(f"✅ Table de faits: Simulation enregistrée (ID: {id_simulation})")
        
        # 7. Insérer les détails
        print("\n[7/8] Insertion des tables de détail...")
        count_pression = insert_detail_pression(engine, id_simulation, result_data)
        count_vitesse = insert_detail_vitesse(engine, id_simulation, result_data)
        count_variantes = insert_variantes(engine, id_simulation, result_data)
        
        # 8. Résumé final
        print("\n[8/8] Résumé de l'enregistrement...")
        print("="*80)
        print("✅ ENREGISTREMENT RÉUSSI")
        print("="*80)
        print(f"   ID Simulation: {id_simulation}")
        print(f"   Projet: {project_name} (ID: {id_projet})")
        print(f"   Scénario: {scenario_name} (ID: {id_scenario})")
        print(f"   Verdict: {verdict} (ID: {id_verdict})")
        print(f"   Date: {run_dt.strftime('%Y-%m-%d %H:%M:%S')} (ID: {id_date})")
        print(f"   Détails pression: {count_pression} nœuds")
        print(f"   Détails vitesse: {count_vitesse} nœuds")
        print(f"   Variantes futures: {count_variantes} variantes")
        print("="*80 + "\n")
        
    except DatabaseStarError as e:
        print("\n" + "="*80)
        print("❌ ERREUR D'ENREGISTREMENT EN BASE DE DONNÉES")
        print("="*80)
        print(f"   {str(e)}")
        print("="*80 + "\n")
        
    except Exception as e:
        import traceback
        print("\n" + "="*80)
        print("❌ ERREUR INATTENDUE LORS DE L'ENREGISTREMENT")
        print("="*80)
        print(f"   Type d'erreur: {type(e).__name__}")
        print(f"   Message: {str(e)}")
        print("\n   Trace complète:")
        print(traceback.format_exc())
        print("="*80 + "\n")


def execute_simulation(args, progress_cb=None):
    def _reset_project_outputs(project_dir: str | None):
        if not project_dir:
            return
        proj = Path(project_dir)
        if not proj.exists():
            return

        outputs_dir = proj / "outputs"
        if outputs_dir.exists():
            for child in outputs_dir.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                except Exception:
                    pass
        outputs_dir.mkdir(parents=True, exist_ok=True)

        # Recreate base structure expected by the app
        for sub in ["cartes", "courbes", "logs", "rapports", "reports", "graphiques_300_dpi"]:
            (outputs_dir / sub).mkdir(parents=True, exist_ok=True)
        (outputs_dir / "courbes" / "pression_vitesse").mkdir(parents=True, exist_ok=True)

        data_csv_dir = proj / "data_csv"
        if data_csv_dir.exists():
            for child in data_csv_dir.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                except Exception:
                    pass
        data_csv_dir.mkdir(parents=True, exist_ok=True)

    def _merge_actions(base, extra):
        out = []
        seen = set()
        for item in (base or []) + (extra or []):
            txt = str(item).strip()
            if not txt or txt in seen:
                continue
            seen.add(txt)
            out.append(txt)
        return out

    scenario_name = str(getattr(args, "scenario_name", "") or "").strip()
    if not scenario_name:
        scenario_name = str(getattr(args, "profile", "") or "").strip() or "non_precise"

    # Reset outputs at the start of each simulation run
    _reset_project_outputs(getattr(args, "project", None))

    _progress(progress_cb, 5, "Lecture du fichier réseau hydraulique...")
    run_dt = datetime.now()
    tech_log_path = dated_report_path(args.log_technique, date_value=run_dt)
    exploit_log_path = dated_report_path(args.log_exploitation, date_value=run_dt)
    decision_report_path = dated_report_path(args.rapport_decision, date_value=run_dt)
    listing_report_path = dated_report_path(args.rapport_listing_non_conformites, date_value=run_dt)
    audit_report_target = dated_report_path(args.rapport_audit_hydraulique, date_value=run_dt)
    wn_probe = charger_reseau(args.inp)
    try:
        assets = asset_summary(wn_probe)
        doc_flags = _load_document_keyword_flags(getattr(args, "project", None))
        assets["has_external_pumping"] = bool(doc_flags.get("pompage"))
        include_document_daily_inputs = bool(getattr(args, "use_document_daily_inputs", False))
        inlet_flow_context = _compute_inlet_flow_context(
            getattr(args, "project", None),
            include_document_sources=include_document_daily_inputs,
        )
        assets["inlet_flow_context"] = inlet_flow_context
        inlet_demand_multiplier = _compute_hydraulic_demand_multiplier(
            wn_probe,
            getattr(args, "project", None),
            inlet_flow_context=inlet_flow_context,
            include_document_sources=include_document_daily_inputs,
        )
        assets["inlet_demand_multiplier"] = inlet_demand_multiplier
        pump_id, node_id, _, _, components = resolve_ids(wn_probe, args.pump_id, args.node_id)
        if args.list_elements:
            print_element_listing(list_elements_lines(components))
            return {"network": Path(str(args.inp)).name, "verdict": "LISTE_ELEMENTS", "procedure": False}
    finally:
        wn_probe.unload()

    if not args.no_console_output:
        print_configuration(args, pump_id, node_id)

    _progress(progress_cb, 20, "Optimisation de la pompe...")
    consigne_start = float(args.speed_start) if args.mode_pompe == "speed" else (1 if args.etat_start >= 1 else 0)
    rounds = run_dialogue(
        inp_path=args.inp,
        pump_id=pump_id,
        node_focus=node_id,
        mode_pompe=args.mode_pompe,
        seuil_min=args.seuil,
        seuil_max=args.seuil_max,
        consigne_start=consigne_start,
        speed_min=args.speed_min,
        speed_max=args.speed_max,
        speed_step=args.speed_step,
        max_rounds=args.max_rounds,
        seuil_vitesse_min=args.seuil_vitesse_min,
        seuil_vitesse_max=args.seuil_vitesse_max,
        time_step_s=args.time_step_s,
        demand_multiplier=float((assets or {}).get("inlet_demand_multiplier", 1.0) or 1.0),
        progress_cb=progress_cb,
    )

    if not args.no_console_output:
        print_rounds_journal(rounds, mode_pompe=args.mode_pompe, node_id=node_id, compact=args.console_compact)

    _progress(progress_cb, 45, "Calcul des indicateurs de performance...")
    final = select_best_round(rounds, args.seuil, args.seuil_max)
    final_analysis = final["analysis"]
    pressure_diag = diagnostiquer_persistance_pression(rounds, seuil_recurrence=args.seuil_recurrence_pression)
    energy_diag = diagnostiquer_persistance_energie(
        rounds,
        mode_pompe=args.mode_pompe,
        seuil_recurrence=args.seuil_recurrence_energie,
        seuil_recurrence_vitesse=args.seuil_recurrence_vitesse,
    )
    velocity_hotspots_data = []
    try:
        velocity_hotspots_data = velocity_hotspots(
            inp_path=args.inp,
            pump_id=pump_id,
            mode_pompe=args.mode_pompe,
            consigne=final["consigne"],
            seuil_v_min=args.seuil_vitesse_min,
            seuil_v_max=args.seuil_vitesse_max,
            top_n=6,
            time_step_s=args.time_step_s,
        )
    except Exception:
        velocity_hotspots_data = []

    data_readiness = evaluate_data_readiness(
        project_dir=getattr(args, "project", None),
        inp_path=getattr(args, "inp", None),
    )
    pumping_context = _build_pumping_context(args, assets, data_readiness)

    # Analyse de croisement pression/vitesse
    crossing_analysis = None
    print("[DEBUG] === Début run_critical_crossing_analysis ===")
    import time
    t_crossing_start = time.time()
    try:
        project_dir = getattr(args, "project", None)
        if project_dir:
            # Vérifier si le réseau a une pompe pilotable
            has_pump = (bool(assets.get("has_pump", False)) and bool(args.pump_id)) or bool(assets.get("has_external_pumping", False))
            
            print("[DEBUG] Appels run_critical_crossing_analysis avec run_simulation=True")
            crossing_analysis = run_critical_crossing_analysis(
                project_dir,
                pressure_min=args.seuil,
                pressure_max=args.seuil_max,
                velocity_min=args.seuil_vitesse_min,
                velocity_max=args.seuil_vitesse_max,
                has_pump=has_pump,
                pump_mode=args.mode_pompe,
                run_simulation=True,  # Extraire les données temporelles depuis EPANET
                delta_p_threshold=3.0,  # Seuil réduit pour détecter plus de segments
            )
            print(f"[DEBUG] run_critical_crossing_analysis terminé en {time.time()-t_crossing_start:.1f}s")
            
            # Générer graphique de croisement temporel-spatial UNIQUEMENT si skip_courbes est False
            if not args.skip_courbes:
                if crossing_analysis and crossing_analysis.get("temporal_spatial_crossing"):
                    try:
                        from core.crossing_visualization import generate_temporal_spatial_crossing_chart
                        
                        ts_crossing = crossing_analysis["temporal_spatial_crossing"]
                        output_dir = Path(project_dir) / "outputs" / "courbes" / "pression_vitesse"
                        output_dir.mkdir(parents=True, exist_ok=True)
                        
                        generate_temporal_spatial_crossing_chart(
                            ts_crossing,
                            str(output_dir / "croisement_temporel_spatial.png")
                        )
                    except Exception as e:
                        print(f"[WARN] Erreur génération graphique croisement: {e}")
                
                if not args.skip_courbes:
                    # Générer cartes avec profils de pression superposés
                    # Utiliser les fichiers branches_critiques existants pour extraire les données
                    try:
                        import re
                        
                        output_dir_maps = Path(project_dir) / "outputs" / "cartes"
                        output_dir_maps.mkdir(parents=True, exist_ok=True)
                        
                        # Chercher les fichiers branches_critiques_*_source_*.txt
                        source_files = list(output_dir_maps.glob("branches_critiques_*_source_*.txt"))
                        
                        for txt_file in source_files:
                            try:
                                # Extraire le nom de la source depuis le nom du fichier
                                # Format: branches_critiques_{project}_source_{source_id}.txt
                                match = re.search(r'source_(.+)\.txt$', txt_file.name)
                                if not match:
                                    continue
                                
                                source_id = match.group(1)
                                
                                # Lire le fichier pour extraire les nœuds terminaux
                                terminal_nodes = []
                                with open(txt_file, 'r', encoding='utf-8') as f:
                                    content = f.read()
                                    # Chercher les lignes "Profil #N: NODE_ID"
                                    profile_matches = re.findall(r'Profil #\d+:\s+(\S+)', content)
                                    terminal_nodes = profile_matches[:10]  # Limiter à 10
                                
                                if not terminal_nodes:
                                    print(f"[INFO] Aucun terminal trouvé pour source {source_id}, skip")
                                    continue
                                
                                print(f"[INFO] Génération cartes pour source {source_id} avec {len(terminal_nodes)} terminaux")
                                
                                # Carte profils de chute de pression
                                try:
                                    map_path = output_dir_maps / f"carte_profils_chute_pression_{source_id}.png"
                                    export_pressure_drop_map(
                                        inp_path=args.inp,
                                        source_node=source_id,
                                        target_nodes=terminal_nodes,
                                        output_path=str(map_path),
                                        pressure_min=args.seuil,
                                        pressure_max=args.seuil_max,
                                        scenario_name=scenario_name,
                                        add_title=False,
                                    )
                                    print(f"[INFO] ✓ Carte profils chute pression: {map_path.name}")
                                except Exception as e:
                                    print(f"[WARN] Erreur carte profils {source_id}: {e}")
                                
                                # Carte comparatif pression/distance
                                # Construire le chemin ordenado: source + terminaux
                                try:
                                    ordered_path = [source_id] + terminal_nodes[:15]
                                    map_path = output_dir_maps / f"carte_comparatif_pression_distance_{source_id}.png"
                                    export_pressure_distance_map(
                                        inp_path=args.inp,
                                        path_nodes=ordered_path,
                                        output_path=str(map_path),
                                        pressure_min=args.seuil,
                                        pressure_max=args.seuil_max,
                                        scenario_name=scenario_name,
                                        add_title=False,
                                    )
                                    print(f"[INFO] ✓ Carte comparatif pression/distance: {map_path.name}")
                                except Exception as e:
                                    print(f"[WARN] Erreur carte comparatif {source_id}: {e}")
                            
                            except Exception as e:
                                print(f"[WARN] Erreur traitement {txt_file.name}: {e}")
                        
                        if not source_files:
                            print("[INFO] Aucun fichier branches_critiques source trouvé, cartes pression non générées")
                    
                    except Exception as e:
                        print(f"[WARN] Erreur génération cartes pression: {e}")
            else:
                # Mode léger: régénérer uniquement les cartes profils de chute si les fichiers branches_critiques existent déjà
                try:
                    import re
                    
                    output_dir_maps = Path(project_dir) / "outputs" / "cartes"
                    output_dir_maps.mkdir(parents=True, exist_ok=True)
                    
                    source_files = list(output_dir_maps.glob("branches_critiques_*_source_*.txt"))
                    for txt_file in source_files:
                        try:
                            match = re.search(r'source_(.+)\.txt$', txt_file.name)
                            if not match:
                                continue
                            source_id = match.group(1)
                            terminal_nodes = []
                            with open(txt_file, 'r', encoding='utf-8') as f:
                                content = f.read()
                                profile_matches = re.findall(r'Profil #\d+:\s+(\S+)', content)
                                terminal_nodes = profile_matches[:10]
                            if not terminal_nodes:
                                continue
                            map_path = output_dir_maps / f"carte_profils_chute_pression_{source_id}.png"
                            export_pressure_drop_map(
                                inp_path=args.inp,
                                source_node=source_id,
                                target_nodes=terminal_nodes,
                                output_path=str(map_path),
                                pressure_min=args.seuil,
                                pressure_max=args.seuil_max,
                                scenario_name=scenario_name,
                                add_title=False,
                            )
                        except Exception:
                            continue
                except Exception:
                    pass
    except Exception as e:
        print(f"[WARN] Erreur analyse croisement: {e}")

    conference = build_agent_conference(
        analysis=final_analysis,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        velocity_hotspots=velocity_hotspots_data,
        mode_pompe=args.mode_pompe,
        asset_info=assets,
        network_inventory=components,
        seuil_min=args.seuil,
        seuil_max=args.seuil_max,
        data_readiness=data_readiness,
        crossing_analysis=crossing_analysis,
    )

    procedure_declenchee = bool(pressure_diag.get("recurrence") or energy_diag.get("recurrence"))
    simulate_future = True
    base_actions_technique = actions_techniques(
        final_analysis,
        final["warnings"],
        mode_pompe=args.mode_pompe,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        asset_info=assets,
    )
    base_actions_exploitation = actions_exploitation(
        final_analysis,
        final["warnings"],
        consigne=final["consigne"],
        mode_pompe=args.mode_pompe,
        seuil_min=args.seuil,
        seuil_max=args.seuil_max,
    )
    final_actions_technique = _merge_actions(base_actions_technique, conference.get("technical_actions", []))
    final_actions_exploitation = _merge_actions(base_actions_exploitation, conference.get("operations_actions", []))
    contradictions = detect_agent_contradictions(
        technical_actions=final_actions_technique,
        operations_actions=final_actions_exploitation,
        coordinator_decision=conference.get("coordinator_decision", ""),
    )
    traceable_actions = build_traceable_actions(
        actions=final_actions_technique + final_actions_exploitation,
        theses=conference.get("theses", []),
        action_type="multi_agents",
    )
    actions_by_horizon = {
        "immediat_0_24h": [x for x in traceable_actions if x.get("horizon") == "immediat_0_24h"],
        "court_terme_1_7j": [x for x in traceable_actions if x.get("horizon") == "court_terme_1_7j"],
        "structurel_plus_7j": [x for x in traceable_actions if x.get("horizon") == "structurel_plus_7j"],
    }
    curve_robustness_proxy = {
        "min_points_per_series": int(final_analysis.get("steps_valid", 0) or 0),
    }
    decision_confidence = build_decision_confidence(
        readiness=data_readiness,
        contradiction_summary=contradictions,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        curve_robustness=curve_robustness_proxy,
    )
    has_pump = int((assets or {}).get("pump_count", 0) or 0) > 0
    has_external_pumping = bool((assets or {}).get("has_external_pumping", False))
    has_pump_effective = has_pump or has_external_pumping
    if not has_pump_effective:
        consigne_finale = "N/A (pilotage pompe non applicable)"
    elif has_external_pumping and not has_pump:
        consigne_finale = "N/A (pompage mentionné dans le diagnostic, hors modèle INP)"
    else:
        consigne_finale = "MARCHE" if (args.mode_pompe == "onoff" and int(final["consigne"]) >= 1) else (
            "ARRÊT" if args.mode_pompe == "onoff" else f"{float(final['consigne']):.2f}"
        )
    pressure_kpi_current = _non_conformity_kpis(final_analysis.get("node_non_conformity", []))
    velocity_kpi_current = _non_conformity_kpis(final_analysis.get("node_velocity_non_conformity", []))

    future_inp_path = None
    future_final = None
    future_analysis = None
    future_build_actions = []
    future_variants = []
    agent_variant_assessment = []
    coordinator_proposals = []
    coordinator_report_text = ""
    selected_variant_label = "Variante future"
    if simulate_future:
        if getattr(args, "project", None):
            future_base = Path(str(args.project)) / "data"
        else:
            future_base = Path(str(args.inp)).parent if args.inp else Path(".")

        # --- Nouveau système multi-agent : collecte de propositions ---
        try:
            from core.variant_coordinator import (
                collect_all_proposals,
                build_variants,
                coordinator_report,
            )
            coordinator_proposals = collect_all_proposals(
                final_analysis=final_analysis,
                pressure_diag=pressure_diag,
                energy_diag=energy_diag,
                assets=assets,
                has_pump=has_pump_effective,
                mode_pompe=args.mode_pompe,
                data_readiness=data_readiness,
            )
            variant_defs = build_variants(coordinator_proposals, max_variants=4)
            coordinator_report_text = coordinator_report(variant_defs, coordinator_proposals)
            agent_variant_assessment.append(
                f"Coordinateur: {len(coordinator_proposals)} propositions reçues "
                f"de {len(set(p['agent'] for p in coordinator_proposals))} agent(s), "
                f"{len(variant_defs)} variante(s) construite(s)."
            )
            if coordinator_report_text:
                agent_variant_assessment.append(coordinator_report_text)
        except Exception as _coord_err:
            variant_defs = []
            agent_variant_assessment.append(
                f"Coordinateur: erreur ({_coord_err}), fallback vers système legacy."
            )

        # --- Fallback legacy si le coordinateur ne produit rien ---
        if not variant_defs:
            variant_defs_legacy, hydraulic_notes = propose_hydraulic_variants(
                final_analysis=final_analysis,
                pressure_diag=pressure_diag,
                assets=assets,
                mode_pompe=args.mode_pompe,
                data_readiness=data_readiness,
            )
            agent_variant_assessment.extend(hydraulic_notes or [])
            variant_defs = variant_defs_legacy

        # --- Simulation de chaque variante (séquentiel, INP isolés) ---
        for i, variant in enumerate(variant_defs, start=1):
            v_label = variant.get("label", f"Variante {i}")
            _progress(progress_cb, 52 + i * 2, f"Simulation scénario futur: {v_label}...")
            v_key = variant.get("key", f"v{i}")
            v_inp_path = _future_variant_path(str(future_base / f"{Path(str(args.inp)).stem}_future.inp"), v_key, ".inp")
            try:
                future_build = build_future_inp(
                    inp_path=args.inp,
                    output_inp_path=v_inp_path,
                    pump_id=pump_id,
                    mode_pompe=args.mode_pompe,
                    consigne=final["consigne"],
                    pressure_diag=pressure_diag,
                    seuil_min=args.seuil,
                    seuil_max=args.seuil_max,
                    pressure_mean_nonconformity=pressure_kpi_current["mean_rate"],
                    variant_name=v_key,
                    withdrawal_peaks=final_analysis.get("withdrawal_peaks", []),
                    design=variant.get("design", {}),
                )
                v_actions = list(future_build.get("actions", []) or [])
                v_start = future_build.get("applied_consigne", final["consigne"])
                v_rounds = run_dialogue(
                    inp_path=v_inp_path,
                    pump_id=pump_id,
                    node_focus=node_id,
                    mode_pompe=args.mode_pompe,
                    seuil_min=args.seuil,
                    seuil_max=args.seuil_max,
                    consigne_start=v_start,
                    speed_min=args.speed_min,
                    speed_max=args.speed_max,
                    speed_step=args.speed_step,
                    max_rounds=args.max_rounds,
                    seuil_vitesse_min=args.seuil_vitesse_min,
                    seuil_vitesse_max=args.seuil_vitesse_max,
                    time_step_s=args.time_step_s,
                    progress_cb=progress_cb,
                )
                if not v_rounds:
                    continue
                v_final = select_best_round(v_rounds, args.seuil, args.seuil_max)
                v_analysis = v_final.get("analysis", {})
                p_k = _non_conformity_kpis(v_analysis.get("node_non_conformity", []))
                v_k = _non_conformity_kpis(v_analysis.get("node_velocity_non_conformity", []))
                score = 2.0 * float(p_k["mean_rate"]) + 0.35 * float(v_k["mean_rate"])
                future_variants.append(
                    {
                        "key": v_key,
                        "label": v_label,
                        "inp_path": v_inp_path,
                        "final": v_final,
                        "analysis": v_analysis,
                        "actions": v_actions,
                        "pressure_kpi": p_k,
                        "velocity_kpi": v_k,
                        "score": score,
                    }
                )
            except Exception:
                continue

        if future_variants:
            best = min(future_variants, key=lambda x: float(x.get("score", 1e9)))
            future_inp_path = best["inp_path"]
            future_final = best["final"]
            future_analysis = best["analysis"]
            future_build_actions = best["actions"]
            selected_variant_label = best.get("label", "Variante future")
            for v in future_variants:
                gp = float(pressure_kpi_current["mean_rate"] - v["pressure_kpi"]["mean_rate"])
                gv = float(velocity_kpi_current["mean_rate"] - v["velocity_kpi"]["mean_rate"])
                global_delta = gp + 0.5 * gv
                if gp > 0.05:
                    p_txt = f"pression améliorée (+{gp:.1f} pts)"
                elif gp < -0.05:
                    p_txt = f"pression dégradée ({gp:.1f} pts)"
                else:
                    p_txt = "pression stable (0.0 pt)"
                if gv > 0.05:
                    v_txt = f"vitesse améliorée (+{gv:.1f} pts)"
                elif gv < -0.05:
                    v_txt = f"vitesse dégradée ({gv:.1f} pts)"
                else:
                    v_txt = "vitesse stable (0.0 pt)"
                if global_delta > 0.05:
                    agent_variant_assessment.append(
                        f"Agent Pression/Énergie: {v['label']} apporte une amélioration globale "
                        f"({p_txt}, {v_txt})."
                    )
                else:
                    agent_variant_assessment.append(
                        f"Agent Pression/Énergie: {v['label']} n'améliore pas globalement le système "
                        f"({p_txt}, {v_txt}) ; passage à la variante suivante."
                    )
            for v in future_variants:
                if v.get("inp_path") == future_inp_path:
                    continue
                try:
                    Path(str(v.get("inp_path"))).unlink(missing_ok=True)
                except Exception:
                    pass

    if future_build_actions:
        final_actions_technique = _merge_actions(final_actions_technique, future_build_actions)

    _progress(progress_cb, 60, "Génération de la carte du réseau...")
    simulation_dt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    map_metadata = {
        "datetime": simulation_dt,
        "scenario": scenario_name,
        "mode_pompe": args.mode_pompe,
        "consigne": consigne_finale,
        "seuil_min": f"{args.seuil:.1f}",
        "seuil_max": f"{args.seuil_max:.1f}",
        "seuil_vitesse_min": f"{args.seuil_vitesse_min:.2f}",
        "seuil_vitesse_max": f"{args.seuil_vitesse_max:.2f}",
        "steps_valid": final_analysis.get("steps_valid"),
        "steps_total": final_analysis.get("steps_total"),
        "seuil_recurrence_pression": f"{args.seuil_recurrence_pression:.2f}",
        "seuil_recurrence_energie": f"{args.seuil_recurrence_energie:.2f}",
    }
    network_map_path = export_non_conformity_map(
        inp_path=args.inp,
        node_non_conformity=final_analysis.get("node_non_conformity", []),
        output_path=args.carte_reseau,
        title="Current map - pressure non-compliance (24h simulation)",
        metadata=map_metadata,
    )
    network_map_future_path = None
    future_variant_maps = []
    if simulate_future:
        if future_analysis and future_inp_path:
            v_meta = dict(map_metadata)
            if future_final:
                if args.mode_pompe == "onoff":
                    v_meta["consigne"] = "MARCHE" if int(future_final.get("consigne", 1)) >= 1 else "ARRÊT"
                else:
                    v_meta["consigne"] = f"{float(future_final.get('consigne', final['consigne'])):.2f}"
            v_meta["steps_valid"] = future_analysis.get("steps_valid")
            v_meta["steps_total"] = future_analysis.get("steps_total")
            network_map_future_path = export_recommended_map(
                inp_path=future_inp_path,
                node_non_conformity=future_analysis.get("node_non_conformity", []),
                pressure_diag=pressure_diag,
                asset_info=assets,
                agent_recommendations=conference.get("map_recommendations", []),
                output_path=args.carte_reseau_futur,
                title=f"Future map - {selected_variant_label}",
                metadata=v_meta,
            )
            future_variant_maps = [{"key": "best", "label": selected_variant_label, "map": network_map_future_path}]

    curves_summary = None
    critical_branches_map_path = None
    outputs_dir = None
    if not args.skip_courbes:
        _progress(progress_cb, 75, "Génération des courbes de performance...")
        curves_summary = export_pressure_velocity_curves(
            inp_path=args.inp,
            pump_id=pump_id,
            mode_pompe=args.mode_pompe,
            consigne=final["consigne"],
            scenario_name=scenario_name,
            seuil_min=args.seuil,
            seuil_max=args.seuil_max,
            seuil_vitesse_min=args.seuil_vitesse_min,
            seuil_vitesse_max=args.seuil_vitesse_max,
            output_dir=args.courbes_dir,
            comparison_scope=args.comparatif_scope,
            time_step_s=args.time_step_s,
        )
        try:
            inp_path_obj = Path(args.inp).resolve()
            if inp_path_obj.parent.name.lower() == "data":
                project_root = inp_path_obj.parent.parent
                outputs_dir = project_root / "outputs"
                if outputs_dir.exists():
                    if create_critical_profiles_map(
                        project_root, outputs_dir / "cartes", top_per_zone=5, scenario_name=scenario_name
                    ):
                        critical_branches_map_path = str(
                            outputs_dir / "cartes" / f"branches_critiques_{project_root.name}.png"
                        )
        except Exception:
            critical_branches_map_path = None
    
    # Analyse avancée des chemins hydrauliques critiques (conduites limitantes)
    critical_paths_analysis = None
    try:
        _progress(progress_cb, 78, "Analyse des chemins hydrauliques...")
        # Identifier les nœuds critiques (sous-pression persistante OU pire pression)
        critical_nodes = []
        if pressure_diag:
            persistent_under = pressure_diag.get("persistent_under_nodes", [])
            if persistent_under:
                # Gérer les deux formats: [(node, ratio), ...] ou [{"node": node, ...}, ...]
                for item in persistent_under[:10]:
                    if isinstance(item, tuple):
                        critical_nodes.append(str(item[0]))
                    elif isinstance(item, dict):
                        critical_nodes.append(item.get("node"))
                    else:
                        critical_nodes.append(str(item))
                print(f"[DEBUG] Nœuds critiques depuis persistent_under: {len(critical_nodes)}")
        
        # Si pas de nœuds persistants, utiliser les nœuds avec les pires pressions depuis final_analysis
        if not critical_nodes and final_analysis:
            # Récupérer les nœuds de performance depuis final_analysis
            perf_nodes = final_analysis.get("node_non_conformity", [])
            print(f"[DEBUG] Nœuds non-conformes disponibles: {len(perf_nodes)}")
            if perf_nodes:
                # Utiliser tous les nœuds non conformes pour l'analyse complète
                critical_nodes = [node.get("node") for node in perf_nodes]
                # Limiter strictement pour éviter un calcul trop long (583 nœuds → timeout)
                critical_nodes = [n for n in critical_nodes if n][:10]
                print(f"[DEBUG] Nœuds critiques sélectionnés: {len(critical_nodes)} - {critical_nodes}")
        
        # Identifier les sources (réservoirs)
        elev_by_node = {}
        wn_temp = charger_reseau(args.inp)
        try:
            sources = [str(x) for x in wn_temp.getNodeReservoirNameID()]
            print(f"[DEBUG] Sources identifiées: {len(sources)} - {sources}")
            all_nodes = [str(x) for x in wn_temp.getNodeNameID()]
            elevations = [float(x) for x in wn_temp.getNodeElevations()]
            elev_by_node = {
                all_nodes[i]: elevations[i]
                for i in range(min(len(all_nodes), len(elevations)))
            }
        finally:
            wn_temp.unload()
        
        print(f"[DEBUG] Conditions pour analyse: critical_nodes={len(critical_nodes)}, sources={len(sources)}")
        
        # Récupérer les données de pression depuis crossing_analysis si disponibles
        cached_pressure_results = {}
        cached_head_results = {}
        cached_time_hours = []
        cached_velocity_results = {}
        cached_sim_results = {}
        
        if crossing_analysis and crossing_analysis.get("pressure_data_loaded"):
            pd = crossing_analysis.get("pressure_data", {})
            cached_pressure_results = pd.get("pressures", {})
            cached_time_hours = pd.get("time_hours", [])
            hd = crossing_analysis.get("head_data", {})
            if hd:
                cached_head_results = hd.get("heads", {}) or {}
            vd = crossing_analysis.get("velocity_data", {})
            if vd:
                cached_velocity_results = vd.get("velocities", {})
            
            # Construire le format sim_results pour export_critical_path_biaxial
            if cached_pressure_results and not cached_head_results:
                for node_id, series in cached_pressure_results.items():
                    elev = float(elev_by_node.get(str(node_id), 0.0))
                    cached_head_results[str(node_id)] = [float(p) + elev for p in (series or [])]

            cached_sim_results = {
                "node": {"pressure_ts": cached_pressure_results, "head_ts": cached_head_results},
                "link": {"velocity_ts": cached_velocity_results},
            }
            print(f"[DEBUG] Données récupérées depuis crossing_analysis: {len(cached_pressure_results)} nœuds, {len(cached_time_hours)} pas de temps")
        
        if critical_nodes and sources:
            print(f"[DEBUG] Lancement analyze_critical_hydraulic_paths...")
            
            critical_paths_analysis = analyze_critical_hydraulic_paths(
                inp_path=args.inp,
                pressure_results=cached_pressure_results if cached_pressure_results else {},
                head_results=cached_head_results if cached_head_results else None,
                critical_nodes=critical_nodes,
                sources=sources,
                time_hours=cached_time_hours if cached_time_hours else [],
                velocity_results=cached_velocity_results if cached_velocity_results else None,
                quick_mode=True,
            )
            
            print(f"[DEBUG] Résultat analyse: {len(critical_paths_analysis) if critical_paths_analysis else 0} chemins")
            
            # Générer un rapport texte des chemins critiques
            if critical_paths_analysis and outputs_dir is not None:
                paths_summary = format_critical_paths_summary(critical_paths_analysis)
                paths_report_path = outputs_dir / "rapports" / "chemins_critiques_analyse.txt"
                paths_report_path.parent.mkdir(parents=True, exist_ok=True)
                with paths_report_path.open("w", encoding="utf-8") as f:
                    f.write("\n".join(paths_summary))
                print(f"[DEBUG] Rapport texte généré: {paths_report_path}")
                
                # Note: Les graphiques chemin_critique_biaxial sont générés par high_res_output.py
                # On ne les génère pas ici pour éviter doublons et lenteur
                print(f"[DEBUG] Analyse terminée, graphiques générés par étape haute résolution")
                
        else:
            print(f"[DEBUG] Analyse ignorée - conditions non remplies")
    except Exception as e:
        import traceback
        print(f"[ERROR] Erreur analyse chemins critiques: {e}")
        print(traceback.format_exc())
        critical_paths_analysis = None
    conference = enrich_conference_with_graphs(
        conference=conference,
        final_analysis=final_analysis,
        velocity_hotspots=velocity_hotspots_data,
        curves_summary=curves_summary,
    )

    audit_report_path = None
    if not args.skip_audit_hydraulique:
        _progress(progress_cb, 85, "Génération du rapport d'audit hydraulique...")
        if float(args.time_step_s or 0) > 0:
            audit = run_hydraulic_audit(args.inp, time_step_s=args.time_step_s)
        else:
            audit = run_hydraulic_audit(args.inp)
        audit_report_path = write_hydraulic_audit_report(audit_report_target, audit)

    pressure_kpi_future = _non_conformity_kpis((future_analysis or {}).get("node_non_conformity", []))
    velocity_kpi_future = _non_conformity_kpis((future_analysis or {}).get("node_velocity_non_conformity", []))
    compare_future = None
    if future_analysis:
        gain_p_max = float(pressure_kpi_current["max_rate"] - pressure_kpi_future["max_rate"])
        gain_p_min = float(pressure_kpi_current["min_rate"] - pressure_kpi_future["min_rate"])
        gain_p_mean = float(pressure_kpi_current["mean_rate"] - pressure_kpi_future["mean_rate"])
        gain_v_max = float(velocity_kpi_current["max_rate"] - velocity_kpi_future["max_rate"])
        gain_v_min = float(velocity_kpi_current["min_rate"] - velocity_kpi_future["min_rate"])
        gain_v_mean = float(velocity_kpi_current["mean_rate"] - velocity_kpi_future["mean_rate"])
        has_gain = any(x > 0.05 for x in [gain_p_max, gain_p_min, gain_p_mean, gain_v_max, gain_v_min, gain_v_mean])
        compare_future = {
            "pressure": {
                "current": pressure_kpi_current,
                "future": pressure_kpi_future,
                "gain_max_pct": gain_p_max,
                "gain_min_pct": gain_p_min,
                "gain_mean_pct": gain_p_mean,
            },
            "velocity": {
                "current": velocity_kpi_current,
                "future": velocity_kpi_future,
                "gain_max_pct": gain_v_max,
                "gain_min_pct": gain_v_min,
                "gain_mean_pct": gain_v_mean,
            },
            "has_gain": bool(has_gain),
            "future_actions": list(future_build_actions or []),
            "agent_assessment": list(agent_variant_assessment or []),
            "selected_variant": selected_variant_label,
            "optimization_iterations": int(len(future_variants)),
        }

    _progress(progress_cb, 92, "Écriture des fichiers de sortie...")
    decision_audit_payload = {
        "timestamp": run_dt.isoformat(),
        "scenario": scenario_name,
        "project": str(getattr(args, "project", "") or ""),
        "decision_confidence": decision_confidence,
        "data_readiness": data_readiness,
        "contradictions": contradictions,
        "actions_by_horizon": actions_by_horizon,
        "traceable_actions": traceable_actions,
        "coordinator_decision": conference.get("coordinator_decision", ""),
    }
    decision_audit_log_path = write_decision_audit_log(
        project_dir=getattr(args, "project", ""),
        payload=decision_audit_payload,
    )
    append_actions_log(
        tech_log_path,
        section_title="Recommandations techniques",
        round_id=final["round"],
        verdict=final_analysis["verdict"],
        actions=final_actions_technique,
        coordinator_note=conference.get("coordinator_decision"),
        dialogue=conference.get("transcript", []),
        scenario_name=scenario_name,
    )
    append_actions_log(
        exploit_log_path,
        section_title="Recommandations exploitation",
        round_id=final["round"],
        verdict=final_analysis["verdict"],
        actions=final_actions_exploitation,
        coordinator_note=conference.get("coordinator_decision"),
        dialogue=conference.get("transcript", []),
        scenario_name=scenario_name,
    )
    report_params = {
        "profile": getattr(args, "profile", "N/A"),
        "scenario_name": scenario_name,
        "mode_pompe": args.mode_pompe,
        "time_step_s": float(args.time_step_s or 0),
        "max_rounds": int(args.max_rounds),
        "seuil": float(args.seuil),
        "seuil_max": float(args.seuil_max),
        "seuil_vitesse_min": float(args.seuil_vitesse_min),
        "seuil_vitesse_max": float(args.seuil_vitesse_max),
        "seuil_recurrence_pression": float(args.seuil_recurrence_pression),
        "seuil_recurrence_energie": float(args.seuil_recurrence_energie),
        "seuil_recurrence_vitesse": float(args.seuil_recurrence_vitesse),
        "comparatif_scope": args.comparatif_scope,
        "skip_courbes": bool(args.skip_courbes),
        "skip_audit_hydraulique": bool(args.skip_audit_hydraulique),
    }

    append_decision_report(
        decision_report_path,
        payload={
            "inp": args.inp,
            "scenario_name": scenario_name,
            "round": final["round"],
            "verdict": final_analysis["verdict"],
            "verdict_global": final_analysis.get("verdict_global", final_analysis["verdict"]),
            "consigne": consigne_finale,
            "mode_pompe": args.mode_pompe,
            "node_focus": node_id,
            "focus_pressure": final["focus_pressure"],
            "time_hour": final_analysis.get("time_hour"),
            "steps_total": final_analysis.get("steps_total"),
            "steps_valid": final_analysis.get("steps_valid"),
            "steps_invalid": final_analysis.get("steps_invalid"),
            "steps_non_ok": final_analysis.get("steps_non_ok"),
            "under_fmt": format_nodes(final_analysis["under"]),
            "over_fmt": format_nodes(final_analysis["over"]),
            "node_non_conformity": final_analysis.get("node_non_conformity", []),
            "node_velocity_non_conformity": final_analysis.get("node_velocity_non_conformity", []),
            "withdrawal_peaks": final_analysis.get("withdrawal_peaks", []),
            "seuil_min": args.seuil,
            "seuil_vitesse_min": args.seuil_vitesse_min,
            "seuil_vitesse_max": args.seuil_vitesse_max,
            "network_map_path": network_map_path,
            "network_map_future_path": network_map_future_path,
            "future_inp_path": future_inp_path,
            "future_verdict": (future_analysis or {}).get("verdict_global", (future_analysis or {}).get("verdict")),
            "compare_future": compare_future,
            "procedure_declenchee": procedure_declenchee,
            "recurrence_ratio_pct": f"{100.0 * float(pressure_diag.get('recurrence_ratio', 0.0)):.1f}",
            "seuil_recurrence_pression_pct": f"{100.0 * float(args.seuil_recurrence_pression):.0f}",
            "seuil_recurrence_energie_pct": f"{100.0 * float(args.seuil_recurrence_energie):.0f}",
            "agent_dialogue": conference.get("transcript", []),
            "agent_graph_notes": conference.get("graph_notes", []),
            "agent_theses": conference.get("theses", []),
            "decision_data_readiness": data_readiness,
            "asset_info": assets,
            "coordinator_decision": conference.get("coordinator_decision", ""),
            "agent_actions_technique": final_actions_technique,
            "agent_actions_exploitation": final_actions_exploitation,
            "decision_confidence": decision_confidence,
            "decision_contradictions": contradictions,
            "traceable_actions": traceable_actions,
            "actions_by_horizon": actions_by_horizon,
            "decision_audit_log_path": decision_audit_log_path,
            "pumping_context": pumping_context,
            "listing_non_conformites_path": (
                listing_report_path if bool(getattr(args, "generer_listing_non_conformites", False)) else None
            ),
            "zone_balance_nodes_csv": (curves_summary or {}).get("zone_balance_nodes_csv"),
            "params_used": report_params,
        },
    )
    if bool(getattr(args, "generer_listing_non_conformites", False)):
        write_non_conformity_listing_report(
            listing_report_path,
            payload={
                "inp": args.inp,
                "node_non_conformity": final_analysis.get("node_non_conformity", []),
                "node_velocity_non_conformity": final_analysis.get("node_velocity_non_conformity", []),
                "params_used": report_params,
            },
            threshold_pct=float(getattr(args, "seuil_listing_non_conformites", 20.0)),
        )

    if not args.no_console_output:
        print_decision(
            final=final,
            final_analysis=final_analysis,
            consigne_finale=consigne_finale,
            final_actions_technique=final_actions_technique,
            final_actions_exploitation=final_actions_exploitation,
            log_technique=tech_log_path,
            log_exploitation=exploit_log_path,
            rapport_decision=decision_report_path,
            carte_reseau_actuelle=network_map_path,
            carte_reseau_future=network_map_future_path,
            courbes_dir=(curves_summary or {}).get("output_dir"),
            courbes_index=(curves_summary or {}).get("index_csv"),
            courbes_overview=(curves_summary or {}).get("overview_png"),
            courbes_zone_balance_nodes_csv=(curves_summary or {}).get("zone_balance_nodes_csv"),
            courbes_compare_pressure=(curves_summary or {}).get("compare_pressure_png"),
            courbes_compare_velocity=(curves_summary or {}).get("compare_velocity_png"),
            courbes_pressure_profile=(curves_summary or {}).get("pressure_profile_png"),
            courbes_top_nodes=(curves_summary or {}).get("top_nodes_png"),
            courbes_profile_csv=(curves_summary or {}).get("profile_csv"),
            courbes_profile_summary_csv=(curves_summary or {}).get("profile_summary_csv"),
            courbes_count=(curves_summary or {}).get("files_count", 0),
            audit_report_path=audit_report_path,
            procedure_declenchee=procedure_declenchee,
            seuil_recurrence_pression=args.seuil_recurrence_pression,
            seuil_recurrence_energie=args.seuil_recurrence_energie,
            taux_non_conformite_global=pressure_diag.get("recurrence_ratio", 0.0),
            decision_data_readiness=data_readiness,
            scenario_name=scenario_name,
            compact=args.console_compact,
        )

    # Génération du document de synthèse multi-agents
    synthesis_path = None
    try:
        synthesis_path = generate_synthesis_from_project(
            project_dir=getattr(args, "project", None),
            date_str=run_dt.strftime("%Y-%m-%d"),
        )
        if synthesis_path and not args.no_console_output:
            print(f"Document de synthèse: {synthesis_path}")
    except Exception:
        synthesis_path = None

    _progress(progress_cb, 100, "Simulation terminée.")
    result = {
        "network": Path(args.inp).name,
        "scenario_name": scenario_name,
        "verdict": final_analysis.get("verdict_global", final_analysis["verdict"]),
        "consigne": consigne_finale,
        "critical_hour": (
            f"H+{float(final_analysis.get('time_hour')):.2f} h"
            if final_analysis.get("time_hour") is not None
            else "N/A"
        ),
        "procedure": procedure_declenchee,
        "decision_report": decision_report_path,
        "tech_log": tech_log_path,
        "exploit_log": exploit_log_path,
        "synthesis_report": synthesis_path or "N/A",
        "map_current": network_map_path,
        "map_future": network_map_future_path or "N/A",
        "map_branches": critical_branches_map_path or "N/A",
        "future_inp": future_inp_path or "N/A",
        "curves_dir": (curves_summary or {}).get("output_dir", "N/A"),
        "zone_balance_nodes_csv": (curves_summary or {}).get("zone_balance_nodes_csv", "N/A"),
        "audit_report": audit_report_path or "N/A",
        "decision_data_readiness": data_readiness,
        "decision_confidence": decision_confidence,
        "decision_contradictions": contradictions,
        "traceable_actions": traceable_actions,
        "actions_by_horizon": actions_by_horizon,
        "decision_audit_log": decision_audit_log_path,
        "pumping_context": pumping_context,
        "velocity_hotspots": velocity_hotspots_data,
        "critical_paths_analysis": critical_paths_analysis,
        "kpis": {
            "service": {
                "steps_total": int(final_analysis.get("steps_total", 0) or 0),
                "steps_valid": int(final_analysis.get("steps_valid", 0) or 0),
                "steps_non_ok": int(final_analysis.get("steps_non_ok", 0) or 0),
                "pressure_conformity_pct": (
                    100.0
                    * max(
                        0.0,
                        1.0
                        - (
                            float(final_analysis.get("steps_non_ok", 0) or 0)
                            / max(1.0, float(final_analysis.get("steps_valid", 0) or 0))
                        ),
                    )
                ),
                "verdict_global": final_analysis.get("verdict_global", final_analysis["verdict"]),
                "critical_hour_h": (
                    float(final_analysis.get("time_hour"))
                    if final_analysis.get("time_hour") is not None
                    else None
                ),
            },
            "hydraulique": {
                "node_under_count_critical_step": len(final_analysis.get("under", [])),
                "node_over_count_critical_step": len(final_analysis.get("over", [])),
                "worst_pressure_node": final_analysis.get("min_node"),
                "worst_pressure_m": float(final_analysis.get("min_p", 0.0) or 0.0),
                "pressure_recurrence_ratio_pct": 100.0 * float(pressure_diag.get("recurrence_ratio", 0.0) or 0.0),
                "persistent_under_nodes_count": len(pressure_diag.get("persistent_under_nodes", []) or []),
                "persistent_over_nodes_count": len(pressure_diag.get("persistent_over_nodes", []) or []),
            },
            "vitesse_risque": {
                "velocity_non_ok_nodes_count": len(
                    [x for x in final_analysis.get("node_velocity_non_conformity", []) if (x.get("non_ok_count", 0) or 0) > 0]
                ),
                "velocity_steps_non_ok": int(final_analysis.get("velocity_steps_non_ok", 0) or 0),
                "persistent_low_velocity_nodes_count": len(energy_diag.get("persistent_low_velocity_nodes", []) or []),
                "persistent_high_velocity_nodes_count": len(energy_diag.get("persistent_high_velocity_nodes", []) or []),
                "procedure_declenchee": bool(procedure_declenchee),
            },
            "comparatif_futur": compare_future or {},
        },
        "params_used": {
            "profile": getattr(args, "profile", "N/A"),
            "scenario_name": scenario_name,
            "mode_pompe": args.mode_pompe,
            "time_step_s": float(args.time_step_s or 0),
            "max_rounds": int(args.max_rounds),
            "seuil": float(args.seuil),
            "seuil_max": float(args.seuil_max),
            "seuil_vitesse_min": float(args.seuil_vitesse_min),
            "seuil_vitesse_max": float(args.seuil_vitesse_max),
            "seuil_recurrence_pression": float(args.seuil_recurrence_pression),
            "seuil_recurrence_energie": float(args.seuil_recurrence_energie),
            "seuil_recurrence_vitesse": float(args.seuil_recurrence_vitesse),
            "comparatif_scope": args.comparatif_scope,
            "skip_courbes": bool(args.skip_courbes),
            "skip_audit_hydraulique": bool(args.skip_audit_hydraulique),
            "inlet_demand_multiplier": float((assets or {}).get("inlet_demand_multiplier", 1.0) or 1.0),
        },
        "final_analysis": final_analysis,
        "pressure_diag": pressure_diag,
        "energy_diag": energy_diag,
        "crossing_analysis": crossing_analysis,
        "agent_conference": conference,
        "agent_dialogue": conference.get("transcript", []),
        "agent_theses": conference.get("theses", []),
        "agent_graph_notes": conference.get("graph_notes", []),
        "agent_actions_technique": final_actions_technique,
        "agent_actions_exploitation": final_actions_exploitation,
        "future_variants": [
            {
                "key": str(v.get("key", "")),
                "label": str(v.get("label", "")),
                "score": float(v.get("score", 0.0) or 0.0),
                "pressure_kpi": dict(v.get("pressure_kpi", {}) or {}),
                "velocity_kpi": dict(v.get("velocity_kpi", {}) or {}),
            }
            for v in list(future_variants or [])
        ],
        "coordinator": {
            "proposals_count": len(coordinator_proposals),
            "proposals": coordinator_proposals[:20],
            "report": coordinator_report_text,
        },
    }

    # Write KPIs to database if enabled
    if not getattr(args, "skip_db_write", False):
        _write_kpis_to_database(result, args, run_dt)

    return result

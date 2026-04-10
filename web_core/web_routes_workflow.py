"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 10/04/2026
Date de modification : 10/04/2026
Descriptif        : Points d'entrée API pour le workflow de simulation, l'extraction documentaire et la gestion des données projets.
"""

from __future__ import annotations
import json
import os
import threading
from pathlib import Path
from datetime import datetime
from flask import jsonify, request

from core.decision_readiness import evaluate_data_readiness
from core.decision_intelligence import build_workflow_readiness_gate
from core.project_manager import ensure_units_reference
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
from web_core.web_simulation_pipeline import run_web_simulation, set_progress_callback
from web_core.web_routes_utils import (
    _safe_filename, _as_float, _as_bool, _get_first, _normalize_pump_mode,
    _normalize_time_step_seconds, _normalize_datetime_text, _to_web_path,
    _extract_pdf_pages_text, _extract_text_from_document, _extract_simulation_insights,
    _apply_document_thresholds, _read_daily_csv, _write_daily_csv, _m3_h_to_l_s,
    _l_s_to_m3_h, _load_business_bounds, _save_business_bounds, _load_latest_document_insights
)

def register_workflow_routes(app):
    @app.route('/run_simulation', methods=['POST'])
    def run_simulation():
        """Lance une simulation hydraulique isolée ou paramétrée via l'interface web."""
        try:
            body = request.get_json(silent=True) or {}
            p_id = str(body.get('project_id', '')).strip()
            if not p_id or not Path(f"projects/{p_id}").exists():
                return jsonify({'error': 'Projet non trouvé'}), 404

            p_path = f"projects/{p_id}"
            inps = sorted(Path(p_path).joinpath('data').glob('*.inp'))
            if not inps: return jsonify({'error': 'Fichier INP absent'}), 400
            
            readi = evaluate_data_readiness(p_path, str(inps[0]))
            gate = build_workflow_readiness_gate(readi)
            
            def run_async():
                try:
                    cfg = {k: body.get(k) for k in ['scenario','pumpMode','pressureMin','pressureMax','velocityMin','velocityMax','consigneStart','maxRounds','timeStep']}
                    sim_cfg = {
                        'scenario': _get_first(body, ['scenario','scenario_name'], 'normal'),
                        'mode_pompe': _normalize_pump_mode(_get_first(body, ['pumpMode','mode_pompe'])),
                        'seuil': float(_get_first(body, ['pressureMin','pressure_min'], 20)),
                        'time_step_s': _normalize_time_step_seconds(_get_first(body, ['timeStep','time_step'], 0)),
                        'max_rounds': int(_get_first(body, ['maxRounds','max_rounds'], 10))
                    }
                    sim_cfg, _ = _apply_document_thresholds(body, Path(p_path), sim_cfg)
                    
                    def cb(p, m):
                        with open(f'{p_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                            json.dump({'status': 'running', 'progress': p, 'message': m}, f, ensure_ascii=False)
                    
                    set_progress_callback(cb)
                    results = run_web_simulation(p_id, str(inps[0]), sim_cfg['scenario'], sim_cfg)
                    with open(f'{p_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({'status': 'completed', 'progress': 100, 'results': results}, f, ensure_ascii=False)
                except Exception as e:
                    with open(f'{p_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({'status': 'error', 'error': str(e)}, f, ensure_ascii=False)

            threading.Thread(target=run_async, daemon=True).start()
            return jsonify({'success': True, 'mode': 'decisional' if gate.get('is_decisional') else 'indicative'})
        except Exception as e: return jsonify({'error': str(e)}), 500

    @app.route('/extract_simulation_document', methods=['POST'])
    def extract_simulation_document():
        """Analyse un document technique (PDF/Docx) pour en extraire des paramètres hydrauliques."""
        try:
            p_id = str(request.form.get('project_id', '')).strip()
            if 'document' not in request.files: return jsonify({'error': 'Fichier manquant'}), 400
            file = request.files['document']
            ext = Path(file.filename).suffix.lower()
            ex_dir = Path(f"projects/{p_id}/inputs/extracted"); ex_dir.mkdir(parents=True, exist_ok=True)
            s_path = ex_dir / _safe_filename(file.filename); file.save(str(s_path))
            
            pgs = _extract_pdf_pages_text(s_path) if ext==".pdf" else []
            txt = "\n".join([p["text"] for p in pgs]) if pgs else _extract_text_from_document(s_path, ext)
            ins = _extract_simulation_insights(txt, pgs)
            
            out = {"file": s_path.name, "insights": ins, "preview": txt[:3000]}
            (ex_dir / "document_insights_latest.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
            return jsonify({'success': True, 'insights': ins, 'quality': ins.get('data_quality')})
        except Exception as e: return jsonify({'error': str(e)}), 500

    @app.route('/get_daily_inputs/<project_id>', methods=['GET'])
    def get_daily_inputs(project_id):
        """Récupère les chroniques journalières enregistrées pour un projet."""
        try:
            p_path = Path('projects') / str(project_id)
            d_dir = p_path / 'inputs' / 'daily'
            rows_p = _read_daily_csv(d_dir / "pressure_timeseries.csv", "pression_bar")
            rows_i = _read_daily_csv(d_dir / "inlet_flow_timeseries.csv", "debit_m3_h")
            for r in rows_i: r["debit_ls"] = f"{_m3_h_to_l_s(r.get('debit_m3_h')):.2f}"
            return jsonify({"success": True, "pressure_rows": rows_p, "inlet_rows": rows_i})
        except Exception as e: return jsonify({"error": str(e)}), 500

    @app.route('/save_daily_inputs/<project_id>', methods=['POST'])
    def save_daily_inputs(project_id):
        """Met à jour les chroniques journalières (pression, débit, demande) du projet."""
        try:
            body = request.get_json() or {}; p_path = Path('projects') / str(project_id)
            d_dir = p_path / 'inputs' / 'daily'; d_dir.mkdir(parents=True, exist_ok=True)
            for r in body.get("inlet_rows", []): r["debit_m3_h"] = f"{_l_s_to_m3_h(r.get('debit_ls')):.2f}"
            _write_daily_csv(d_dir / "pressure_timeseries.csv", body.get("pressure_rows", []), "pression_bar", "GD03PP")
            _write_daily_csv(d_dir / "inlet_flow_timeseries.csv", body.get("inlet_rows", []), "debit_m3_h", "RV800_OUTLET")
            return jsonify({"success": True})
        except Exception as e: return jsonify({"error": str(e)}), 500

    @app.route('/simulation_status/<project_id>')
    def simulation_status(project_id):
        """Consulte l'état d'avancement de la simulation asynchrone en cours."""
        s_file = f'projects/{project_id}/simulation_status.json'
        if os.path.exists(s_file):
            with open(s_file, 'r', encoding='utf-8') as f: return jsonify(json.load(f))
        return jsonify({'status': 'not_started'})

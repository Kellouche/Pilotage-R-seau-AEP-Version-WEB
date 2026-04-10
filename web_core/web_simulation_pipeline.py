"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Pipeline de simulation principal pour l'interface Web HydroPilot.
"""

import json
from pathlib import Path

from core.simulation_pipeline import execute_simulation
from core.high_res_output import generate_high_res_outputs, is_high_res_enabled
from web_core.web_simulation_utils import (
    update_progress,
    _build_args,
)
from web_core.web_payload_builder import _build_web_payload

class WebSimulationPipeline:
    """Gère le cycle de vie complet d'une simulation web multi-agents."""
    def __init__(self, project_id, inp_path):
        self.project_id = project_id
        self.inp_path = inp_path
        self.project_path = Path("projects") / project_id

    def run_web_simulation(self, scenario="normal", config_overrides=None):
        """Lance l'exécution de la simulation et génère les sorties web."""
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
    """Interface fonctionnelle pour le pipeline de simulation web."""
    pipeline = WebSimulationPipeline(project_id, inp_path)
    return pipeline.run_web_simulation(scenario=scenario, config_overrides=config_overrides)

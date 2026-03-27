import argparse
import json
from pathlib import Path

from core.hydraulic_audit import DEFAULT_HYDRAULIC_AUDIT_PATH
from core.network_map import DEFAULT_NETWORK_MAP_FUTURE_PATH, DEFAULT_NETWORK_MAP_PATH
from core.performance_curves import DEFAULT_PRESSURE_VELOCITY_DIR
from core.reporting import (
    DEFAULT_DECISION_REPORT_PATH,
    DEFAULT_EXPLOIT_LOG_PATH,
    DEFAULT_TECH_LOG_PATH,
)
from core.simulation_profiles import available_profiles


CONFIG_KEYS = [
    "project",
    "scenario_name",
    "inp",
    "pump_id",
    "node_id",
    "mode_pompe",
    "seuil",
    "seuil_max",
    "seuil_vitesse_min",
    "seuil_vitesse_max",
    "speed_start",
    "speed_min",
    "speed_max",
    "speed_step",
    "time_step_s",
    "etat_start",
    "max_rounds",
    "log_technique",
    "log_exploitation",
    "rapport_decision",
    "rapport_listing_non_conformites",
    "generer_listing_non_conformites",
    "seuil_listing_non_conformites",
    "carte_reseau",
    "carte_reseau_futur",
    "seuil_recurrence_pression",
    "seuil_recurrence_energie",
    "seuil_recurrence_vitesse",
    "courbes_dir",
    "skip_courbes",
    "comparatif_scope",
    "rapport_audit_hydraulique",
    "skip_audit_hydraulique",
    "console_compact",
    "scenarios_dir",
]


def config_from_args(args):
    out = {}
    for key in CONFIG_KEYS:
        if hasattr(args, key):
            out[key] = getattr(args, key)
    return out


def apply_config_to_args(args, data):
    if not isinstance(data, dict):
        return args
    for key in CONFIG_KEYS:
        if key in data and hasattr(args, key):
            setattr(args, key, data[key])
    return args


def load_config_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_config_json(path, payload):
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Orchestration multi-agents Énergie <-> Pression pour aide à la décision."
    )
    parser.add_argument("--inp", default="data/reseau_test.inp", help="Chemin du fichier .inp")
    parser.add_argument("--project", default=None, help="Répertoire projet (projects/<nom>).")

    parser.add_argument("--scenario-name", default=None, help="Nom du scenario utilise pour cette simulation.")
    parser.add_argument("--pump-id", default=None, help="ID de la pompe (auto si omis)")
    parser.add_argument("--node-id", default=None, help="Nœud focus (auto si omis)")
    parser.add_argument("--mode-pompe", choices=["onoff", "speed"], default="onoff")
    parser.add_argument("--seuil", type=float, default=20.0)
    parser.add_argument("--seuil-max", type=float, default=70.0)
    parser.add_argument("--seuil-vitesse-min", type=float, default=0.30)
    parser.add_argument("--seuil-vitesse-max", type=float, default=2.00)
    parser.add_argument("--speed-start", type=float, default=0.80)
    parser.add_argument("--speed-min", type=float, default=0.40)
    parser.add_argument("--speed-max", type=float, default=1.20)
    parser.add_argument("--speed-step", type=float, default=0.05)
    parser.add_argument("--time-step-s", type=float, default=0.0, help="Pas de temps hydraulique en secondes (0 = INP)")
    parser.add_argument("--etat-start", type=int, default=1)
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--list-elements", action="store_true")
    parser.add_argument("--log-technique", default=DEFAULT_TECH_LOG_PATH)
    parser.add_argument("--log-exploitation", default=DEFAULT_EXPLOIT_LOG_PATH)
    parser.add_argument("--rapport-decision", default=DEFAULT_DECISION_REPORT_PATH)
    parser.add_argument("--rapport-listing-non-conformites", default="reports/rapports/non_conformites_listing.txt")
    parser.add_argument("--generer-listing-non-conformites", action="store_true")
    parser.add_argument("--seuil-listing-non-conformites", type=float, default=20.0)
    parser.add_argument("--carte-reseau", default=DEFAULT_NETWORK_MAP_PATH)
    parser.add_argument("--carte-reseau-futur", default=DEFAULT_NETWORK_MAP_FUTURE_PATH)
    parser.add_argument("--seuil-recurrence-pression", type=float, default=0.20)
    parser.add_argument("--seuil-recurrence-energie", type=float, default=0.20)
    parser.add_argument("--seuil-recurrence-vitesse", type=float, default=0.20)
    parser.add_argument("--courbes-dir", default=DEFAULT_PRESSURE_VELOCITY_DIR)
    parser.add_argument("--skip-courbes", action="store_true")
    parser.add_argument("--comparatif-scope", choices=["demand-only", "all"], default="demand-only")
    parser.add_argument("--rapport-audit-hydraulique", default=DEFAULT_HYDRAULIC_AUDIT_PATH)
    parser.add_argument("--skip-audit-hydraulique", action="store_true")
    parser.add_argument("--profile", choices=available_profiles(), default=None)
    parser.add_argument("--config-json", default=None)
    parser.add_argument("--save-config-json", default=None)
    parser.add_argument("--launcher", action="store_true")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--no-console-output", action="store_true")
    parser.add_argument("--console-compact", action="store_true")
    return parser

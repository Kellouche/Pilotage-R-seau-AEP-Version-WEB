"""
Fonctions orphelines déplacées depuis core/app_config.py

Raison: Pipeline argparse abandonné au profit de Flask. Ces fonctions
permettaient de transférer des configs entre argparse et des dicts.
Audit: 2026-03-29
"""
import json
from pathlib import Path


CONFIG_KEYS = [
    "project", "scenario_name", "inp", "pump_id", "node_id",
    "mode_pompe", "seuil", "seuil_max", "seuil_vitesse_min",
    "seuil_vitesse_max", "speed_start", "speed_min", "speed_max",
    "speed_step", "time_step_s", "etat_start", "max_rounds",
    "log_technique", "log_exploitation", "rapport_decision",
    "rapport_listing_non_conformites", "generer_listing_non_conformites",
    "seuil_listing_non_conformites", "carte_reseau", "carte_reseau_futur",
    "seuil_recurrence_pression", "seuil_recurrence_energie",
    "seuil_recurrence_vitesse", "courbes_dir", "skip_courbes",
    "comparatif_scope", "rapport_audit_hydraulique", "skip_audit_hydraulique",
    "console_compact", "scenarios_dir",
]


def config_from_args(args):
    """Extrait les clés de config depuis un namespace argparse."""
    out = {}
    for key in CONFIG_KEYS:
        if hasattr(args, key):
            out[key] = getattr(args, key)
    return out


def apply_config_to_args(args, data):
    """Applique un dict de config sur un namespace argparse."""
    if not isinstance(data, dict):
        return args
    for key in CONFIG_KEYS:
        if key in data and hasattr(args, key):
            setattr(args, key, data[key])
    return args


def save_config_json(path, payload):
    """Sauvegarde un dict en JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

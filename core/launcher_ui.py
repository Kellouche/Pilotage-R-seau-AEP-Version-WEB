import json
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.decision_readiness import INPUT_REQUIREMENTS, missing_inputs_user_lines


def _libelle_mode_pompe(value):
    v = str(value).strip().lower()
    if v == "onoff":
        return "Marche/Arrêt"
    if v == "speed":
        return "Vitesse variable"
    return str(value)


def _libelle_portee_comparatif(value):
    v = str(value).strip().lower()
    if v == "all":
        return "Toutes les jonctions"
    if v == "demand-only":
        return "Jonctions avec demande"
    return str(value)


def _oui_non(value):
    return "Oui" if bool(value) else "Non"


def _missing_inputs_bullets(readiness):
    missing = list((readiness or {}).get("missing_inputs", []) or [])
    if not missing:
        return ["- Non précisées"]
    lines = []
    for key in missing:
        meta = INPUT_REQUIREMENTS.get(key, {})
        label = str(meta.get("label", key))
        lines.append(f"- {label}")
    return lines


def _fields_schema():
    return [
        {"name": "inp", "label": "Fichier INP", "type": "str"},
        {"name": "mode_pompe", "label": "Mode de pilotage pompe", "type": "choice", "choices": ["onoff", "speed"]},
        {"name": "seuil", "label": "Seuil pression min (m)", "type": "float"},
        {"name": "seuil_max", "label": "Seuil pression max (m)", "type": "float"},
        {"name": "seuil_vitesse_min", "label": "Seuil vitesse min (m/s)", "type": "float"},
        {"name": "seuil_vitesse_max", "label": "Seuil vitesse max (m/s)", "type": "float"},
        {"name": "speed_start", "label": "Vitesse départ", "type": "float"},
        {"name": "speed_min", "label": "Vitesse min", "type": "float"},
        {"name": "speed_max", "label": "Vitesse max", "type": "float"},
        {"name": "speed_step", "label": "Pas vitesse", "type": "float"},
        {"name": "time_step_s", "label": "Pas de temps (s)", "type": "float"},
        {"name": "etat_start", "label": "État initial (onoff)", "type": "int"},
        {"name": "max_rounds", "label": "Nombre d'itérations", "type": "int"},
        {"name": "generer_listing_non_conformites", "label": "Générer listing non-conformités", "type": "bool"},
        {"name": "seuil_listing_non_conformites", "label": "Seuil listing non-conformités (%)", "type": "float"},
        {"name": "rapport_listing_non_conformites", "label": "Rapport listing détaillé", "type": "str"},
        {"name": "seuil_recurrence_pression", "label": "Seuil récurrence pression", "type": "float"},
        {"name": "seuil_recurrence_energie", "label": "Seuil récurrence énergie", "type": "float"},
        {"name": "seuil_recurrence_vitesse", "label": "Seuil récurrence vitesse", "type": "float"},
        {"name": "comparatif_scope", "label": "Portée du comparatif", "type": "choice", "choices": ["demand-only", "all"]},
        {"name": "skip_courbes", "label": "Ignorer les courbes", "type": "bool"},
        {"name": "skip_audit_hydraulique", "label": "Ignorer l'audit hydraulique", "type": "bool"},
        {"name": "console_compact", "label": "Console compacte", "type": "bool"},
    ]


def _to_typed(raw, typ):
    if typ == "float":
        return float(raw)
    if typ == "int":
        return int(float(raw))
    if typ == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in {"1", "true", "vrai", "yes", "oui", "on"}
    return str(raw)


def _center_window(window, width, height, parent=None):
    window.update_idletasks()
    if parent is None:
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        x = max(0, int((screen_w - width) / 2))
        y = max(0, int((screen_h - height) / 2))
    else:
        parent.update_idletasks()
        x = parent.winfo_x() + max(0, int((parent.winfo_width() - width) / 2))
        y = parent.winfo_y() + max(0, int((parent.winfo_height() - height) / 2))
    window.geometry(f"{width}x{height}+{x}+{y}")

PROFILE_PRESETS = {
    "normal": {
        "mode_pompe": "speed",
        "seuil": 20.0,
        "seuil_max": 70.0,
        "seuil_vitesse_min": 0.30,
        "seuil_vitesse_max": 2.00,
        "speed_start": 0.80,
        "speed_min": 0.40,
        "speed_max": 1.20,
        "speed_step": 0.05,
        "time_step_s": 0,
        "etat_start": 1,
        "max_rounds": 3,
        "seuil_recurrence_pression": 0.20,
        "seuil_recurrence_energie": 0.20,
        "seuil_recurrence_vitesse": 0.20,
        "comparatif_scope": "demand-only",
        "console_compact": True,
    },
    "pointe": {
        "mode_pompe": "speed",
        "seuil": 22.0,
        "seuil_max": 72.0,
        "seuil_vitesse_min": 0.35,
        "seuil_vitesse_max": 2.00,
        "speed_start": 0.95,
        "speed_min": 0.50,
        "speed_max": 1.30,
        "speed_step": 0.05,
        "time_step_s": 0,
        "etat_start": 1,
        "max_rounds": 5,
        "seuil_recurrence_pression": 0.15,
        "seuil_recurrence_energie": 0.15,
        "seuil_recurrence_vitesse": 0.15,
        "comparatif_scope": "all",
        "console_compact": True,
    },
    "nuit": {
        "mode_pompe": "speed",
        "seuil": 18.0,
        "seuil_max": 60.0,
        "seuil_vitesse_min": 0.25,
        "seuil_vitesse_max": 1.50,
        "speed_start": 0.65,
        "speed_min": 0.35,
        "speed_max": 1.00,
        "speed_step": 0.05,
        "time_step_s": 0,
        "etat_start": 1,
        "max_rounds": 3,
        "seuil_recurrence_pression": 0.25,
        "seuil_recurrence_energie": 0.25,
        "seuil_recurrence_vitesse": 0.25,
        "comparatif_scope": "demand-only",
        "console_compact": True,
    },
    "urgence": {
        "mode_pompe": "onoff",
        "seuil": 20.0,
        "seuil_max": 75.0,
        "seuil_vitesse_min": 0.30,
        "seuil_vitesse_max": 2.20,
        "speed_start": 0.80,
        "speed_min": 0.40,
        "speed_max": 1.20,
        "speed_step": 0.05,
        "time_step_s": 0,
        "etat_start": 1,
        "max_rounds": 1,
        "seuil_recurrence_pression": 0.10,
        "seuil_recurrence_energie": 0.10,
        "seuil_recurrence_vitesse": 0.10,
        "comparatif_scope": "all",
        "console_compact": True,
    },
}


def available_profiles():
    return sorted(PROFILE_PRESETS.keys())


def apply_profile(args, profile_name):
    preset = PROFILE_PRESETS.get(str(profile_name or "").strip().lower())
    if not preset:
        return args
    for key, value in preset.items():
        if hasattr(args, key):
            setattr(args, key, value)
    return args

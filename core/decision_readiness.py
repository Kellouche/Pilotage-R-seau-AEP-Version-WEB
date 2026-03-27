import csv
import json
from pathlib import Path


DEFAULT_RULES_PATH = Path("config") / "rules_minimum_decision.json"
VALID_QUALITY_FLAGS = {"ok", "valide", "validé", "admis", "approved"}

INPUT_REQUIREMENTS = {
    "inp_model": {
        "label": "Modèle hydraulique INP",
        "definition": "Fichier EPANET du réseau (topologie, paramètres et options de simulation).",
        "expected_file": "projects/<projet>/data/<reseau>.inp",
    },
    "pressure_timeseries_min_3_points": {
        "label": "Série temporelle de pression (>= 3 points)",
        "definition": "Mesures de pression horodatées sur un ou plusieurs nœuds pour caler/qualifier la décision.",
        "expected_file": "projects/<projet>/inputs/daily/pressure_timeseries.csv",
    },
    "inlet_flow_timeseries": {
        "label": "Série temporelle de débit entrant",
        "definition": "Mesures de débit d'alimentation (entrée réservoir/station) horodatées.",
        "expected_file": "projects/<projet>/inputs/daily/inlet_flow_timeseries.csv",
    },
    "hourly_demand_pattern": {
        "label": "Profil horaire de demande",
        "definition": "Répartition horaire de la consommation (24 h) via [PATTERNS] dans l'INP ou CSV dédié.",
        "expected_file": "projects/<projet>/inputs/daily/hourly_demand_pattern.csv",
    },
}


def _load_rules(rules_path=None):
    p = Path(rules_path) if rules_path else DEFAULT_RULES_PATH
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _count_csv_rows(csv_path):
    try:
        with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            rows = [r for r in reader if any(str(c).strip() for c in r)]
        if not rows:
            return 0
        # Ignore header-like first line.
        return max(0, len(rows) - 1)
    except Exception:
        return 0


def _count_validated_csv_rows(csv_path):
    try:
        p = Path(csv_path)
        raw = p.read_text(encoding="utf-8-sig")
        if not raw.strip():
            return 0
        sample = raw[:2048]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        except Exception:
            class _FallbackDialect(csv.Dialect):
                delimiter = ";"
                quotechar = '"'
                escapechar = None
                doublequote = True
                skipinitialspace = False
                lineterminator = "\n"
                quoting = csv.QUOTE_MINIMAL
            dialect = _FallbackDialect

        with p.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, dialect=dialect)
            if not reader.fieldnames:
                return 0
            quality_key = None
            for name in reader.fieldnames:
                if str(name).strip().lower() == "qualite":
                    quality_key = name
                    break
            if not quality_key:
                return _count_csv_rows(csv_path)
            count = 0
            for row in reader:
                if not row:
                    continue
                quality = str(row.get(quality_key, "")).strip().lower()
                if quality in VALID_QUALITY_FLAGS:
                    count += 1
            return count
    except Exception:
        return 0


def _inp_has_patterns(inp_path):
    p = Path(inp_path)
    if not p.exists():
        return False
    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return False
    in_patterns = False
    count = 0
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("["):
            in_patterns = line.upper().startswith("[PATTERNS]")
            continue
        if not in_patterns:
            continue
        if line.startswith(";"):
            continue
        count += 1
    return count > 0


def evaluate_data_readiness(project_dir=None, inp_path=None, rules_path=None):
    rules = _load_rules(rules_path)
    rule = dict(rules.get("decision_status_rule", {}) or {})
    required_inputs = list(rule.get("required_inputs", []) or [])
    ok_status = str(rule.get("if_all_present", "admissible_exploitation"))
    ko_status = str(rule.get("else", "indicatif_uniquement"))
    min_window_h = int(rules.get("minimum_calibration_window_h", 24) or 24)

    proj = Path(project_dir) if project_dir else None
    inp = Path(inp_path) if inp_path else None
    if inp is None and proj is not None:
        # Fallback to first INP in project data.
        data_dir = proj / "data"
        candidates = sorted(data_dir.glob("*.inp")) if data_dir.exists() else []
        if candidates:
            inp = candidates[0]

    daily_dir = (proj / "inputs" / "daily") if proj is not None else None
    checks = {}

    # 1) INP model.
    inp_ok = bool(inp and inp.exists())
    checks["inp_model"] = {
        "ok": inp_ok,
        "detail": str(inp) if inp_ok else "INP absent",
    }

    # 2) Pressure timeseries with at least 3 points.
    pressure_points = 0
    pressure_file = None
    if daily_dir and daily_dir.exists():
        preferred = daily_dir / "pressure_timeseries.csv"
        if preferred.exists():
            pressure_file = preferred
        else:
            candidates = sorted(daily_dir.glob("*pressure*.csv"))
            if candidates:
                pressure_file = candidates[0]
    if pressure_file:
        pressure_points = _count_validated_csv_rows(pressure_file)
    p_ok = pressure_points >= 3
    checks["pressure_timeseries_min_3_points"] = {
        "ok": p_ok,
        "detail": f"{pressure_points} point(s)" + (f" via {pressure_file.name}" if pressure_file else ""),
    }

    # 3) Inlet flow timeseries.
    inlet_points = 0
    inlet_file = None
    if daily_dir and daily_dir.exists():
        preferred = daily_dir / "inlet_flow_timeseries.csv"
        if preferred.exists():
            inlet_file = preferred
        else:
            candidates = sorted(daily_dir.glob("*inlet*flow*.csv"))
            if not candidates:
                candidates = sorted(daily_dir.glob("*flow*.csv"))
            if candidates:
                inlet_file = candidates[0]
    if inlet_file:
        inlet_points = _count_validated_csv_rows(inlet_file)
    checks["inlet_flow_timeseries"] = {
        "ok": inlet_points >= 1,
        "detail": f"{inlet_points} point(s)" + (f" via {inlet_file.name}" if inlet_file else ""),
    }

    # 4) Hourly demand pattern either in INP [PATTERNS] or external CSV.
    demand_csv_points = 0
    demand_file = None
    if daily_dir and daily_dir.exists():
        preferred = daily_dir / "hourly_demand_pattern.csv"
        if preferred.exists():
            demand_file = preferred
        else:
            candidates = sorted(daily_dir.glob("*demand*pattern*.csv"))
            if candidates:
                demand_file = candidates[0]
    if demand_file:
        demand_csv_points = _count_csv_rows(demand_file)
    pat_ok_inp = _inp_has_patterns(inp) if inp else False
    checks["hourly_demand_pattern"] = {
        "ok": bool(pat_ok_inp or demand_csv_points >= 24),
        "detail": (
            "patterns INP: OUI"
            if pat_ok_inp
            else f"CSV points={demand_csv_points}" + (f" via {demand_file.name}" if demand_file else "")
        ),
    }

    available = [k for k, v in checks.items() if bool(v.get("ok"))]
    missing = [k for k in required_inputs if not bool(checks.get(k, {}).get("ok"))]
    status = ok_status if not missing else ko_status

    notes = []
    if pressure_points > 0 and pressure_points < min_window_h:
        notes.append(
            f"Fenetre pression courte: {pressure_points} point(s), cible minimale recommandee {min_window_h}."
        )

    return {
        "status": status,
        "required_inputs": required_inputs,
        "available_inputs": available,
        "missing_inputs": missing,
        "checks": checks,
        "minimum_calibration_window_h": min_window_h,
        "notes": notes,
    }


def readiness_summary_lines(readiness):
    r = dict(readiness or {})
    lines = [f"Statut decision: {r.get('status', 'indicatif_uniquement')}"]
    missing = list(r.get("missing_inputs", []) or [])
    if missing:
        lines.append("Données minimales manquantes:")
        for key in missing:
            meta = INPUT_REQUIREMENTS.get(key, {})
            label = meta.get("label", key)
            definition = meta.get("definition", "Définition non disponible.")
            expected = meta.get("expected_file", "Fichier non défini.")
            lines.append(f"- {label}")
            lines.append(f"  Définition: {definition}")
            lines.append(f"  Fichier attendu: {expected}")
        lines.append("Gabarits disponibles: config/scenario_template.json, config/rules_minimum_decision.json")
    checks = dict(r.get("checks", {}) or {})
    for k in sorted(checks.keys()):
        c = checks[k]
        lines.append(f"- {k}: {'OK' if c.get('ok') else 'NON'} ({c.get('detail', 'N/A')})")
    for note in list(r.get("notes", []) or []):
        lines.append(f"Note: {note}")
    return lines


def missing_inputs_user_lines(readiness):
    r = dict(readiness or {})
    missing = list(r.get("missing_inputs", []) or [])
    if not missing:
        return ["Aucune donnée minimale manquante."]
    lines = []
    for key in missing:
        meta = INPUT_REQUIREMENTS.get(key, {})
        label = meta.get("label", key)
        definition = meta.get("definition", "Définition non disponible.")
        expected = meta.get("expected_file", "Fichier non défini.")
        lines.append(f"- {label}: {definition}")
        lines.append(f"  -> À préparer: {expected}")
    lines.append("Gabarits prêts: config/scenario_template.json et config/rules_minimum_decision.json")
    return lines

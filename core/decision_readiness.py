"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-23
Objet : Contrôle des données terrain exigées pour le mode décisionnel, et mise à niveau à la lecture
        des résultats calculés avant l'ajout du critère d'accord entre relevés et calcul (ADR 0010).
"""

import csv
import json
import logging
from pathlib import Path

from core.calage_terrain import concordance

DEFAULT_RULES_PATH = Path("config") / "rules_minimum_decision.json"
logger = logging.getLogger(__name__)

# Exigences appliquées quand le fichier de règles manque, est illisible ou n'exige rien : les mêmes que
# celles livrées. Un fichier perdu ne doit jamais suffire à déclarer un résultat « décisionnel ».
REGLES_DE_REPLI = {
    "decision_status_rule": {
        "required_inputs": [
            "inp_model",
            "pressure_timeseries_min_3_points",
            "inlet_flow_timeseries",
            "hourly_demand_pattern",
        ],
        "concordance_requise": True,
        "if_all_present": "admissible_exploitation",
        "else": "indicatif_uniquement",
    },
    "minimum_calibration_window_h": 24,
}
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
    "releves_concordants": {
        "label": "Accord entre relevés et calcul",
        "definition": "Pressions et débits relevés dans les tolérances du guide CWMAG 2020 (ADR 0010).",
        "expected_file": "écran « Données terrain » de l'atelier",
    },
}


def _load_rules(rules_path=None):
    p = Path(rules_path) if rules_path else DEFAULT_RULES_PATH
    try:
        regles = json.loads(p.read_text(encoding="utf-8"))
        if regles["decision_status_rule"]["required_inputs"]:
            return regles
        motif = "aucune donnée exigée"
    except (OSError, ValueError, KeyError, TypeError) as erreur:
        motif = f"{type(erreur).__name__}: {erreur}"
    logger.warning("Règles de décision inutilisables (%s) : exigences de repli appliquées. %s", p, motif)
    return REGLES_DE_REPLI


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
    # 5) Accord entre relevés et calcul (ADR 0010) : évalué seulement quand tout le reste est présent.
    if rule.get("concordance_requise") and not missing and proj is not None:
        checks["releves_concordants"] = concordance(proj)
        required_inputs.append("releves_concordants")
        (available if checks["releves_concordants"]["ok"] else missing).append("releves_concordants")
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



ACCORD_NON_VERIFIE = "non vérifié : calcul antérieur à ce contrôle, à relancer"


def completer_criteres_anterieurs(resultats):
    """Résultat calculé avant l'ADR 0010 : l'accord entre relevés et calcul y est dit non vérifié.

    Sans cela, il s'afficherait « décisionnel » sur quatre critères à côté d'un calcul récent qui en
    compte cinq. Rien n'est recalculé ni réécrit : seul ce qui est rendu à l'écran est complété.
    """
    rapport = resultats.get("desktop_result") or {}
    controle = rapport.get("decision_data_readiness") or {}
    verifs = controle.get("checks") or {}
    exige = (_load_rules().get("decision_status_rule") or {}).get("concordance_requise")
    if not exige or not verifs or "releves_concordants" in verifs or controle.get("missing_inputs"):
        return resultats
    verifs["releves_concordants"] = {"ok": False, "detail": ACCORD_NON_VERIFIE, "non_verifie": True}
    controle["required_inputs"] = [*(controle.get("required_inputs") or []), "releves_concordants"]
    controle["missing_inputs"] = ["releves_concordants"]
    controle["status"] = "indicatif_uniquement"
    portail = (resultats.get("workflow") or {}).get("readiness_gate")
    if portail:
        portail.update(status="indicatif_uniquement", missing_inputs=["releves_concordants"], can_run=False)
    for porteur in (rapport, resultats, resultats.get("decision_intelligence") or {}):
        for cle in ("decision_confidence", "confidence"):
            confiance = porteur.get(cle)
            if isinstance(confiance, dict) and "status_data" in confiance:
                confiance["status_data"] = "indicatif_uniquement"
    return resultats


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

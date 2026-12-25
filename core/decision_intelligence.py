from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json
import math


def _clamp(value, low=0.0, high=100.0):
    return max(low, min(high, float(value)))


def _is_missing_value(value):
    if value is None:
        return True
    try:
        v = float(value)
    except Exception:
        return True
    return not math.isfinite(v)


def _clean_numeric_series(series):
    cleaned = []
    for x in list(series or []):
        if _is_missing_value(x):
            continue
        cleaned.append(float(x))
    return cleaned


def _mean(values):
    vals = list(values or [])
    return sum(vals) / len(vals) if vals else 0.0


def _std_pop(values):
    vals = list(values or [])
    if len(vals) < 2:
        return 0.0
    mu = _mean(vals)
    return math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals))


def _pearson_corr(a_vals, b_vals):
    a = list(a_vals or [])
    b = list(b_vals or [])
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    a = a[:n]
    b = b[:n]
    ma = _mean(a)
    mb = _mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den_a = math.sqrt(sum((x - ma) ** 2 for x in a))
    den_b = math.sqrt(sum((y - mb) ** 2 for y in b))
    den = den_a * den_b
    if den <= 0:
        return 0.0
    return float(num / den)


def detect_agent_contradictions(technical_actions, operations_actions, coordinator_decision=""):
    technical = [str(x).lower() for x in (technical_actions or [])]
    operations = [str(x).lower() for x in (operations_actions or [])]
    coord = str(coordinator_decision or "").lower()

    contradictions = []
    pairs = [
        ("augmenter", "abaisser", "Consignes opposées sur l'ajustement de la consigne."),
        ("ouvrir", "fermer", "Consignes opposées d'ouverture/fermeture d'organe."),
        ("booster", "arrêt", "Conflit entre renforcement et arrêt d'actif."),
        ("purge", "maintien", "Conflit entre action de purge et maintien en l'état."),
    ]

    all_ops = technical + operations
    for pos_kw, neg_kw, message in pairs:
        # « augmenter le renouvellement de l'eau » ne s'oppose pas à « abaisser la consigne » (ADR 0026).
        phrases = [txt for txt in all_ops if "consigne" in txt] if pos_kw == "augmenter" else all_ops
        has_pos = any(pos_kw in txt for txt in phrases)
        has_neg = any(neg_kw in txt for txt in phrases)
        if has_pos and has_neg:
            contradictions.append(
                {
                    "severity": "medium",
                    "keywords": [pos_kw, neg_kw],
                    "message": message,
                }
            )

    if "indicatif_uniquement" in coord and any("priorité immédiate" in txt for txt in all_ops):
        contradictions.append(
            {
                "severity": "high",
                "keywords": ["indicatif_uniquement", "priorité immédiate"],
                "message": "Décision immédiate proposée alors que la qualification données est indicative.",
            }
        )

    return {
        "has_conflict": bool(contradictions),
        "count": len(contradictions),
        "items": contradictions,
    }


def classify_action_horizon(action_text):
    txt = str(action_text or "").lower()
    if any(k in txt for k in ["immédiat", "immédiate", "urgence", "maintenant", "priorité", "vérifier", "contrôler"]):
        return "immediat_0_24h"
    if any(k in txt for k in ["planifier", "rinçage", "sectorisation", "réglage", "recalage", "inspection"]):
        return "court_terme_1_7j"
    if any(k in txt for k in ["installer", "ajouter", "renforcement", "diamètre", "ouvrage", "investissement"]):
        return "structurel_plus_7j"
    return "court_terme_1_7j"


def build_traceable_actions(actions, theses, action_type):
    theses = list(theses or [])
    traceable = []
    for raw in list(actions or []):
        text = str(raw).strip()
        if not text:
            continue
        horizon = classify_action_horizon(text)
        lower = text.lower()

        matched_thesis = None
        agent_hints = {
            "Agent Hydraulicien": [
                "couloir",
                "branche",
                "pertes de charge",
                "maillage",
                "hydraul",
                "segment",
            ],
            "Agent Pression": [
                "sous-pression",
                "surpression",
                "prv",
                "psv",
                "pression",
            ],
            "Agent Énergie": [
                "vitesse",
                "pompage",
                "consigne",
                "oscillation",
                "énergie",
                "rinçage",
            ],
        }
        for thesis in theses:
            agent_name = str(thesis.get("agent", "")).strip()
            hints = list(agent_hints.get(agent_name, []) or [])
            if hints and any(h in lower for h in hints):
                matched_thesis = thesis
                break

        if matched_thesis is None:
            for t in theses:
                proposition = str(t.get("proposition", "")).lower()
                constat = str(t.get("constat", "")).lower()
                if proposition and any(tok in lower for tok in proposition.split()[:3]):
                    matched_thesis = t
                    break
                if constat and any(tok in lower for tok in constat.split()[:2]):
                    matched_thesis = t
                    break

        preuves = list((matched_thesis or {}).get("preuves", []) or [])
        agent = str((matched_thesis or {}).get("agent", "Coordinateur"))
        traceable.append(
            {
                "type": str(action_type),
                "action": text,
                "horizon": horizon,
                "agent_source": agent,
                "evidence": preuves[:4],
                "trigger_threshold": "seuils pression/vitesse + récurrence",
                "expected_impact": str((matched_thesis or {}).get("impact_attendu", "Stabilisation hydraulique")),
            }
        )
    return traceable


def build_decision_confidence(readiness, contradiction_summary, pressure_diag, energy_diag, curve_robustness=None):
    readiness = dict(readiness or {})
    contradiction_summary = dict(contradiction_summary or {})
    curve_robustness = dict(curve_robustness or {})
    pressure_diag = dict(pressure_diag or {})
    energy_diag = dict(energy_diag or {})

    # Score de base - on commence avec une valeur basse pour refléter l'incertitude inhérente des données
    score = 50.0
    
    status = str(readiness.get("status", "indicatif_uniquement"))
    missing = list(readiness.get("missing_inputs", []) or [])
    missing_count = len(missing)
    checks = dict(readiness.get("checks", {}) or {})

    # Si des données minimales sont présentes, on ajoute des bonus progressifs
    if missing_count == 0:
        # Données minimales présentes: +15 points
        score += 15.0
        
        # Vérifier la qualité des données de pression (au-delà du minimum de 3)
        pressure_check = checks.get("pressure_timeseries_min_3_points", {})
        pressure_detail = str(pressure_check.get("detail", ""))
        if "point(s)" in pressure_detail:
            try:
                pressure_pts = int(pressure_detail.split(" point(s)")[0].split()[-1])
                if pressure_pts >= 24:
                    score += 10.0  # Fenêtre de calibration suffisante
                elif pressure_pts >= 12:
                    score += 5.0   # Fenêtre partielle
            except (ValueError, IndexError):
                pass
        
        # Vérifier les données de débit
        inlet_check = checks.get("inlet_flow_timeseries", {})
        inlet_detail = str(inlet_check.get("detail", ""))
        if "point(s)" in inlet_detail:
            try:
                inlet_pts = int(inlet_detail.split(" point(s)")[0].split()[-1])
                if inlet_pts >= 24:
                    score += 10.0
                elif inlet_pts >= 12:
                    score += 5.0
            except (ValueError, IndexError):
                pass
        
        # Vérifier le profil de demande horaire
        demand_check = checks.get("hourly_demand_pattern", {})
        if demand_check.get("ok"):
            score += 5.0
    else:
        # Données manquantes: pénalité progressive
        score -= min(25.0, missing_count * 8.0)

    contradiction_count = int(contradiction_summary.get("count", 0) or 0)
    score -= min(20.0, float(contradiction_count) * 10.0)

    if bool(pressure_diag.get("recurrence")):
        score -= 6.0
    if bool(energy_diag.get("recurrence")):
        score -= 6.0

    # Only apply robustness penalty if we have actual simulation data
    robustness_score = None
    if curve_robustness:
        robustness_score = curve_robustness.get("score_0_100")
        if robustness_score is not None:
            robustness_score = float(robustness_score)
            if robustness_score < 40.0:
                score -= 15.0
            elif robustness_score < 70.0:
                score -= 5.0
        else:
            # Check if we have actual simulation time series data
            points_count = int(curve_robustness.get("min_points_per_series", 0) or 0)
            if points_count < 3:
                score -= 15.0
            elif points_count < 12:
                score -= 5.0

    score = _clamp(score)
    level = "high" if score >= 75 else ("medium" if score >= 50 else "low")

    return {
        "score": round(score, 1),
        "level": level,
        "status_data": status,
        "missing_inputs_count": missing,
        "conflicts_count": int(contradiction_summary.get("count", 0) or 0),
        "curve_robustness_score": round(float(robustness_score), 1) if robustness_score is not None else None,
    }


def indicateurs_scenario(stats_pression, stats_vitesse, seuils) -> dict:
    """Indice de gravité continu d'un scénario, à partir des statistiques réelles des éléments.

    Ne sature pas comme un simple décompte : il combine le déficit de pression moyen
    (jusqu'à 60 points), la part de nœuds en service (20), l'excès de vitesse (10) et la
    surpression (10). 0 = conforme, 100 = très dégradé. Aucune valeur inventée : les
    statistiques viennent du calcul, les seuils des paramètres du projet.
    """
    seuils = dict(seuils or {})
    s_min = float(seuils.get('seuil') or 0)
    s_max = float(seuils.get('seuil_max') or 0)
    v_min = float(seuils.get('seuil_vitesse_min') or 0)
    v_max = float(seuils.get('seuil_vitesse_max') or 0)
    noeuds = [v for v in dict(stats_pression or {}).values()
              if isinstance(v, dict) and v.get('min') is not None and v.get('max') is not None]
    liens = [v for v in dict(stats_vitesse or {}).values()
             if isinstance(v, dict) and v.get('max') is not None]
    n, m = len(noeuds), len(liens)

    service = deficit = surplus = depressions = 0
    mediane = 0.0
    if n:
        service = sum(1 for v in noeuds if float(v['min']) >= s_min and (not s_max or float(v['max']) <= s_max))
        deficit = sum(max(0.0, s_min - float(v['min'])) for v in noeuds)
        surplus = sum(max(0.0, float(v['max']) - s_max) for v in noeuds) if s_max else 0.0
        depressions = sum(1 for v in noeuds if float(v['min']) < 0)
        mins = sorted(float(v['min']) for v in noeuds)
        mediane = mins[len(mins) // 2]

    sous_vitesse = sum(1 for v in liens if v_min and float(v['max']) < v_min)
    sur_vitesse = sum(1 for v in liens if v_max and float(v['max']) > v_max)
    service_pct = 100.0 * service / n if n else 0.0
    deficit_moyen = deficit / n if n else 0.0
    surplus_moyen = surplus / n if n else 0.0

    penalite_pression = min(60.0, 60.0 * deficit_moyen / max(s_min, 1.0))
    penalite_service = 20.0 * (1.0 - service_pct / 100.0)
    penalite_vitesse = 10.0 * min(1.0, ((sous_vitesse + sur_vitesse) / m) if m else 0.0)
    penalite_surplus = min(10.0, 10.0 * surplus_moyen / max(s_max, 1.0)) if s_max else 0.0
    gravite = max(0.0, min(100.0, penalite_pression + penalite_service + penalite_vitesse + penalite_surplus))

    return {
        'score': round(gravite, 1),
        'service_pct': round(service_pct, 1),
        'deficit_moyen_m': round(deficit_moyen, 2),
        'surplus_moyen_m': round(surplus_moyen, 2),
        'pression_mediane_m': round(mediane, 2),
        'noeuds_depression': depressions,
        'vitesse_sous_pct': round(100.0 * sous_vitesse / m, 1) if m else 0.0,
        'vitesse_sur_pct': round(100.0 * sur_vitesse / m, 1) if m else 0.0,
        'noeuds': n,
        'liens': m,
    }


def build_curve_robustness_metrics(sim_snapshot, n_ref=24):
    snapshot = dict(sim_snapshot or {})
    pressure_ts = dict(snapshot.get("node_pressure_ts", {}) or {})
    velocity_ts = dict(snapshot.get("link_velocity_ts", {}) or {})

    pressure_series_raw = [list(v or []) for v in pressure_ts.values()]
    velocity_series_raw = [list(v or []) for v in velocity_ts.values()]
    series_list = pressure_series_raw + velocity_series_raw

    p_lengths = [len(_clean_numeric_series(v)) for v in pressure_series_raw]
    v_lengths = [len(_clean_numeric_series(v)) for v in velocity_series_raw]
    all_lengths = p_lengths + v_lengths

    min_points = min(all_lengths) if all_lengths else 0
    max_points = max(all_lengths) if all_lengths else 0

    length_score = 0.0
    if min_points > 0:
        length_score = min(float(min_points) / max(float(n_ref), 1.0), 1.0)

    continuity_ratio = 0.0
    if series_list:
        continuity_scores = []
        for seq in series_list:
            if not seq:
                continuity_scores.append(0.0)
                continue
            gaps = 0
            for i in range(1, len(seq)):
                if _is_missing_value(seq[i]) or _is_missing_value(seq[i - 1]):
                    gaps += 1
            continuity_scores.append(1.0 - (float(gaps) / max(len(seq), 1)))
        continuity_ratio = _mean(continuity_scores)

    variability_scores = []
    for seq in series_list:
        arr = _clean_numeric_series(seq)
        if len(arr) > 1:
            mu = _mean(arr)
            if abs(mu) < 1e-9:
                variability_scores.append(1.0)
            else:
                variability_scores.append(abs(_std_pop(arr) / mu))
    variability_raw = _mean(variability_scores) if variability_scores else 0.0
    variability_norm = min(max(variability_raw, 0.0), 1.0)

    coherence_score = 0.0
    if pressure_series_raw and velocity_series_raw:
        p0 = _clean_numeric_series(pressure_series_raw[0])
        v0 = _clean_numeric_series(velocity_series_raw[0])
        corr = _pearson_corr(p0, v0)
        coherence_score = max(float(corr), 0.0)

    score_0_100 = (
        30.0 * length_score
        + 25.0 * continuity_ratio
        + 25.0 * (1.0 - variability_norm)
        + 20.0 * coherence_score
    )
    score_0_100 = _clamp(score_0_100, 0.0, 100.0)

    return {
        "pressure_series_count": len(p_lengths),
        "velocity_series_count": len(v_lengths),
        "min_points_per_series": int(min_points),
        "max_points_per_series": int(max_points),
        "continuity_ratio": round(float(continuity_ratio), 3),
        "length_score": round(float(length_score), 3),
        "variability_norm": round(float(variability_norm), 3),
        "coherence_inter_series": round(float(coherence_score), 3),
        "score_0_100": round(float(score_0_100), 2),
        "is_robust": bool(score_0_100 >= 70.0),
    }


def build_workflow_readiness_gate(readiness):
    readiness = dict(readiness or {})
    missing = list(readiness.get("missing_inputs", []) or [])
    status = str(readiness.get("status", "indicatif_uniquement"))
    # Mode décisionnel uniquement si TOUTES les données requises sont présentes
    is_decisional = (status == "admissible_exploitation" and len(missing) == 0)
    return {
        "status": status,
        "can_run": True,  # La simulation peut toujours tourner
        "blocking": False,  # Ne jamais bloquer la simulation
        "is_decisional": is_decisional,
        "missing_inputs": missing,
        "reason": (
            "Mode DÉCISIONNEL: Toutes les données minimales sont présentes et qualifiées."
            if is_decisional
            else "Mode INDICATIF: les relevés ne concordent pas avec le calcul (tolérances CWMAG)."
            if missing == ["releves_concordants"]
            else f"Mode INDICATIF: {len(missing)} donnée(s) manquante(s) pour un mode décisionnel."
        ),
    }


def write_decision_audit_log(project_dir, payload):
    project = Path(project_dir)
    audit_dir = project / "reports" / "rapports"
    audit_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    audit_path = audit_dir / f"decision_audit_{stamp}.json"
    with audit_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return str(audit_path)


def append_field_feedback(project_dir, feedback_item):
    project = Path(project_dir)
    reports_dir = project / "reports" / "rapports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    feedback_file = reports_dir / "field_feedback_log.jsonl"

    item = dict(feedback_item or {})
    item.setdefault("timestamp", datetime.now().isoformat())

    with feedback_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

    return str(feedback_file)

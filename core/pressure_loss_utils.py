"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de traitement des données de profils de pertes de charge.
"""

import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

def _safe_float(value, default=0.0) -> float:
    """Conversion sécurisée en float."""
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default

def load_profiles_from_csv(csv_path: str | Path) -> Dict[str, Any]:
    """Charge les profils de chute de pression depuis un fichier CSV."""
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Fichier CSV introuvable: {csv_path}")
    profiles_map = defaultdict(list)
    scenario_name = "unknown"
    with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            source, cible = str(row.get("source", "")).strip(), str(row.get("cible", "")).strip()
            if not source or not cible: continue
            scenario_name = str(row.get("scenario", scenario_name)).strip()
            profiles_map[(source, cible)].append({
                "noeud": str(row.get("noeud", "")).strip(),
                "segment": str(row.get("segment", "")).strip(),
                "distance_km": _safe_float(row.get("distance_km")),
                "pression_m": _safe_float(row.get("pression_m")),
                "chute_pression_m": _safe_float(row.get("chute_pression_m")),
                "heure_h": _safe_float(row.get("heure_h")),
            })
    for key in profiles_map: profiles_map[key].sort(key=lambda r: r["distance_km"])
    sources = defaultdict(list)
    for (source, cible), rows in profiles_map.items():
        sources[source].append({
            "cible": cible, "rows": rows, "max_chute": max((r["chute_pression_m"] for r in rows), default=0.0),
            "longueur_km": max((r["distance_km"] for r in rows), default=0.0),
            "heure_h": rows[0]["heure_h"] if rows else 0.0,
        })
    for source in sources: sources[source].sort(key=lambda p: p["max_chute"], reverse=True)
    return {"scenario": scenario_name, "sources": dict(sources), "profile_count": sum(len(v) for v in sources.values())}

def load_profiles_from_branch_data(branches, scenario_name: str = "ensemble") -> Dict[str, Any]:
    """Charge les profils directement depuis le dictionnaire branches."""
    profiles_map = defaultdict(list)
    for terminal, data in branches.items():
        source = str(data.get("source", ""))
        if not source: continue
        for r in data.get("rows", []):
            profiles_map[(source, terminal)].append({
                "noeud": str(r.get("noeud", "")), "segment": str(r.get("segment", "")),
                "distance_km": _safe_float(r.get("distance_km")), "pression_m": _safe_float(r.get("pression_m")),
                "chute_pression_m": _safe_float(r.get("chute_pression_m")), "heure_h": _safe_float(r.get("heure_h")),
            })
    for key in profiles_map: profiles_map[key].sort(key=lambda r: r["distance_km"])
    sources = defaultdict(list)
    for (source, cible), rows in profiles_map.items():
        sources[source].append({
            "cible": cible, "rows": rows, "max_chute": max((r["chute_pression_m"] for r in rows), default=0.0),
            "longueur_km": max((r["distance_km"] for r in rows), default=0.0),
            "heure_h": rows[0]["heure_h"] if rows else 0.0,
        })
    for source in sources: sources[source].sort(key=lambda p: p["max_chute"], reverse=True)
    return {"scenario": scenario_name, "sources": dict(sources), "profile_count": sum(len(v) for v in sources.values())}

def _build_segment_annotations(profile_rows: List[dict]) -> List[Tuple[float, float, str]]:
    """Construit les annotations de segments pour le tracé."""
    annotations = []
    for i in range(1, len(profile_rows)):
        prev, curr = profile_rows[i - 1], profile_rows[i]
        dist_mid = (prev["distance_km"] + curr["distance_km"]) / 2.0
        delta_pdc = curr["chute_pression_m"] - prev["chute_pression_m"]
        annotations.append((dist_mid, delta_pdc, curr.get("segment", curr.get("noeud", ""))))
    return annotations

def export_profiles_csv(profiles_data: Dict[str, Any], source_id: str, output_path: str | Path, max_profiles: int = 5, scenario_name: str = "") -> Optional[Path]:
    """Exporte les profils PDC d'une source en CSV."""
    sources = profiles_data.get("sources", {})
    source_profiles = sources.get(source_id, [])[:max_profiles]
    if not source_profiles: return None
    scenario = scenario_name or profiles_data.get("scenario", "unknown")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["scenario", "source", "cible", "heure_h", "noeud", "segment", "distance_km", "pression_m", "chute_pression_m"])
        writer.writeheader()
        for profile in source_profiles:
            for r in profile["rows"]:
                writer.writerow({
                    "scenario": scenario, "source": source_id, "cible": profile["cible"],
                    "heure_h": f"{float(r.get('heure_h', 0.0)):.2f}", "noeud": r.get("noeud", ""),
                    "segment": r.get("segment", ""), "distance_km": f"{float(r.get('distance_km', 0.0)):.3f}",
                    "pression_m": f"{float(r.get('pression_m', 0.0)):.3f}", "chute_pression_m": f"{float(r.get('chute_pression_m', 0.0)):.3f}",
                })
    return out

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-24
Objet : Préparation des profils critiques à partir du modèle EPANET (lecture des tronçons,
        simulation source seule ou ensemble, choix des profils les plus défavorables et export CSV).
        Chaque profil suit le trajet réel de l'eau (core/trajet_eau.py, ADR 0021).
        Bilan des avertissements EPANET par scénario (pressions négatives) conservé à côté des
        profils, pour que l'affichage ne présente pas une pression non physique comme une mesure.
        Demande dépendante de la pression (ADR 0009) pour les scénarios source seule : débit livré,
        déficit et jonctions servies consignés dans le bilan du scénario.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

from core.epanet_interface import calculer_series, charger_reseau, lancer_simulation
from core.inp_parser import parse_inp_file
from core.network_inventory import demand_junction_ids
from core.trajet_eau import Trajets

SOURCES_MAX = 5   # sources présentées, les plus pénalisées d'abord (ADR 0021)


def _safe_name(name: str) -> str:
    out = []
    for ch in str(name):
        if ch.isalnum() or ch in ("_", "-", "."):
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)


def _norm_id(value: str) -> str:
    return str(value or "").strip().lower()


def parse_inp_coordinates(inp_file: Path) -> dict[str, tuple[float, float]]:
    coordinates = {}
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == "[COORDINATES]":
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                parts = line.split()
                if len(parts) >= 3:
                    coordinates[parts[0]] = (float(parts[1]), float(parts[2]))
    return coordinates


def parse_section_ids(inp_file: Path, section_name: str) -> list[str]:
    ids = []
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == section_name:
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                ids.append(line.split()[0])
    return ids


def parse_links(inp_file: Path, section_name: str) -> list[tuple[str, str, str]]:
    links = []
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == section_name:
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                parts = line.split()
                if len(parts) >= 3:
                    links.append((parts[0], parts[1], parts[2]))
    return links


def _links_touching_reservoirs(inp_file: Path, reservoirs: set[str]) -> set[str]:
    links = []
    for section in ("[PIPES]", "[PUMPS]", "[VALVES]"):
        links.extend(parse_links(inp_file, section))
    to_close = set()
    for lid, n1, n2 in links:
        if n1 in reservoirs or n2 in reservoirs:
            to_close.add(lid)
    return to_close


def _write_inp_with_closed_links(
    base_inp: Path,
    output_inp: Path,
    links_to_close: set[str],
    links_to_open: set[str] | None = None,
):
    text = base_inp.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()

    status_start = None
    status_end = None
    for i, ln in enumerate(lines):
        if ln.strip().upper() == "[STATUS]":
            status_start = i
            continue
        if status_start is not None and i > status_start and ln.strip().startswith("["):
            status_end = i
            break
    if status_start is not None and status_end is None:
        status_end = len(lines)

    close_set = set(links_to_close or set())
    open_set = set(links_to_open or set()) - close_set
    close_rows = [f"{lid:>12}   Closed" for lid in sorted(close_set)]
    open_rows = [f"{lid:>12}   Open" for lid in sorted(open_set)]

    if status_start is None:
        insert_at = len(lines)
        for i, ln in enumerate(lines):
            if ln.strip().upper() == "[END]":
                insert_at = i
                break
        block = [
            "",
            "[STATUS]",
            ";------------------------------------------------------------------",
            "; link              Setting",
            "; ID",
            ";------------------------------------------------------------------",
        ] + close_rows + open_rows + [""]
        lines = lines[:insert_at] + block + lines[insert_at:]
    else:
        old_block = lines[status_start:status_end]
        keep = []
        for ln in old_block:
            s = ln.strip()
            if not s or s.startswith(";") or s.upper() == "[STATUS]":
                keep.append(ln)
                continue
            parts = s.split()
            lid = parts[0] if parts else ""
            if lid in close_set or lid in open_set:
                continue
            keep.append(ln)
        if keep and keep[-1].strip() and not keep[-1].strip().startswith(";"):
            keep.append("")
        keep.extend(close_rows + open_rows)
        lines = lines[:status_start] + keep + lines[status_end:]

    output_inp.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _bilan_demande(wn, results: dict, demande_pression: dict | None) -> dict:
    """Débit demandé, débit livré et déficit du scénario, à l'instant le plus défavorable.

    En PDA (ADR 0009), EPANET réduit le débit livré selon la pression : le déficit est la
    différence entre la demande et ce qui est réellement fourni. En DDA, toute la demande est
    imposée et le déficit est nul. Les valeurs sont lues dans le moteur, jamais estimées.
    """
    mode = "PDA" if demande_pression is not None else "DDA"
    if demande_pression is not None:
        pmin = float(demande_pression["pmin"])
        preq = float(demande_pression["preq"])
        pexp = float(demande_pression["pexp"])
    else:
        pmin = preq = pexp = None

    data, _ = calculer_series(wn, ["DemandRequested", "DemandDelivered", "DemandDeficit"])

    node_ids = [str(x) for x in wn.getNodeNameID()]
    junctions = {str(x) for x in wn.getNodeJunctionNameID()}
    demand_nodes = [str(x) for x in demand_junction_ids(wn)]
    target_nodes = demand_nodes if demand_nodes else [n for n in node_ids if n in junctions]
    target_idx = [node_ids.index(n) for n in target_nodes if n in node_ids]

    requested_rows = [[float(v) for v in row] for row in data.DemandRequested]
    delivered_rows = [[float(v) for v in row] for row in data.DemandDelivered]
    pressure_ts = results.get("node", {}).get("pressure_ts", {})
    hours = results.get("time", {}).get("hours", [])

    totals = []
    best_i = 0
    best_ratio = None
    for i in range(min(len(requested_rows), len(delivered_rows))):
        requested = sum(requested_rows[i][j] for j in target_idx)
        # Le débit livré ne peut pas dépasser la demande : EPANET peut le majorer d'un epsilon.
        delivered = sum(
            min(delivered_rows[i][j], requested_rows[i][j]) for j in target_idx
        )
        totals.append((requested, delivered))
        if requested > 0:
            ratio = delivered / requested
            if best_ratio is None or ratio < best_ratio:
                best_ratio = ratio
                best_i = i

    debit_demande, debit_livre = totals[best_i] if totals else (0.0, 0.0)
    deficit = max(0.0, debit_demande - debit_livre)
    deficit_pct = (deficit / debit_demande * 100.0) if debit_demande > 0 else 0.0
    instant_h = float(hours[best_i]) if best_i < len(hours) else 0.0

    if mode == "PDA":
        servies = 0
        non_servies = 0
        for node in target_nodes:
            series = pressure_ts.get(node) or []
            if best_i >= len(series):
                continue
            pression = float(series[best_i])
            if not _valid_p(pression):
                continue
            if pression >= preq:
                servies += 1
            if pression <= pmin:
                non_servies += 1
        partielles = max(0, len(target_nodes) - servies - non_servies)
    else:
        # En DDA la demande est imposée en entier : toutes les jonctions sont servies.
        servies = len(target_nodes)
        non_servies = 0
        partielles = 0

    return {
        "mode": mode,
        "pmin": pmin,
        "preq": preq,
        "pexp": pexp,
        "du_modele": (demande_pression or {}).get("du_modele") or [],
        "note": (demande_pression or {}).get("note"),
        "instant_h": instant_h,
        "debit_demande": debit_demande,
        "debit_livre": debit_livre,
        "deficit": deficit,
        "deficit_pct": deficit_pct,
        "jonctions_total": len(target_nodes),
        "jonctions_servies": servies,
        "jonctions_partielles": partielles,
        "jonctions_non_servies": non_servies,
    }


def _simulate_profiles_for_sources(
    inp_path: Path,
    bilan: dict | None = None,
    demande_pression: dict | None = None,
):
    """Profils des extrémités du réseau, par source ; « bilan » (facultatif) reçoit les avertissements EPANET du calcul.

    « demande_pression » (facultatif) bascule le calcul en PDA avec les paramètres fournis
    (pmin, preq, pexp). Sans lui, le calcul garde le mode du fichier : demande imposée (DDA) par défaut.
    """
    wn = charger_reseau(str(inp_path))
    try:
        if demande_pression is not None:
            wn.setDemandModel(
                "PDA",
                float(demande_pression["pmin"]),
                float(demande_pression["preq"]),
                float(demande_pression["pexp"]),
            )
            # Un réglage refusé n'est qu'un avertissement d'EPANET, qui garderait la demande imposée sans le dire.
            if wn.getDemandModel().DemandModelType != "PDA":
                raise ValueError(f"EPANET refuse la demande dépendante de la pression : {demande_pression}")
        elif (moteur := wn.getDemandModel()).DemandModelType == "PDA":
            # Le fichier demande lui-même ce mode : le bilan dit ce qu'EPANET calcule réellement.
            demande_pression = {"pmin": moteur.DemandModelPmin, "preq": moteur.DemandModelPreq, "pexp": moteur.DemandModelPexp,
                                "du_modele": ["pmin", "preq", "pexp"]}
        results = lancer_simulation(wn)
        hours = results.get("time", {}).get("hours", [])
        if bilan is not None:
            bilan["pas_total"] = len(hours)
            bilan["avertissements"] = dict(Counter(results.get("warnings", []) or []))
            bilan["unite_debit"] = wn.getFlowUnits()
            bilan["demande"] = _bilan_demande(wn, results, demande_pression)
        demand_nodes = demand_junction_ids(wn)
        target_nodes = [str(n) for n in (demand_nodes or wn.getNodeJunctionNameID())]
    finally:
        wn.unload()

    noeuds, liens, _ = parse_inp_file(str(inp_path))
    reseau = Trajets(noeuds, liens, {
        "time_hours": hours,
        "node_pressure_ts": results.get("node", {}).get("pressure_ts", {}),
        "link_velocity_ts": results.get("link", {}).get("velocity_ts", {}),
    })
    return _branches(reseau, target_nodes)


def _branches(reseau: Trajets, cibles: list[str]) -> dict:
    """Profil de chaque extrémité desservie, le long du trajet réel de l'eau (ADR 0018, 0021), à l'heure de sa pression la plus basse.

    La source est celle dont l'eau arrive vraiment, réservoir compris. La perte cumulée ne compte que les conduites, comme la
    page de résultats : une pompe relève la charge sans effacer les pertes, une vanne la réduit par réglage.
    """
    branches = {}
    for cible in sorted(set(cibles) & set(reseau.noeuds)):
        # Bout de réseau : un seul tronçon où l'eau circule.
        actifs = [lien for lien, _ in reseau.voisins[cible] if any(abs(float(v)) > 1e-9 for v in reseau.vitesses.get(lien) or [])]
        valides = [(float(v), i) for i, v in enumerate(reseau.pressions.get(cible) or []) if _valid_p(v)]
        if len(actifs) != 1 or not valides:
            continue
        trajet = reseau.trajet(cible, min(valides)[1])
        if trajet is None or len(trajet["points"]) < 3:
            continue
        points, rows, perte = trajet["points"][1:], [], 0.0   # référence : premier nœud en aval de la source
        for k, p in enumerate(points):
            if k and p["type_lien"] == "pipe":
                perte += max(0.0, points[k - 1]["charge"] - p["charge"])
            rows.append({
                "source": trajet["source"], "cible": cible, "heure_h": trajet["heure"], "noeud": p["noeud"],
                "segment": p["lien"], "distance_km": p["x"] / 1000.0, "pression_m": p["pression"], "charge_m": p["charge"],
                "chute_pression_m": perte,
            })
        branches[cible] = {
            "source": trajet["source"], "rows": rows, "head_start_m": rows[0]["charge_m"], "head_end_m": rows[-1]["charge_m"],
            "delta_h_total_m": max(0.0, rows[0]["charge_m"] - rows[-1]["charge_m"]), "max_drop": perte, "length_km": rows[-1]["distance_km"],
        }
    pires = {}
    for b in branches.values():
        pires[b["source"]] = max(b["max_drop"], pires.get(b["source"], 0.0))
    retenues = sorted(pires, key=pires.get, reverse=True)[:SOURCES_MAX]
    return {cible: b for cible, b in branches.items() if b["source"] in retenues}


def _valid_p(v):
    try:
        x = float(v)
    except Exception:
        return False
    return x == x and abs(x) < 1e6


def _select_top(branches: dict, top_per_zone: int):
    # Keep any physically non-zero drop; avoid showing 0.000 m artefacts.
    min_drop_m = 1e-3
    grouped = {}
    all_by_src = {}
    for target, b in branches.items():
        src = str(b.get("source", ""))
        if not src:
            continue
        max_drop = float(b.get("max_drop", 0.0) or 0.0)
        if not math.isfinite(max_drop):
            continue
        all_by_src.setdefault(src, []).append((target, max_drop, float(b["length_km"])))
        # Exclude anything that would print as 0.000 m.
        if max_drop < min_drop_m or round(max_drop, 3) <= 0.0:
            continue
        grouped.setdefault(src, []).append((target, max_drop, float(b["length_km"])))
    # Safety fallback: if a source has drops > 0 but all were filtered by formatting/noise,
    # keep its best strictly positive branch so the source is not hidden.
    for src, items in all_by_src.items():
        if src in grouped and grouped[src]:
            continue
        positive = [x for x in items if float(x[1]) > 0.0]
        if positive:
            best = max(positive, key=lambda x: float(x[1]))
            grouped[src] = [best]
    for src in grouped:
        grouped[src].sort(key=lambda x: x[1], reverse=True)
        grouped[src] = grouped[src][: max(1, int(top_per_zone))]
    return grouped


def _export_profile_csv(csv_path: Path, branches: dict, scenario_name: str):
    MAX_PROFILES_PER_SOURCE = 5

    # Construire tous les groupes (source, cible) avec leurs lignes
    from collections import defaultdict
    profile_groups = defaultdict(list)
    for target, data in branches.items():
        src = data.get("source", "")
        for r in data.get("rows", []):
            key = (src, target)
            profile_groups[key].append(
                {
                    "scenario": scenario_name,
                    "source": r["source"],
                    "cible": target,
                    "heure_h": f"{float(r['heure_h']):.2f}",
                    "noeud": r["noeud"],
                    "segment": r.get("segment", r["noeud"]),
                    "distance_km": f"{float(r['distance_km']):.3f}",
                    "pression_m": f"{float(r['pression_m']):.3f}",
                    "chute_pression_m": f"{float(r['chute_pression_m']):.3f}",
                }
            )

    # Sélectionner les top profils par source (profils complets, pas de troncature)
    filtered_rows = []
    if profile_groups:
        # Grouper par source, trier par chute max décroissante, garder les top N profils
        by_source = defaultdict(list)
        for (src, cible), rows in profile_groups.items():
            max_chute = max((float(r["chute_pression_m"]) for r in rows), default=0.0)
            by_source[src].append((max_chute, rows))

        for src, profiles in by_source.items():
            profiles.sort(key=lambda x: x[0], reverse=True)
            for _, rows in profiles[:MAX_PROFILES_PER_SOURCE]:
                filtered_rows.extend(rows)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["scenario", "source", "cible", "heure_h", "noeud", "segment", "distance_km", "pression_m", "chute_pression_m"],
        )
        writer.writeheader()
        writer.writerows(filtered_rows)


def ecrire_profils_ensemble(projet: Path, inp_path: Path | str) -> tuple[dict, dict]:
    """Profils du modèle calculé maintenant, écrits avant l'analyse des tronçons critiques qui les relit.

    Sans cela, le premier calcul d'un projet n'en trouvait aucun et les suivants lisaient ceux du calcul précédent.
    Rend (profils, bilan EPANET), que les cartes reprennent au lieu de tout recalculer.
    """
    chemin = Path(projet) / "outputs" / "courbes" / "pression_vitesse" / "profils_chute_pression_ensemble.csv"
    chemin.unlink(missing_ok=True)   # en cas d'échec, mieux vaut aucun profil que ceux d'un autre calcul
    bilan: dict = {}
    branches = _simulate_profiles_for_sources(Path(inp_path), bilan=bilan)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    _export_profile_csv(chemin, branches, scenario_name="ensemble")
    return branches, bilan


def ecrire_bilan_epanet(chemin: Path, bilans: dict) -> Path:
    """Écrit le bilan des avertissements EPANET par scénario (« source_only:<src> », « ensemble »).

    Chaque scénario : pas_total (instants simulés) et avertissements {message: nombre d'instants}.
    EPANET émet « negative pressures » quand la demande imposée ne peut pas être satisfaite.
    """
    chemin = Path(chemin)
    chemin.write_text(json.dumps(bilans, ensure_ascii=False, indent=1), encoding="utf-8")
    return chemin

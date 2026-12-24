"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-24
Objet : Préparation des profils critiques à partir du modèle EPANET (lecture des tronçons,
        simulation source seule ou ensemble, choix des profils les plus défavorables et export CSV).
        Extrait de scripts/visualize_branches_critiques.py sans changement de comportement.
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
from core.network_inventory import demand_junction_ids
from core.performance_curves import (
    _assign_nodes_to_sources,
    _build_topology_with_lengths,
    _distribution_active_indices_by_source,
    _shortest_path,
)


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
    active_sources: list[str],
    bilan: dict | None = None,
    demande_pression: dict | None = None,
):
    """Profils des sources actives ; « bilan » (facultatif) reçoit les avertissements EPANET du calcul.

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
        pressure_ts = results.get("node", {}).get("pressure_ts", {})
        flow_ts = results.get("link", {}).get("flowrate_ts", {})
        topo_adj, link_meta = _build_topology_with_lengths(wn)
        all_nodes = [str(x) for x in wn.getNodeNameID()]
        all_junctions = list(wn.getNodeJunctionNameID())
        demand_nodes = demand_junction_ids(wn)
        target_nodes = demand_nodes if demand_nodes else all_junctions
        elevations = [float(x) for x in wn.getNodeElevations()]
        elev_by_node = {all_nodes[i]: elevations[i] for i in range(min(len(all_nodes), len(elevations)))}
    finally:
        wn.unload()

    def _series_for_link(link_id):
        if link_id in flow_ts:
            return flow_ts.get(link_id) or []
        lid = str(link_id)
        if lid in flow_ts:
            return flow_ts.get(lid) or []
        try:
            lid_i = int(float(lid))
            if lid_i in flow_ts:
                return flow_ts.get(lid_i) or []
            if str(lid_i) in flow_ts:
                return flow_ts.get(str(lid_i)) or []
        except Exception:
            pass
        return []

    def _flow_at(link_id, idx):
        series = _series_for_link(link_id)
        if not series or idx >= len(series):
            return None
        try:
            return float(series[idx])
        except Exception:
            return None

    active_links = set()
    for lid, series in (flow_ts or {}).items():
        has_flow = False
        for v in (series or []):
            try:
                fv = float(v)
            except Exception:
                continue
            if math.isfinite(fv) and abs(fv) > 1e-9:
                has_flow = True
                break
        if has_flow:
            active_links.add(str(lid))

    topo_adj_active = {}
    if active_links:
        for node, edges in topo_adj.items():
            kept = [e for e in edges if str(e.get("link_id", "")) in active_links]
            if kept:
                topo_adj_active[node] = kept
    else:
        topo_adj_active = topo_adj

    source_owner = _assign_nodes_to_sources(topo_adj_active, active_sources)
    active_idx_by_source = _distribution_active_indices_by_source(
        reservoirs=active_sources,
        topo_adj=topo_adj_active,
        link_meta=link_meta,
        flow_ts=flow_ts,
        time_steps=len(hours),
    )

    # Filtrer les terminaux non accessibles dans la topologie active
    reachable = set()
    if topo_adj_active:
        queue = [str(s) for s in active_sources if str(s) in topo_adj_active]
        visited = set(queue)
        while queue:
            node = queue.pop(0)
            reachable.add(node)
            for edge in topo_adj_active.get(node, []):
                nxt = str(edge.get("node"))
                if nxt and nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
    if reachable:
        target_nodes = [n for n in target_nodes if str(n) in reachable]

    degree_map = {node: len(topo_adj_active.get(node, [])) for node in topo_adj_active.keys()}
    terminals = [n for n in set(target_nodes) if degree_map.get(n, 0) <= 1]

    branches = {}
    for terminal in sorted(terminals):
        src = source_owner.get(terminal)
        if not src:
            continue
        path = _shortest_path(topo_adj_active, src, terminal)
        if not path:
            continue
        p_src = pressure_ts.get(src, [])
        p_term = pressure_ts.get(terminal, [])
        m = min(len(p_src), len(p_term))
        if m <= 0:
            continue
        active_idx = [i for i in (active_idx_by_source.get(src, []) or []) if i < m]
        valid_idx = [i for i in active_idx if _valid_p(p_src[i]) and _valid_p(p_term[i])]
        if not valid_idx:
            valid_idx = [i for i in range(m) if _valid_p(p_src[i]) and _valid_p(p_term[i])]
        if not valid_idx:
            continue
        elev_src = float(elev_by_node.get(str(src), 0.0))
        elev_term = float(elev_by_node.get(str(terminal), 0.0))
        worst_i = max(
            valid_idx,
            key=lambda i: (float(p_src[i]) + elev_src) - (float(p_term[i]) + elev_term),
        )

        # Build branch profile at worst hour, then use the first downstream
        # distribution node as pressure reference (not the reservoir).
        path_rows = []
        cumulative_m = 0.0
        invalid_path = False
        for idx, step in enumerate(path):
            node = step["node"]
            link_name = None
            if idx > 0:
                lid = step["link_in"]
                link_name = lid
                flow_val = _flow_at(link_name, worst_i)
                if flow_val is None or not math.isfinite(flow_val) or abs(flow_val) <= 1e-9:
                    invalid_path = True
                    break
                cumulative_m += float(link_meta.get(lid, {}).get("length", 0.0))
            pn = float(pressure_ts.get(node, [float("nan")])[worst_i])
            if not _valid_p(pn):
                continue
            hn = float(pn) + float(elev_by_node.get(str(node), 0.0))
            path_rows.append(
                {
                    "source": src,
                    "cible": terminal,
                    "heure_h": float(hours[worst_i]) if worst_i < len(hours) else 0.0,
                    "noeud": node,
                    "segment": link_name or node,
                    "distance_km": cumulative_m / 1000.0,
                    "pression_m": pn,
                    "charge_m": hn,
                    "chute_pression_m": 0.0,
                }
            )
        if invalid_path:
            continue
        if path_rows:
            start_idx = None
            for i, r in enumerate(path_rows):
                if str(r.get("noeud")) != str(src):
                    start_idx = i
                    break
            if start_idx is None:
                continue
            rows = path_rows[start_idx:]
            h0 = float(rows[0]["charge_m"])
            for r in rows:
                r["chute_pression_m"] = max(0.0, h0 - float(r["charge_m"]))
            h_end = float(rows[-1]["charge_m"]) if rows else h0
            max_drop = max(r["chute_pression_m"] for r in rows) if rows else 0.0
            length_km = max(r["distance_km"] for r in rows) if rows else 0.0
            branches[terminal] = {
                "source": src,
                "rows": rows,
                "head_start_m": h0,
                "head_end_m": h_end,
                "delta_h_total_m": max(0.0, h0 - h_end),
                "max_drop": max_drop,
                "length_km": length_km,
            }
    return branches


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


def ecrire_bilan_epanet(chemin: Path, bilans: dict) -> Path:
    """Écrit le bilan des avertissements EPANET par scénario (« source_only:<src> », « ensemble »).

    Chaque scénario : pas_total (instants simulés) et avertissements {message: nombre d'instants}.
    EPANET émet « negative pressures » quand la demande imposée ne peut pas être satisfaite.
    """
    chemin = Path(chemin)
    chemin.write_text(json.dumps(bilans, ensure_ascii=False, indent=1), encoding="utf-8")
    return chemin

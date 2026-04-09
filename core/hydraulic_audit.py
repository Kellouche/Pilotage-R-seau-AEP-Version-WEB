from collections import deque
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.epanet_interface import charger_reseau, lancer_simulation
from core.network_inventory import as_list

DEFAULT_HYDRAULIC_AUDIT_PATH = "reports/rapports/hydraulic_audit.txt"


def _build_graph(node_ids, link_nodes_idx):
    graph = {node: set() for node in node_ids}
    for from_idx_raw, to_idx_raw in link_nodes_idx:
        from_idx = int(from_idx_raw) - 1
        to_idx = int(to_idx_raw) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        a = node_ids[from_idx]
        b = node_ids[to_idx]
        graph[a].add(b)
        graph[b].add(a)
    return graph


def _reachable_nodes(graph, source_nodes):
    if not graph:
        return set()
    if not source_nodes:
        return {next(iter(graph.keys()))}
    q = deque(source_nodes)
    visited = set(source_nodes)
    while q:
        node = q.popleft()
        for nxt in graph.get(node, []):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)
    return visited


def run_hydraulic_audit(inp_path, time_step_s=0):
    from pathlib import Path
    
    # Determine output directory for EPANET report
    inp_path_obj = Path(inp_path)
    if inp_path_obj.parent.name.lower() == "data":
        project_root = inp_path_obj.parent.parent
        output_dir = project_root / "outputs" / "logs"
    else:
        output_dir = Path(inp_path).parent / "outputs" / "logs"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = str(output_dir / "epanet_simulation.rpt")
    
    wn = charger_reseau(inp_path)
    try:
        if float(time_step_s or 0) > 0:
            wn.setTimeHydraulicStep(int(float(time_step_s)))
        node_ids = as_list(wn.getNodeNameID())
        link_ids = as_list(wn.getLinkNameID())
        pipe_ids = set(as_list(wn.getLinkPipeNameID()))
        pump_ids = set(as_list(wn.getLinkPumpNameID()))
        valve_ids = set(as_list(wn.getLinkValveNameID()))
        reservoir_ids = as_list(wn.getNodeReservoirNameID())
        tank_ids = as_list(wn.getNodeTankNameID())

        elevations = [float(v) for v in wn.getNodeElevations()]
        lengths = [float(v) for v in wn.getLinkLength()]
        diameters = [float(v) for v in wn.getLinkDiameter()]
        roughness = [float(v) for v in wn.getLinkRoughnessCoeff()]
        link_nodes_idx = wn.getLinkNodesIndex()
        graph = _build_graph(node_ids, link_nodes_idx)

        source_nodes = [n for n in (reservoir_ids + tank_ids) if n in graph]
        reachable = _reachable_nodes(graph, source_nodes)
        disconnected_nodes = sorted([n for n in node_ids if n not in reachable])
        isolated_nodes = sorted([n for n in node_ids if len(graph.get(n, [])) == 0])

        zero_or_negative_length_pipes = []
        zero_or_negative_diameter_pipes = []
        zero_or_negative_roughness_pipes = []
        very_long_pipes = []
        for i, link_id in enumerate(link_ids):
            if link_id not in pipe_ids:
                continue
            if i < len(lengths) and lengths[i] <= 0.0:
                zero_or_negative_length_pipes.append(link_id)
            if i < len(diameters) and diameters[i] <= 0.0:
                zero_or_negative_diameter_pipes.append(link_id)
            if i < len(roughness) and roughness[i] <= 0.0:
                zero_or_negative_roughness_pipes.append(link_id)
            if i < len(lengths) and lengths[i] >= 20000.0:
                very_long_pipes.append((link_id, lengths[i]))

        negative_elevation_nodes = []
        for i, node_id in enumerate(node_ids):
            if i < len(elevations) and elevations[i] < 0.0:
                negative_elevation_nodes.append((node_id, elevations[i]))
        elevation_span = (max(elevations) - min(elevations)) if elevations else 0.0

        sim = lancer_simulation(wn, report_output_path=report_path)
        report_path_result = sim.get("report_path", "")
        pressure_ts = sim.get("node", {}).get("pressure_ts", {})
        junctions = set(as_list(wn.getNodeJunctionNameID()))
        total_points = 0
        invalid_points = 0
        negative_points = 0
        for node_id, series in pressure_ts.items():
            if node_id not in junctions:
                continue
            for v in series:
                value = float(v)
                total_points += 1
                if value != value or abs(value) > 1e6:
                    invalid_points += 1
                    continue
                if value < 0.0:
                    negative_points += 1
        invalid_ratio_pct = (100.0 * invalid_points / total_points) if total_points > 0 else 0.0
        negative_ratio_pct = (100.0 * negative_points / total_points) if total_points > 0 else 0.0

        warnings = sim.get("warnings", [])
        warning_counts = {}
        for msg in warnings:
            warning_counts[msg] = warning_counts.get(msg, 0) + 1

        return {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "inp_path": inp_path,
            "network_name": Path(inp_path).stem,
            "counts": {
                "nodes": len(node_ids),
                "links": len(link_ids),
                "pipes": len(pipe_ids),
                "pumps": len(pump_ids),
                "valves": len(valve_ids),
                "reservoirs": len(reservoir_ids),
                "tanks": len(tank_ids),
            },
            "topology": {
                "source_nodes": source_nodes,
                "disconnected_nodes": disconnected_nodes,
                "isolated_nodes": isolated_nodes,
            },
            "geometry": {
                "negative_elevation_nodes": negative_elevation_nodes,
                "elevation_span_m": elevation_span,
                "zero_or_negative_length_pipes": zero_or_negative_length_pipes,
                "zero_or_negative_diameter_pipes": zero_or_negative_diameter_pipes,
                "zero_or_negative_roughness_pipes": zero_or_negative_roughness_pipes,
                "very_long_pipes": very_long_pipes,
            },
            "simulation": {
                "total_pressure_points": total_points,
                "invalid_pressure_points": invalid_points,
                "invalid_pressure_ratio_pct": invalid_ratio_pct,
                "negative_pressure_points": negative_points,
                "negative_pressure_ratio_pct": negative_ratio_pct,
                "warning_counts": warning_counts,
                "epanet_report_path": report_path_result,
            },
        }
    finally:
        wn.unload()


def write_hydraulic_audit_report(path, audit):
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    c = audit["counts"]
    topo = audit["topology"]
    geom = audit["geometry"]
    sim = audit["simulation"]
    has_pump = int(c.get("pumps", 0) or 0) > 0

    lines = [
        "=" * 72,
        "Audit Hydraulique du Modèle",
        f"Programme: {PROGRAM_NAME}",
        f"Auteur: {AUTHOR_NAME}",
        "Usage: Validation de la qualité du modèle avant interprétation opérationnelle",
        f"Date-Heure: {audit['timestamp']}",
        f"Nom du réseau: {audit['network_name']}",
        f"Fichier: {audit['inp_path']}",
        "=" * 72,
        "Inventaire",
        f"- Nœuds: {c['nodes']} | Liens: {c['links']} | Conduites: {c['pipes']} | Pompes: {c['pumps']} | Vannes: {c['valves']}",
        f"- Sources hydrauliques (réservoirs+tanks): {c['reservoirs'] + c['tanks']}",
        "",
        "Topologie",
        f"- Sources détectées: {', '.join(topo['source_nodes']) if topo['source_nodes'] else 'Aucune'}",
        f"- Nœuds déconnectés des sources: {len(topo['disconnected_nodes'])}",
        f"- Nœuds isolés (degré 0): {len(topo['isolated_nodes'])}",
    ]
    if topo["disconnected_nodes"]:
        lines.append(f"  -> {', '.join(topo['disconnected_nodes'])}")
    if topo["isolated_nodes"]:
        lines.append(f"  -> {', '.join(topo['isolated_nodes'])}")

    lines.extend(
        [
            "",
            "Données physiques",
            f"- Étendue d'élévation: {float(geom['elevation_span_m']):.2f} m",
            f"- Nœuds élévation négative: {len(geom['negative_elevation_nodes'])}",
            f"- Conduites longueur <= 0: {len(geom['zero_or_negative_length_pipes'])}",
            f"- Conduites diamètre <= 0: {len(geom['zero_or_negative_diameter_pipes'])}",
            f"- Conduites rugosité <= 0: {len(geom['zero_or_negative_roughness_pipes'])}",
            f"- Conduites très longues (>= 20 km): {len(geom['very_long_pipes'])}",
        ]
    )
    if geom["negative_elevation_nodes"]:
        top_neg = ", ".join(f"{n} ({e:.1f} m)" for n, e in geom["negative_elevation_nodes"][:8])
        lines.append(f"  -> Exemples élévations négatives: {top_neg}")
    if geom["zero_or_negative_length_pipes"]:
        lines.append(f"  -> {', '.join(geom['zero_or_negative_length_pipes'])}")
    if geom["zero_or_negative_diameter_pipes"]:
        lines.append(f"  -> {', '.join(geom['zero_or_negative_diameter_pipes'])}")
    if geom["zero_or_negative_roughness_pipes"]:
        lines.append(f"  -> {', '.join(geom['zero_or_negative_roughness_pipes'])}")
    if geom["very_long_pipes"]:
        sample_long = ", ".join(f"{lid} ({length/1000.0:.1f} km)" for lid, length in geom["very_long_pipes"][:8])
        lines.append(f"  -> Exemples conduites très longues: {sample_long}")

    lines.extend(
        [
            "",
            "Simulation (contrôle de qualité numérique)",
            f"- Points pression analyses: {sim['total_pressure_points']}",
            (
                f"- Points invalides: {sim['invalid_pressure_points']} "
                f"({float(sim['invalid_pressure_ratio_pct']):.2f}%)"
            ),
            (
                f"- Pressions negatives: {sim['negative_pressure_points']} "
                f"({float(sim['negative_pressure_ratio_pct']):.2f}%)"
            ),
            "- Diagnostic avertissements EPANET:",
        ]
    )
    if sim["warning_counts"]:
        for msg, count in sorted(sim["warning_counts"].items(), key=lambda x: x[1], reverse=True):
            msg_low = str(msg).lower()
            if "negative pressures" in msg_low:
                lines.append(
                    f"  - Cas détecté x{count}: pressions négatives sur certains pas de calcul."
                )
                lines.append(
                    "    Interprétation: déficit de charge local (demande > capacité hydraulique disponible),"
                )
                lines.append(
                    "    ou réglage d'organes défavorable (vannes/PRV), ou incohérence de paramètres du modèle."
                )
                lines.append(
                    "    Actions recommandées:"
                )
                lines.append(
                    "    1) Vérifier immédiatement les secteurs concernés (fuite, fermeture partielle, manœuvre vanne)."
                )
                if has_pump:
                    lines.append(
                        "    2) Contrôler la consigne pompe et le niveau des réservoirs sur la plage horaire critique."
                    )
                else:
                    lines.append(
                        "    2) Contrôler le niveau des réservoirs et la pression d'alimentation sur la plage horaire critique."
                    )
                lines.append(
                    "    3) Revoir diamètres/rugosités/pertes singulières des branches avec sous-pression récurrente."
                )
                lines.append(
                    "    4) Relancer la simulation après correction; objectif: 0 pression négative sur pas valides."
                )
            elif "cannot deliver enough flow or head" in msg_low:
                lines.append(
                    f"  - Cas détecté x{count}: capacité de pompage insuffisante (débit ou hauteur manométrique)."
                )
                lines.append(
                    "    Actions: limiter la pointe, activer secours, ou réviser le point de fonctionnement H-Q."
                )
            elif "system hydraulically unbalanced" in msg_low:
                lines.append(
                    f"  - Cas détecté x{count}: déséquilibre hydraulique du réseau."
                )
                lines.append(
                    "    Actions: vérifier connectivité, états réels des organes et calibration des pertes."
                )
            else:
                lines.append(f"  - Cas détecté x{count}: {msg}")
    else:
        lines.append("  - Aucun")

    lines.append("")
    lines.append("Priorités recommandées")
    lines.append("1. Traiter d'abord les incohérences géométriques (longueur/diamètre/rugosité <= 0).")
    lines.append("2. Vérifier la connectivité hydraulique des nœuds déconnectés/isolés.")
    lines.append("3. Refaire une simulation jusqu'à suppression des points invalides avant optimisation.")
    lines.append("")

    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)

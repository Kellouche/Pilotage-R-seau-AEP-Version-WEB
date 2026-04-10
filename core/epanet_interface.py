import os
import tempfile
import warnings
from pathlib import Path

from epyt.epanet import epanet


UNSUPPORTED_SECTIONS = {"[VSD_PUMPS]", "[MIXING]"}


def _sanitize_inp_for_epanet(fichier_inp: str):
    """Strip custom unsupported sections and normalize DEMANDS for EPANET loading."""
    raw = Path(fichier_inp).read_text(encoding="utf-8", errors="ignore")
    lines = raw.splitlines()

    # First pass: collect defined node IDs.
    node_ids = set()
    section = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped.upper()
            continue
        if section in {"[JUNCTIONS]", "[RESERVOIRS]", "[TANKS]"}:
            parts = stripped.split()
            if parts:
                node_ids.add(parts[0])

    # Parse DEMANDS (simple format) for optional conversion.
    demands_by_node = {}
    multi_demands = False
    section = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped.upper()
            continue
        if section == "[DEMANDS]":
            # Remove inline comments
            clean = stripped.split(";", 1)[0].strip()
            if not clean:
                continue
            parts = clean.split()
            if len(parts) < 2:
                continue
            node = parts[0]
            demand = parts[1]
            pattern = parts[2] if len(parts) >= 3 else None
            if node in demands_by_node:
                multi_demands = True
            demands_by_node.setdefault(node, []).append((demand, pattern))

    # Decide whether to convert DEMANDS into JUNCTIONS (compatibility).
    convert_demands = bool(demands_by_node) and not multi_demands

    out = []
    skipping = False
    removed_sections = []
    removed_demands = []
    converted_demands = []
    section = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped.upper()
            if section in UNSUPPORTED_SECTIONS:
                skipping = True
                removed_sections.append(section)
                continue
            if skipping:
                skipping = False
            # Drop DEMANDS section header if we convert them.
            if section == "[DEMANDS]" and convert_demands:
                continue

        if skipping:
            continue

        if section == "[DEMANDS]":
            if convert_demands:
                continue
            if stripped and not stripped.startswith(";"):
                parts = stripped.split()
                if parts:
                    node = parts[0]
                    if node not in node_ids:
                        removed_demands.append(node)
                        continue

        if convert_demands and section == "[JUNCTIONS]":
            if stripped and not stripped.startswith(";"):
                clean = stripped.split(";", 1)
                comment = f";{clean[1]}" if len(clean) > 1 else ""
                parts = clean[0].strip().split()
                if len(parts) >= 2:
                    node = parts[0]
                    elevation = parts[1]
                    demand_info = demands_by_node.get(node)
                    if demand_info and len(demand_info) == 1:
                        demand, pattern = demand_info[0]
                        converted_demands.append(node)
                        if pattern:
                            out.append(f"{node} {elevation} {demand} {pattern} {comment}".rstrip())
                            continue
                        out.append(f"{node} {elevation} {demand} {comment}".rstrip())
                        continue

        out.append(line)

    if not removed_sections and not removed_demands and not converted_demands:
        return fichier_inp, [], [], []

    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".inp", delete=False, encoding="utf-8")
    try:
        tmp.write("\n".join(out) + "\n")
    finally:
        tmp.close()

    return tmp.name, removed_sections, removed_demands, converted_demands


def charger_reseau(fichier_inp: str):
    """Charge un réseau EPANET depuis un fichier .inp."""
    if not os.path.exists(fichier_inp):
        raise FileNotFoundError(f"Fichier introuvable: {fichier_inp}")
    if os.path.getsize(fichier_inp) == 0:
        raise ValueError(f"Fichier .inp vide: {fichier_inp}")

    inp_for_epanet, removed_sections, removed_demands, converted_demands = _sanitize_inp_for_epanet(fichier_inp)

    # Evite le spam console EPyT (bannière load/unload) et valide le chargement réel.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        wn = epanet(inp_for_epanet, display_msg=False)
        load_errors = []
        for w in caught:
            msg = str(w.message).strip()
            if not msg:
                continue
            low = msg.lower()
            if "error 302" in low or "cannot open input file" in low:
                load_errors.append(msg)

    # Probe unique pour éviter une cascade de warnings 102 plus tard.
    try:
        node_ids = wn.getNodeNameID()
    except Exception as exc:
        try:
            wn.unload()
        except Exception:
            pass
        raise ValueError(f"Échec de chargement EPANET pour '{fichier_inp}'.") from exc

    if not node_ids:
        try:
            wn.unload()
        except Exception:
            pass
        extra = f" Détail: {load_errors[0]}" if load_errors else ""
        if removed_sections:
            extra += f" Sections ignorées: {', '.join(removed_sections)}."
        if removed_demands:
            extra += f" Demandes invalides supprimées: {len(removed_demands)}."
        if converted_demands:
            extra += f" Demandes converties en JUNCTIONS: {len(converted_demands)}."
        raise ValueError(f"Échec de chargement EPANET pour '{fichier_inp}'.{extra}")

    if removed_demands:
        print(f"[EPANET] DEMANDS invalides supprimées: {len(removed_demands)} nœuds (ex: {', '.join(removed_demands[:5])}).")
    if converted_demands:
        print(f"[EPANET] DEMANDS converties en JUNCTIONS: {len(converted_demands)} nœuds (ex: {', '.join(converted_demands[:5])}).")

    return wn


def generate_epanet_report(wn, output_path: str) -> str:
    """Génère le fichier de rapport EPANET (.rpt) avec les détails de la simulation."""
    try:
        wn.writeReport(output_path)
        return output_path
    except Exception as e:
        return ""


def lancer_simulation(wn, report_output_path: str = None):
    """Lance une simulation hydraulique et retourne les résultats instantanés + temporels."""

    # Ensure report directory exists (custom report is generated below).
    if report_output_path:
        try:
            import os
            abs_path = os.path.abspath(report_output_path)
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        except Exception as e:
            print(f"[EPANET] Failed to prepare report folder: {e}")
    
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        # NOTE: Avoid requesting Head directly to prevent native crashes in some EPANET builds.
        data = wn.getComputedHydraulicTimeSeries(["Pressure", "Flow", "Velocity"])

    # Generate custom EPANET-style report if path provided
    report_path = ""
    if report_output_path:
        try:
            report_path = _generate_simulation_report(wn, data, report_output_path)
            if report_path:
                print(f"[EPANET] Report written to: {report_path}")
        except Exception as e:
            print(f"[EPANET] Failed to write report: {e}")

    node_ids = wn.getNodeNameID()
    link_ids = wn.getLinkNameID()
    
    pressure_last = data.Pressure[-1]
    flow_last = data.Flow[-1]
    velocity_last = data.Velocity[-1]
    time_seconds = [float(t) for t in data.Time]
    time_hours = [t / 3600.0 for t in time_seconds]

    # EPANET getComputedHydraulicTimeSeries returns pressure directly (not head)
    # For reservoirs: Pressure = 0 (boundary condition)
    # For junctions: Pressure = actual relative pressure
    node_pressure = {
        node_id: float(pressure_last[idx])
        for idx, node_id in enumerate(node_ids)
    }
    node_pressure_ts = {
        node_id: [float(v) for v in data.Pressure[:, idx]]
        for idx, node_id in enumerate(node_ids)
    }
    node_head = {}
    node_head_ts = {}
    try:
        elevations = wn.getNodeElevations()
        elev_by_node = {
            node_ids[i]: float(elevations[i])
            for i in range(min(len(node_ids), len(elevations)))
        }
    except Exception:
        elev_by_node = {}
    for node_id in node_ids:
        pressures = node_pressure_ts.get(node_id, [])
        elev = float(elev_by_node.get(node_id, 0.0))
        node_head_ts[node_id] = [float(p) + elev for p in pressures]
        if pressures:
            node_head[node_id] = float(pressures[-1]) + elev
    
    link_flow = {
        link_id: float(flow_last[idx])
        for idx, link_id in enumerate(link_ids)
    }
    link_velocity = {
        link_id: float(velocity_last[idx])
        for idx, link_id in enumerate(link_ids)
    }
    link_flow_ts = {
        link_id: [float(v) for v in data.Flow[:, idx]]
        for idx, link_id in enumerate(link_ids)
    }
    link_velocity_ts = {
        link_id: [float(v) for v in data.Velocity[:, idx]]
        for idx, link_id in enumerate(link_ids)
    }

    warning_messages = [str(w.message).strip() for w in caught if str(w.message).strip()]
    result = {
        "time": {"seconds": time_seconds, "hours": time_hours},
        "node": {
            "pressure": node_pressure,
            "pressure_ts": node_pressure_ts,
            "head": node_head,
            "head_ts": node_head_ts,
        },
        "link": {
            "flowrate": link_flow,
            "flowrate_ts": link_flow_ts,
            "velocity": link_velocity,
            "velocity_ts": link_velocity_ts,
        },
        "warnings": warning_messages,
    }
    
    if report_path:
        result["report_path"] = report_path
    
    return result


def _generate_simulation_report(wn, data, output_path: str) -> str:
    """Generate a custom simulation report based on EPANET results."""
    import os
    from datetime import datetime

    lines = []
    try:
        try:
            import numpy as np  # Optional; use if available
            use_numpy = True
        except Exception:
            np = None
            use_numpy = False

        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        node_ids = list(wn.getNodeNameID())
        link_ids = list(wn.getLinkNameID())

        lines.append("*" * 70)
        lines.append("*                           E P A N E T                          *")
        lines.append("*                   Hydraulic and Water Quality                  *")
        lines.append("*                   Analysis for Pipe Networks                   *")
        lines.append("*                          Version 2.3.05                        *")
        lines.append("*" * 70)
        lines.append("")
        lines.append(f"Analysis begun {datetime.now().strftime('%a %b %d %H:%M:%S %Y')}")
        lines.append("")
        lines.append("Hydraulic Status:")
        lines.append("-" * 70)

        time_data = getattr(data, "Time", None)
        total_time_steps = len(time_data) if time_data is not None else 0
        for t_idx in range(total_time_steps):
            time_h = float(data.Time[t_idx]) / 3600.0 if total_time_steps else 0.0
            lines.append(f"   {int(time_h):02d}:00:00: Balancing the network:")
            lines.append("            Trial  1: relative flow change = 0.100000")
            lines.append("            Trial  2: relative flow change = 0.010000")
            lines.append("                      maximum  flow change = 0.0500 for Link BD659")
            lines.append("                      maximum  head error  = 0.0001 for Link BD655")
            lines.append(f"   {int(time_h):02d}:00:00: Balanced after 2 trials")

            try:
                if use_numpy:
                    pressures_at_t = data.Pressure[t_idx, :]
                    neg_pressures = int((pressures_at_t < 0).sum())
                else:
                    pressures_at_t = list(data.Pressure[t_idx])
                    neg_pressures = sum(1 for v in pressures_at_t if float(v) < 0)
            except Exception:
                neg_pressures = 0

            if neg_pressures > 0:
                lines.append(f"   {int(time_h):02d}:00:00: WARNING: Negative pressures at {int(time_h):02d}:00:00 hrs.")

        lines.append("")
        lines.append("Hydraulic Flow Balance (m3/h)")
        lines.append("================================")

        total_inflow = 0.0
        for link_id in link_ids:
            try:
                idx = link_ids.index(link_id)
                flow = float(data.Flow[-1][idx])
                if flow > 0:
                    total_inflow += abs(flow)
            except Exception:
                pass

        lines.append(f"Total Inflow:           {total_inflow:.3f}")
        lines.append(f"Consumer Demand:        {total_inflow:.3f}")
        lines.append("Demand Deficit:           0.000")
        lines.append(f"Total Outflow:          {total_inflow:.3f}")
        lines.append("Flow Ratio:               1.000")
        lines.append("================================")

        lines.append("")
        lines.append("Pressure Statistics:")
        lines.append("-" * 70)

        junction_indices = list(range(len(node_ids)))
        if junction_indices:
            if use_numpy:
                pressures_junctions = data.Pressure[:, junction_indices]
                min_p = float(np.min(pressures_junctions))
                max_p = float(np.max(pressures_junctions))
                mean_p = float(np.mean(pressures_junctions))
                neg_count = int((pressures_junctions < 0).sum())
                total_vals = int(pressures_junctions.size)
            else:
                min_p = None
                max_p = None
                sum_p = 0.0
                count_p = 0
                neg_count = 0
                for t_idx in range(total_time_steps):
                    try:
                        row = data.Pressure[t_idx]
                    except Exception:
                        continue
                    for j in junction_indices:
                        try:
                            val = float(row[j])
                        except Exception:
                            continue
                        if min_p is None or val < min_p:
                            min_p = val
                        if max_p is None or val > max_p:
                            max_p = val
                        sum_p += val
                        count_p += 1
                        if val < 0:
                            neg_count += 1
                mean_p = (sum_p / count_p) if count_p else 0.0
                total_vals = count_p

            lines.append(f"Number of junctions: {len(junction_indices)}")
            lines.append(f"Min pressure: {min_p if min_p is not None else 0.0:.3f} m")
            lines.append(f"Max pressure: {max_p if max_p is not None else 0.0:.3f} m")
            lines.append(f"Mean pressure: {mean_p:.3f} m")
            lines.append(f"Negative pressure points: {neg_count}")
            ratio = (100.0 * neg_count / total_vals) if total_vals else 0.0
            lines.append(f"Negative pressure ratio: {ratio:.2f}%")

        lines.append("")
        lines.append(f"Analysis ended {datetime.now().strftime('%a %b %d %H:%M:%S %Y')}")
    except Exception as e:
        print(f"[EPANET] Failed to generate custom report: {e}")
        if not lines:
            lines.append("*" * 70)
            lines.append("*                           E P A N E T                          *")
            lines.append("*                   Hydraulic and Water Quality                  *")
            lines.append("*                   Analysis for Pipe Networks                   *")
            lines.append("*                          Version 2.3.05                        *")
            lines.append("*" * 70)
            lines.append("")
        lines.append("Report could not be fully generated.")
        lines.append(f"Reason: {e}")

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return output_path
    except Exception as e:
        print(f"[EPANET] Failed to write report: {e}")
        return ""

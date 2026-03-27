import os
import tempfile
import warnings
from pathlib import Path

from epyt.epanet import epanet


UNSUPPORTED_SECTIONS = {"[VSD_PUMPS]"}


def _sanitize_inp_for_epanet(fichier_inp: str):
    """Strip custom unsupported sections before EPANET loading."""
    raw = Path(fichier_inp).read_text(encoding="utf-8", errors="ignore")
    lines = raw.splitlines(keepends=True)

    out = []
    skipping = False
    removed_sections = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            upper = stripped.upper()
            if upper in UNSUPPORTED_SECTIONS:
                skipping = True
                removed_sections.append(upper)
                continue
            if skipping:
                skipping = False

        if skipping:
            continue
        out.append(line)

    if not removed_sections:
        return fichier_inp, []

    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".inp", delete=False, encoding="utf-8")
    try:
        tmp.write("".join(out))
    finally:
        tmp.close()

    return tmp.name, removed_sections


def charger_reseau(fichier_inp: str):
    """Charge un réseau EPANET depuis un fichier .inp."""
    if not os.path.exists(fichier_inp):
        raise FileNotFoundError(f"Fichier introuvable: {fichier_inp}")
    if os.path.getsize(fichier_inp) == 0:
        raise ValueError(f"Fichier .inp vide: {fichier_inp}")

    inp_for_epanet, removed_sections = _sanitize_inp_for_epanet(fichier_inp)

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
        raise ValueError(f"Échec de chargement EPANET pour '{fichier_inp}'.{extra}")

    return wn


def lancer_simulation(wn):
    """Lance une simulation hydraulique et retourne les résultats instantanés + temporels."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        data = wn.getComputedHydraulicTimeSeries(["Pressure", "Flow", "Velocity"])

    node_ids = wn.getNodeNameID()
    link_ids = wn.getLinkNameID()
    pressure_last = data.Pressure[-1]
    flow_last = data.Flow[-1]
    velocity_last = data.Velocity[-1]
    time_seconds = [float(t) for t in data.Time]
    time_hours = [t / 3600.0 for t in time_seconds]

    node_pressure = {
        node_id: float(pressure_last[idx])
        for idx, node_id in enumerate(node_ids)
    }
    node_pressure_ts = {
        node_id: [float(v) for v in data.Pressure[:, idx]]
        for idx, node_id in enumerate(node_ids)
    }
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
    return {
        "time": {"seconds": time_seconds, "hours": time_hours},
        "node": {"pressure": node_pressure, "pressure_ts": node_pressure_ts},
        "link": {
            "flowrate": link_flow,
            "flowrate_ts": link_flow_ts,
            "velocity": link_velocity,
            "velocity_ts": link_velocity_ts,
        },
        "warnings": warning_messages,
    }


def lire_pression(results, node_id: str):
    """Lit la pression au nœud spécifié."""
    return results["node"]["pressure"][node_id]


def lire_debit(results, link_id: str):
    """Lit le débit sur la liaison spécifiée."""
    return results["link"]["flowrate"][link_id]

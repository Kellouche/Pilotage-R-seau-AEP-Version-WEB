import warnings
from pathlib import Path
import re

from core.epanet_interface import charger_reseau, restitution_du_modele
from core.inp_parser import MARQUE_RESTITUTION


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return float(default)


def _top_ratio(items):
    vals = []
    for row in items or []:
        try:
            vals.append(float(row[1]))
        except Exception:
            continue
    return max(vals) if vals else 0.0


def _build_link_index(wn):
    node_ids = [str(x) for x in wn.getNodeNameID()]
    node_types = [str(x).upper() for x in wn.getNodeType()]
    link_ids = [str(x) for x in wn.getLinkNameID()]
    link_types = [str(x).upper() for x in wn.getLinkType()]
    link_nodes = wn.getLinkNodesIndex()

    idx_to_node = {i + 1: node_ids[i] for i in range(len(node_ids))}
    idx_to_node_type = {i + 1: node_types[i] for i in range(len(node_types))}
    by_node = {}
    edges = {}
    for i, lid in enumerate(link_ids):
        n1i = int(link_nodes[i][0])
        n2i = int(link_nodes[i][1])
        n1 = idx_to_node.get(n1i)
        n2 = idx_to_node.get(n2i)
        t1 = idx_to_node_type.get(n1i, "")
        t2 = idx_to_node_type.get(n2i, "")
        edges[lid] = {
            "type": link_types[i],
            "from": n1,
            "to": n2,
            "from_type": t1,
            "to_type": t2,
        }
        if n1:
            by_node.setdefault(n1, []).append(lid)
        if n2:
            by_node.setdefault(n2, []).append(lid)
    return edges, by_node


def _pick_pipe_candidates(edges, by_node, priority_nodes, max_count=3, junction_only=False):
    out = []
    seen = set()
    for node in priority_nodes:
        for lid in by_node.get(str(node), []):
            if lid in seen:
                continue
            meta = edges.get(lid, {})
            if meta.get("type") != "PIPE":
                continue
            if junction_only and not (meta.get("from_type") == "JUNCTION" and meta.get("to_type") == "JUNCTION"):
                continue
            seen.add(lid)
            out.append(lid)
            if len(out) >= int(max_count):
                return out
    return out


def _hhmm_from_hour(hour_value):
    h = float(_safe_float(hour_value, 0.0))
    total_min = int(round(h * 60.0))
    hh = (total_min // 60) % 24
    mm = total_min % 60
    return f"{hh:02d}:{mm:02d}"


def _is_rule_safe_id(link_id):
    s = str(link_id or "").strip()
    # Évite les IDs purement numériques ou avec caractères ambigus pour parser RULES EPANET.
    return bool(re.match(r"^[A-Za-z_][A-Za-z0-9_\\-\\.]*$", s))


def _append_rules_block(inp_path, rules_lines):
    if not rules_lines:
        return
    p = Path(inp_path)
    txt = p.read_text(encoding="utf-8", errors="ignore")
    lines = txt.splitlines()
    # Supprime un ancien bloc [RULES] si présent.
    out = []
    skipping = False
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if s.upper() == "[RULES]":
                skipping = True
                continue
            if skipping:
                skipping = False
        if not skipping:
            out.append(line)
    # Ajoute le nouveau bloc en fin de fichier.
    if out and out[-1].strip():
        out.append("")
    out.append("[RULES]")
    out.extend(rules_lines)
    out.append("")
    p.write_text("\n".join(out), encoding="utf-8", newline="\n")


def build_future_inp(
    inp_path,
    output_inp_path,
    pump_id,
    mode_pompe,
    consigne,
    pressure_diag,
    seuil_min,
    seuil_max,
    pressure_mean_nonconformity=None,
    variant_name="reglage",
    withdrawal_peaks=None,
    design=None,
):
    """
    Crée un INP futur en appliquant automatiquement une variante simulable:
    - réglage pompe (si pompe pilotable),
    - ajout de PRV via conversion de conduites (surpression),
    - renforcement de diamètre sur conduites critiques (sous-pression).
    """
    out = Path(output_inp_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wn = charger_reseau(str(inp_path))
    actions = []
    applied_consigne = consigne
    try:
        warnings.filterwarnings("ignore", category=UserWarning, message=".*Error 204.*")
        warnings.filterwarnings("ignore", category=UserWarning, message=".*Error 219.*")
        under_items = list((pressure_diag or {}).get("persistent_under_nodes", []) or [])
        over_items = list((pressure_diag or {}).get("persistent_over_nodes", []) or [])
        persistent_under = bool(under_items)
        persistent_over = bool(over_items)
        under_ratio = _top_ratio(under_items)
        over_ratio = _top_ratio(over_items)

        edges, by_node = _build_link_index(wn)
        has_pump = bool([str(x) for x in wn.getLinkPumpNameID()])

        vname = str(variant_name or "reglage").strip().lower()
        design = dict(design or {})
        is_reglage = vname == "reglage"
        is_renforcement = vname == "renforcement"
        is_invest = vname == "investissement"

        # 0) Pilotage de la demande (sectorisation/exploitation en pointe).
        #    Ce levier est souvent le plus efficace à court terme sur un réseau déficitaire.
        demand_mult = _safe_float(
            design.get(
                "demand_multiplier",
                0.85 if is_renforcement else (0.65 if is_invest else 1.00),
            ),
            1.0,
        )
        try:
            wn.setOptionsPatternDemandMultiplier(float(demand_mult))
            if demand_mult < 0.999:
                actions.append(
                    f"Exploitation sectorisée: multiplicateur global de demande réglé à {demand_mult:.2f} "
                    "(écrêtage pointe)."
                )
        except Exception:
            pass

        # 1) Ajustement pompe
        if pump_id is not None:
            pump_idx = wn.getLinkIndex(pump_id)
            if str(mode_pompe).lower() == "speed":
                c0 = _safe_float(consigne, 1.0)
                c = c0
                if persistent_over and not persistent_under:
                    c = max(0.40, c - 0.12)
                elif persistent_under and not persistent_over:
                    c = min(1.40, c + 0.12)
                elif persistent_over and persistent_under:
                    if over_ratio > under_ratio + 0.02:
                        c = max(0.40, c - 0.08)
                    elif under_ratio > over_ratio + 0.02:
                        c = min(1.40, c + 0.08)
                pump_speed_delta = _safe_float(
                    design.get(
                        "pump_speed_delta",
                        0.04 if is_renforcement else (0.08 if is_invest else 0.0),
                    ),
                    0.0,
                )
                c = max(0.40, min(1.40, c + pump_speed_delta))
                wn.setLinkInitialSetting(float(c), pump_idx)
                applied_consigne = float(c)
                if abs(c - c0) > 1e-9:
                    actions.append(f"Pompe {pump_id}: consigne initiale réglée à {c:.2f}.")
            else:
                s = 1 if int(_safe_float(consigne, 1)) >= 1 else 0
                if persistent_over and not persistent_under:
                    s = 0
                elif persistent_under and not persistent_over:
                    s = 1
                elif persistent_over and persistent_under:
                    s = 0 if over_ratio >= under_ratio else 1
                wn.setLinkInitialStatus(pump_idx, int(s))
                applied_consigne = int(s)
                actions.append(f"Pompe {pump_id}: état initial {'MARCHE' if s >= 1 else 'ARRÊT'}.")

        # 2) Surpression -> conversion de conduites en PRV (jonction-jonction uniquement)
        created_prv_ids = []
        if persistent_over:
            over_nodes = [x[0] for x in sorted(over_items, key=lambda t: float(t[1]), reverse=True)[:6]]
            prv_count = int(
                _safe_float(
                    design.get(
                        "prv_count",
                        2 if is_reglage else (4 if is_renforcement else 6),
                    ),
                    2.0,
                )
            )
            prv_pipes = _pick_pipe_candidates(edges, by_node, over_nodes, max_count=prv_count, junction_only=True)
            target_prv = max(float(seuil_min) + 1.0, min(float(seuil_max) - 2.0, float(seuil_max) * 0.85))
            for lid in prv_pipes:
                try:
                    wn.setLinkTypeValvePRV(lid)
                    wn.setLinkInitialSetting(float(target_prv), wn.getLinkIndex(lid))
                    created_prv_ids.append(lid)
                    actions.append(f"{lid}: convertie en PRV, réglage initial {target_prv:.1f} m.")
                except Exception:
                    continue

        # 3) Sous-pression sans solution de pompage -> renforcement diamètre
        #    (utile sur réseaux sans pompe pilotable)
        scheduled_pipes = []
        if persistent_under:
            under_nodes = [x[0] for x in sorted(under_items, key=lambda t: float(t[1]), reverse=True)[:5]]
            upsize_count = int(
                _safe_float(
                    design.get(
                        "targeted_pipe_count",
                        3 if is_reglage else (6 if is_renforcement else 10),
                    ),
                    3.0,
                )
            )
            upsize_pipes = _pick_pipe_candidates(edges, by_node, under_nodes, max_count=upsize_count, junction_only=False)
            for lid in upsize_pipes:
                try:
                    li = wn.getLinkIndex(lid)
                    d0 = float(wn.getLinkDiameter(li))
                    if d0 <= 0:
                        continue
                    # Si pas de pompe pilotable, effort plus marqué sur les diamètres.
                    default_factor = (
                        (1.20 if not has_pump else 1.12)
                        if is_reglage
                        else ((1.35 if not has_pump else 1.18) if is_renforcement else (1.50 if not has_pump else 1.25))
                    )
                    factor = _safe_float(design.get("targeted_pipe_upsize_factor", default_factor), default_factor)
                    d1 = d0 * factor
                    wn.setLinkDiameter(float(d1), li)
                    scheduled_pipes.append(lid)
                    actions.append(f"{lid}: diamètre augmenté {d0:.1f} -> {d1:.1f} (renforcement sous-pression).")
                except Exception:
                    continue

        # 4) Sous-pression diffuse et massive: variante d'investissement globale.
        #    On renforce un ensemble plus large de conduites pour rendre la variante future
        #    réellement différenciée pour l'aide à la décision.
        severe_under = _safe_float(pressure_mean_nonconformity, 0.0) >= 40.0
        apply_global = _safe_float(design.get("global_upsize_factor", 1.0), 1.0) > 1.001 or (
            is_invest or (is_renforcement and (len(under_items) >= 20 or severe_under))
        )
        if persistent_under and apply_global:
            pipe_ids = [lid for lid, meta in edges.items() if meta.get("type") == "PIPE"]
            touched = 0
            for lid in pipe_ids:
                try:
                    li = wn.getLinkIndex(lid)
                    d0 = float(wn.getLinkDiameter(li))
                    if d0 <= 0:
                        continue
                    base = _safe_float(
                        design.get(
                            "global_upsize_factor",
                            (1.25 if is_invest else 1.15) + (0.05 if severe_under else 0.0),
                        ),
                        1.10,
                    )
                    d1 = d0 * base
                    wn.setLinkDiameter(float(d1), li)
                    # Rugosité légèrement améliorée (réhabilitation conduite).
                    r0 = _safe_float(wn.getLinkRoughnessCoeff(li), 0.0)
                    if r0 > 0:
                        rr = _safe_float(
                            design.get(
                                "global_roughness_factor",
                                (1.12 if is_invest else 1.06) + (0.03 if severe_under else 0.0),
                            ),
                            1.03,
                        )
                        wn.setLinkRoughnessCoeff(float(r0 * rr), li)
                    touched += 1
                except Exception:
                    continue
            if touched > 0:
                actions.append(
                    f"Variante investissement: renforcement global appliqué sur {touched} conduites "
                    f"(diamètre majoré, rugosité majorée quand disponible)."
                )

        # 4-bis) Investissement stockage: augmentation capacité utile des bâches/réservoirs.
        tank_ids = [str(x) for x in wn.getNodeTankNameID()]
        tank_factor = _safe_float(design.get("tank_diameter_factor", 1.0), 1.0)
        tank_level_delta = _safe_float(design.get("tank_level_delta_m", 0.0), 0.0)
        if tank_ids and (tank_factor > 1.001 or abs(tank_level_delta) > 1e-9):
            for tid in tank_ids:
                try:
                    ti = wn.getNodeIndex(tid)
                    d0 = _safe_float(wn.getNodeTankDiameter(ti), 0.0)
                    max0 = _safe_float(wn.getNodeTankMaximumWaterLevel(ti), 0.0)
                    if d0 > 0 and tank_factor > 1.001:
                        wn.setNodeTankDiameter(float(d0 * tank_factor), ti)
                    if max0 > 0 and abs(tank_level_delta) > 1e-9:
                        wn.setNodeTankMaximumWaterLevel(float(max0 + tank_level_delta), ti)
                    actions.append(
                        f"{tid}: capacité stockage renforcée (diamètre x{tank_factor:.2f}, niveau max +{tank_level_delta:.1f} m)."
                    )
                except Exception:
                    continue

        # 5) Manœuvre horaire des organes (règles EPANET).
        #    Objectif: dépasser la simple pose d'organes et tester une conduite d'exploitation.
        peaks = list(withdrawal_peaks or [])
        if peaks:
            p0 = peaks[0]
            peak_start_h = _safe_float(p0.get("start_hour"), 6.0)
            peak_end_h = _safe_float(p0.get("end_hour"), 10.0)
        else:
            peak_start_h = 6.0
            peak_end_h = 10.0
        if abs(peak_end_h - peak_start_h) < 0.25:
            peak_start_h = 6.0
            peak_end_h = 10.0
        hh_peak_start = _hhmm_from_hour(peak_start_h)
        hh_peak_end = _hhmm_from_hour(peak_end_h)
        if hh_peak_end == hh_peak_start:
            hh_peak_start = "06:00"
            hh_peak_end = "10:00"
        hh_night = "23:00"

        # Une manœuvre n'est annoncée que si ses règles sont écrites dans le modèle simulé.
        programmer = bool(design.get("schedule_rules", True))
        rules = []
        rule_idx = 1
        # PRV: plus permissive en pointe, plus restrictive hors pointe.
        safe_prv_ids = [x for x in created_prv_ids[:3] if _is_rule_safe_id(x)]
        for vid in safe_prv_ids:
            try:
                v_idx = wn.getLinkIndex(vid)
                base_set = _safe_float(wn.getLinkSettings(v_idx), _safe_float(seuil_min, 20.0))
            except Exception:
                base_set = _safe_float(seuil_min, 20.0)
            peak_set = max(float(seuil_min) + 1.0, min(float(seuil_max), base_set + 2.0))
            night_set = max(float(seuil_min), min(float(seuil_max) - 1.0, base_set - 2.0))
            rules.extend(
                [
                    f"RULE R_{rule_idx}",
                    f"IF SYSTEM CLOCKTIME >= {hh_peak_start}",
                    f"THEN VALVE {vid} SETTING = {peak_set:.2f}",
                    "PRIORITY 5",
                    "",
                ]
            )
            rule_idx += 1
            rules.extend(
                [
                    f"RULE R_{rule_idx}",
                    f"IF SYSTEM CLOCKTIME >= {hh_night}",
                    f"THEN VALVE {vid} SETTING = {night_set:.2f}",
                    "PRIORITY 5",
                    "",
                ]
            )
            rule_idx += 1
            if programmer:
                actions.append(
                    f"{vid}: programmation horaire PRV (pointe {hh_peak_start}=>{peak_set:.1f} m, nuit {hh_night}=>{night_set:.1f} m)."
                )

        # Conduites sectorielles: ouverture en pointe, fermeture hors pointe (test d'exploitation).
        safe_sched_pipes = [x for x in scheduled_pipes[:2] if _is_rule_safe_id(x)]
        if not safe_sched_pipes:
            safe_sched_pipes = [
                lid
                for lid, meta in edges.items()
                if meta.get("type") == "PIPE" and _is_rule_safe_id(lid)
            ][:2]
        for lid in safe_sched_pipes:
            rules.extend(
                [
                    f"RULE R_{rule_idx}",
                    f"IF SYSTEM CLOCKTIME >= {hh_peak_start}",
                    f"THEN PIPE {lid} STATUS = OPEN",
                    "PRIORITY 4",
                    "",
                ]
            )
            rule_idx += 1
            rules.extend(
                [
                    f"RULE R_{rule_idx}",
                    f"IF SYSTEM CLOCKTIME >= {hh_peak_end}",
                    f"THEN PIPE {lid} STATUS = CLOSED",
                    "PRIORITY 4",
                    "",
                ]
            )
            rule_idx += 1
            if programmer:
                actions.append(
                    f"{lid}: programmation horaire vanne virtuelle (OUVERT en pointe {hh_peak_start}, FERMÉ hors pointe dès {hh_peak_end})."
                )

        if not actions:
            actions.append(
                "Aucun organe/paramètre exploitable détecté: "
                "le scénario futur reste proche du scénario actuel."
            )

        wn.saveInputFile(str(out))
    finally:
        wn.unload()

        if rules and programmer:
            _append_rules_block(str(out), rules)

    # EPANET ne réécrit pas les commentaires : l'écart entre instants gardés suit le modèle (ADR 0013).
    restitution_s = restitution_du_modele(inp_path)
    if restitution_s:
        with out.open('a', encoding='utf-8') as f:
            f.write(f'\n{MARQUE_RESTITUTION} {restitution_s}\n')

    return {
        "future_inp_path": str(out),
        "applied_consigne": applied_consigne,
        "actions": actions,
    }

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Fabrication du modèle d'une variante : demande, pompe, régulateurs de pression, diamètres, rugosité
        et réservoirs. N'est annoncé que ce qui se trouve dans le modèle remis à EPANET.
"""

import logging
import re
import warnings
from pathlib import Path

from agents.agent_energie import agent_energie
from core.epanet_interface import charger_reseau, restitution_du_modele
from core.inp_parser import MARQUE_RESTITUTION
from core.organes_variante import (
    FIN_DE_POINTE,
    agrandir,
    conduites_alimentant,
    conduites_limitantes,
    ecrire,
    hazen_williams,
    poser_regulateur,
    programmer_regulateur,
    rehabiliter,
)

logger = logging.getLogger(__name__)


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


def vitesse_plafond(consigne) -> float:
    """Vitesse relative la plus haute qu'une variante propose : la nominale, ou celle du modèle si elle la dépasse déjà."""
    return max(1.0, _safe_float(consigne, 1.0))


def _reporter_restitution(restitution_s, out: Path) -> None:
    """EPANET ne réécrit pas les commentaires : l'écart entre instants gardés suit le modèle (ADR 0013)."""
    if restitution_s:
        with out.open('a', encoding='utf-8') as f:
            f.write(f'\n{MARQUE_RESTITUTION} {restitution_s}\n')


def libelle_consigne(pump_id, mode_pompe, consigne) -> str:
    if str(mode_pompe).lower() == "speed":
        return f"Pompe {pump_id}: consigne initiale réglée à {float(consigne):.2f}."
    return f"Pompe {pump_id}: état initial {'MARCHE' if int(consigne) >= 1 else 'ARRÊT'}."


def fixer_consigne(inp_path, pump_id, mode_pompe, consigne, actions) -> list:
    """Écrit dans le fichier de la variante la consigne que les agents ont finalement retenue, et la dit dans ses actions."""
    restitution_s = restitution_du_modele(inp_path)
    wn = charger_reseau(str(inp_path))
    try:
        agent_energie(wn, pump_id=pump_id, mode_pompe=mode_pompe, consigne=consigne)
        wn.saveInputFile(str(inp_path))
    finally:
        wn.unload()
    _reporter_restitution(restitution_s, Path(inp_path))
    autres = [a for a in actions if not str(a).startswith((f"Pompe {pump_id}: consigne initiale", f"Pompe {pump_id}: état initial"))]
    return [libelle_consigne(pump_id, mode_pompe, consigne), *autres]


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
    - ajout de PRV sur la conduite qui alimente chaque nœud en surpression,
    - renforcement des conduites où se perd la pression qui manque aux nœuds en sous-pression.

    `modifie` vaut False quand rien ne change dans le modèle : la variante n'a alors rien à simuler.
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
        if abs(demand_mult - 1.0) > 1e-9:
            # Le modèle a parfois déjà son propre multiplicateur : la variante s'y ajoute, elle ne l'efface pas.
            demande_du_modele = float(wn.getOptionsPatternDemandMultiplier())
            wn.setOptionsPatternDemandMultiplier(demande_du_modele * demand_mult)
            actions.append(
                f"Exploitation sectorisée: multiplicateur global de demande réglé à {demand_mult:.2f} "
                "(écrêtage pointe)."
            )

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
                # Au-delà de la vitesse nominale (1), la courbe du constructeur ne garantit plus rien (ADR 0027).
                c = max(0.40, min(vitesse_plafond(c0), c + pump_speed_delta)) if c0 > 0 else c0
                applied_consigne = float(c)
                if abs(c - c0) > 1e-9:
                    wn.setLinkInitialSetting(pump_idx, float(c))
                    actions.append(libelle_consigne(pump_id, "speed", c))
            else:
                s = 1 if int(_safe_float(consigne, 1)) >= 1 else 0
                if persistent_over and not persistent_under:
                    s = 0
                elif persistent_under and not persistent_over:
                    s = 1
                elif persistent_over and persistent_under:
                    s = 0 if over_ratio >= under_ratio else 1
                applied_consigne = int(s)
                if s != int(_safe_float(consigne, 1)):
                    wn.setLinkInitialStatus(pump_idx, int(s))
                    actions.append(libelle_consigne(pump_id, "onoff", s))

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
            target_prv = max(float(seuil_min) + 1.0, min(float(seuil_max) - 2.0, float(seuil_max) * 0.85))
            alimentations = conduites_alimentant(wn, over_nodes, edges, by_node) if prv_count > 0 else []
            for lid, amont, aval in alimentations[:max(prv_count, 0)]:
                try:
                    if poser_regulateur(wn, lid, amont, aval, target_prv):
                        created_prv_ids.append(lid)
                        actions.append(f"{lid}: convertie en PRV, réglage initial {target_prv:.1f} m.")
                except Exception:
                    logger.warning("Régulateur non posé sur %s", lid, exc_info=True)

        # 3) Sous-pression sans solution de pompage -> renforcement diamètre
        #    (utile sur réseaux sans pompe pilotable)
        if persistent_under:
            under_nodes = [x[0] for x in under_items]
            upsize_count = int(
                _safe_float(
                    design.get(
                        "targeted_pipe_count",
                        3 if is_reglage else (6 if is_renforcement else 10),
                    ),
                    3.0,
                )
            )
            upsize_pipes = conduites_limitantes(wn, under_nodes, edges, by_node, upsize_count)
            # Si pas de pompe pilotable, effort plus marqué sur les diamètres.
            default_factor = (
                (1.20 if not has_pump else 1.12)
                if is_reglage
                else ((1.35 if not has_pump else 1.18) if is_renforcement else (1.50 if not has_pump else 1.25))
            )
            factor = _safe_float(design.get("targeted_pipe_upsize_factor", default_factor), default_factor)
            for lid in upsize_pipes:
                change = None if lid in created_prv_ids else agrandir(wn, lid, factor)
                if change:
                    actions.append(f"{lid}: diamètre augmenté de {change[0]:.1f} à {change[1]:.1f} mm (renforcement sous-pression).")

        # 4) Sous-pression diffuse et massive: variante d'investissement globale.
        #    On renforce un ensemble plus large de conduites pour rendre la variante future
        #    réellement différenciée pour l'aide à la décision.
        severe_under = _safe_float(pressure_mean_nonconformity, 0.0) >= 40.0
        global_defaut = persistent_under and (is_invest or (is_renforcement and (len(under_items) >= 20 or severe_under)))
        majoration = 0.05 if severe_under else 0.0
        diametres = _safe_float(design.get(
            "global_upsize_factor", (1.25 if is_invest else 1.15) + majoration if global_defaut else 1.0), 1.0)
        majoration = 0.03 if severe_under else 0.0
        rugosites = _safe_float(design.get(
            "global_roughness_factor", (1.12 if is_invest else 1.06) + majoration if global_defaut else 1.0), 1.0)
        conduites = [lid for lid, meta in edges.items() if meta.get("type") == "PIPE" and lid not in created_prv_ids]
        if diametres > 1.001:
            touchees = sum(1 for lid in conduites if agrandir(wn, lid, diametres))
            if touchees:
                actions.append(f"Renforcement global: diamètre multiplié par {diametres:.2f} sur {touchees} conduites.")
        if rugosites > 1.001:
            touchees = sum(1 for lid in conduites if rehabiliter(wn, lid, rugosites))
            if touchees:
                sens = "coefficient de Hazen-Williams multiplié" if hazen_williams(wn) else "rugosité divisée"
                actions.append(f"Réhabilitation des conduites: {sens} par {rugosites:.2f} sur {touchees} conduites.")

        # 4-bis) Investissement stockage: augmentation capacité utile des bâches/réservoirs.
        tank_ids = [str(x) for x in wn.getNodeTankNameID()]
        tank_factor = _safe_float(design.get("tank_diameter_factor", 1.0), 1.0)
        tank_level_delta = _safe_float(design.get("tank_level_delta_m", 0.0), 0.0)
        if tank_ids and (tank_factor > 1.001 or abs(tank_level_delta) > 1e-9):
            for tid in tank_ids:
                ti = wn.getNodeIndex(tid)
                d0 = _safe_float(wn.getNodeTankDiameter(ti), 0.0)
                max0 = _safe_float(wn.getNodeTankMaximumWaterLevel(ti), 0.0)
                changes = []
                if d0 > 0 and tank_factor > 1.001 and ecrire(
                        wn.getNodeTankDiameter, wn.setNodeTankDiameter, ti, d0 * tank_factor):
                    changes.append(f"diamètre x{tank_factor:.2f}")
                if max0 > 0 and abs(tank_level_delta) > 1e-9 and ecrire(
                        wn.getNodeTankMaximumWaterLevel, wn.setNodeTankMaximumWaterLevel, ti, max0 + tank_level_delta):
                    changes.append(f"niveau max {tank_level_delta:+.1f} m")
                if changes:
                    actions.append(f"{tid}: capacité stockage renforcée ({', '.join(changes)}).")

        # 5) Réglage horaire des régulateurs posés. Les conduites ne sont jamais manœuvrées : aucune mesure
        #    ne désigne laquelle fermer, et couper une conduite prive d'eau ce qu'elle dessert.
        if bool(design.get("schedule_rules", True)):
            pointe = (list(withdrawal_peaks or []) or [{}])[0]
            debut_h, fin_h = _safe_float(pointe.get("start_hour"), 6.0), _safe_float(pointe.get("end_hour"), 10.0)
            debut = _hhmm_from_hour(debut_h if abs(fin_h - debut_h) >= 0.25 else 6.0)
            jour = max(float(seuil_min) + 1.0, min(float(seuil_max), target_prv + 2.0)) if created_prv_ids else 0.0
            nuit = max(float(seuil_min), min(float(seuil_max) - 1.0, target_prv - 2.0)) if created_prv_ids else 0.0
            for vid in filter(_is_rule_safe_id, created_prv_ids):
                if programmer_regulateur(wn, vid, debut, jour, nuit):
                    actions.append(
                        f"{vid}: programmation horaire PRV (dès {debut}: {jour:.1f} m, dès {FIN_DE_POINTE}: {nuit:.1f} m)."
                    )

        modifie = bool(actions)
        wn.saveInputFile(str(out))
        if not modifie:
            actions.append(
                "Aucun organe/paramètre exploitable détecté: "
                "le scénario futur reste proche du scénario actuel."
            )
    finally:
        wn.unload()

    _reporter_restitution(restitution_du_modele(inp_path), out)

    return {
        "future_inp_path": str(out),
        "modifie": modifie,
        "applied_consigne": applied_consigne,
        "actions": actions,
    }

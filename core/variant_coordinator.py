"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-31
Date de modification : 2026-12-25
Objet : Coordinateur de variantes multi-agent.

Reçoit les propositions de tous les agents (hydraulique, pression, énergie),
évalue la compatibilité, et les assemble en 1 à 4 variantes optimisées
pour la simulation.
"""

from core.modification_proposal import (
    create_proposal,
    proposals_conflict,
    total_gain,
    compatibility_score,
    deduplicate,
    sort_by_gain,
    filter_by_category_group,
    CAT_DIAMETER_UP,
    CAT_FLOW_REBALANCE,
    CAT_PUMP_SPEED,
    CAT_ROUGHNESS_REHAB,
    CAT_TANK_ADJUST,
    CAT_VALVE_ADD,
    HYDRAULIC_CATEGORIES,
    PRESSURE_CATEGORIES,
    ENERGY_CATEGORIES,
    COST_LOW,
    COST_MEDIUM,
    COST_HIGH,
)

MAX_VARIANTS = 4

# Seules ces propositions modifient le modèle remis à EPANET. Les autres (surpresseur, horaires de pompage,
# rendement, variateur) demandent une courbe de pompe ou un choix d'exploitation que le modèle ne contient pas.
CATEGORIES_SIMULEES = {CAT_FLOW_REBALANCE, CAT_DIAMETER_UP, CAT_ROUGHNESS_REHAB, CAT_TANK_ADJUST, CAT_PUMP_SPEED, CAT_VALVE_ADD}


def propositions_non_simulees(variante) -> list:
    """Effet annoncé des propositions de la variante qu'EPANET ne calcule pas."""
    return [str(p.get("expected_effect") or p["category"]) for p in variante.get("proposals", [])
            if p["category"] not in CATEGORIES_SIMULEES]


def variante_sans_calcul(variante) -> bool:
    """Vrai si aucune proposition de la variante ne modifie le modèle : il n'y a rien à simuler."""
    propositions = variante.get("proposals", [])
    return bool(propositions) and len(propositions_non_simulees(variante)) == len(propositions)


def collect_all_proposals(final_analysis, pressure_diag, energy_diag, assets,
                          has_pump=False, mode_pompe="speed", data_readiness=None):
    """
    Collecte les propositions de tous les agents.
    Retourne une liste plate de propositions.
    """
    from agents.agent_hydraulicien import generate_hydraulic_proposals
    from agents.agent_pression import generate_pressure_proposals
    from agents.agent_energie import generate_energy_proposals

    all_proposals = []

    hydraulic = generate_hydraulic_proposals(
        final_analysis, pressure_diag, assets, data_readiness
    )
    all_proposals.extend(hydraulic)

    pressure = generate_pressure_proposals(
        final_analysis, pressure_diag, has_pump=has_pump, mode_pompe=mode_pompe
    )
    all_proposals.extend(pressure)

    energy = generate_energy_proposals(
        energy_diag, has_pump=has_pump, mode_pompe=mode_pompe
    )
    all_proposals.extend(energy)

    return deduplicate(all_proposals)


def _proposals_compatible_subset(proposals, candidate):
    """Vérifie si candidate est compatible avec toutes les propositions de la liste."""
    for p in proposals:
        if proposals_conflict(p, candidate):
            return False
    return True


def _group_into_variant(proposals, cost_range=(1, 3), max_count=None):
    """
    Construit un sous-ensemble de propositions compatibles dans une plage de coût.
    Utilise un greedy knapsack sur le gain combiné.
    """
    filtered = [
        p for p in proposals
        if cost_range[0] <= p.get("cost_level", 2) <= cost_range[1]
    ]
    sorted_p = sort_by_gain(filtered)
    selected = []
    for p in sorted_p:
        if max_count and len(selected) >= max_count:
            break
        if _proposals_compatible_subset(selected, p):
            selected.append(p)
    return selected


def _label_for_variant(proposals, variant_index):
    """Génère un label descriptif pour une variante."""
    agents = sorted(set(p["agent"] for p in proposals))
    categories = sorted(set(p["category"] for p in proposals))
    gain = sum(total_gain(p) for p in proposals)

    agent_labels = {
        "hydraulique": "Hydraulique",
        "pression": "Pression",
        "energie": "Énergie",
    }
    agent_str = " + ".join(agent_labels.get(a, a) for a in agents)

    if gain > 30:
        prefix = "Investissement"
    elif gain > 15:
        prefix = "Renforcement"
    else:
        prefix = "Pilotage"

    return f"Variante {variant_index} - {prefix} {agent_str}"


def _key_for_variant(variant_index):
    """Clé interne pour une variante."""
    return {1: "pilotage", 2: "renforcement", 3: "investissement", 4: "optimisee"}.get(
        variant_index, f"variante_{variant_index}"
    )


def _variants_are_different(v1, v2, threshold=0.7):
    """
    Vérifie que deux variantes sont suffisamment différentes.
    Utilise l'indice de Jaccard sur les éléments ciblés.
    """
    elems1 = set()
    elems2 = set()
    for p in v1:
        elems1.update(p.get("target_elements", []))
    for p in v2:
        elems2.update(p.get("target_elements", []))
    if not elems1 and not elems2:
        return False
    intersection = len(elems1 & elems2)
    union = len(elems1 | elems2)
    jaccard = intersection / max(union, 1)
    return jaccard < threshold


def build_variants(all_proposals, max_variants=MAX_VARIANTS):
    """
    Assemble les propositions en 1 à max_variants variantes distinctes.

    Stratégie :
    1. Variante "pilotage"   = propositions à faible coût (cost=1)
    2. Variante "renforcement" = propositions coût moyen (cost=1-2)
    3. Variante "investissement" = toutes propositions compatibles
    4. Variante "optimisée" = si propositions restantes significatives

    Les variantes en conflit ou trop similaires (>70% Jaccard) sont éliminées.
    """
    if not all_proposals:
        return []

    sorted_proposals = sort_by_gain(all_proposals)
    variants = []

    # Variante 1 : pilotage (coût faible)
    v1 = _group_into_variant(sorted_proposals, cost_range=(COST_LOW, COST_LOW), max_count=3)
    if v1:
        variants.append(v1)

    # Variante 2 : renforcement (coût moyen)
    v2 = _group_into_variant(sorted_proposals, cost_range=(COST_LOW, COST_MEDIUM), max_count=5)
    if v2 and _variants_are_different(v2, variants[-1] if variants else []):
        variants.append(v2)

    # Variante 3 : investissement (tous coûts)
    v3 = _group_into_variant(sorted_proposals, cost_range=(COST_LOW, COST_HIGH), max_count=8)
    if v3:
        is_new = True
        for existing in variants:
            if not _variants_are_different(v3, existing):
                is_new = False
                break
        if is_new:
            variants.append(v3)

    # Variante 4 : propositions restantes significatives
    used_keys = set()
    for v in variants:
        for p in v:
            used_keys.add((p["category"], tuple(sorted(p.get("target_elements", [])))))

    remaining = [
        p for p in sorted_proposals
        if (p["category"], tuple(sorted(p.get("target_elements", [])))) not in used_keys
    ]
    if remaining and len(variants) < max_variants:
        v4 = _group_into_variant(remaining, cost_range=(COST_LOW, COST_HIGH), max_count=5)
        if v4:
            is_new = True
            for existing in variants:
                if not _variants_are_different(v4, existing):
                    is_new = False
                    break
            if is_new:
                variants.append(v4)

    # Limiter à max_variants
    variants = variants[:max_variants]

    # Construire les objets variantes finaux
    result = []
    for i, proposals in enumerate(variants, start=1):
        result.append({
            "key": _key_for_variant(i),
            "label": _label_for_variant(proposals, i),
            "proposals": proposals,
            "proposal_count": len(proposals),
            "total_gain": round(sum(total_gain(p) for p in proposals), 1),
            "agents": sorted(set(p["agent"] for p in proposals)),
            "compatibility": round(compatibility_score(proposals), 2),
            "design": _proposals_to_design(proposals),
        })

    return result


def _proposals_to_design(proposals):
    """
    Convertit un ensemble de propositions en un dict `design` compatible
    avec build_future_inp (rétro-compatibilité avec l'ancien système).
    """
    design = {
        "demand_multiplier": 1.0,
        "targeted_pipe_count": 0,
        "targeted_pipe_upsize_factor": 1.0,
        "global_upsize_factor": 1.0,
        "global_roughness_factor": 1.0,
        "tank_diameter_factor": 1.0,
        "tank_level_delta_m": 0.0,
        "pump_speed_delta": 0.0,
        "prv_count": 0,
        "schedule_rules": False,
    }

    for p in proposals:
        cat = p["category"]
        params = p.get("params", {})

        if cat == "flow_rebalance":
            design["demand_multiplier"] = params.get("demand_multiplier", 1.0)
        elif cat == "diameter_up":
            design["targeted_pipe_count"] = max(
                design["targeted_pipe_count"], params.get("pipe_count", 3)
            )
            design["targeted_pipe_upsize_factor"] = max(
                design["targeted_pipe_upsize_factor"], params.get("upsize_factor", 1.10)
            )
        elif cat == "roughness_rehab":
            design["global_roughness_factor"] = max(
                design["global_roughness_factor"], params.get("roughness_factor", 1.05)
            )
        elif cat == "tank_adjust":
            design["tank_diameter_factor"] = max(
                design["tank_diameter_factor"], params.get("diameter_factor", 1.05)
            )
            design["tank_level_delta_m"] = max(
                design["tank_level_delta_m"], params.get("level_delta_m", 0.0)
            )
        elif cat == "pump_speed":
            design["pump_speed_delta"] = params.get("speed_delta", 0.0)
        elif cat == "valve_add":
            design["prv_count"] = max(design["prv_count"], params.get("count", 2))
            design["schedule_rules"] = True

    return design


def coordinator_report(variants, all_proposals):
    """Rapport textuel des décisions du coordinateur pour traçabilité."""
    lines = [
        f"Coordinateur: {len(all_proposals)} propositions reçues, "
        f"{len(variants)} variante(s) construite(s).",
        "",
    ]
    for v in variants:
        lines.append(f"--- {v['label']} (gain: {v['total_gain']}, compat: {v['compatibility']}) ---")
        for p in v["proposals"]:
            lines.append(
                f"  [{p['agent']}] {p['category']}: {p['expected_effect']}"
            )
        lines.append("")
    return "\n".join(lines)

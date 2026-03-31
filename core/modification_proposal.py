"""
Modèle de proposition de modification pour le système multi-agent.

Chaque agent produit des ModificationProposal décrivant une action unitaire
sur le réseau. Le coordinateur les agrège en variantes (1 à 4 max).

Ce module fournit les helpers pour créer, valider et sérialiser les propositions
sans imposer de classe/dataclass pour rester compatible avec le style dict du projet.
"""

# Catégories de modifications hydrauliques
CAT_DIAMETER_UP = "diameter_up"
CAT_DIAMETER_DOWN = "diameter_down"
CAT_VALVE_ADD = "valve_add"
CAT_VALVE_REMOVE = "valve_remove"
CAT_VALVE_OPEN = "valve_open"
CAT_VALVE_CLOSE = "valve_close"
CAT_ROUGHNESS_REHAB = "roughness_rehab"
CAT_FLOW_REBALANCE = "flow_rebalance"

# Catégories de modifications pression/pompage
CAT_PUMP_SPEED = "pump_speed"
CAT_PUMP_SCHEDULE = "pump_schedule"
CAT_PUMP_ADD = "pump_add"
CAT_PUMP_REMOVE = "pump_remove"
CAT_BOOSTER_ADD = "booster_add"

# Catégories énergie
CAT_PUMP_EFFICIENCY = "pump_efficiency"
CAT_VARIABLE_SPEED = "variable_speed"
CAT_TANK_ADJUST = "tank_adjust"

# Niveaux de coût
COST_LOW = 1
COST_MEDIUM = 2
COST_HIGH = 3

# Priorités
PRIORITY_URGENT = 1
PRIORITY_IMPORTANT = 2
PRIORITY_SUGGESTED = 3

# Toutes les catégories valides
ALL_CATEGORIES = {
    CAT_DIAMETER_UP, CAT_DIAMETER_DOWN,
    CAT_VALVE_ADD, CAT_VALVE_REMOVE, CAT_VALVE_OPEN, CAT_VALVE_CLOSE,
    CAT_ROUGHNESS_REHAB, CAT_FLOW_REBALANCE,
    CAT_PUMP_SPEED, CAT_PUMP_SCHEDULE, CAT_PUMP_ADD, CAT_PUMP_REMOVE,
    CAT_BOOSTER_ADD,
    CAT_PUMP_EFFICIENCY, CAT_VARIABLE_SPEED, CAT_TANK_ADJUST,
}

# Groupes par agent pour le filtrage
HYDRAULIC_CATEGORIES = {
    CAT_DIAMETER_UP, CAT_DIAMETER_DOWN,
    CAT_VALVE_ADD, CAT_VALVE_REMOVE, CAT_VALVE_OPEN, CAT_VALVE_CLOSE,
    CAT_ROUGHNESS_REHAB, CAT_FLOW_REBALANCE,
}
PRESSURE_CATEGORIES = {
    CAT_PUMP_SPEED, CAT_PUMP_SCHEDULE, CAT_PUMP_ADD, CAT_PUMP_REMOVE,
    CAT_BOOSTER_ADD,
}
ENERGY_CATEGORIES = {
    CAT_PUMP_EFFICIENCY, CAT_VARIABLE_SPEED, CAT_TANK_ADJUST,
}

# Conflits connus : deux propositions de ces paires sur le même élément
# ne peuvent pas coexister dans une même variante
CATEGORY_CONFLICTS = {
    frozenset({CAT_DIAMETER_UP, CAT_DIAMETER_DOWN}),
    frozenset({CAT_VALVE_ADD, CAT_VALVE_REMOVE}),
    frozenset({CAT_VALVE_OPEN, CAT_VALVE_CLOSE}),
    frozenset({CAT_PUMP_ADD, CAT_PUMP_REMOVE}),
    frozenset({CAT_PUMP_SPEED, CAT_PUMP_EFFICIENCY}),
}


def create_proposal(
    agent,
    category,
    target_elements=None,
    params=None,
    expected_effect="",
    expected_pressure_gain=0.0,
    expected_velocity_gain=0.0,
    cost_level=COST_MEDIUM,
    priority=PRIORITY_IMPORTANT,
):
    """Crée une proposition de modification validée."""
    if category not in ALL_CATEGORIES:
        raise ValueError(f"Catégorie inconnue: {category}")
    if cost_level not in (COST_LOW, COST_MEDIUM, COST_HIGH):
        raise ValueError(f"Niveau de coût invalide: {cost_level}")
    if priority not in (PRIORITY_URGENT, PRIORITY_IMPORTANT, PRIORITY_SUGGESTED):
        raise ValueError(f"Priorité invalide: {priority}")
    return {
        "agent": str(agent),
        "category": category,
        "target_elements": list(target_elements or []),
        "params": dict(params or {}),
        "expected_effect": str(expected_effect),
        "expected_pressure_gain": float(expected_pressure_gain),
        "expected_velocity_gain": float(expected_velocity_gain),
        "cost_level": int(cost_level),
        "priority": int(priority),
    }


def validate_proposal(proposal):
    """Valide une proposition. Retourne (is_valid, errors)."""
    errors = []
    if not isinstance(proposal, dict):
        return False, ["La proposition doit être un dict"]
    for key in ("agent", "category", "expected_effect"):
        if key not in proposal:
            errors.append(f"Champ manquant: {key}")
    cat = proposal.get("category", "")
    if cat not in ALL_CATEGORIES:
        errors.append(f"Catégorie inconnue: {cat}")
    targets = proposal.get("target_elements", [])
    if not isinstance(targets, list):
        errors.append("target_elements doit être une liste")
    gain_p = proposal.get("expected_pressure_gain", 0)
    gain_v = proposal.get("expected_velocity_gain", 0)
    if not isinstance(gain_p, (int, float)):
        errors.append("expected_pressure_gain doit être un nombre")
    if not isinstance(gain_v, (int, float)):
        errors.append("expected_velocity_gain doit être un nombre")
    return len(errors) == 0, errors


def proposals_conflict(p1, p2):
    """Vérifie si deux propositions sont en conflit sur le même élément."""
    cat_pair = frozenset({p1["category"], p2["category"]})
    if cat_pair not in CATEGORY_CONFLICTS:
        return False
    shared = set(p1.get("target_elements", [])) & set(p2.get("target_elements", []))
    return len(shared) > 0


def total_gain(proposal):
    """Gain combiné pression + vitesse d'une proposition."""
    return float(proposal.get("expected_pressure_gain", 0)) + 0.5 * float(
        proposal.get("expected_velocity_gain", 0)
    )


def proposals_share_elements(p1, p2):
    """Vérifie si deux propositions ciblent des éléments communs."""
    return bool(
        set(p1.get("target_elements", [])) & set(p2.get("target_elements", []))
    )


def compatibility_score(proposals):
    """Score de compatibilité d'un ensemble de propositions (0-1). 1 = parfaitement compatibles."""
    if len(proposals) <= 1:
        return 1.0
    conflicts = 0
    pairs = 0
    for i in range(len(proposals)):
        for j in range(i + 1, len(proposals)):
            pairs += 1
            if proposals_conflict(proposals[i], proposals[j]):
                conflicts += 1
    return 1.0 - (conflicts / max(pairs, 1))


def deduplicate(proposals):
    """Supprime les propositions dupliquées (même catégorie + mêmes éléments)."""
    seen = set()
    unique = []
    for p in proposals:
        key = (p["category"], tuple(sorted(p.get("target_elements", []))))
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def filter_by_agent(proposals, agent_name):
    """Filtre les propositions d'un agent donné."""
    return [p for p in proposals if p.get("agent") == agent_name]


def filter_by_category_group(proposals, categories):
    """Filtre les propositions appartenant à un groupe de catégories."""
    return [p for p in proposals if p.get("category") in categories]


def sort_by_gain(proposals, reverse=True):
    """Trie les propositions par gain combiné décroissant."""
    return sorted(proposals, key=total_gain, reverse=reverse)


def to_summary(proposals):
    """Résumé textuel d'un ensemble de propositions pour le coordinateur."""
    lines = []
    for i, p in enumerate(proposals, 1):
        targets = ", ".join(p.get("target_elements", [])[:3])
        if len(p.get("target_elements", [])) > 3:
            targets += "..."
        lines.append(
            f"  {i}. [{p['agent']}] {p['category']} sur {targets or 'global'} "
            f"-> {p['expected_effect']} "
            f"(gain: +{p.get('expected_pressure_gain', 0):.1f}P/+{p.get('expected_velocity_gain', 0):.1f}V, "
            f"coût: {p.get('cost_level', '?')})"
        )
    return "\n".join(lines)

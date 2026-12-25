"""
Inventaire des composants EPANET avec liste standard complète.

Ce module permet de recenser tous les organes d'un réseau EPANET,
en affichant même ceux qui sont absents (compteur = 0).
"""

# Inventaire standard des organes EPANET (comme métadonnées)
EPANET_STANDARD_COMPONENTS = {
    "nodes": {
        "junctions": {
            "label": "Jonctions",
            "description": "Points de consommation ou connexion",
            "epanet_section": "[JUNCTIONS]",
        },
        "reservoirs": {
            "label": "Bâches",
            "description": "Points d'alimentation à niveau constant",
            "epanet_section": "[RESERVOIRS]",
        },
        "tanks": {
            "label": "Réservoirs/Châteaux d'eau",
            "description": "Réservoirs avec variation de niveau",
            "epanet_section": "[TANKS]",
        },
    },
    "links": {
        "pipes": {
            "label": "Tuyaux/Conduites",
            "description": "Canalisations de transport",
            "epanet_section": "[PIPES]",
        },
        "pumps": {
            "label": "Pompes",
            "description": "Stations de pompage",
            "epanet_section": "[PUMPS]",
        },
        "valves": {
            "label": "Vannes",
            "description": "Organes de régulation",
            "epanet_section": "[VALVES]",
            "subtypes": {
                "PRV": "Vanne réductrice de pression",
                "PSV": "Vanne sustaining de pression",
                "PBV": "Vanne de rupture de pression",
                "FCV": "Vanne de contrôle de débit",
                "TCV": "Vanne de contrôle de turbine",
                "PCV": "Vanne de contrôle de pression",
                "GPV": "Vanne à caractéristique générale",
            },
        },
    },
    "controls": {
        "controls": {
            "label": "Contrôles",
            "description": "Règles de contrôle simples",
            "epanet_section": "[CONTROLS]",
        },
        "rules": {
            "label": "Règles",
            "description": "Règles de contrôle avancées",
            "epanet_section": "[RULES]",
        },
    },
    "patterns": {
        "patterns": {
            "label": "Profils de demande",
            "description": "Variations temporelles de consommation",
            "epanet_section": "[PATTERNS]",
        },
        "curves": {
            "label": "Courbes",
            "description": "Courbes de pompe, perte de charge, etc.",
            "epanet_section": "[CURVES]",
        },
    },
    "quality": {
        "sources": {
            "label": "Sources de qualité",
            "description": "Points d'injection de qualité",
            "epanet_section": "[SOURCES]",
        },
    },
}


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _safe_ids(wn, method_name):
    method = getattr(wn, method_name, None)
    if method is None:
        return []
    try:
        return as_list(method())
    except Exception:
        return []


def collect_components(wn):
    """Collecte les composants du réseau EPANET."""
    node_groups = {
        "all": _safe_ids(wn, "getNodeNameID"),
        "junctions": _safe_ids(wn, "getNodeJunctionNameID"),
        "reservoirs": _safe_ids(wn, "getNodeReservoirNameID"),
        "tanks": _safe_ids(wn, "getNodeTankNameID"),
    }
    link_groups = {
        "all": _safe_ids(wn, "getLinkNameID"),
        "pipes": _safe_ids(wn, "getLinkPipeNameID"),
        "pumps": _safe_ids(wn, "getLinkPumpNameID"),
        "valves": _safe_ids(wn, "getLinkValveNameID"),
    }
    return {"nodes": node_groups, "links": link_groups}


def collect_components_full(wn):
    """
    Collecte tous les composants EPANET avec l'inventaire standard complet.
    Affiche même les organes absents (compteur = 0).
    
    Returns:
        Dictionnaire complet avec tous les types d'organes EPANET
    """
    # Composants de base détectés
    basic = collect_components(wn)
    
    # Construire l'inventaire complet
    inventory = {
        "nodes": {},
        "links": {},
        "controls": {},
        "patterns": {},
        "quality": {},
    }
    
    # Nœuds
    for comp_type, comp_info in EPANET_STANDARD_COMPONENTS["nodes"].items():
        count = len(basic["nodes"].get(comp_type, []))
        inventory["nodes"][comp_type] = {
            "label": comp_info["label"],
            "description": comp_info["description"],
            "count": count,
            "ids": basic["nodes"].get(comp_type, []),
            "epanet_section": comp_info["epanet_section"],
        }
    
    # Total nœuds
    inventory["nodes"]["total"] = {
        "label": "Total Nœuds",
        "count": len(basic["nodes"].get("all", [])),
    }
    
    # Liens
    for comp_type, comp_info in EPANET_STANDARD_COMPONENTS["links"].items():
        count = len(basic["links"].get(comp_type, []))
        inventory["links"][comp_type] = {
            "label": comp_info["label"],
            "description": comp_info["description"],
            "count": count,
            "ids": basic["links"].get(comp_type, []),
            "epanet_section": comp_info["epanet_section"],
        }
    
    # Total liens
    inventory["links"]["total"] = {
        "label": "Total Liens",
        "count": len(basic["links"].get("all", [])),
    }
    
    # Contrôles (non détectables directement via API epanet-python)
    for comp_type, comp_info in EPANET_STANDARD_COMPONENTS["controls"].items():
        inventory["controls"][comp_type] = {
            "label": comp_info["label"],
            "description": comp_info["description"],
            "count": 0,  # Non détectable directement
            "epanet_section": comp_info["epanet_section"],
        }
    
    # Patterns et courbes (non détectables directement)
    for comp_type, comp_info in EPANET_STANDARD_COMPONENTS["patterns"].items():
        inventory["patterns"][comp_type] = {
            "label": comp_info["label"],
            "description": comp_info["description"],
            "count": 0,  # À extraire du fichier INP
            "epanet_section": comp_info["epanet_section"],
        }
    
    # Qualité
    for comp_type, comp_info in EPANET_STANDARD_COMPONENTS["quality"].items():
        inventory["quality"][comp_type] = {
            "label": comp_info["label"],
            "description": comp_info["description"],
            "count": 0,
            "epanet_section": comp_info["epanet_section"],
        }
    
    return inventory


def format_inventory_summary(inventory):
    """
    Formate l'inventaire pour affichage dans les rapports.
    
    Args:
        inventory: Dictionnaire d'inventaire complet
    
    Returns:
        Liste de lignes formatées
    """
    lines = [
        "=" * 60,
        "INVENTAIRE DU RÉSEAU EPANET",
        "=" * 60,
        "",
        "NŒUDS:",
    ]
    
    for comp_type, data in inventory.get("nodes", {}).items():
        if comp_type == "total":
            continue
        lines.append(f"  - {data['label']}: {data['count']}")
    
    lines.append(f"  - Total: {inventory['nodes']['total']['count']}")
    lines.append("")
    lines.append("LIENS:")
    
    for comp_type, data in inventory.get("links", {}).items():
        if comp_type == "total":
            continue
        lines.append(f"  - {data['label']}: {data['count']}")
    
    lines.append(f"  - Total: {inventory['links']['total']['count']}")
    lines.append("")
    lines.append("AUTRES ORGANES:")
    
    for category in ["controls", "patterns", "quality"]:
        for comp_type, data in inventory.get(category, {}).items():
            lines.append(f"  - {data['label']}: {data['count']}")
    
    lines.append("")
    lines.append("=" * 60)
    
    return lines


def resolve_ids(wn, pump_id, node_id):
    components = collect_components(wn)
    pump_ids = components["links"]["pumps"]
    node_ids = components["nodes"]["all"]
    junction_ids = components["nodes"]["junctions"]

    if not node_ids:
        raise ValueError("Le réseau ne contient aucun nœud.")

    if pump_ids and pump_id is None:
        pump_id = pump_ids[0]
    if node_id is None:
        node_id = junction_ids[0] if junction_ids else node_ids[0]

    if pump_id is not None and pump_id not in pump_ids:
        raise ValueError(f"Pompe invalide: {pump_id}. Disponibles: {pump_ids}")
    if node_id not in node_ids:
        raise ValueError(f"Nœud invalide: {node_id}. Disponibles: {node_ids}")

    return pump_id, node_id, pump_ids, node_ids, components


def list_elements_lines(components):
    return [
        "Liens EPANET détectés :",
        f"  - Tous       : {', '.join(components['links']['all']) or 'Aucun'}",
        f"  - Conduites  : {', '.join(components['links']['pipes']) or 'Aucun'}",
        f"  - Pompes     : {', '.join(components['links']['pumps']) or 'Aucun'}",
        f"  - Vannes     : {', '.join(components['links']['valves']) or 'Aucun'}",
        "Nœuds EPANET détectés :",
        f"  - Tous       : {', '.join(components['nodes']['all']) or 'Aucun'}",
        f"  - Jonctions  : {', '.join(components['nodes']['junctions']) or 'Aucun'}",
        f"  - Bâches     : {', '.join(components['nodes']['reservoirs']) or 'Aucun'}",
        f"  - Réservoirs : {', '.join(components['nodes']['tanks']) or 'Aucun'}",
    ]


def demand_junction_ids(wn, min_base_demand=1e-9):
    junctions = set(as_list(wn.getNodeJunctionNameID()))
    node_ids = as_list(wn.getNodeNameID())
    base_demands = wn.getNodeBaseDemands()
    demand_vector = []
    if isinstance(base_demands, dict) and base_demands:
        first_key = next(iter(base_demands.keys()))
        demand_vector = list(base_demands[first_key])

    out = []
    for idx, node_id in enumerate(node_ids):
        if node_id not in junctions:
            continue
        demand = float(demand_vector[idx]) if idx < len(demand_vector) else 0.0
        if demand > float(min_base_demand):
            out.append(node_id)
    return out


def sans_pompage(assets) -> bool:
    """Vrai si l'inventaire dit qu'aucune pompe n'est à conduire ; un inventaire absent ne prouve rien (ADR 0026)."""
    assets = assets or {}
    return 'pump_count' in assets and not int(assets.get('pump_count') or 0) and not assets.get('has_external_pumping')


def sans_vanne_de_regulation(assets) -> bool:
    """Vrai si l'inventaire dit que le modèle n'a aucune vanne de régulation."""
    assets = assets or {}
    return 'valve_count' in assets and not int(assets.get('valve_count') or 0)


def asset_summary(wn):
    link_types = [str(t).upper() for t in as_list(wn.getLinkType())]
    pump_count = sum(1 for t in link_types if t == "PUMP")
    valve_types = {"PRV", "PSV", "PBV", "FCV", "TCV", "PCV", "GPV"}
    valve_count = sum(1 for t in link_types if t in valve_types)
    return {
        "has_pump": pump_count > 0,
        "pump_count": pump_count,
        "valve_count": valve_count,
        "has_prv": "PRV" in link_types,
        "has_psv": "PSV" in link_types,
        "has_pcv": "PCV" in link_types,
        "has_tcv": "TCV" in link_types,
        "has_fcv": "FCV" in link_types,
    }

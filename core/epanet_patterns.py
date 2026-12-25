"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-23
Objet : Profils de demande et scénarios proposés dans l'atelier. Seuls les scénarios réellement
        traduits dans le modèle EPANET (facteur de demande) sont proposés.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Any
import re


# Profils par défaut si le fichier INP n'en contient pas
# Les profils = patterns de demande horaires
DEFAULT_PATTERNS = {
    "CONSTANT": {
        "description": "Demande constante sur 24 h",
        "multipliers": [1.0] * 24,
        "category": "reference",
    },
    "DOMESTIQUE": {
        "description": "Profil domestique typique avec pics matin/soir",
        "multipliers": [
            0.6, 0.5, 0.4, 0.4, 0.5, 0.7,  # 0h-5h (nuit)
            1.2, 1.5, 1.4, 1.1, 1.0, 1.0,  # 6h-11h (matin)
            1.1, 1.2, 1.1, 1.0, 1.1, 1.3,  # 12h-17h (après-midi)
            1.5, 1.4, 1.2, 1.0, 0.8, 0.7,  # 18h-23h (soir)
        ],
        "category": "domestique",
    },
    "INDUSTRIEL": {
        "description": "Profil industriel - consommation continue",
        "multipliers": [
            0.9, 0.9, 0.9, 0.9, 0.9, 0.9,  # 0h-5h
            1.0, 1.1, 1.1, 1.1, 1.1, 1.0,  # 6h-11h
            1.0, 1.0, 1.0, 1.0, 1.0, 1.0,  # 12h-17h
            0.9, 0.8, 0.8, 0.9, 0.9, 0.9,  # 18h-23h
        ],
        "category": "industriel",
    },
    "COMMERCIAL": {
        "description": "Profil commercial - bureaux et magasins",
        "multipliers": [
            0.2, 0.1, 0.1, 0.1, 0.1, 0.2,  # 0h-5h (fermé)
            0.4, 0.8, 1.0, 1.1, 1.1, 1.0,  # 6h-11h (ouverture)
            1.1, 1.2, 1.1, 1.0, 1.0, 0.9,  # 12h-17h
            0.8, 0.6, 0.4, 0.3, 0.2, 0.2,  # 18h-23h (fermeture)
        ],
        "category": "tertiaire",
    },
}

# Pas encore traduits dans EPANET : arrêt de pompe, baisse du plan d'eau, débit d'incendie ajouté en un
# point. Un simple facteur de demande global ne les représente pas ; ils ne sont donc pas proposés.
SCENARIOS_NON_MODELISES = {"PANNE_POMPE", "SECHERESSE", "INCENDIE"}

PROFIL_MODELE = "MODELE"

# Scénarios par défaut
# Les scénarios = conditions de fonctionnement
DEFAULT_SCENARIOS = {
    "NORMAL": {
        "description": "Conditions normales de référence",
        "demand_factor": 1.0,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.3,
        "velocity_max": 2.0,
        "duration_hours": 24,
        "category": "reference",
    },
    "JOUR": {
        "description": "Fonctionnement de jour - demande active",
        "demand_factor": 1.1,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.3,
        "velocity_max": 2.0,
        "duration_hours": 16,
        "category": "routine",
    },
    "NUIT": {
        "description": "Fonctionnement nocturne - demande minimale",
        "demand_factor": 0.5,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.2,
        "velocity_max": 1.5,
        "duration_hours": 8,
        "category": "routine",
    },
    "POINTE": {
        "description": "Heures de pointe - demande maximale",
        "demand_factor": 1.5,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.5,
        "velocity_max": 2.5,
        "duration_hours": 4,
        "category": "extreme",
    },
    "INCENDIE": {
        "description": "Débit incendie - test pression minimale",
        "demand_factor": 2.0,
        "pressure_min": 15.0,
        "pressure_max": 70.0,
        "velocity_min": 0.5,
        "velocity_max": 3.0,
        "duration_hours": 2,
        "category": "urgence",
    },
    "PANNE_POMPE": {
        "description": "Arrêt pompe principale - test redondance",
        "demand_factor": 1.0,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.3,
        "velocity_max": 2.0,
        "duration_hours": 4,
        "category": "urgence",
    },
    "ETE": {
        "label": "Été",
        "description": "Période estivale - consommation élevée",
        "demand_factor": 1.4,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.4,
        "velocity_max": 2.2,
        "duration_hours": 24,
        "category": "saisonnier",
    },
    "HIVER": {
        "description": "Période hivernale - consommation réduite",
        "demand_factor": 0.9,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.3,
        "velocity_max": 1.8,
        "duration_hours": 24,
        "category": "saisonnier",
    },
    "FUTUR_10ANS": {
        "label": "Dans 10 ans",
        "description": "Demande projetée +10 ans",
        "demand_factor": 1.2,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.3,
        "velocity_max": 2.0,
        "duration_hours": 24,
        "category": "planification",
    },
    "SECHERESSE": {
        "description": "Baisse niveau source/réservoir",
        "demand_factor": 0.8,
        "pressure_min": 20.0,
        "pressure_max": 70.0,
        "velocity_min": 0.2,
        "velocity_max": 1.5,
        "duration_hours": 24,
        "category": "saisonnier",
    },
}

# Variations temporelles disponibles
TIME_VARIATIONS = {
    "24h": {"label": "24 heures", "hours": 24, "default": True},
    "48h": {"label": "48 heures", "hours": 48, "default": False},
    "72h": {"label": "72 heures (3 jours)", "hours": 72, "default": False},
    "168h": {"label": "1 semaine (168h)", "hours": 168, "default": False},
}


def extract_patterns_from_inp(inp_path: str) -> Dict[str, Dict[str, Any]]:
    """
    Extrait les patterns (profils de demande) depuis un fichier INP EPANET.
    
    Args:
        inp_path: Chemin vers le fichier .inp
    
    Returns:
        Dictionnaire des patterns avec leurs multiplicateurs
    """
    patterns = {}
    
    if not inp_path or not str(inp_path).strip():
        return patterns
    
    inp_file = Path(inp_path)
    
    if not inp_file.exists() or not inp_file.is_file():
        return patterns
    
    content = inp_file.read_text(encoding="utf-8", errors="ignore")
    
    # Trouver la section [PATTERNS]
    pattern_match = re.search(
        r'\[PATTERNS\](.*?)(?=\[|$)', 
        content, 
        re.DOTALL | re.IGNORECASE
    )
    
    if not pattern_match:
        return patterns
    
    pattern_section = pattern_match.group(1)
    
    # Parser les lignes de pattern
    # Format: PatternID Multiplier (peut être multiligne)
    # EPANET format: chaque ligne peut avoir un pattern_id et plusieurs multiplicateurs
    # Les lignes suivantes avec le même pattern_id continuent les multiplicateurs
    
    pattern_multipliers = {}  # {pattern_id: [mult1, mult2, ...]}
    
    for line in pattern_section.split('\n'):
        line = line.strip()
        
        # Ignorer commentaires et lignes vides
        if not line or line.startswith(';') or line.startswith('#'):
            continue
        
        parts = line.split()
        
        if len(parts) >= 2:
            pattern_id = parts[0]
            
            # Extraire les multiplicateurs de cette ligne
            for val in parts[1:]:
                try:
                    mult = float(val)
                    if pattern_id not in pattern_multipliers:
                        pattern_multipliers[pattern_id] = []
                    pattern_multipliers[pattern_id].append(mult)
                except ValueError:
                    continue
    
    # Construire le dictionnaire des patterns
    for pattern_id, mults in pattern_multipliers.items():
        if mults:
            # Créer un label plus descriptif
            label = f"INP: {pattern_id}"
            description = f"Pattern '{pattern_id}' extrait du fichier INP ({len(mults)} valeurs)"
            
            patterns[f"INP_{pattern_id}"] = {
                "original_id": pattern_id,
                "description": description,
                "multipliers": mults,
                "category": "extrait",
                "source": "inp_file",
            }
    
    return patterns


def get_available_patterns(inp_path: str) -> Dict[str, Dict[str, Any]]:
    """
    Retourne les patterns disponibles: ceux du fichier INP + les défauts.
    
    Args:
        inp_path: Chemin vers le fichier .inp
    
    Returns:
        Dictionnaire combiné des patterns
    """
    # Commencer par les patterns par défaut
    patterns = dict(DEFAULT_PATTERNS)
    
    # Extraire les patterns du fichier INP
    inp_patterns = extract_patterns_from_inp(inp_path)
    
    # Les patterns extraits écrasent les défauts si même ID
    for pattern_id, pattern_data in inp_patterns.items():
        patterns[pattern_id] = pattern_data
    
    return patterns


def get_available_scenarios() -> Dict[str, Dict[str, Any]]:
    """
    Retourne les scénarios disponibles.
    
    Returns:
        Dictionnaire des scénarios
    """
    return {k: v for k, v in DEFAULT_SCENARIOS.items() if k not in SCENARIOS_NON_MODELISES}


class ScenarioInconnu(ValueError):
    """Le scénario demandé n'est pas au catalogue."""


def lire_scenario(valeur) -> str:
    """Scénario demandé, tel quel s'il est au catalogue. Son nom sert à nommer des fichiers : tout autre texte est refusé."""
    nom = str(valeur or "NORMAL").strip()
    if nom.upper() not in DEFAULT_SCENARIOS:
        raise ScenarioInconnu("Scénario inconnu : choisissez l'un de ceux que propose l'atelier.")
    return nom


def facteur_demande(scenario: Optional[str]) -> float:
    """Facteur appliqué à toutes les demandes pour ce scénario ; 1 s'il est inconnu."""
    return float(DEFAULT_SCENARIOS.get(str(scenario or "").strip().upper(), {}).get("demand_factor", 1.0))


def profil_type(identifiant: Optional[str]) -> Optional[List[float]]:
    """24 facteurs d'un profil type, ramenés à une moyenne de 1 ; None pour garder les profils du modèle.

    Dans EPANET la demande de base est la demande moyenne : un profil de moyenne différente de 1
    changerait le volume journalier, et non sa seule répartition dans la journée.
    """
    profil = DEFAULT_PATTERNS.get(str(identifiant or "").strip().upper())
    if not profil:
        return None
    moyenne = sum(profil["multipliers"]) / len(profil["multipliers"])
    return [m / moyenne for m in profil["multipliers"]]


def get_time_variations() -> Dict[str, Dict[str, Any]]:
    """
    Retourne les variations temporelles disponibles.
    
    Returns:
        Dictionnaire des variations temporelles
    """
    return dict(TIME_VARIATIONS)


def get_default_time_variation() -> str:
    """
    Retourne la variation temporelle par défaut.
    
    Returns:
        ID de la variation par défaut
    """
    for var_id, var_data in TIME_VARIATIONS.items():
        if var_data.get("default", False):
            return var_id
    return "24h"


def build_simulation_metadata(
    pattern_id: str,
    scenario_id: str,
    time_variation: str,
    inp_path: str,
) -> Dict[str, Any]:
    """
    Construit les métadonnées de simulation pour les rapports.
    
    Args:
        pattern_id: ID du profil de demande
        scenario_id: ID du scénario
        time_variation: ID de la variation temporelle
        inp_path: Chemin du fichier INP
    
    Returns:
        Métadonnées complètes pour le rapport
    """
    patterns = get_available_patterns(inp_path)
    scenarios = DEFAULT_SCENARIOS
    variations = get_time_variations()
    
    pattern_info = patterns.get(pattern_id, DEFAULT_PATTERNS["CONSTANT"])
    scenario_info = scenarios.get(scenario_id, DEFAULT_SCENARIOS["NORMAL"])
    variation_info = variations.get(time_variation, TIME_VARIATIONS["24h"])
    
    return {
        "pattern": {
            "id": pattern_id,
            "description": pattern_info.get("description", "N/A"),
            "category": pattern_info.get("category", "inconnu"),
            "source": pattern_info.get("source", "defaut"),
            "multipliers_count": len(pattern_info.get("multipliers", [])),
        },
        "scenario": {
            "id": scenario_id,
            "description": scenario_info.get("description", "N/A"),
            "category": scenario_info.get("category", "inconnu"),
            "demand_factor": scenario_info.get("demand_factor", 1.0),
        },
        "time_variation": {
            "id": time_variation,
            "label": variation_info.get("label", "24 heures"),
            "hours": variation_info.get("hours", 24),
        },
        "constraints": {
            "pressure_min": scenario_info.get("pressure_min", 20.0),
            "pressure_max": scenario_info.get("pressure_max", 70.0),
        },
        "warnings": _build_metadata_warnings(pattern_info, scenario_info, variation_info),
    }


def _build_metadata_warnings(
    pattern_info: Dict[str, Any],
    scenario_info: Dict[str, Any],
    variation_info: Dict[str, Any],
) -> List[str]:
    """
    Génère les avertissements pour les contraintes de simulation.
    """
    warnings = []
    
    # Vérifier cohérence pattern/scénario
    if pattern_info.get("category") == "extrait" and scenario_info.get("category") == "planification":
        warnings.append("Pattern extrait utilisé avec scénario de planification - vérifier la cohérence temporelle")
    
    # Vérifier durée vs pattern
    pattern_hours = len(pattern_info.get("multipliers", []))
    sim_hours = variation_info.get("hours", 24)
    if pattern_hours < sim_hours:
        warnings.append(f"Pattern défini sur {pattern_hours}h mais simulation sur {sim_hours}h - le pattern sera répété")
    
    # Vérifier scénario extrême
    if scenario_info.get("category") == "urgence":
        warnings.append("Scénario d'urgence activé - les résultats doivent être interprétés avec précaution")
    
    # Vérifier saisonnalité
    if scenario_info.get("category") == "saisonnier":
        warnings.append("Scénario saisonnier - les conditions météo/ressource doivent être prises en compte")
    
    return warnings


def format_metadata_for_report(metadata: Dict[str, Any]) -> str:
    """
    Formate les métadonnées pour inclusion dans un rapport texte.
    
    Args:
        metadata: Métadonnées de simulation
    
    Returns:
        Texte formaté
    """
    lines = [
        "=" * 60,
        "MÉTADONNÉES DE SIMULATION",
        "=" * 60,
        "",
        f"Profil de demande: {metadata['pattern']['id']}",
        f"  - Description: {metadata['pattern']['description']}",
        f"  - Catégorie: {metadata['pattern']['category']}",
        f"  - Source: {metadata['pattern']['source']}",
        "",
        f"Scénario: {metadata['scenario']['id']}",
        f"  - Description: {metadata['scenario']['description']}",
        f"  - Facteur de demande: {metadata['scenario']['demand_factor']:.2f}",
        f"  - Catégorie: {metadata['scenario']['category']}",
        "",
        f"Variation temporelle: {metadata['time_variation']['label']}",
        f"  - Durée: {metadata['time_variation']['hours']} heures",
        "",
        f"Contraintes:",
        f"  - Pression minimale: {metadata['constraints']['pressure_min']:.1f} m",
        f"  - Pression maximale: {metadata['constraints']['pressure_max']:.1f} m",
    ]
    
    if metadata.get("warnings"):
        lines.append("")
        lines.append("AVERTISSEMENTS:")
        for warning in metadata["warnings"]:
            lines.append(f"  ⚠ {warning}")
    
    lines.append("")
    lines.append("=" * 60)
    
    return "\n".join(lines)

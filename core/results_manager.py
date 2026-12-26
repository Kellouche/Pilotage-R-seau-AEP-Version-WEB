"""
Module de gestion des résultats de simulation avec support de fichiers split.

results_core.json    - Résultats principaux (KPIs, summary, metadata)
results_export.json - Données d'export (séries temporelles pour CSV/PNG)
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

RESULTS_CORE_FILE = "results_core.json"
RESULTS_EXPORT_FILE = "results_export.json"
TAILLE_DEBUT = 65536   # octets lus pour le résumé d'un projet

EXPORT_KEYS = {
    "pressures",
    "velocities", 
    "pressure_node_ids",
    "velocity_link_ids",
    "time_hours",
    "node_pressure_ts",
    "link_velocity_ts",
    "node_pressure_stats",
    "link_velocity_stats",
    "node_velocity_stats",
    "node_distances_km",
    "node_avg_velocity",
}


class ResultsManagerError(Exception):
    """Exception pentru les erreurs de gestion des résultats."""
    pass


class ResultsNotFoundError(ResultsManagerError):
    """Fichier de résultats non trouvé."""
    pass


class ResultsFormatError(ResultsManagerError):
    """Format de fichier de résultats invalide."""
    pass


def en_json(contenu: Dict[str, Any]) -> str:
    """Texte d'un fichier de résultats, sans mise en forme : 40 % plus court et trois fois plus rapide à écrire (SC2026-Base)."""
    return json.dumps(contenu, ensure_ascii=False, separators=(",", ":"))


def split_results(full_results: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Divise les résultats en deux parties: core et export.
    
    Args:
        full_results: Résultats complets
        
    Returns:
        Tuple (results_core, results_export)
    """
    export_data = {"simulation": {}}
    
    sim = full_results.get("simulation", {})
    for key in EXPORT_KEYS:
        if key in sim:
            export_data["simulation"][key] = sim[key]
    
    core_results = dict(full_results)
    core_results["simulation"] = {
        k: v for k, v in sim.items() 
        if k not in EXPORT_KEYS
    }
    
    return core_results, export_data


def write_split_results(
    project_path: Path,
    results: Dict[str, Any],
    write_export: bool = True
) -> Tuple[Optional[Path], Optional[Path]]:
    """
    Écrit les résultats split dans les fichiers appropriés.

    L'écriture passe par un fichier temporaire renommé atomiquement : un lecteur
    concurrent ne voit jamais un JSON partiel.

    Args:
        project_path: Chemin du projet
        results: Résultats à écrire
        write_export: Écrire aussi results_export.json

    Returns:
        Tuple (core_path, export_path)
    """
    core_path = project_path / RESULTS_CORE_FILE
    export_path = project_path / RESULTS_EXPORT_FILE if write_export else None

    core_results, export_results = split_results(results)

    def _ecrire_atomique(chemin: Path, contenu: Dict[str, Any]) -> None:
        temporaire = chemin.with_name(chemin.name + '.tmp')
        temporaire.write_text(en_json(contenu), encoding="utf-8")
        # Windows : le renommage peut échouer tant qu'un lecteur garde le fichier ouvert.
        for tentative in range(5):
            try:
                os.replace(temporaire, chemin)
                return
            except PermissionError:
                if tentative == 4:
                    raise
                time.sleep(0.2 * (tentative + 1))

    _ecrire_atomique(core_path, core_results)
    logger.info(f"Écrit: {core_path}")

    if write_export and export_path and export_results.get("simulation"):
        _ecrire_atomique(export_path, export_results)
        logger.info(f"Écrit: {export_path}")
    elif write_export and not export_results.get("simulation"):
        logger.warning("Aucune donnée d'export à écrire")

    return core_path, export_path


def load_results_core(project_path: Path) -> Dict[str, Any]:
    """
    Charge les résultats principaux (results_core.json).
    
    Args:
        project_path: Chemin du projet
        
    Returns:
        Résultats principaux
        
    Raises:
        ResultsNotFoundError: Fichier non trouvé
        ResultsFormatError: Format invalide
    """
    core_path = project_path / RESULTS_CORE_FILE
    
    if not core_path.exists():
        legacy_path = project_path / "results.json"
        if legacy_path.exists():
            logger.warning(f"Legacy file found: {legacy_path}, using it")
            with legacy_path.open("r", encoding="utf-8") as f:
                return json.load(f)
        raise ResultsNotFoundError(f"Fichier non trouvé: {core_path}")
    
    try:
        with core_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        
        if not isinstance(data, dict):
            raise ResultsFormatError(f"Format invalide: attendu dict, obtenu {type(data)}")
        
        if "summary" not in data and "project_info" not in data:
            raise ResultsFormatError("Fichier de résultats invalide : il manque « summary » ou « project_info »")
        
        logger.info(f"Chargé: {core_path}")
        return data
        
    except json.JSONDecodeError as e:
        raise ResultsFormatError(f"JSON invalide dans {core_path}: {e}") from e


def resume_du_debut(texte: str) -> Dict[str, Any] | None:
    """« project_info » et « summary » lus au début d'un fichier de résultats, sans lire la suite.

    Ils sont écrits en tête d'un fichier de plusieurs dizaines de Mo. None si le début ne suffit pas :
    l'appelant lit alors le fichier entier.
    """
    decodeur, blancs, trouve = json.JSONDecoder(), " \t\r\n", {}

    def passer(i: int, attendu: str) -> int:
        while texte[i] in blancs:
            i += 1
        if texte[i] != attendu:
            raise ValueError(attendu)
        i += 1
        while texte[i] in blancs:
            i += 1
        return i

    try:
        i = passer(0, "{")
        while True:
            cle, i = decodeur.raw_decode(texte, i)
            valeur, i = decodeur.raw_decode(texte, passer(i, ":"))
            if cle in ("project_info", "summary"):
                trouve[cle] = valeur
                if len(trouve) == 2:
                    return trouve
            i = passer(i, ",")
    except (ValueError, IndexError):
        return None


def load_results_summary(project_path: Path) -> Dict[str, Any]:
    """« project_info » et « summary » d'un projet, pour les listes ; mêmes erreurs que load_results."""
    fichier = next((f for f in (project_path / RESULTS_CORE_FILE, project_path / "results.json") if f.exists()), None)
    if fichier:
        with fichier.open("rb") as f:
            resume = resume_du_debut(f.read(TAILLE_DEBUT).decode("utf-8", errors="ignore"))
        if resume:
            return resume
    return load_results(project_path, load_export=False)


def load_results_export(project_path: Path) -> Dict[str, Any]:
    """
    Charge les données d'export (results_export.json).
    
    Args:
        project_path: Chemin du projet
        
    Returns:
        Données d'export (simulation section)
        
    Raises:
        ResultsNotFoundError: Fichier non trouvé
        ResultsFormatError: Format invalide
    """
    export_path = project_path / RESULTS_EXPORT_FILE
    
    if not export_path.exists():
        logger.warning(f"Fichier export non trouvé: {export_path}")
        return {"simulation": {}}
    
    try:
        with export_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        
        if not isinstance(data, dict):
            raise ResultsFormatError(f"Format invalide: attendu dict, obtenu {type(data)}")
        
        logger.info(f"Chargé: {export_path}")
        return data
        
    except json.JSONDecodeError as e:
        raise ResultsFormatError(f"JSON invalide dans {export_path}: {e}") from e


def load_results(
    project_path: Path,
    load_export: bool = False
) -> Dict[str, Any]:
    """
    Charge les résultats, avec chargement optionnel des données d'export.
    
    Args:
        project_path: Chemin du projet
        load_export: Charger aussi les données d'export (pour CSV/PNG)
        
    Returns:
        Résultats combinés
    """
    core = load_results_core(project_path)
    
    if load_export:
        export = load_results_export(project_path)
        sim_core = core.get("simulation", {})
        sim_export = export.get("simulation", {})
        
        core["simulation"] = {**sim_core, **sim_export}
        logger.info("Données export fusionnées")
    
    return core


def migrate_legacy_results(project_path: Path) -> bool:
    """
    Migre un ancien results.json vers les fichiers split.
    
    Args:
        project_path: Chemin du projet
        
    Returns:
        True si migration réussie
    """
    legacy_path = project_path / "results.json"
    core_path = project_path / RESULTS_CORE_FILE
    export_path = project_path / RESULTS_EXPORT_FILE
    
    if core_path.exists():
        logger.info("Migration non nécessaire: core existe déjà")
        return False
    
    if not legacy_path.exists():
        raise ResultsNotFoundError(f"Aucun fichier à migrer: {legacy_path}")
    
    logger.info(f"Migration: {legacy_path} -> {core_path} + {export_path}")
    
    with legacy_path.open("r", encoding="utf-8") as f:
        full_results = json.load(f)
    
    core_results, export_results = split_results(full_results)
    
    with core_path.open("w", encoding="utf-8") as f:
        json.dump(core_results, f, ensure_ascii=False, indent=2)
    
    if export_results.get("simulation"):
        with export_path.open("w", encoding="utf-8") as f:
            json.dump(export_results, f, ensure_ascii=False, indent=2)
    
    logger.info("Migration terminée")
    return True


def get_results_info(project_path: Path) -> Dict[str, Any]:
    """
    Récupère les infos de base sans charger les données complètes.
    
    Args:
        project_path: Chemin du projet
        
    Returns:
        Infos (project_info, summary)
    """
    try:
        core = load_results_core(project_path)
        return {
            "project_info": core.get("project_info", {}),
            "summary": core.get("summary", {}),
            "has_export": (project_path / RESULTS_EXPORT_FILE).exists()
        }
    except ResultsNotFoundError:
        return {"has_export": False}
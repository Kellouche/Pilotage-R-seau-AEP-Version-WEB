"""
Wrapper SaaS pour la gestion des résultats avec ArtifactStore — Phase 1.2.

Ce module fournit une interface compatible avec results_manager.py mais utilise
ArtifactStore au lieu du système de fichiers local pour stocker les résultats
de simulation (results_core.json, results_export.json).

Conforme à la Roadmap SaaS Phase 1.2 (ADR-0004) et aux principes P3 (Postgres = source
de vérité, S3 = stockage d'artefacts).
"""

import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from core.storage import get_storage, ArtifactStore, StorageNotFoundError
from core.results_manager import (
    ResultsManagerError,
    ResultsNotFoundError,
    ResultsFormatError,
    split_results,
    resume_du_debut,
    EXPORT_KEYS,
    TAILLE_DEBUT,
)

logger = logging.getLogger(__name__)

RESULTS_CORE_FILE = "results_core.json"
RESULTS_EXPORT_FILE = "results_export.json"


class ResultsManagerSaaS:
    """
    Gestionnaire de résultats multi-tenant utilisant ArtifactStore.

    Cette classe encapsule la logique de lecture et écriture des résultats
    de simulation en utilisant ArtifactStore pour le stockage.
    """

    def __init__(self, storage: Optional[ArtifactStore] = None):
        """
        Initialise le gestionnaire avec un backend de stockage.

        Args:
            storage: Instance ArtifactStore. Si None, utilise get_storage().
        """
        self.storage = storage or get_storage()

    def _build_results_key(self, org_id: str, project_id: str, filename: str) -> str:
        """
        Construit une clé de stockage pour un fichier de résultats.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            filename: Nom du fichier (ex: results_core.json)

        Returns:
            Clé complète de stockage
        """
        return ArtifactStore.build_key(org_id, project_id, filename)

    def write_split_results(
        self,
        org_id: str,
        project_id: str,
        results: Dict[str, Any],
        write_export: bool = True,
    ) -> Tuple[str, Optional[str]]:
        """
        Écrit les résultats split dans ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            results: Résultats à écrire
            write_export: Écrire aussi results_export.json

        Returns:
            Tuple (core_key, export_key)

        Raises:
            StorageError: Si l'écriture échoue
        """
        core_key = self._build_results_key(org_id, project_id, RESULTS_CORE_FILE)
        export_key = self._build_results_key(org_id, project_id, RESULTS_EXPORT_FILE) if write_export else None

        core_results, export_results = split_results(results)

        # Écrire results_core.json
        self.storage.put_bytes(
            core_key,
            json.dumps(core_results, indent=2, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
        )
        logger.info(f"Écrit: {core_key}")

        # Écrire results_export.json si demandé et si des données d'export existent
        if write_export and export_key and export_results.get("simulation"):
            self.storage.put_bytes(
                export_key,
                json.dumps(export_results, indent=2, ensure_ascii=False).encode("utf-8"),
                content_type="application/json",
            )
            logger.info(f"Écrit: {export_key}")
        elif write_export and not export_results.get("simulation"):
            logger.warning("Aucune donnée d'export à écrire")
            export_key = None

        return core_key, export_key

    def load_results_core(self, org_id: str, project_id: str) -> Dict[str, Any]:
        """
        Charge les résultats principaux (results_core.json) depuis ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet

        Returns:
            Résultats principaux

        Raises:
            ResultsNotFoundError: Fichier non trouvé
            ResultsFormatError: Format invalide
        """
        core_key = self._build_results_key(org_id, project_id, RESULTS_CORE_FILE)

        try:
            data_bytes = self.storage.get_bytes(core_key)
            data = json.loads(data_bytes.decode("utf-8"))
        except StorageNotFoundError:
            # Essayer le fichier legacy results.json
            legacy_key = self._build_results_key(org_id, project_id, "results.json")
            try:
                logger.warning(f"Legacy file found: {legacy_key}, using it")
                data_bytes = self.storage.get_bytes(legacy_key)
                data = json.loads(data_bytes.decode("utf-8"))
            except StorageNotFoundError:
                raise ResultsNotFoundError(f"Fichier non trouvé: {core_key}")
        except json.JSONDecodeError as e:
            raise ResultsFormatError(f"JSON invalide dans {core_key}: {e}")

        if not isinstance(data, dict):
            raise ResultsFormatError(f"Format invalide: attendu dict, obtenu {type(data)}")

        if "summary" not in data and "project_info" not in data:
            raise ResultsFormatError("Fichier core invalide: manque summary ou project_info")

        logger.info(f"Chargé: {core_key}")
        return data

    def load_results_summary(self, org_id: str, project_id: str) -> Dict[str, Any]:
        """« project_info » et « summary », pour les listes ; mêmes erreurs que load_results_core."""
        try:
            debut = self.storage.get_head(self._build_results_key(org_id, project_id, RESULTS_CORE_FILE), TAILLE_DEBUT)
            resume = resume_du_debut(debut.decode("utf-8", errors="ignore"))
        except StorageNotFoundError:
            resume = None
        return resume or self.load_results_core(org_id, project_id)

    def load_results_export(self, org_id: str, project_id: str) -> Dict[str, Any]:
        """
        Charge les données d'export (results_export.json) depuis ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet

        Returns:
            Données d'export (simulation section)
        """
        export_key = self._build_results_key(org_id, project_id, RESULTS_EXPORT_FILE)

        try:
            data_bytes = self.storage.get_bytes(export_key)
            data = json.loads(data_bytes.decode("utf-8"))
        except StorageNotFoundError:
            logger.warning(f"Fichier export non trouvé: {export_key}")
            return {"simulation": {}}
        except json.JSONDecodeError as e:
            raise ResultsFormatError(f"JSON invalide dans {export_key}: {e}")

        if not isinstance(data, dict):
            raise ResultsFormatError(f"Format invalide: attendu dict, obtenu {type(data)}")

        logger.info(f"Chargé: {export_key}")
        return data

    def load_results(
        self,
        org_id: str,
        project_id: str,
        load_export: bool = False,
    ) -> Dict[str, Any]:
        """
        Charge les résultats avec lazy loading optionnel des données d'export.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            load_export: Charger aussi les données d'export (pour CSV/PNG)

        Returns:
            Résultats combinés
        """
        core = self.load_results_core(org_id, project_id)

        if load_export:
            export = self.load_results_export(org_id, project_id)
            sim_core = core.get("simulation", {})
            sim_export = export.get("simulation", {})

            core["simulation"] = {**sim_core, **sim_export}
            logger.info("Données export fusionnées")

        return core

    def get_results_info(self, org_id: str, project_id: str) -> Dict[str, Any]:
        """
        Récupère les infos de base sans charger les données complètes.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet

        Returns:
            Infos (project_info, summary)
        """
        try:
            core = self.load_results_core(org_id, project_id)
            return {
                "project_info": core.get("project_info", {}),
                "summary": core.get("summary", {}),
                "has_export": self.storage.exists(
                    self._build_results_key(org_id, project_id, RESULTS_EXPORT_FILE)
                ),
            }
        except ResultsNotFoundError:
            return {"has_export": False}

    def delete_results(self, org_id: str, project_id: str) -> bool:
        """
        Supprime les fichiers de résultats d'un projet.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet

        Returns:
            True si au moins un fichier a été supprimé
        """
        core_key = self._build_results_key(org_id, project_id, RESULTS_CORE_FILE)
        export_key = self._build_results_key(org_id, project_id, RESULTS_EXPORT_FILE)
        legacy_key = self._build_results_key(org_id, project_id, "results.json")

        count = 0
        if self.storage.delete(core_key):
            count += 1
        if self.storage.delete(export_key):
            count += 1
        if self.storage.delete(legacy_key):
            count += 1

        logger.info(f"Résultats supprimés: {project_id} ({count} fichiers)")
        return count > 0


# Instance globale pour compatibilité avec l'API existante
_results_manager_saas: Optional[ResultsManagerSaaS] = None


def get_results_manager_saas() -> ResultsManagerSaaS:
    """
    Récupère l'instance singleton du gestionnaire de résultats SaaS.
    """
    global _results_manager_saas
    if _results_manager_saas is None:
        _results_manager_saas = ResultsManagerSaaS()
    return _results_manager_saas

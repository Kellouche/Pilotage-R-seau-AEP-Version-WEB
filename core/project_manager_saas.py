"""
Wrapper SaaS pour la gestion des projets avec ArtifactStore — Phase 1.2.

Ce module fournit une interface compatible avec project_manager.py mais utilise
ArtifactStore au lieu du système de fichiers local pour stocker les artefacts
de projet (fichiers .inp, configurations, résultats, rapports).

Conforme à la Roadmap SaaS Phase 1.2 (ADR-0004) et aux principes P3 (Postgres = source
de vérité, S3 = stockage d'artefacts).
"""

import json
import logging
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

from core.storage import get_storage, ArtifactStore
from core.project_manager import (
    _safe_project_name,
    _default_units_reference,
    _infer_units_reference_from_inp,
    _generate_project_jsons,
    _generate_initial_network_map,
)
from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.epanet_interface import charger_reseau
from core.network_map import export_non_conformity_map

logger = logging.getLogger(__name__)


class ProjectManagerSaaS:
    """
    Gestionnaire de projets multi-tenant utilisant ArtifactStore.

    Cette classe encapsule la logique de création, chargement et suppression
    de projets en utilisant ArtifactStore pour le stockage des artefacts et
    la base de données pour les métadonnées.
    """

    def __init__(self, storage: Optional[ArtifactStore] = None):
        """
        Initialise le gestionnaire avec un backend de stockage.

        Args:
            storage: Instance ArtifactStore. Si None, utilise get_storage().
        """
        self.storage = storage or get_storage()

    def _build_project_key(self, org_id: str, project_id: str, *path_parts: str) -> str:
        """
        Construit une clé de stockage pour un artefact de projet.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            path_parts: Parties additionnelles du chemin (ex: 'data', 'config')

        Returns:
            Clé complète de stockage
        """
        relative_path = "/".join(str(p) for p in path_parts)
        return ArtifactStore.build_key(org_id, project_id, relative_path)

    def create_project(
        self,
        org_id: str,
        project_id: str,
        project_name: str,
        inp_source_path: Path,
        nodes_count: int = 0,
        pipes_count: int = 0,
        profils: Optional[tuple[Dict[str, Any], Dict[str, Any]]] = None,
        calculer_profils: bool = True,
    ) -> Dict[str, Any]:
        """
        Crée un nouveau projet avec ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID unique du projet (slug)
            project_name: Nom affiché du projet
            inp_source_path: Chemin local du fichier .inp source
            nodes_count: Nombre de nœuds (optionnel, calculé depuis .inp)
            pipes_count: Nombre de conduites (optionnel, calculé depuis .inp)

        Returns:
            Dictionnaire contenant les métadonnées du projet créé

        Raises:
            FileNotFoundError: Si le fichier .inp source n'existe pas
            StorageError: Si l'écriture dans ArtifactStore échoue
        """
        inp_source_path = Path(inp_source_path)
        if not inp_source_path.exists():
            raise FileNotFoundError(f"Fichier INP introuvable: {inp_source_path}")

        # 1. Stocker le fichier .inp dans ArtifactStore
        inp_key = self._build_project_key(org_id, project_id, "data", inp_source_path.name)
        self.storage.put_file(inp_key, inp_source_path, content_type="text/plain")

        # 2. Créer la structure de configuration par défaut
        defaults = self._project_defaults_saas(org_id, project_id, inp_source_path.name)

        # 3. Stocker les configurations
        config_key = self._build_project_key(org_id, project_id, "config", "run_defaults.json")
        self.storage.put_bytes(config_key, json.dumps(defaults, indent=2, ensure_ascii=False).encode("utf-8"))

        # 4. Générer et stocker les métadonnées réseau
        units_key = self._build_project_key(org_id, project_id, "config", "units_reference.json")
        units_payload = _infer_units_reference_from_inp(inp_source_path)
        self.storage.put_bytes(units_key, json.dumps(units_payload, indent=2, ensure_ascii=False).encode("utf-8"))

        # 5. Générer les profils réseau (network_profile.json, mapping.json)
        try:
            if profils is not None:
                network_profile, mapping = profils
            elif calculer_profils:
                network_profile, mapping = self._generate_network_profiles(inp_source_path)
            else:
                network_profile, mapping = None, None
            if network_profile is not None and mapping is not None:
                profile_key = self._build_project_key(org_id, project_id, "config", "network_profile.json")
                mapping_key = self._build_project_key(org_id, project_id, "config", "mapping.json")
                self.storage.put_bytes(profile_key, json.dumps(network_profile, indent=2, ensure_ascii=False).encode("utf-8"))
                self.storage.put_bytes(mapping_key, json.dumps(mapping, indent=2, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            logger.warning(f"Erreur lors de la génération des profils réseau: {e}")

        # 6. Générer la carte initiale (optionnel, peut être fait à la demande)
        # Pour éviter les dépendances matplotlib dans la création initiale,
        # la carte sera générée à la première demande ou lors de la simulation

        logger.info(f"Projet créé: {project_id} pour org {org_id} ({nodes_count} nœuds, {pipes_count} conduites)")

        return {
            "project_id": project_id,
            "project_name": project_name,
            "org_id": org_id,
            "source_inp_key": inp_key,
            "nodes_count": nodes_count,
            "pipes_count": pipes_count,
            "created_at": datetime.now().isoformat(),
        }

    def _project_defaults_saas(self, org_id: str, project_id: str, inp_filename: str) -> Dict[str, Any]:
        """
        Génère les valeurs par défaut pour un projet SaaS.

        Les chemins sont des clés ArtifactStore plutôt que des chemins filesystem.
        """
        return {
            "project_id": project_id,
            "org_id": org_id,
            "inp_key": self._build_project_key(org_id, project_id, "data", inp_filename),
            "log_technique": self._build_project_key(org_id, project_id, "outputs", "logs", "technique.log"),
            "log_exploitation": self._build_project_key(org_id, project_id, "outputs", "logs", "exploitation.log"),
            "rapport_decision": self._build_project_key(org_id, project_id, "outputs", "reports", "decision_report.txt"),
            "carte_reseau": self._build_project_key(org_id, project_id, "outputs", "cartes", "non_conformite_pression_actuelle.png"),
            "carte_reseau_futur": self._build_project_key(org_id, project_id, "outputs", "cartes", "non_conformite_pression_futur.png"),
            "courbes_dir": self._build_project_key(org_id, project_id, "outputs", "courbes", "pression_vitesse"),
            "rapport_audit_hydraulique": self._build_project_key(org_id, project_id, "outputs", "reports", "hydraulic_audit.txt"),
            "scenarios_dir": self._build_project_key(org_id, project_id, "outputs", "scenarios"),
            "time_step_s": 0.0,
        }

    def _generate_network_profiles(self, inp_path: Path) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Génère les profils réseau à partir du fichier .inp.

        Returns:
            Tuple (network_profile, mapping)
        """
        wn = charger_reseau(str(inp_path))
        try:
            pumps = [str(x) for x in wn.getLinkPumpNameID()]
            valves = [str(x) for x in wn.getLinkValveNameID()]
            reservoirs = [str(x) for x in wn.getNodeReservoirNameID()]
            tanks = [str(x) for x in wn.getNodeTankNameID()]
            junctions = [str(x) for x in wn.getNodeJunctionNameID()]
            links = [str(x) for x in wn.getLinkNameID()]
            nodes = [str(x) for x in wn.getNodeNameID()]
        finally:
            wn.unload()

        profile = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "network_file": str(inp_path),
            "counts": {
                "nodes": len(nodes),
                "junctions": len(junctions),
                "links": len(links),
                "pumps": len(pumps),
                "valves": len(valves),
                "reservoirs": len(reservoirs),
                "tanks": len(tanks),
            },
        }

        mapping = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "roles": {
                "main_pump": pumps[0] if pumps else None,
                "focus_node": junctions[0] if junctions else (nodes[0] if nodes else None),
                "priority_nodes": junctions[:5],
            },
            "assets": {
                "pumps": pumps,
                "valves": valves,
                "reservoirs": reservoirs,
                "tanks": tanks,
                "junctions": junctions,
            },
        }

        return profile, mapping

    def delete_project(self, org_id: str, project_id: str) -> bool:
        """
        Supprime tous les artefacts d'un projet d'ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet

        Returns:
            True si la suppression a réussi
        """
        prefix = ArtifactStore.build_key(org_id, project_id, "")
        count = self.storage.delete_prefix(prefix)
        logger.info(f"Projet supprimé: {project_id} ({count} artefacts)")
        return count > 0

    def get_project_artifact(self, org_id: str, project_id: str, artifact_path: str) -> Optional[bytes]:
        """
        Récupère un artefact de projet depuis ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            artifact_path: Chemin relatif de l'artefact (ex: 'data/reseau.inp')

        Returns:
            Contenu binaire de l'artefact, ou None si introuvable
        """
        key = self._build_project_key(org_id, project_id, artifact_path)
        try:
            return self.storage.get_bytes(key)
        except Exception as e:
            logger.warning(f"Artefact introuvable: {key} - {e}")
            return None

    def put_project_artifact(
        self,
        org_id: str,
        project_id: str,
        artifact_path: str,
        data: bytes,
        content_type: Optional[str] = None,
    ) -> str:
        """
        Stocke un artefact de projet dans ArtifactStore.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            artifact_path: Chemin relatif de l'artefact
            data: Contenu binaire
            content_type: Type MIME (optionnel)

        Returns:
            Clé de stockage
        """
        key = self._build_project_key(org_id, project_id, artifact_path)
        return self.storage.put_bytes(key, data, content_type=content_type)

    def list_project_artifacts(self, org_id: str, project_id: str, prefix: str = "") -> list[str]:
        """
        Liste les artefacts d'un projet.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            prefix: Préfixe de filtrage (ex: 'outputs/')

        Returns:
            Liste des clés d'artefacts
        """
        full_prefix = ArtifactStore.build_key(org_id, project_id, prefix)
        keys = self.storage.list_keys(full_prefix)
        # Retirer le préfixe org/project pour ne retourner que les chemins relatifs
        prefix_to_strip = f"{org_id}/{project_id}/"
        return [k[len(prefix_to_strip):] for k in keys if k.startswith(prefix_to_strip)]

    def artifact_exists(self, org_id: str, project_id: str, artifact_path: str) -> bool:
        """
        Vérifie si un artefact existe.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            artifact_path: Chemin relatif de l'artefact

        Returns:
            True si l'artefact existe
        """
        key = self._build_project_key(org_id, project_id, artifact_path)
        return self.storage.exists(key)

    def sync_local_directory_to_storage(
        self,
        org_id: str,
        project_id: str,
        local_dir: Path,
        target_prefix: str = "outputs",
    ) -> int:
        """
        Synchronise tous les fichiers d'un dossier local vers ArtifactStore.
        Utile après l'exécution d'une simulation pour téléverser les cartes, courbes et rapports.

        Args:
            org_id: ID de l'organisation
            project_id: ID du projet
            local_dir: Dossier local source
            target_prefix: Préfixe cible dans ArtifactStore (défaut: 'outputs')

        Returns:
            Nombre de fichiers synchronisés
        """
        local_path = Path(local_dir)
        if not local_path.exists() or not local_path.is_dir():
            return 0

        synced_count = 0
        for p in local_path.rglob("*"):
            if p.is_file():
                rel_path = p.relative_to(local_path)
                clean_rel = str(rel_path).replace("\\", "/")
                artifact_path = f"{target_prefix}/{clean_rel}".strip("/")
                try:
                    key = self._build_project_key(org_id, project_id, artifact_path)
                    self.storage.put_file(key, p)
                    synced_count += 1
                except Exception as e:
                    logger.warning("Échec synchro artefact %s vers store : %s", p, e)

        logger.info("Synchronisé %d artefacts pour %s/%s", synced_count, org_id, project_id)
        return synced_count


# Instance globale pour compatibilité avec l'API existante
_project_manager_saas: Optional[ProjectManagerSaaS] = None


def get_project_manager_saas() -> ProjectManagerSaaS:
    """
    Récupère l'instance singleton du gestionnaire de projets SaaS.
    """
    global _project_manager_saas
    if _project_manager_saas is None:
        _project_manager_saas = ProjectManagerSaaS()
    return _project_manager_saas

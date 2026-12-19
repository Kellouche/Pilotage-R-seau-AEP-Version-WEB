#!/usr/bin/env python3
"""
Tests pour le module core/results_manager.py
"""

import json
import tempfile
from pathlib import Path
import pytest

from core.results_manager import (
    split_results,
    write_split_results,
    load_results_core,
    load_results_export,
    load_results,
    migrate_legacy_results,
    get_results_info,
    RESULTS_CORE_FILE,
    RESULTS_EXPORT_FILE,
    ResultsNotFoundError,
    ResultsFormatError,
)


TEST_RESULTS = {
    "project_info": {"name": "TEST_PROJECT", "mode": "test"},
    "summary": {"overall_status": "OK", "critical_issues": 0},
    "workflow": {"status": "completed"},
    "simulation": {
        "network": "test.inp",
        "pressures": [25.0, 26.0, 27.0],
        "velocities": [0.5, 0.6, 0.7],
        "pressure_node_ids": ["N1", "N2", "N3"],
        "velocity_link_ids": ["L1", "L2", "L3"],
        "time_hours": [0, 1, 2],
        "node_pressure_ts": {"N1": [25.0, 26.0, 27.0], "N2": [24.0, 25.0, 26.0]},
        "link_velocity_ts": {"L1": [0.5, 0.6, 0.7]},
        "node_pressure_stats": {"N1": {"min": 25.0, "max": 27.0}},
        "link_velocity_stats": {"L1": {"min": 0.5, "max": 0.7}},
        "node_velocity_stats": {},
        "node_distances_km": {},
        "node_avg_velocity": {},
    },
    "analysis": {"nodes_analyzed": 3},
}


@pytest.fixture
def temp_project(tmp_path):
    """Crée un répertoire de projet temporaire."""
    project_dir = tmp_path / "test_project"
    project_dir.mkdir()
    return project_dir


class TestSplitResults:
    """Tests pour la fonction split_results."""

    def test_split_basic(self):
        """Test le split de base."""
        core, export = split_results(TEST_RESULTS)
        
        assert "project_info" in core
        assert "summary" in core
        assert "simulation" in core
        
        sim_core = core["simulation"]
        assert "network" in sim_core
        assert "pressures" not in sim_core
        assert "velocities" not in sim_core
        
        sim_export = export["simulation"]
        assert "pressures" in sim_export
        assert "velocities" in sim_export
        assert "node_pressure_ts" in sim_export
    
    def test_split_export_keys(self):
        """Test que toutes les clés d'export sont Extraites."""
        core, export = split_results(TEST_RESULTS)
        sim_export = export["simulation"]
        
        expected_keys = {
            "pressures", "velocities", "pressure_node_ids", "velocity_link_ids",
            "time_hours", "node_pressure_ts", "link_velocity_ts",
            "node_pressure_stats", "link_velocity_stats"
        }
        
        for key in expected_keys:
            assert key in sim_export, f"Missing key: {key}"

    def test_source_node_ids_reste_dans_le_coeur(self):
        """Les sources restent dans results_core.json : la carte des durées peut les écarter."""
        core, export = split_results({"simulation": {
            "source_node_ids": ["R1", "R2"],
            "time_hours": [0, 1],
            "node_pressure_ts": {"N1": [20.0, 21.0]},
        }})
        assert core["simulation"]["source_node_ids"] == ["R1", "R2"]
        assert "source_node_ids" not in export["simulation"]


class TestWriteSplitResults:
    """Tests pour write_split_results."""

    def test_write_with_export(self, temp_project):
        """Test l'écriture avec export."""
        core_path, export_path = write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        assert core_path.exists()
        assert export_path.exists()
        
        with core_path.open() as f:
            core_data = json.load(f)
        assert "project_info" in core_data
    
    def test_write_without_export(self, temp_project):
        """Test l'écriture sans export."""
        core_path, export_path = write_split_results(temp_project, TEST_RESULTS, write_export=False)
        
        assert core_path.exists()
        assert export_path is None


class TestLoadResults:
    """Tests pour load_results_core et load_results_export."""

    def test_load_core_success(self, temp_project):
        """Test le chargement du core."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        core = load_results_core(temp_project)
        
        assert "project_info" in core
        assert core["project_info"]["name"] == "TEST_PROJECT"

    def test_load_core_not_found(self, temp_project):
        """Test erreur si fichier non trouvé."""
        with pytest.raises(ResultsNotFoundError):
            load_results_core(temp_project)
    
    def test_load_export_success(self, temp_project):
        """Test le chargement de l'export."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        export = load_results_export(temp_project)
        
        assert "simulation" in export
        assert len(export["simulation"]["pressures"]) == 3
    
    def test_load_export_missing(self, temp_project):
        """Test que export manquante retourne dict vide."""
        write_split_results(temp_project, TEST_RESULTS, write_export=False)
        
        export = load_results_export(temp_project)
        
        assert export == {"simulation": {}}
    
    def test_load_results_with_export(self, temp_project):
        """Test load_results avec load_export=True."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        results = load_results(temp_project, load_export=True)
        
        sim = results["simulation"]
        assert "pressures" in sim
        assert "node_pressure_ts" in sim
    
    def test_load_results_without_export(self, temp_project):
        """Test load_results avec load_export=False."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        results = load_results(temp_project, load_export=False)
        
        sim = results["simulation"]
        assert "network" in sim
        assert "pressures" not in sim


class TestLegacyMigration:
    """Tests pour migrate_legacy_results."""

    def test_migrate_legacy(self, temp_project):
        """Test la migration d'un ancien fichier."""
        legacy_path = temp_project / "results.json"
        with legacy_path.open("w") as f:
            json.dump(TEST_RESULTS, f)
        
        result = migrate_legacy_results(temp_project)
        
        assert result is True
        assert (temp_project / RESULTS_CORE_FILE).exists()
        assert (temp_project / RESULTS_EXPORT_FILE).exists()
    
    def test_migrate_skip_if_core_exists(self, temp_project):
        """Test que la migration est ignorée si core existe."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        legacy_path = temp_project / "results.json"
        with legacy_path.open("w") as f:
            json.dump(TEST_RESULTS, f)
        
        result = migrate_legacy_results(temp_project)
        
        assert result is False


class TestGetResultsInfo:
    """Tests pour get_results_info."""

    def test_get_info(self, temp_project):
        """Test la récupération d'info rapide."""
        write_split_results(temp_project, TEST_RESULTS, write_export=True)
        
        info = get_results_info(temp_project)
        
        assert info["project_info"]["name"] == "TEST_PROJECT"
        assert info["summary"]["overall_status"] == "OK"
        assert info["has_export"] is True
    
    def test_get_info_no_core(self, temp_project):
        """Test info quand core absent."""
        info = get_results_info(temp_project)
        
        assert info["has_export"] is False


class TestErrorHandling:
    """Tests pour la gestion d'erreurs."""

    def test_format_error_core(self, temp_project):
        """Test erreur de format pour core."""
        core_path = temp_project / RESULTS_CORE_FILE
        core_path.write_text("not valid json")
        
        with pytest.raises(ResultsFormatError):
            load_results_core(temp_project)
    
    def test_format_error_wrong_struct(self, temp_project):
        """Test erreur pour structure invalide."""
        core_path = temp_project / RESULTS_CORE_FILE
        with core_path.open("w") as f:
            json.dump({"other": "data"}, f)
        
        with pytest.raises(ResultsFormatError):
            load_results_core(temp_project)
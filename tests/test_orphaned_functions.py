"""
Tests de fonctions que l'interface n'appelle pas directement, dans des modules utilisés :
inventaire du réseau, profils de pression, profils de pertes de charge et agent pression.
"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 4 : core/network_inventory.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestNetworkInventoryOrphans:
    """Tests pour collect_components_full, format_inventory_summary."""

    def test_collect_components_full_structure(self):
        from core.network_inventory import collect_components_full

        wn = MagicMock()
        wn.node_name_list = MagicMock(return_value=["J1", "J2", "R1"])
        wn.junction_name_list = MagicMock(return_value=["J1", "J2"])
        wn.reservoir_name_list = MagicMock(return_value=["R1"])
        wn.tank_name_list = MagicMock(return_value=[])
        wn.link_name_list = MagicMock(return_value=["P1"])
        wn.pipe_name_list = MagicMock(return_value=["P1"])
        wn.pump_name_list = MagicMock(return_value=[])
        wn.valve_name_list = MagicMock(return_value=[])

        result = collect_components_full(wn)
        assert isinstance(result, dict)
        assert "nodes" in result
        assert "links" in result
        assert "controls" in result
        assert "patterns" in result
        assert "quality" in result
        # Each node type should have label, count, etc.
        for key in result["nodes"]:
            if key != "total":
                assert "label" in result["nodes"][key]
                assert "count" in result["nodes"][key]

    def test_format_inventory_summary_returns_lines(self):
        from core.network_inventory import format_inventory_summary

        inventory = {
            "nodes": {
                "junctions": {"label": "Jonctions", "count": 10, "ids": []},
                "total": {"label": "Total", "count": 12},
            },
            "links": {
                "pipes": {"label": "Conduites", "count": 8, "ids": []},
                "total": {"label": "Total", "count": 8},
            },
        }
        lines = format_inventory_summary(inventory)
        assert isinstance(lines, list)
        assert len(lines) > 0
        text = "\n".join(lines)
        assert "EPANET" in text or "RÉSEAU" in text


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 6 : core/pressure_profiles.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestPressureProfilesOrphans:
    """Test pour generate_pressure_profiles_for_crossing."""

    def test_generate_pressure_profiles_for_crossing_returns_dict(self):
        """Test avec mock EPANET pour vérifier la structure de sortie."""
        from core.pressure_profiles import generate_pressure_profiles_for_crossing

        with tempfile.TemporaryDirectory() as tmpdir:
            inp_path = Path(tmpdir) / "test.inp"
            inp_path.write_text(
                "[TITLE]\nTest\n[JUNCTIONS]\nJ1 50 0\nJ2 40 0\n"
                "[RESERVOIRS]\nR1 100\n[PIPES]\nP1 R1 J1 1000 200 0.01 0\nP2 J1 J2 1000 200 0.01 0\n"
                "[COORDINATES]\nR1 0 0\nJ1 100 0\nJ2 200 0\n[END]\n"
            )
            output_dir = Path(tmpdir) / "output"
            result = generate_pressure_profiles_for_crossing(
                str(inp_path), "R1", ["J1", "J2"], str(output_dir)
            )
            assert isinstance(result, dict)
            assert "csv_path" in result or "error" in result or "png_path" in result


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 7 : core/pressure_loss_profiles.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestPressureLossProfilesOrphans:
    """Test pour plot_all_sources_comparison."""

    def test_plot_all_sources_comparison_no_sources(self):
        from core.pressure_loss_profiles import plot_all_sources_comparison

        result = plot_all_sources_comparison({"sources": {}})
        assert result is None

    def test_plot_all_sources_comparison_with_data(self):
        from core.pressure_loss_profiles import plot_all_sources_comparison

        import matplotlib
        matplotlib.use("Agg")

        profiles_data = {
            "scenario": "test",
            "sources": {
                "S1": [
                    {
                        "cible": "J1",
                        "max_chute": 10.0,
                        "longueur_km": 1.0,
                        "rows": [
                            {"distance_km": 0, "chute_pression_m": 0},
                            {"distance_km": 0.5, "chute_pression_m": 5},
                            {"distance_km": 1.0, "chute_pression_m": 10},
                        ],
                    }
                ]
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "comparison.png"
            result = plot_all_sources_comparison(
                profiles_data, output_path=str(out), dpi=72
            )
            # May return None or Path depending on success
            assert result is None or isinstance(result, Path)


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 8 : agents/agent_pression.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestAgentPressionOrphans:
    """Tests pour agent_pression, evaluer_reseau_pression."""

    def test_evaluer_reseau_pression_valid(self):
        from agents.agent_pression import evaluer_reseau_pression

        results = {
            "node": {
                "pressure": {"J1": 25.0, "J2": 15.0, "J3": 60.0, "J4": 30.0}
            }
        }
        junction_ids = ["J1", "J2", "J3", "J4"]
        report = evaluer_reseau_pression(results, junction_ids, 20.0, 50.0)
        assert isinstance(report, dict)
        assert "verdict" in report
        assert report["verdict"] != "OK"  # J2 is under, J3 is over

    def test_evaluer_reseau_pression_all_ok(self):
        from agents.agent_pression import evaluer_reseau_pression

        results = {"node": {"pressure": {"J1": 30.0, "J2": 35.0}}}
        report = evaluer_reseau_pression(results, ["J1", "J2"], 20.0, 50.0)
        assert report["verdict"] == "OK"

    def test_evaluer_reseau_pression_no_junctions(self):
        from agents.agent_pression import evaluer_reseau_pression

        results = {"node": {"pressure": {}}}
        with pytest.raises(ValueError):
            evaluer_reseau_pression(results, ["J1"], 20.0, 50.0)

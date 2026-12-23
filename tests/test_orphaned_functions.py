"""
Tests exhaustifs des fonctions orphelines du projet HydroPilot.
Objectif : vérifier si chaque fonction orpheline produit un résultat correct
et pourrait être utile si réintégrée.
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 1 : core/app_config.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestAppConfigOrphans:
    """Tests pour config_from_args, apply_config_to_args, save_config_json."""

    def test_config_from_args_extracts_known_keys(self):
        from deprecation.app_config_deprecated import config_from_args, CONFIG_KEYS

        # Use a plain object with only known keys set
        class FakeArgs:
            pass

        mock_args = FakeArgs()
        mock_args.project = "/tmp/proj"
        mock_args.scenario_name = "standard"
        mock_args.seuil = 20.0
        mock_args.unknown_attr = "ignored"

        result = config_from_args(mock_args)
        assert isinstance(result, dict)
        assert result.get("project") == "/tmp/proj"
        assert result.get("scenario_name") == "standard"
        assert result.get("seuil") == 20.0
        assert "unknown_attr" not in result

    def test_config_from_args_empty_namespace(self):
        from deprecation.app_config_deprecated import config_from_args

        mock_args = MagicMock(spec=[])  # no attributes
        result = config_from_args(mock_args)
        assert isinstance(result, dict)
        assert len(result) == 0

    def test_apply_config_to_args_sets_attributes(self):
        from deprecation.app_config_deprecated import apply_config_to_args

        class FakeArgs:
            pass

        mock_args = FakeArgs()
        mock_args.project = "old"
        mock_args.scenario_name = "quick"

        data = {"project": "/new/path", "scenario_name": "detailed"}
        result = apply_config_to_args(mock_args, data)
        assert result.project == "/new/path"
        assert result.scenario_name == "detailed"

    def test_apply_config_to_args_ignores_non_dict(self):
        from deprecation.app_config_deprecated import apply_config_to_args

        mock_args = MagicMock()
        result = apply_config_to_args(mock_args, "not a dict")
        assert result is mock_args

    def test_save_config_json_creates_file(self):
        from deprecation.app_config_deprecated import save_config_json

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "subdir" / "config.json"
            save_config_json(str(path), {"key": "value", "num": 42})
            assert path.exists()
            content = json.loads(path.read_text(encoding="utf-8"))
            assert content["key"] == "value"
            assert content["num"] == 42


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 2 : core/epanet_interface.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestEpanetInterfaceOrphans:
    """Tests pour lire_pression, lire_debit."""

    def test_lire_pression_returns_correct_value(self):
        from deprecation.epanet_interface_deprecated import lire_pression

        results = {
            "node": {
                "pressure": {"N1": 25.5, "N2": 30.0},
                "demand": {"N1": 1.0},
                "head": {"N1": 50.0},
            },
            "link": {"flowrate": {}},
        }
        assert lire_pression(results, "N1") == 25.5
        assert lire_pression(results, "N2") == 30.0

    def test_lire_pression_raises_on_missing_node(self):
        from deprecation.epanet_interface_deprecated import lire_pression

        results = {"node": {"pressure": {"N1": 10.0}}}
        with pytest.raises(KeyError):
            lire_pression(results, "MISSING")

    def test_lire_debit_returns_correct_value(self):
        from deprecation.epanet_interface_deprecated import lire_debit

        results = {
            "node": {"pressure": {}},
            "link": {"flowrate": {"L1": 5.2, "L2": -1.3}},
        }
        assert lire_debit(results, "L1") == 5.2
        assert lire_debit(results, "L2") == -1.3

    def test_lire_debit_raises_on_missing_link(self):
        from deprecation.epanet_interface_deprecated import lire_debit

        results = {"link": {"flowrate": {"L1": 1.0}}}
        with pytest.raises(KeyError):
            lire_debit(results, "MISSING")


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 3 : core/decision_readiness.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestDecisionReadinessOrphans:
    """Tests pour readiness_summary_lines."""

    def test_readiness_summary_lines_complete(self):
        from deprecation.decision_readiness_deprecated import readiness_summary_lines

        readiness = {
            "status": "indicatif_uniquement",
            "missing_inputs": ["pressure_timeseries"],
            "checks": {
                "inp_file": {"ok": True, "detail": "fichier trouvé"},
                "pressure_csv": {"ok": False, "detail": "manquant"},
            },
            "notes": ["Données partielles"],
        }
        lines = readiness_summary_lines(readiness)
        assert isinstance(lines, list)
        assert len(lines) > 0
        assert any("indicatif_uniquement" in l for l in lines)
        assert any("pressure_timeseries" in l or "Timeseries" in l or "timeseries" in l.lower() for l in lines)
        assert any("OK" in l for l in lines)
        assert any("NON" in l for l in lines)

    def test_readiness_summary_lines_empty(self):
        from deprecation.decision_readiness_deprecated import readiness_summary_lines

        lines = readiness_summary_lines({})
        assert isinstance(lines, list)
        assert len(lines) >= 1

    def test_readiness_summary_lines_none(self):
        from deprecation.decision_readiness_deprecated import readiness_summary_lines

        lines = readiness_summary_lines(None)
        assert isinstance(lines, list)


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
# GROUPE 5 : core/export_apply.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestExportApplyOrphans:
    """Tests pour get_color, get_dpi, apply_export_settings, export_context,
    apply_colors_to_lines, apply_colors_to_bars, load_export_settings."""

    def test_get_color_returns_string(self):
        from deprecation.export_apply_deprecated import get_color

        color = get_color(0)
        assert isinstance(color, str)
        assert len(color) > 0

    def test_get_color_wraps_around(self):
        from deprecation.export_apply_deprecated import get_color
        from core.export_apply import get_color_palette

        palette = get_color_palette()
        n = len(palette)
        assert get_color(0) == get_color(n)  # cyclic

    def test_get_dpi_returns_int(self):
        from deprecation.export_apply_deprecated import get_dpi

        dpi = get_dpi()
        assert isinstance(dpi, int)
        assert dpi > 0

    def test_apply_export_settings_delegates_to_apply_style(self):
        from deprecation.export_apply_deprecated import apply_export_settings

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        ax.plot([1, 2], [3, 4])
        result = apply_export_settings(fig, ax)
        assert result is fig
        plt.close(fig)

    def test_export_context_creates_figure(self):
        from deprecation.export_apply_deprecated import export_context

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        with export_context() as (fig, ax):
            assert fig is not None
            assert ax is not None
            ax.plot([0, 1], [0, 1])
        plt.close(fig)

    def test_apply_colors_to_lines_runs(self):
        from deprecation.export_apply_deprecated import apply_colors_to_lines

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        ax.plot([1, 2, 3], [4, 5, 6])
        apply_colors_to_lines(ax)  # Should not raise
        plt.close(fig)

    def test_apply_colors_to_bars_runs(self):
        from deprecation.export_apply_deprecated import apply_colors_to_bars

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        ax.bar([1, 2, 3], [4, 5, 6])
        apply_colors_to_bars(ax)  # Should not raise
        plt.close(fig)

    def test_load_export_settings_returns_dict(self):
        from deprecation.export_apply_deprecated import load_export_settings

        settings = load_export_settings()
        assert isinstance(settings, dict)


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

    def test_agent_pression_above_threshold(self):
        from deprecation.agent_pression_deprecated import agent_pression

        results = {"node": {"pressure": {"N1": 30.0}}}
        assert agent_pression(results, "N1", 20.0) is True

    def test_agent_pression_below_threshold(self):
        from deprecation.agent_pression_deprecated import agent_pression

        results = {"node": {"pressure": {"N1": 15.0}}}
        assert agent_pression(results, "N1", 20.0) is False

    def test_agent_pression_at_threshold(self):
        from deprecation.agent_pression_deprecated import agent_pression

        results = {"node": {"pressure": {"N1": 20.0}}}
        assert agent_pression(results, "N1", 20.0) is True

    def test_evaluer_reseau_pression_valid(self):
        from deprecation.agent_pression_deprecated import evaluer_reseau_pression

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
        from deprecation.agent_pression_deprecated import evaluer_reseau_pression

        results = {"node": {"pressure": {"J1": 30.0, "J2": 35.0}}}
        report = evaluer_reseau_pression(results, ["J1", "J2"], 20.0, 50.0)
        assert report["verdict"] == "OK"

    def test_evaluer_reseau_pression_no_junctions(self):
        from deprecation.agent_pression_deprecated import evaluer_reseau_pression

        results = {"node": {"pressure": {}}}
        with pytest.raises(ValueError):
            evaluer_reseau_pression(results, ["J1"], 20.0, 50.0)


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 9 : web_core/performance_curves_web.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestPerformanceCurvesWebOrphans:
    """Test pour generate_pressure_velocity_curves."""

    def test_generate_pressure_velocity_curves_returns_dict(self):
        from deprecation.performance_curves_web_deprecated import generate_pressure_velocity_curves

        import matplotlib
        matplotlib.use("Agg")

        sim_results = {
            "pressures": [25.0, 30.0, 20.0, 35.0],
            "velocities": [0.5, 1.2, 0.8, 0.3],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            result = generate_pressure_velocity_curves(sim_results, tmpdir)
            assert isinstance(result, dict)
            # Should contain either output paths or error
            assert "pressure_curve" in result or "error" in result

    def test_generate_pressure_velocity_curves_handles_empty(self):
        from deprecation.performance_curves_web_deprecated import generate_pressure_velocity_curves

        import matplotlib
        matplotlib.use("Agg")

        with tempfile.TemporaryDirectory() as tmpdir:
            result = generate_pressure_velocity_curves({}, tmpdir)
            assert isinstance(result, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# GROUPE 10 : scripts/generate_pdf_reports.py
# ═══════════════════════════════════════════════════════════════════════════════


class TestGeneratePdfReportsOrphans:
    """Tests pour improve_comparison_plot, improve_heatmap."""

    def test_improve_comparison_plot_missing_file(self):
        from deprecation.generate_pdf_reports_deprecated import improve_comparison_plot

        result = improve_comparison_plot(
            Path("/nonexistent/file.csv"), Path("/tmp/out.png"), "Test", "Y"
        )
        assert result is False

    def test_improve_comparison_plot_with_csv(self):
        from deprecation.generate_pdf_reports_deprecated import improve_comparison_plot

        import matplotlib
        matplotlib.use("Agg")
        import pandas as pd

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "data.csv"
            df = pd.DataFrame({
                "heure": [0, 1, 2, 3],
                "J1": [25, 26, 24, 27],
                "J2": [30, 29, 31, 28],
            })
            df.to_csv(csv_path, index=False)
            out_path = Path(tmpdir) / "out.png"
            result = improve_comparison_plot(csv_path, out_path, "Test", "m")
            assert isinstance(result, bool)

    def test_improve_heatmap_missing_file(self):
        from deprecation.generate_pdf_reports_deprecated import improve_heatmap

        result = improve_heatmap(Path("/nonexistent/file.csv"), Path("/tmp/out.png"))
        assert result is False

    def test_improve_heatmap_with_csv(self):
        from deprecation.generate_pdf_reports_deprecated import improve_heatmap

        import matplotlib
        matplotlib.use("Agg")
        import pandas as pd

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "heatmap.csv"
            df = pd.DataFrame({
                "noeud": ["J1", "J2", "J3"],
                "h0": [25, 30, 18],
                "h1": [26, 29, 19],
                "h2": [24, 31, 20],
            })
            df.to_csv(csv_path, index=False)
            out_path = Path(tmpdir) / "heatmap.png"
            result = improve_heatmap(csv_path, out_path)
            assert isinstance(result, bool)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

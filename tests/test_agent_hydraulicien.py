"""Tests pour agents/agent_hydraulicien.py — generate_hydraulic_proposals."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.agent_hydraulicien import (
    generate_hydraulic_proposals,
    propose_hydraulic_variants,
    _pressure_severity,
)
from core.modification_proposal import (
    validate_proposal,
    compatibility_score,
    CAT_DIAMETER_UP,
    CAT_ROUGHNESS_REHAB,
    CAT_VALVE_ADD,
    CAT_FLOW_REBALANCE,
    CAT_TANK_ADJUST,
)


def _make_analysis(rate_pct=50.0, n_nodes=10):
    """Crée un final_analysis factice avec non-conformités."""
    return {
        "node_non_conformity": [
            {"node": f"J{i}", "rate_pct": rate_pct, "steps": 25, "non_ok_count": 25,
             "under_count": 25, "over_count": 0}
            for i in range(n_nodes)
        ]
    }


def _make_pressure_diag(under_nodes=None, over_nodes=None):
    return {
        "persistent_under_nodes": under_nodes or [],
        "persistent_over_nodes": over_nodes or [],
    }


def _make_readiness(qualified=True):
    return {
        "status": "qualified" if qualified else "indicatif_uniquement",
        "checks": {
            "pressure_timeseries_min_3_points": {"ok": qualified},
            "inlet_flow_timeseries": {"ok": qualified},
        },
    }


class TestPressureSeverity:
    def test_empty(self):
        assert _pressure_severity({}) == 0.0

    def test_with_items(self):
        analysis = _make_analysis(rate_pct=60.0, n_nodes=5)
        assert _pressure_severity(analysis) == pytest.approx(60.0)

    def test_mixed(self):
        analysis = {
            "node_non_conformity": [
                {"rate_pct": 80.0},
                {"rate_pct": 20.0},
            ]
        }
        assert _pressure_severity(analysis) == pytest.approx(50.0)


class TestGenerateHydraulicProposals:
    def test_no_severity_no_proposals(self):
        analysis = {"node_non_conformity": []}
        proposals = generate_hydraulic_proposals(analysis, {}, {})
        assert len(proposals) == 0

    def test_moderate_severity_triggers_demand_reduction(self):
        analysis = _make_analysis(rate_pct=25.0, n_nodes=5)
        proposals = generate_hydraulic_proposals(analysis, {}, {}, _make_readiness())
        cats = [p["category"] for p in proposals]
        assert CAT_FLOW_REBALANCE in cats

    def test_heavy_triggers_multiple_proposals(self):
        under_nodes = [(f"J{i}", 0.9) for i in range(5)]
        analysis = _make_analysis(rate_pct=50.0, n_nodes=10)
        diag = _make_pressure_diag(under_nodes=under_nodes)
        proposals = generate_hydraulic_proposals(analysis, diag, {}, _make_readiness())
        cats = {p["category"] for p in proposals}
        assert CAT_FLOW_REBALANCE in cats
        assert CAT_DIAMETER_UP in cats
        assert CAT_ROUGHNESS_REHAB in cats

    def test_overpressure_triggers_valve(self):
        over_nodes = [("OV1", 0.8), ("OV2", 0.6)]
        analysis = _make_analysis(rate_pct=40.0, n_nodes=5)
        diag = _make_pressure_diag(over_nodes=over_nodes)
        proposals = generate_hydraulic_proposals(analysis, diag, {}, _make_readiness())
        cats = [p["category"] for p in proposals]
        assert CAT_VALVE_ADD in cats

    def test_tanks_trigger_tank_adjust(self):
        under_nodes = [("J1", 0.9)]
        analysis = _make_analysis(rate_pct=50.0, n_nodes=5)
        diag = _make_pressure_diag(under_nodes=under_nodes)
        assets = {"tank_ids": ["TANK1"]}
        proposals = generate_hydraulic_proposals(analysis, diag, assets, _make_readiness())
        cats = [p["category"] for p in proposals]
        assert CAT_TANK_ADJUST in cats

    def test_no_tanks_no_tank_proposal(self):
        analysis = _make_analysis(rate_pct=50.0, n_nodes=5)
        diag = _make_pressure_diag(under_nodes=[("J1", 0.9)])
        proposals = generate_hydraulic_proposals(analysis, diag, {}, _make_readiness())
        cats = [p["category"] for p in proposals]
        assert CAT_TANK_ADJUST not in cats

    def test_all_proposals_valid(self):
        under_nodes = [(f"J{i}", 0.8) for i in range(5)]
        over_nodes = [("OV1", 0.7)]
        analysis = _make_analysis(rate_pct=50.0, n_nodes=10)
        diag = _make_pressure_diag(under_nodes=under_nodes, over_nodes=over_nodes)
        assets = {"tank_ids": ["T1"]}
        proposals = generate_hydraulic_proposals(analysis, diag, assets, _make_readiness())
        for p in proposals:
            ok, errors = validate_proposal(p)
            assert ok, f"Invalid proposal: {errors}"

    def test_proposals_are_compatible(self):
        under_nodes = [(f"J{i}", 0.8) for i in range(5)]
        over_nodes = [("OV1", 0.7)]
        analysis = _make_analysis(rate_pct=50.0, n_nodes=10)
        diag = _make_pressure_diag(under_nodes=under_nodes, over_nodes=over_nodes)
        assets = {"tank_ids": ["T1"]}
        proposals = generate_hydraulic_proposals(analysis, diag, assets, _make_readiness())
        score = compatibility_score(proposals)
        assert score == 1.0, f"Proposals have conflicts, score={score}"

    def test_unqualified_data_reduces_aggressiveness(self):
        analysis = _make_analysis(rate_pct=50.0, n_nodes=5)
        diag = _make_pressure_diag(under_nodes=[("J1", 0.9)])
        proposals = generate_hydraulic_proposals(analysis, diag, {}, _make_readiness(qualified=False))
        demand = [p for p in proposals if p["category"] == CAT_FLOW_REBALANCE]
        if demand:
            assert demand[0]["params"]["demand_multiplier"] >= 0.82


class TestBackwardCompatibility:
    """L'ancien propose_hydraulic_variants doit continuer à fonctionner."""

    def test_returns_three_variants(self):
        analysis = _make_analysis(rate_pct=50.0, n_nodes=10)
        diag = _make_pressure_diag(under_nodes=[("J1", 0.9)])
        variants, notes = propose_hydraulic_variants(analysis, diag, {}, "speed")
        assert len(variants) == 3
        assert variants[0]["key"] == "pilotage"
        assert variants[1]["key"] == "renforcement"
        assert variants[2]["key"] == "investissement"

    def test_notes_present(self):
        analysis = _make_analysis(rate_pct=50.0, n_nodes=5)
        variants, notes = propose_hydraulic_variants(analysis, {}, {}, "onoff")
        assert len(notes) >= 3
        assert any("Hydraulicien" in n for n in notes)

    def test_design_has_all_keys(self):
        analysis = _make_analysis(rate_pct=50.0, n_nodes=5)
        variants, _ = propose_hydraulic_variants(analysis, {}, {}, "speed")
        required_keys = {"demand_multiplier", "targeted_pipe_count", "targeted_pipe_upsize_factor",
                         "global_upsize_factor", "global_roughness_factor", "tank_diameter_factor",
                         "tank_level_delta_m", "pump_speed_delta", "schedule_rules"}
        for v in variants:
            assert required_keys.issubset(v["design"].keys())

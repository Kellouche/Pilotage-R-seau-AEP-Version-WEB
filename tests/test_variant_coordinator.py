"""Tests pour core/variant_coordinator.py — assemblage de variantes."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.variant_coordinator import (
    build_variants,
    _proposals_to_design,
    coordinator_report,
    _variants_are_different,
)
from core.modification_proposal import (
    create_proposal,
    CAT_DIAMETER_UP,
    CAT_ROUGHNESS_REHAB,
    CAT_VALVE_ADD,
    CAT_FLOW_REBALANCE,
    CAT_PUMP_SPEED,
    CAT_PUMP_SCHEDULE,
    CAT_TANK_ADJUST,
    COST_LOW,
    COST_MEDIUM,
    COST_HIGH,
)


def _make_hydraulic_proposals(n=3):
    return [
        create_proposal(
            agent="hydraulique",
            category=CAT_DIAMETER_UP,
            target_elements=[f"P{i}"],
            params={"upsize_factor": 1.10 + i * 0.05, "pipe_count": 1},
            expected_effect=f"Augmenter P{i}",
            expected_pressure_gain=5.0 - i,
            cost_level=COST_MEDIUM,
        )
        for i in range(n)
    ]


class TestBuildVariants:
    def test_empty_proposals(self):
        assert build_variants([]) == []

    def test_single_proposal_creates_one_variant(self):
        proposals = [
            create_proposal(agent="h", category=CAT_FLOW_REBALANCE,
                            target_elements=["__global__"],
                            params={"demand_multiplier": 0.92},
                            expected_effect="Réduire demande",
                            expected_pressure_gain=10.0,
                            cost_level=COST_LOW),
        ]
        variants = build_variants(proposals)
        assert len(variants) >= 1
        assert variants[0]["proposal_count"] >= 1

    def test_max_four_variants(self):
        proposals = _make_hydraulic_proposals(20) + [
            create_proposal(agent="p", category=CAT_PUMP_SPEED,
                            target_elements=["PU1"],
                            params={"speed_delta": 0.05},
                            expected_effect="Ajuster pompe",
                            expected_pressure_gain=8.0,
                            cost_level=COST_LOW),
        ]
        variants = build_variants(proposals)
        assert len(variants) <= 4

    def test_variants_have_required_keys(self):
        proposals = _make_hydraulic_proposals(3)
        variants = build_variants(proposals)
        for v in variants:
            assert "key" in v
            assert "label" in v
            assert "proposals" in v
            assert "design" in v
            assert "total_gain" in v
            assert "compatibility" in v
            assert "agents" in v

    def test_variants_are_different(self):
        proposals = _make_hydraulic_proposals(10) + [
            create_proposal(agent="p", category=CAT_PUMP_SPEED,
                            target_elements=["PU1"],
                            params={"speed_delta": 0.05},
                            expected_effect="Pompe",
                            expected_pressure_gain=8.0,
                            cost_level=COST_LOW),
            create_proposal(agent="h", category=CAT_TANK_ADJUST,
                            target_elements=["TANK1"],
                            params={"diameter_factor": 1.15},
                            expected_effect="Bâche",
                            expected_pressure_gain=3.0,
                            cost_level=COST_HIGH),
        ]
        variants = build_variants(proposals)
        if len(variants) >= 2:
            for i in range(len(variants)):
                for j in range(i + 1, len(variants)):
                    assert _variants_are_different(variants[i]["proposals"], variants[j]["proposals"])

    def test_variants_sorted_by_cost_tiers(self):
        proposals = [
            create_proposal(agent="h", category=CAT_FLOW_REBALANCE,
                            target_elements=["__global__"],
                            params={"demand_multiplier": 0.95},
                            expected_effect="Léger",
                            expected_pressure_gain=3.0,
                            cost_level=COST_LOW),
            create_proposal(agent="h", category=CAT_DIAMETER_UP,
                            target_elements=["P1", "P2"],
                            params={"upsize_factor": 1.20, "pipe_count": 2},
                            expected_effect="Moyen",
                            expected_pressure_gain=10.0,
                            cost_level=COST_MEDIUM),
            create_proposal(agent="h", category=CAT_ROUGHNESS_REHAB,
                            target_elements=["__all_pipes__"],
                            params={"roughness_factor": 1.10},
                            expected_effect="Lourd",
                            expected_pressure_gain=20.0,
                            cost_level=COST_HIGH),
        ]
        variants = build_variants(proposals)
        assert len(variants) >= 1
        # The first variant should have lower-cost proposals
        v1 = variants[0]
        assert all(p["cost_level"] <= COST_LOW for p in v1["proposals"])

    def test_no_duplicate_proposals_across_variants(self):
        proposals = _make_hydraulic_proposals(5)
        variants = build_variants(proposals)
        seen = set()
        for v in variants:
            for p in v["proposals"]:
                key = (p["category"], tuple(sorted(p["target_elements"])))
                assert key not in seen, f"Duplicate proposal across variants: {key}"
                seen.add(key)


class TestProposalsToDesign:
    def test_demand_multiplier(self):
        proposals = [
            create_proposal(agent="h", category=CAT_FLOW_REBALANCE,
                            target_elements=["__global__"],
                            params={"demand_multiplier": 0.85}),
        ]
        design = _proposals_to_design(proposals)
        assert design["demand_multiplier"] == 0.85

    def test_pipe_upsize(self):
        proposals = [
            create_proposal(agent="h", category=CAT_DIAMETER_UP,
                            target_elements=["P1"],
                            params={"upsize_factor": 1.25, "pipe_count": 5}),
        ]
        design = _proposals_to_design(proposals)
        assert design["targeted_pipe_upsize_factor"] == 1.25
        assert design["targeted_pipe_count"] == 5

    def test_combined_design(self):
        proposals = [
            create_proposal(agent="h", category=CAT_FLOW_REBALANCE,
                            target_elements=["__global__"],
                            params={"demand_multiplier": 0.82}),
            create_proposal(agent="h", category=CAT_DIAMETER_UP,
                            target_elements=["P1"],
                            params={"upsize_factor": 1.20, "pipe_count": 3}),
            create_proposal(agent="p", category=CAT_PUMP_SPEED,
                            target_elements=["PU1"],
                            params={"speed_delta": 0.08}),
            create_proposal(agent="h", category=CAT_ROUGHNESS_REHAB,
                            target_elements=["__all_pipes__"],
                            params={"roughness_factor": 1.10}),
        ]
        design = _proposals_to_design(proposals)
        assert design["demand_multiplier"] == 0.82
        assert design["targeted_pipe_count"] == 3
        assert design["pump_speed_delta"] == pytest.approx(0.08)
        assert design["global_roughness_factor"] == 1.10
        assert design["schedule_rules"] is False

    def test_pump_schedule_ne_manoeuvre_aucune_conduite(self):
        proposals = [
            create_proposal(agent="p", category=CAT_PUMP_SCHEDULE,
                            target_elements=["PU1"],
                            params={"action": "extend_hours"}),
        ]
        design = _proposals_to_design(proposals)
        assert design["schedule_rules"] is False


class TestCoordinatorReport:
    def test_report_content(self):
        proposals = _make_hydraulic_proposals(2)
        variants = build_variants(proposals)
        report = coordinator_report(variants, proposals)
        assert "propositions reçues" in report
        assert "variante" in report.lower()

    def test_empty_report(self):
        report = coordinator_report([], [])
        assert "0 proposition" in report

"""Tests pour core/modification_proposal.py — modèle de propositions multi-agent."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.modification_proposal import (
    create_proposal,
    validate_proposal,
    proposals_conflict,
    total_gain,
    proposals_share_elements,
    compatibility_score,
    deduplicate,
    filter_by_agent,
    filter_by_category_group,
    sort_by_gain,
    to_summary,
    CAT_DIAMETER_UP,
    CAT_DIAMETER_DOWN,
    CAT_VALVE_ADD,
    CAT_VALVE_REMOVE,
    CAT_VALVE_OPEN,
    CAT_VALVE_CLOSE,
    CAT_PUMP_SPEED,
    CAT_PUMP_SCHEDULE,
    CAT_PUMP_EFFICIENCY,
    CAT_ROUGHNESS_REHAB,
    HYDRAULIC_CATEGORIES,
    PRESSURE_CATEGORIES,
    ENERGY_CATEGORIES,
    COST_LOW,
    COST_MEDIUM,
    COST_HIGH,
    PRIORITY_URGENT,
    PRIORITY_IMPORTANT,
    PRIORITY_SUGGESTED,
)


class TestCreateProposal:
    def test_basic_creation(self):
        p = create_proposal(
            agent="hydraulique",
            category=CAT_DIAMETER_UP,
            target_elements=["P1", "P2"],
            params={"factor": 1.25},
            expected_effect="Augmenter débit branche nord",
            expected_pressure_gain=5.0,
            expected_velocity_gain=2.0,
            cost_level=COST_MEDIUM,
            priority=PRIORITY_IMPORTANT,
        )
        assert p["agent"] == "hydraulique"
        assert p["category"] == CAT_DIAMETER_UP
        assert p["target_elements"] == ["P1", "P2"]
        assert p["params"] == {"factor": 1.25}
        assert p["expected_pressure_gain"] == 5.0
        assert p["expected_velocity_gain"] == 2.0
        assert p["cost_level"] == COST_MEDIUM

    def test_defaults(self):
        p = create_proposal(agent="pression", category=CAT_PUMP_SPEED)
        assert p["target_elements"] == []
        assert p["params"] == {}
        assert p["expected_pressure_gain"] == 0.0
        assert p["expected_velocity_gain"] == 0.0
        assert p["cost_level"] == COST_MEDIUM
        assert p["priority"] == PRIORITY_IMPORTANT

    def test_invalid_category_raises(self):
        with pytest.raises(ValueError, match="Catégorie inconnue"):
            create_proposal(agent="test", category="invalid_cat")

    def test_invalid_cost_raises(self):
        with pytest.raises(ValueError, match="coût"):
            create_proposal(agent="test", category=CAT_DIAMETER_UP, cost_level=99)

    def test_invalid_priority_raises(self):
        with pytest.raises(ValueError, match="Priorité"):
            create_proposal(agent="test", category=CAT_DIAMETER_UP, priority=99)

    def test_immutable_targets(self):
        targets = ["P1", "P2"]
        p = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=targets)
        targets.append("P3")
        assert p["target_elements"] == ["P1", "P2"]


class TestValidateProposal:
    def test_valid_proposal(self):
        p = create_proposal(agent="h", category=CAT_VALVE_ADD, target_elements=["V1"])
        ok, errors = validate_proposal(p)
        assert ok is True
        assert errors == []

    def test_missing_fields(self):
        ok, errors = validate_proposal({"category": CAT_DIAMETER_UP})
        assert ok is False
        assert any("agent" in e for e in errors)
        assert any("expected_effect" in e for e in errors)

    def test_not_a_dict(self):
        ok, errors = validate_proposal("not a dict")
        assert ok is False

    def test_non_numeric_gain(self):
        # create_proposal raises ValueError for non-numeric gain
        with pytest.raises(ValueError):
            create_proposal(
                agent="h",
                category=CAT_DIAMETER_UP,
                expected_pressure_gain="invalid",
            )
        # validate_proposal catches non-numeric on raw dicts
        p = {"agent": "h", "category": CAT_DIAMETER_UP, "expected_effect": "x",
             "expected_pressure_gain": "invalid"}
        ok, errors = validate_proposal(p)
        assert ok is False
        assert any("pressure_gain" in e for e in errors)

    def test_unknown_category(self):
        p = {"agent": "h", "category": "unknown", "expected_effect": "x"}
        ok, errors = validate_proposal(p)
        assert ok is False


class TestConflicts:
    def test_diameter_conflict_on_same_element(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_DOWN, target_elements=["P1"])
        assert proposals_conflict(p1, p2) is True

    def test_diameter_no_conflict_different_elements(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_DOWN, target_elements=["P2"])
        assert proposals_conflict(p1, p2) is False

    def test_valve_add_remove_conflict(self):
        p1 = create_proposal(agent="h", category=CAT_VALVE_ADD, target_elements=["V1"])
        p2 = create_proposal(agent="h", category=CAT_VALVE_REMOVE, target_elements=["V1"])
        assert proposals_conflict(p1, p2) is True

    def test_valve_open_close_conflict(self):
        p1 = create_proposal(agent="h", category=CAT_VALVE_OPEN, target_elements=["V1"])
        p2 = create_proposal(agent="h", category=CAT_VALVE_CLOSE, target_elements=["V1"])
        assert proposals_conflict(p1, p2) is True

    def test_no_conflict_different_categories(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="p", category=CAT_PUMP_SPEED, target_elements=["P1"])
        assert proposals_conflict(p1, p2) is False

    def test_pump_speed_efficiency_conflict(self):
        p1 = create_proposal(agent="p", category=CAT_PUMP_SPEED, target_elements=["PU1"])
        p2 = create_proposal(agent="e", category=CAT_PUMP_EFFICIENCY, target_elements=["PU1"])
        assert proposals_conflict(p1, p2) is True


class TestGain:
    def test_total_gain(self):
        p = create_proposal(
            agent="h",
            category=CAT_DIAMETER_UP,
            expected_pressure_gain=10.0,
            expected_velocity_gain=4.0,
        )
        assert total_gain(p) == 10.0 + 0.5 * 4.0  # = 12.0

    def test_zero_gain(self):
        p = create_proposal(agent="h", category=CAT_DIAMETER_UP)
        assert total_gain(p) == 0.0


class TestShareElements:
    def test_shared(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1", "P2"])
        p2 = create_proposal(agent="h", category=CAT_ROUGHNESS_REHAB, target_elements=["P2", "P3"])
        assert proposals_share_elements(p1, p2) is True

    def test_not_shared(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P2"])
        assert proposals_share_elements(p1, p2) is False


class TestCompatibilityScore:
    def test_empty(self):
        assert compatibility_score([]) == 1.0

    def test_single(self):
        p = create_proposal(agent="h", category=CAT_DIAMETER_UP)
        assert compatibility_score([p]) == 1.0

    def test_compatible_pair(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="p", category=CAT_PUMP_SPEED, target_elements=["PU1"])
        assert compatibility_score([p1, p2]) == 1.0

    def test_conflicting_pair(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_DOWN, target_elements=["P1"])
        assert compatibility_score([p1, p2]) == 0.0

    def test_mixed(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_DOWN, target_elements=["P1"])
        p3 = create_proposal(agent="p", category=CAT_PUMP_SPEED, target_elements=["PU1"])
        # 3 pairs: (p1,p2)=conflict, (p1,p3)=ok, (p2,p3)=ok -> 1/3 conflicts
        score = compatibility_score([p1, p2, p3])
        assert score == pytest.approx(2.0 / 3.0)


class TestDeduplicate:
    def test_removes_duplicates(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p3 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P2"])
        result = deduplicate([p1, p2, p3])
        assert len(result) == 2

    def test_no_duplicates(self):
        p1 = create_proposal(agent="h", category=CAT_DIAMETER_UP, target_elements=["P1"])
        p2 = create_proposal(agent="p", category=CAT_PUMP_SPEED, target_elements=["PU1"])
        result = deduplicate([p1, p2])
        assert len(result) == 2


class TestFilters:
    def test_filter_by_agent(self):
        proposals = [
            create_proposal(agent="hydraulique", category=CAT_DIAMETER_UP),
            create_proposal(agent="pression", category=CAT_PUMP_SPEED),
            create_proposal(agent="hydraulique", category=CAT_VALVE_ADD),
        ]
        result = filter_by_agent(proposals, "hydraulique")
        assert len(result) == 2
        assert all(p["agent"] == "hydraulique" for p in result)

    def test_filter_by_category_group(self):
        proposals = [
            create_proposal(agent="h", category=CAT_DIAMETER_UP),
            create_proposal(agent="p", category=CAT_PUMP_SPEED),
            create_proposal(agent="h", category=CAT_VALVE_ADD),
        ]
        result = filter_by_category_group(proposals, HYDRAULIC_CATEGORIES)
        assert len(result) == 2

    def test_sort_by_gain(self):
        proposals = [
            create_proposal(agent="h", category=CAT_DIAMETER_UP, expected_pressure_gain=2.0),
            create_proposal(agent="h", category=CAT_VALVE_ADD, expected_pressure_gain=10.0),
            create_proposal(agent="h", category=CAT_ROUGHNESS_REHAB, expected_pressure_gain=5.0),
        ]
        sorted_p = sort_by_gain(proposals)
        assert sorted_p[0]["expected_pressure_gain"] == 10.0
        assert sorted_p[2]["expected_pressure_gain"] == 2.0


class TestSummary:
    def test_to_summary(self):
        proposals = [
            create_proposal(
                agent="hydraulique",
                category=CAT_DIAMETER_UP,
                target_elements=["P1", "P2", "P3", "P4"],
                expected_effect="Renforcement branche",
                expected_pressure_gain=5.0,
                expected_velocity_gain=1.0,
                cost_level=COST_LOW,
            ),
        ]
        text = to_summary(proposals)
        assert "hydraulique" in text
        assert "diameter_up" in text
        assert "P1" in text
        assert "P4" not in text  # truncated to 3 elements
        assert "+5.0P" in text

    def test_empty_summary(self):
        assert to_summary([]) == ""

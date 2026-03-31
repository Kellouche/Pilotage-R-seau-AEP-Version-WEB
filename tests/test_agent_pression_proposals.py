"""Tests pour agents/agent_pression.py — generate_pressure_proposals."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.agent_pression import generate_pressure_proposals
from core.modification_proposal import (
    validate_proposal,
    compatibility_score,
    CAT_PUMP_SPEED,
    CAT_PUMP_SCHEDULE,
    CAT_BOOSTER_ADD,
)


def _make_diag(under=None, over=None, recurrence_ratio=0.0):
    return {
        "persistent_under_nodes": under or [],
        "persistent_over_nodes": over or [],
        "recurrence": recurrence_ratio > 0.20,
        "recurrence_ratio": recurrence_ratio,
    }


class TestGeneratePressureProposals:
    def test_no_issues_no_proposals(self):
        proposals = generate_pressure_proposals({}, _make_diag(), has_pump=True, mode_pompe="speed")
        assert len(proposals) == 0

    def test_under_pressure_with_pump_speed(self):
        diag = _make_diag(under=[("J1", 0.9), ("J2", 0.8)], recurrence_ratio=0.5)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_SPEED in cats
        pump_p = [p for p in proposals if p["category"] == CAT_PUMP_SPEED][0]
        assert pump_p["params"]["direction"] == "increase"
        assert pump_p["expected_pressure_gain"] > 0

    def test_over_pressure_with_pump_speed(self):
        diag = _make_diag(over=[("J1", 0.9), ("J2", 0.7)], recurrence_ratio=0.5)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_SPEED in cats
        pump_p = [p for p in proposals if p["category"] == CAT_PUMP_SPEED][0]
        assert pump_p["params"]["direction"] == "decrease"

    def test_mixed_pressure(self):
        diag = _make_diag(
            under=[("J1", 0.9)],
            over=[("J2", 0.8)],
            recurrence_ratio=0.5,
        )
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        pump_p = [p for p in proposals if p["category"] == CAT_PUMP_SPEED]
        assert len(pump_p) == 1
        assert pump_p[0]["params"]["direction"] == "increase"
        assert "conflict_note" in pump_p[0]["params"]

    def test_onoff_mode_no_speed_proposal(self):
        diag = _make_diag(under=[("J1", 0.9)], recurrence_ratio=0.5)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="onoff")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_SPEED not in cats

    def test_schedule_proposal_high_recurrence(self):
        diag = _make_diag(under=[("J1", 0.9)], recurrence_ratio=0.3)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_SCHEDULE in cats

    def test_no_schedule_low_recurrence(self):
        diag = _make_diag(under=[("J1", 0.9)], recurrence_ratio=0.05)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_SCHEDULE not in cats

    def test_booster_without_pump(self):
        diag = _make_diag(under=[(f"J{i}", 0.9) for i in range(8)], recurrence_ratio=0.5)
        proposals = generate_pressure_proposals({}, diag, has_pump=False)
        cats = [p["category"] for p in proposals]
        assert CAT_BOOSTER_ADD in cats
        booster = [p for p in proposals if p["category"] == CAT_BOOSTER_ADD][0]
        assert len(booster["target_elements"]) <= 5

    def test_no_booster_with_pump(self):
        diag = _make_diag(under=[(f"J{i}", 0.9) for i in range(8)], recurrence_ratio=0.5)
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_BOOSTER_ADD not in cats

    def test_all_proposals_valid(self):
        diag = _make_diag(
            under=[(f"J{i}", 0.9) for i in range(5)],
            over=[("OV1", 0.7)],
            recurrence_ratio=0.3,
        )
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        for p in proposals:
            ok, errors = validate_proposal(p)
            assert ok, f"Invalid: {errors}"

    def test_proposals_compatible(self):
        diag = _make_diag(
            under=[(f"J{i}", 0.9) for i in range(5)],
            recurrence_ratio=0.3,
        )
        proposals = generate_pressure_proposals({}, diag, has_pump=True, mode_pompe="speed")
        assert compatibility_score(proposals) == 1.0

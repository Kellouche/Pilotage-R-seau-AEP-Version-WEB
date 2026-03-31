"""Tests pour agents/agent_energie.py — generate_energy_proposals."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.agent_energie import generate_energy_proposals
from core.modification_proposal import (
    validate_proposal,
    compatibility_score,
    CAT_VARIABLE_SPEED,
    CAT_PUMP_EFFICIENCY,
)


class TestGenerateEnergyProposals:
    def test_no_pump_no_proposals(self):
        proposals = generate_energy_proposals({}, has_pump=False)
        assert len(proposals) == 0

    def test_oscillation_onoff_triggers_vsd(self):
        diag = {"oscillation": True, "stuck_consigne": False, "capacity_warning": False,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="onoff")
        cats = [p["category"] for p in proposals]
        assert CAT_VARIABLE_SPEED in cats

    def test_oscillation_speed_no_vsd(self):
        diag = {"oscillation": True, "stuck_consigne": False, "capacity_warning": False,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        vsd = [p for p in proposals if p["category"] == CAT_VARIABLE_SPEED and "convert_to" in p.get("params", {})]
        assert len(vsd) == 0

    def test_capacity_warning_triggers_efficiency(self):
        diag = {"oscillation": False, "stuck_consigne": False, "capacity_warning": True,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_EFFICIENCY in cats

    def test_stuck_triggers_efficiency(self):
        diag = {"oscillation": False, "stuck_consigne": True, "capacity_warning": False,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_PUMP_EFFICIENCY in cats

    def test_high_velocity_speed_mode(self):
        diag = {"oscillation": False, "stuck_consigne": False, "capacity_warning": False,
                "persistent_high_velocity_nodes": [("V1", 0.9), ("V2", 0.8)],
                "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="speed")
        cats = [p["category"] for p in proposals]
        assert CAT_VARIABLE_SPEED in cats

    def test_no_oscillation_no_capacity_no_proposals(self):
        diag = {"oscillation": False, "stuck_consigne": False, "capacity_warning": False,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="speed")
        assert len(proposals) == 0

    def test_all_valid(self):
        diag = {"oscillation": True, "stuck_consigne": True, "capacity_warning": False,
                "persistent_high_velocity_nodes": [("V1", 0.9)],
                "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="onoff")
        for p in proposals:
            ok, errors = validate_proposal(p)
            assert ok, f"Invalid: {errors}"

    def test_compatible(self):
        diag = {"oscillation": True, "stuck_consigne": True, "capacity_warning": False,
                "persistent_high_velocity_nodes": [], "persistent_low_velocity_nodes": []}
        proposals = generate_energy_proposals(diag, has_pump=True, mode_pompe="onoff")
        assert compatibility_score(proposals) == 1.0

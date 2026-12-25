"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Seuil de récurrence : la page l'envoie en pourcentage (30), les profils en proportion (0,2). Lu tel quel,
        « 30 » n'était jamais atteint et aucun nœud n'était jugé en défaut persistant.
"""

import pytest

from agents.agent_pression import diagnostiquer_persistance_pression
from core.simulation_pipeline import part_du_temps
from web_core.config_simulation import construire_config


@pytest.mark.parametrize('seuil, part', [(30, 0.30), (30.0, 0.30), (0.2, 0.2), (100, 1.0), (1, 0.01), (0.10, 0.10), (0, 0.0)])
def test_part_du_temps(seuil, part):
    assert part_du_temps(seuil) == pytest.approx(part)


def test_noeud_en_defaut_la_moitie_du_temps_avec_le_seuil_de_la_page():
    seuil = part_du_temps(construire_config({})['seuil_recurrence_pression'])
    noeuds = [{'node': n, 'steps': 24, 'non_ok_count': u, 'under_count': u, 'over_count': 0} for n, u in (('A', 12), ('B', 3))]
    diag = diagnostiquer_persistance_pression([{'analysis': {'steps_valid': 24, 'steps_non_ok': 12, 'node_non_conformity': noeuds}}], seuil)
    assert diag['recurrence'] is True and diag['persistent_under_nodes'] == [('A', 0.5)]

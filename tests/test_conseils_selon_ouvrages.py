"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Les conseils des agents ne citent que des ouvrages présents dans le réseau (ADR 0026).
"""

import re

import pytest

from core.agent_conference import build_agent_conference
from core.decision_intelligence import classify_action_horizon, detect_agent_contradictions
from core.network_inventory import sans_pompage, sans_vanne_de_regulation
from core.reporting import actions_exploitation, actions_techniques

POMPE = re.compile(r'pomp|variateur|ON/OFF|H-Q|consigne(?!s des PRV)|MARCHE|ARRÊT|rampe', re.IGNORECASE)
VANNE = re.compile(r'réglages? des (?:PRV|vannes)|vannes de régulation|Recalage', re.IGNORECASE)
DIAG_P = {'recurrence': True, 'persistent_under_nodes': [('N1', 1.0)], 'persistent_over_nodes': [('N2', 1.0)]}
DIAG_E = {'recurrence': True, 'stuck_consigne': True, 'oscillation': True, 'capacity_warning': True,
          'persistent_low_velocity_nodes': [('N3', 1.0)], 'persistent_high_velocity_nodes': [('N4', 1.0)]}
ANALYSE = {'under': [('N1', 5.0)], 'over': [('N2', 90.0)], 'min_node': 'N1', 'max_node': 'N2', 'time_hour': 2.0,
           'velocity_low_nodes': [], 'velocity_high_nodes': []}
RAPIDE = [{'node': 'N4', 'low_count': 0, 'high_count': 5, 'windows': ['H+0 -> H+3']}]


def inventaire(pompes, vannes, **plus):
    return {'pump_count': pompes, 'has_pump': pompes > 0, 'valve_count': vannes, 'has_prv': vannes > 0, 'has_psv': False, **plus}


def phrases(assets, mode='onoff'):
    conference = build_agent_conference(ANALYSE, DIAG_P, DIAG_E, RAPIDE, mode, assets, {}, 20, 70)
    return (actions_techniques(ANALYSE, [], mode, DIAG_P, DIAG_E, assets)
            + actions_exploitation(ANALYSE, [], 1, mode, 20, 70, sans_pompe=sans_pompage(assets), sans_vanne=sans_vanne_de_regulation(assets))
            + conference['technical_actions'] + conference['operations_actions'] + [conference['coordinator_decision']])


@pytest.mark.parametrize('mode', ['onoff', 'speed'])
def test_reseau_sans_pompe_ni_vanne(mode):
    textes = phrases(inventaire(0, 0), mode)
    assert not [t for t in textes if POMPE.search(t) or VANNE.search(t)]
    assert "Surpression sur N2: réduire temporairement la pression d'alimentation du secteur et contrôler la pression obtenue." in textes
    assert any("proposer l'installation d'une vanne PRV" in t for t in textes)   # un ouvrage à créer reste proposé


def test_vanne_sans_pompe():
    textes = phrases(inventaire(0, 2))
    assert not [t for t in textes if POMPE.search(t)]
    assert 'Surpression sur N2: contrôler les réglages des vannes de régulation.' in textes


def test_pompe_sans_vanne():
    textes = phrases(inventaire(1, 0))
    assert not [t for t in textes if VANNE.search(t)]
    assert 'Surpression sur N2: abaisser temporairement la consigne pompe et contrôler la pression obtenue.' in textes
    assert any('variateur de vitesse sur la pompe principale' in t for t in textes)


def test_pompe_et_vanne_phrases_inchangees():
    textes = phrases(inventaire(1, 1))
    assert ('Surpression sur N2: abaisser temporairement la consigne pompe et contrôler les réglages des vannes de '
            'régulation.') in textes
    assert "Vérifier le réglage des PRV et réaliser un basculement de secteur si une alternative d'alimentation existe." in textes


@pytest.mark.parametrize('pompes, vannes', [(0, 0), (0, 1), (1, 0), (1, 1)])
def test_surpression_toujours_immediate(pompes, vannes):
    """La reformulation ne doit pas faire reculer l'action dans le temps : l'horizon se lit dans la phrase."""
    conference = build_agent_conference(ANALYSE, DIAG_P, DIAG_E, RAPIDE, 'onoff', inventaire(pompes, vannes), {}, 20, 70)
    surpressions = [t for t in conference['operations_actions'] if t.startswith('Surpression')]
    assert surpressions and {classify_action_horizon(t) for t in surpressions} == {'immediat_0_24h'}


def test_renouveler_l_eau_ne_contredit_pas_une_consigne():
    purge = "Agent Pression: prévoir purge sectorielle pour augmenter le renouvellement."
    baisse = "Surpression sur N2: abaisser temporairement la consigne pompe et contrôler la pression obtenue."
    assert detect_agent_contradictions([purge], [baisse])['count'] == 0
    assert detect_agent_contradictions(["Augmenter la consigne de la pompe P1."], [baisse])['count'] == 1


def test_inventaire_inconnu_ou_pompage_exterieur():
    assert not sans_pompage(None) and not sans_pompage({}) and not sans_vanne_de_regulation({})
    assert not sans_pompage(inventaire(0, 0, has_external_pumping=True))


def test_profil_ecrit_en_clair():
    from core.reporting import _profil_lisible
    assert _profil_lisible(None) == _profil_lisible('MODELE') == 'celui du modèle' and _profil_lisible('DOMESTIQUE') == 'DOMESTIQUE'

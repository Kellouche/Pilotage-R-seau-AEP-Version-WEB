"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-21
Date de modification : 2026-12-22
Objet : Indice de gravité continu d'un scénario (core.decision_intelligence.indicateurs_scenario) :
        nul pour un réseau conforme, maximal pour un réseau très dégradé, et strictement croissant
        quand la pression baisse ou que les vitesses sortent de plage.
"""

from core.decision_intelligence import indicateurs_scenario

SEUILS = {'seuil': 25, 'seuil_max': 60, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2.0}


def test_reseau_conforme_score_nul():
    ind = indicateurs_scenario(
        {'N1': {'min': 30, 'max': 40}, 'N2': {'min': 26, 'max': 28}},
        {'L1': {'max': 1.0}, 'L2': {'max': 0.5}},
        SEUILS,
    )
    assert ind['score'] == 0.0
    assert ind['service_pct'] == 100.0
    assert ind['deficit_moyen_m'] == 0.0
    assert ind['noeuds'] == 2 and ind['liens'] == 2


def test_reseau_tres_degrade_score_eleve():
    ind = indicateurs_scenario(
        {'N1': {'min': -5, 'max': 10}, 'N2': {'min': 5, 'max': 15}},
        {'L1': {'max': 3.0}},
        SEUILS,
    )
    assert ind['score'] >= 80
    assert ind['service_pct'] == 0.0
    assert ind['noeuds_depression'] == 1
    assert ind['vitesse_sur_pct'] == 100.0


def test_score_croit_quand_la_pression_baisse():
    nuit = indicateurs_scenario({'N1': {'min': 32, 'max': 36}}, {'L1': {'max': 0.8}}, SEUILS)
    normal = indicateurs_scenario({'N1': {'min': 20, 'max': 30}}, {'L1': {'max': 1.2}}, SEUILS)
    pointe = indicateurs_scenario({'N1': {'min': 8, 'max': 26}}, {'L1': {'max': 2.6}}, SEUILS)
    assert nuit['score'] < normal['score'] < pointe['score']


def test_mediane_et_service_suivent_les_seuils():
    ind = indicateurs_scenario(
        {'A': {'min': 30, 'max': 35}, 'B': {'min': 10, 'max': 20}, 'C': {'min': 20, 'max': 22}},
        {},
        SEUILS,
    )
    assert ind['service_pct'] == 33.3
    assert ind['pression_mediane_m'] == 20.0

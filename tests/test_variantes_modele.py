"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Modèle fabriqué pour une variante : tout ce qui est annoncé s'y trouve, sur le bon élément, et rien
        d'autre ne change. Les valeurs sont relues dans EPANET.
"""

import numpy as np
import pytest

from core.epanet_interface import charger_reseau
from core.future_network import build_future_inp
from core.variant_coordinator import _proposals_to_design, propositions_non_simulees, variante_sans_calcul

# Deux branches : C2, étroite, fait perdre la pression de N3 ; C5 est dessinée de l'aval vers l'amont.
MODELE = """[JUNCTIONS]
 N1 10 5
 N2 10 5
 N3 12 20
 N4 -40 10
[RESERVOIRS]
 R1 60
[TANKS]
 T1 45 6 0 12 8 0
[PIPES]
 C1 R1 N1 500 300 {rug} 0 Open
 C2 N1 N2 1500 110 {rug} 0 Open
 C3 N2 N3 100 200 {rug} 0 Open
 C4 T1 N1 300 200 {rug} 0 Open
 C5 N4 N1 400 200 {rug} 0 Open
[PATTERNS]
 1 1 1
[RULES]
RULE CLIENT
IF SYSTEM CLOCKTIME >= 02:00
THEN PIPE C4 STATUS = OPEN
PRIORITY 1

[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss {formule}
 Pattern 1
 Demand Multiplier 0.5
[END]
"""


def etat(chemin) -> dict:
    wn = charger_reseau(str(chemin))
    try:
        r = wn.getComputedHydraulicTimeSeries()
        liens, noeuds = [str(x) for x in wn.getLinkNameID()], [str(x) for x in wn.getNodeNameID()]
        return {
            'diametres': dict(zip(liens, np.round(np.asarray(wn.getLinkDiameter(), dtype=float), 2).tolist())),
            'rugosites': dict(zip(liens, np.round(np.asarray(wn.getLinkRoughnessCoeff(), dtype=float), 4).tolist())),
            'types': dict(zip(liens, wn.getLinkType())), 'regles': int(wn.getRuleCount()),
            'demande': float(wn.getOptionsPatternDemandMultiplier()),
            'reservoir': (round(float(wn.getNodeTankDiameter(wn.getNodeIndex('T1'))), 2),
                          round(float(wn.getNodeTankMaximumWaterLevel(wn.getNodeIndex('T1'))), 2)),
            'heures': np.asarray(r.Time) / 3600,
            'pression': {n: np.asarray(r.Pressure)[:, i] for i, n in enumerate(noeuds)},
        }
    finally:
        wn.unload()


@pytest.fixture
def variante(tmp_path):
    def fabriquer(design, diag=None, formule='H-W', rug=130, **options):
        source, sortie = tmp_path / 'm.inp', tmp_path / 'v.inp'
        source.write_text(MODELE.format(formule=formule, rug=rug), encoding='utf-8')
        r = build_future_inp(inp_path=str(source), output_inp_path=str(sortie), pump_id=None, mode_pompe='speed', consigne=1.0,
                             pressure_diag=diag or {}, seuil_min=20, seuil_max=70, pressure_mean_nonconformity=50,
                             variant_name=options.pop('nom', 'renforcement'), design=design, **options)
        return r, etat(source), etat(sortie)
    return fabriquer


NEUTRE = _proposals_to_design([])
SOUS_PRESSION = {'persistent_under_nodes': [('N3', 1.0)]}
SURPRESSION = {'persistent_over_nodes': [('N4', 1.0)]}


def test_agrandit_la_conduite_annoncee_et_aucune_autre(variante):
    r, avant, apres = variante({**NEUTRE, 'targeted_pipe_count': 1, 'targeted_pipe_upsize_factor': 1.5}, SOUS_PRESSION)
    assert r['actions'] == ['C2: diamètre augmenté de 110.0 à 165.0 mm (renforcement sous-pression).']
    assert apres['diametres'] == {**avant['diametres'], 'C2': 165.0}
    assert apres['pression']['N3'].min() > avant['pression']['N3'].min() + 1


def test_variante_sans_modification(variante):
    r, avant, apres = variante(dict(NEUTRE), {**SOUS_PRESSION, **SURPRESSION}, nom='investissement')
    assert r['modifie'] is False and 'Aucun organe' in r['actions'][0]
    assert (apres['diametres'], apres['types'], apres['demande']) == (avant['diametres'], avant['types'], avant['demande'])


@pytest.mark.parametrize('formule, rug, attendu', [('H-W', 130, 143.0), ('D-W', 0.22, 0.2)])
def test_rehabilitation_rend_les_conduites_plus_lisses(variante, formule, rug, attendu):
    r, avant, apres = variante({**NEUTRE, 'global_roughness_factor': 1.1}, formule=formule, rug=rug)
    assert set(apres['rugosites'].values()) == {attendu} and apres['diametres'] == avant['diametres']
    assert '5 conduites' in r['actions'][0] and apres['pression']['N3'].min() > avant['pression']['N3'].min()


def test_demande_et_reservoir(variante):
    r, avant, apres = variante({**NEUTRE, 'demand_multiplier': 0.8, 'tank_diameter_factor': 1.25, 'tank_level_delta_m': 1.5})
    assert apres['demande'] == pytest.approx(0.8 * avant['demande']) == pytest.approx(0.4)
    assert (avant['reservoir'], apres['reservoir']) == ((8.0, 12.0), (10.0, 13.5))
    assert any(a.startswith('T1: capacité stockage renforcée (diamètre x1.25, niveau max +1.5 m)') for a in r['actions'])


def test_regulateur_pose_dans_le_sens_de_l_eau_et_regle_par_heure(variante):
    r, avant, apres = variante({**NEUTRE, 'prv_count': 1, 'schedule_rules': True}, SURPRESSION, withdrawal_peaks=[{'start_hour': 7, 'end_hour': 9}])
    assert avant['pression']['N4'].min() > 70 and apres['types']['C5'] == 'PRV'
    assert apres['diametres'] == avant['diametres']       # EPANET ramène à 10 mm un organe converti
    assert apres['regles'] == avant['regles'] + 1 == 2    # la règle du client reste, la nouvelle est lue
    p = dict(zip(np.round(apres['heures'], 3), apres['pression']['N4']))
    assert [round(float(p[h]), 1) for h in (3.0, 8.0, 15.0, 23.0)] == [57.5, 61.5, 61.5, 57.5]
    assert 'dès 07:00: 61.5 m, dès 23:00: 57.5 m' in r['actions'][1]


def test_aucune_conduite_n_est_manoeuvree(variante):
    r, avant, apres = variante({**NEUTRE, 'demand_multiplier': 0.9, 'schedule_rules': True}, SOUS_PRESSION)
    assert not any('programmation horaire' in a for a in r['actions']) and apres['regles'] == avant['regles']


def test_propositions_sans_effet_dans_le_modele():
    surpresseur = {'category': 'booster_add', 'params': {}, 'expected_effect': 'Ajout surpresseur'}
    demande = {'category': 'flow_rebalance', 'params': {'demand_multiplier': 0.9}, 'expected_effect': 'Demande réduite'}
    assert propositions_non_simulees({'proposals': [surpresseur, demande]}) == ['Ajout surpresseur']
    assert variante_sans_calcul({'proposals': [surpresseur]}) and not variante_sans_calcul({'proposals': [surpresseur, demande]})
    assert not variante_sans_calcul({'design': {}})


def test_modele_de_variante_fidele_aux_propositions():
    design = _proposals_to_design([
        {'category': 'pump_speed', 'params': {'speed_delta': -0.08}},
        {'category': 'roughness_rehab', 'params': {'roughness_factor': 1.05}},
        {'category': 'valve_add', 'params': {'count': 4}},
    ])
    assert (design['pump_speed_delta'], design['global_upsize_factor'], design['prv_count']) == (-0.08, 1.0, 4)

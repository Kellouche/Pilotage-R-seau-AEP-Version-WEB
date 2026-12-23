"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Tout réseau ouvert est en unités métriques sans changer l'hydraulique (ADR 0012) : comparaison au
        calcul d'EPANET dans les unités d'origine, puissance réelle des pompes, copie enregistrée puis relue.
"""

import warnings

import numpy as np
import pytest
from epyt.epanet import epanet

from core.calage_terrain import simuler
from core.epanet_interface import calculer_series, charger_reseau
from core.inp_parser import parse_inp_file

# Réservoir, cuve, pompe, vanne de réduction de pression, émetteur : tout ce dont les unités diffèrent.
RESEAU = """[JUNCTIONS]
J1 30 0
J2 60 100
J3 20 150
J4 10 80
[RESERVOIRS]
R 40
[TANKS]
T 170 10 2 20 50 0
[PIPES]
P1 J1 J2 3000 12 {rugosite} 0 Open
P2 J2 T 2000 10 {rugosite} 0 Open
P3 J3 J4 1500 6 {rugosite} 0 Open
[PUMPS]
PU R J1 {pompe}
[VALVES]
V1 J2 J3 8 PRV 45 0
[CURVES]
C1 500 200
[EMITTERS]
J4 2
[CONTROLS]
LINK PU CLOSED IF NODE T ABOVE 15
[OPTIONS]
Units {unite}
Headloss {formule}
[TIMES]
Duration 12:00
[COORDINATES]
R 0 0
J1 1 0
J2 2 0
J3 3 0
J4 4 0
T 2 1
[END]
"""
POMPE_SEULE = """[JUNCTIONS]
J1 10 0
J2 20 {debit}
[RESERVOIRS]
R 5
[PIPES]
P1 J1 J2 1000 {diametre} 100 0 Open
[PUMPS]
PU R J1 POWER {puissance}
[OPTIONS]
Units {unite}
Headloss H-W
[COORDINATES]
R 0 0
J1 1 0
J2 2 0
[END]
"""
GRANDEURS = ['Pressure', 'Flow', 'Head', 'Velocity']


def _series_metriques(chemin):
    wn = charger_reseau(str(chemin))
    try:
        return calculer_series(wn, GRANDEURS)[0]
    finally:
        wn.unload()


def _puissance_hydraulique(chemin):
    """Puissance reçue par l'eau (kW) : P = rho.g.Q.H."""
    r = _series_metriques(chemin)
    return 9.81 * r.Flow[-1][1] / 3600 * (r.Head[-1][0] - r.Head[-1][2])


@pytest.mark.parametrize('pompe', ['HEAD C1', 'POWER 40'])
@pytest.mark.parametrize('formule, rugosite', [('H-W', 110), ('D-W', 0.85)])
def test_modele_americain_meme_hydraulique_en_metrique(tmp_path, pompe, formule, rugosite):
    inp = tmp_path / 'us.inp'
    inp.write_text(RESEAU.format(pompe=pompe, formule=formule, rugosite=rugosite, unite='GPM'), encoding='utf-8')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        brut = epanet(str(inp), display_msg=False)
        origine = brut.getComputedHydraulicTimeSeries(GRANDEURS)
        brut.unload()
    r = _series_metriques(inp)
    assert list(r.Time) == list(origine.Time)
    assert np.allclose(r.Head, np.array(origine.Head) * 0.3048, atol=0.01)
    assert np.allclose(r.Pressure, np.array(origine.Pressure) * 0.3048 / 0.4333, atol=0.05)
    assert np.allclose(r.Flow, np.array(origine.Flow) * 0.227125, atol=0.02)
    assert np.allclose(r.Velocity, np.array(origine.Velocity) * 0.3048, atol=0.001)


@pytest.mark.parametrize('unite, debit, diametre, puissance, kw', [
    ('CMH', 100, 200, 10, 10), ('GPM', 440, 8, 10, 7.457),
])
def test_la_pompe_fournit_la_puissance_declaree(tmp_path, unite, debit, diametre, puissance, kw):
    """Garde contre EPANET 2.3, qui fournit 13,4 kW pour 10 kW déclarés dans un modèle métrique."""
    inp = tmp_path / 'pompe.inp'
    inp.write_text(POMPE_SEULE.format(unite=unite, debit=debit, diametre=diametre, puissance=puissance), encoding='utf-8')
    if unite == 'CMH':
        assert _puissance_hydraulique(inp) == pytest.approx(kw, rel=0.005)
    copie = inp
    for i in range(2):   # une variante est enregistrée puis relue : la puissance ne doit pas dériver
        wn = charger_reseau(str(copie))
        copie = tmp_path / f'copie{i}.inp'
        wn.saveInputFile(str(copie))
        wn.unload()
        r = _series_metriques(copie)
        q = debit * (0.227125 if unite == 'GPM' else 1)
        assert 9.81 * q / 3600 * (r.Head[-1][0] - r.Head[-1][2]) == pytest.approx(kw, rel=0.005)


def test_geometrie_lue_en_metres_et_millimetres(tmp_path):
    inp = tmp_path / 'us.inp'
    inp.write_text(RESEAU.format(pompe='HEAD C1', formule='H-W', rugosite=110, unite='GPM'), encoding='utf-8')
    noeuds, liens, _ = parse_inp_file(str(inp))
    assert {n['id']: n for n in noeuds}['J2']['elevation'] == pytest.approx(18.288)
    conduite = {lien['id']: lien for lien in liens}['P3']
    assert (conduite['length'], conduite['diameter']) == (pytest.approx(457.2), pytest.approx(152.4))
    wn = charger_reseau(str(inp))
    try:
        assert wn.getLinkDiameter(3) == pytest.approx(152.4)
        assert wn.getLinkLength(3) == pytest.approx(457.2)
    finally:
        wn.unload()


def test_releves_terrain_compares_en_metres_et_litres(tmp_path):
    inp = tmp_path / 'us.inp'
    inp.write_text(POMPE_SEULE.format(unite='GPM', debit=440, diametre=8, puissance=10), encoding='utf-8')
    s = simuler(inp)
    assert s['demande']['J2'][0] == pytest.approx(440 / 15.850323, rel=1e-4)
    assert s['cotes']['J2'] == pytest.approx(6.096)

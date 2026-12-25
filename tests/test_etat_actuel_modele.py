"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : ADR 0027 — l'état actuel est le modèle du client tel quel ; une consigne de pompe ne change que dans une variante,
        et le fichier de la variante porte la consigne annoncée.
"""

import pytest

from agents.agent_energie import consigne_du_modele, pompe_pilotee
from core.epanet_interface import ErreurCalculEpanet, charger_reseau, lancer_simulation
from core.future_network import build_future_inp, fixer_consigne, vitesse_plafond
from core.orchestrator import run_dialogue

MODELE = """[JUNCTIONS]
 N0 10 0
 N1 10 10
 N2 12 5
[RESERVOIRS]
 R1 10
 R2 45
[PIPES]
 C1 R1 N0 10 300 130 0 Open
 C2 N1 N2 500 200 130 0 Open
 C3 R2 N2 900 150 130 0 Open
[PUMPS]
 P1 N0 N1 {pompe}
[CURVES]
 1 15 95
{plus}[TIMES]
 Duration 6:00
 Hydraulic Timestep 1:00
 Report Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


def _modele(tmp_path, pompe='HEAD 1', plus=''):
    inp = tmp_path / 'm.inp'
    inp.write_text(MODELE.format(pompe=pompe, plus=plus), encoding='utf-8')
    return str(inp)


def _pressions(inp):
    wn = charger_reseau(inp)
    try:
        return lancer_simulation(wn)['node']['pressure']
    finally:
        wn.unload()


def _dialogue(inp, mode='speed', depart=0.75, tours=1, maxi=70):
    return run_dialogue(inp, 'P1', 'N1', mode, 20, maxi, depart, 0.4, 1.2, 0.05, tours, modele_tel_quel=True)


@pytest.mark.parametrize('mode, depart, pompe, attendu', [
    ('speed', 0.75, 'HEAD 1', 1.0), ('speed', 0.75, 'HEAD 1 SPEED 0.9', 0.9), ('onoff', 0, 'HEAD 1', 1)])
def test_etat_actuel_sans_toucher_a_la_pompe(tmp_path, mode, depart, pompe, attendu):
    inp = _modele(tmp_path, pompe)
    tours = _dialogue(inp, mode, depart)
    assert len(tours) == 1 and tours[0]['consigne'] == pytest.approx(attendu)
    assert tours[0]['focus_pressure'] == pytest.approx(_pressions(inp)['N1'], abs=1e-4)


def test_pompe_fermee_reste_fermee(tmp_path):
    inp = _modele(tmp_path, plus='[STATUS]\n P1 Closed\n')
    tours = _dialogue(inp, tours=5)
    assert [t['consigne'] for t in tours] == [0.0]
    assert tours[0]['focus_pressure'] == pytest.approx(_pressions(inp)['N1'], abs=1e-4)


def test_consigne_impossible_a_calculer_ne_fait_pas_echouer(tmp_path, monkeypatch):
    """Une vitesse essayée par les agents qu'EPANET ne résout pas n'est pas retenue ; le modèle, lui, doit se calculer."""
    import core.orchestrator as o
    appels = []

    def lancer(wn):
        appels.append(1)
        if len(appels) == 2:
            raise ErreurCalculEpanet('Error 110')
        return lancer_simulation(wn)
    monkeypatch.setattr(o, 'lancer_simulation', lancer)
    assert len(_dialogue(_modele(tmp_path), tours=5, maxi=30)) == 1 and len(appels) == 2
    appels[:] = [1]
    with pytest.raises(ErreurCalculEpanet):
        _dialogue(_modele(tmp_path))


@pytest.mark.parametrize('pompe, plus, attendu', [
    ('HEAD 1', '', False), ('HEAD 1 PATTERN 7', '[PATTERNS]\n 7 1 0.8\n', True),
    ('HEAD 1', '[CONTROLS]\n LINK P1 CLOSED AT TIME 3\n', True), ('HEAD 1', '[CONTROLS]\n LINK C2 CLOSED AT TIME 3\n', False),
    ('HEAD 1', '[RULES]\nRULE 1\nIF SYSTEM TIME >= 3\nTHEN PUMP P1 STATUS IS CLOSED\n\n', True)])
def test_pompe_pilotee(tmp_path, pompe, plus, attendu):
    wn = charger_reseau(_modele(tmp_path, pompe, plus))
    try:
        assert pompe_pilotee(wn, 'P1') is attendu
    finally:
        wn.unload()


@pytest.mark.parametrize('pompe', ['HEAD 1', 'POWER 12'])
def test_fichier_de_variante_porte_la_consigne_retenue(tmp_path, pompe):
    inp = _modele(tmp_path, pompe)
    avant = _pressions(inp)
    actions = fixer_consigne(inp, 'P1', 'speed', 0.8, ['Pompe P1: consigne initiale réglée à 0.92.', 'autre action'])
    assert actions == ['Pompe P1: consigne initiale réglée à 0.80.', 'autre action']
    wn = charger_reseau(inp)
    try:
        assert consigne_du_modele(wn, 'P1', 'speed') == pytest.approx(0.8)
    finally:
        wn.unload()
    fixer_consigne(inp, 'P1', 'speed', 1.0, [])
    assert _pressions(inp) == pytest.approx(avant, abs=0.01)   # réécrire le fichier ne change pas la puissance


@pytest.mark.parametrize('consigne, sous, sur, attendu', [(1.0, 80, 0, 1.0), (1.1, 80, 0, 1.1), (1.0, 0, 80, 0.88), (0.0, 0, 80, 0.0)])
def test_variante_part_du_modele_sans_depasser_la_vitesse_nominale(tmp_path, consigne, sous, sur, attendu):
    def points(taux):
        return [('N1', taux, 6)] if taux else []
    r = build_future_inp(_modele(tmp_path), tmp_path / 'v.inp', 'P1', 'speed', consigne, design={'prv_count': 0}, seuil_min=20, seuil_max=70,
                         pressure_diag={'persistent_under_nodes': points(sous), 'persistent_over_nodes': points(sur)})
    assert r['applied_consigne'] == pytest.approx(attendu)
    assert any('consigne initiale' in a for a in r['actions']) is (attendu != consigne)
    assert vitesse_plafond(0.8) == 1.0 and vitesse_plafond(1.1) == 1.1

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Un calcul d'EPANET déjà fait n'est réutilisé que pour un modèle strictement identique, et rend les mêmes
        valeurs qu'un calcul refait.
"""

import numpy as np
import pytest

from core import epanet_interface, memoire_calculs
from core.epanet_interface import calculer_series, charger_reseau, lancer_simulation
from core.inp_parser import MARQUE_RESTITUTION
from core.memoire_calculs import calculs_en_memoire

INP = """[JUNCTIONS]
 J1 10 5
 J2 12 3
[RESERVOIRS]
 R1 20
[TANKS]
 T1 45 2 0 5 10 0
[PIPES]
 P1 J1 J2 800 150 110 0 Open
 P2 J2 T1 400 150 110 0 Open
[PUMPS]
 PU1 R1 J1 HEAD C1
[CURVES]
 C1 12 40
[PATTERNS]
 1 0.4 1.0 1.6 0.8
[TIMES]
 Duration 6:00
 Hydraulic Timestep 0:05
 Pattern Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


@pytest.fixture(params=['tous les pas', 'instants espacés'])
def modele(request, tmp_path):
    inp = tmp_path / 'm.inp'
    inp.write_text((f'{MARQUE_RESTITUTION} 3600\n' if request.param == 'instants espacés' else '') + INP, encoding='utf-8')
    return str(inp)


@pytest.fixture
def compteur(monkeypatch):
    faits = []
    calculer = epanet_interface._calculer
    monkeypatch.setattr(epanet_interface, '_calculer', lambda *a, **k: faits.append(1) or calculer(*a, **k))
    return faits


def _calcul(inp, regler=None):
    wn = charger_reseau(inp)
    try:
        if regler:
            regler(wn)
        return lancer_simulation(wn)
    finally:
        wn.unload()


def test_meme_modele_calcule_une_seule_fois_et_memes_valeurs(modele, compteur):
    reference = _calcul(modele)
    compteur.clear()
    with calculs_en_memoire():
        assert _calcul(modele) == reference
        assert _calcul(modele) == reference
        wn = charger_reseau(modele)
        demande, _ = calculer_series(wn, ['DemandDelivered', 'Head'])
        wn.unload()
        assert len(compteur) == 1
    assert demande.DemandDelivered.shape == demande.Head.shape
    _calcul(modele)
    assert len(compteur) == 2 and not memoire_calculs.active()


@pytest.mark.parametrize('regler', [
    lambda wn: wn.setLinkInitialSetting(3, 0.9),
    lambda wn: wn.setLinkInitialSetting(3, 1.00001),
    lambda wn: wn.setNodeBaseDemands(1, 5.00001),
    lambda wn: wn.setOptionsPatternDemandMultiplier(1.2),
    lambda wn: wn.setTimeHydraulicStep(600),
    lambda wn: wn.setDemandModel('PDA', 0.0, 20.0, 0.5),
])
def test_modele_modifie_recalcule(modele, compteur, regler):
    with calculs_en_memoire():
        _calcul(modele)
        obtenu = _calcul(modele, regler)
        assert len(compteur) == 2
    assert obtenu == _calcul(modele, regler)


def test_valeurs_rendues_en_copie(modele):
    with calculs_en_memoire():
        for _ in range(2):
            wn = charger_reseau(modele)
            serie, _messages = calculer_series(wn, ['Pressure'])
            wn.unload()
            assert not (serie.Pressure == -1).any()
            serie.Pressure[:] = -1


def test_memoire_bornee(monkeypatch):
    monkeypatch.setattr(memoire_calculs, 'OCTETS_MAX', 2000)
    with calculs_en_memoire() as memoire:
        for cle in 'abcd':
            memoire_calculs.garder(cle, {'Time': np.zeros(100)}, [])
        assert list(memoire) == ['c', 'd']


class _ArretApres:
    """Moteur EPANET qui annonce la fin du calcul après « pas » avancées."""

    def __init__(self, api, pas):
        self._api, self._pas, self._faits = api, pas, 0

    def __getattr__(self, nom):
        return getattr(self._api, nom)

    def ENinitH(self, mode):
        self._faits = 0
        return self._api.ENinitH(mode)

    def ENnextH(self):
        self._faits += 1
        return self._api.ENnextH() if self._faits < self._pas else 0


def test_calcul_arrete_avant_la_fin_garde_son_dernier_instant(modele):
    wn = charger_reseau(modele)
    api = wn.api
    try:
        wn.api = _ArretApres(api, 15)
        serie = epanet_interface._series_espacees(wn, ['Pressure'], 3600)
        assert list(serie.Time) == [0, 3600, 4200] and len(serie.Pressure) == 3
    finally:
        wn.api = api
        wn.unload()

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Message affiché quand EPANET ne mène pas un calcul à son terme (core/echec_calcul.py) : cause en français et heure de l'arrêt.
"""

import warnings
from types import SimpleNamespace

import pytest

from core import echec_calcul as ec

SANS_SOLUTION = 'Error 110: cannot solve network hydraulic equations'


class FauxApi:
    """EPANET qui cesse de converger à l'instant voulu, comme EPyT le signale : par un avertissement."""

    def __init__(self, arret_s, pas_s=1800):
        self.t, self.arret_s, self.pas_s, self.ferme = -pas_s, arret_s, pas_s, False

    def ENopenH(self): pass
    def ENinitH(self, _): pass
    def ENcloseH(self): self.ferme = True

    def ENrunH(self):
        self.t += self.pas_s
        if self.t == self.arret_s:
            warnings.warn(SANS_SOLUTION, stacklevel=1)
        return self.t

    def ENnextH(self): return self.pas_s if self.t < 86400 else 0


@pytest.mark.parametrize('arret_s, attendu, conseil', [
    (21 * 3600, 'à 21 h de calcul', 'une durée plus courte que 21 h'),
    (5400, 'à 1 h 30 de calcul', 'une durée plus courte que 1 h 30'),
    (0, 'dès le premier instant', None),
])
def test_heure_de_l_arret(arret_s, attendu, conseil):
    api = FauxApi(arret_s)
    message = ec.expliquer(SimpleNamespace(api=api), SANS_SOLUTION)
    assert message.startswith('EPANET ne trouve pas de solution hydraulique ' + attendu)
    assert (conseil in message) if conseil else ('durée' not in message)
    assert SANS_SOLUTION in message and api.ferme


def test_heure_inconnue_ne_masque_pas_la_cause():
    message = ec.expliquer(SimpleNamespace(), SANS_SOLUTION)
    assert message.startswith('EPANET ne trouve pas de solution hydraulique.') and SANS_SOLUTION in message


@pytest.mark.parametrize('erreur, attendu', [
    ('Error 233: network has unconnected nodes', "un nœud n'est relié à aucune conduite"),
    ('Error 224: no tanks or reservoirs in network', "ni bâche ni réservoir"),
    ('Error 305: cannot open hydraulics file', 'Error 305'),
])
def test_autres_causes(erreur, attendu):
    message = ec.expliquer(SimpleNamespace(), erreur)
    assert attendu in message and erreur in message

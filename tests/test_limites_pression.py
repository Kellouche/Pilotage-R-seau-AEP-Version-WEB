"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Limite de service et pression nominale des conduites (core/limites_pression.py) : tri des nœuds
        desservis et des points sans abonné, altitudes douteuses, avertissements, rapports texte.
"""

import pytest

from core.limites_pression import (
    altitudes_douteuses,
    avertissement_altitude,
    completer_rapports,
    controler_pressions,
    lire_pn,
)
from web_core.config_simulation import construire_config

# Une pompe refoule vers un réservoir haut ; N3 dessert des abonnés, NR est l'entrée du réducteur.
MODELE = """[JUNCTIONS]
 N0 100 0
 NR 100 0
 N2 100 0
 N3 {cote3} 5
 N4 150 2
{sup}[RESERVOIRS]
 R1 105
 R2 250
[PIPES]
 C0 R1 N0 10 300 130 0 Open
 C1 NR R2 500 200 130 0 Open
 C2 N2 N3 200 200 130 0 Open
 C3 N3 N4 200 150 130 0 Open
{conduite}[PUMPS]
 P1 N0 NR HEAD 1
[VALVES]
 V1 NR N2 200 PRV 90 0
[CURVES]
 1 20 160
[TIMES]
 Duration 2:00
 Hydraulic Timestep 1:00
 Report Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


@pytest.fixture
def modele(tmp_path):
    def ecrire(cote3=100, sup='', conduite='', contenu=None):
        chemin = tmp_path / 'reseau.inp'
        chemin.write_text(contenu or MODELE.format(cote3=cote3, sup=sup, conduite=conduite), encoding='utf-8')
        return chemin
    return ecrire


def _codes(bloc):
    return [m['code'] for m in bloc['avertissements']]


def test_abonnes_et_points_sans_abonne_separes(modele):
    b = controler_pressions(modele(), 70)
    assert (b['desservis'], b['desservis_dessus']) == (2, 1)
    assert b['desservis_max']['id'] == 'N3' and 88 < b['desservis_max']['max_m'] < 90
    roles = {x['id']: x['role'] for x in b['sans_abonne']}
    assert roles == {'NR': 'refoulement', 'N2': 'passage'}
    assert max(x['max_m'] for x in b['sans_abonne']) > 140          # jamais mêlé à la pression des abonnés


def test_pn_absente_signalee_et_limite_non_modifiee(modele):
    b = controler_pressions(modele(), 70)
    assert b['pn'] is None and b['seuil_max_m'] == 70
    assert _codes(b) == ['service', 'pn_inconnue']
    texte = b['avertissements'][0]['texte']
    assert '1 nœud desservi sur 2 dépasse 70 m' in texte and 'modifiez la pression maximale dans les paramètres' in texte


def test_conduites_comparees_a_leur_pression_nominale(modele):
    b = controler_pressions(modele(), 95, 10)
    assert [x['id'] for x in b['pn']['dessus']] == ['C1'] and b['pn']['conduites'] == 4
    assert b['pn']['limite_m'] == pytest.approx(102, abs=0.1)
    assert _codes(b) == ['conduites'] and b['avertissements'][0]['etat'] == 'crit'
    assert _codes(controler_pressions(modele(), 95, 16)) == ['conduites_ok']


def test_limite_de_service_superieure_a_la_pn(modele):
    assert 'limites' in _codes(controler_pressions(modele(), 120, 10))


def test_altitude_nulle_ecartee_et_signalee(modele):
    chemin = modele(sup=' N5 0 0\n', conduite=' C4 N4 N5 50 100 130 0 Open\n')
    assert altitudes_douteuses(chemin)['noeuds'] == ['N5']
    b = controler_pressions(chemin, 95, 16)
    assert _codes(b) == ['altitude', 'conduites_ok']                 # la fausse pression n'accuse aucune conduite
    assert b['altitudes_pressions'][0] > 180 and 'N5' not in [x['id'] for x in b['sans_abonne']]


def test_reseau_de_plaine_sans_alerte(modele):
    plaine = MODELE.format(cote3=0, sup='', conduite='').replace(' 100 0\n', ' 3 0\n').replace(' N4 150', ' N4 4')
    assert altitudes_douteuses(modele(contenu=plaine)) is None
    assert avertissement_altitude(None) is None


def test_altitudes_en_pieds_converties(modele):
    chemin = modele(sup=' N5 0 0\n', conduite=' C4 N4 N5 50 100 130 0 Open\n')
    chemin.write_text(chemin.read_text(encoding='utf-8').replace('LPS', 'GPM'), encoding='utf-8')
    assert altitudes_douteuses(chemin)['autres_m'] == pytest.approx(30.5, abs=0.1)


def test_rapports_texte_completes(modele, tmp_path):
    rapport = tmp_path / 'decision.txt'
    rapport.write_text('Rapport\n', encoding='utf-8')
    completer_rapports([rapport, None, 'N/A', tmp_path / 'absent.txt'], controler_pressions(modele(), 70))
    texte = rapport.read_text(encoding='utf-8')
    assert texte.startswith('Rapport\n') and 'Pression nominale des conduites : non renseignée' in texte
    assert 'Pression élevée chez les abonnés.' in texte and not (tmp_path / 'absent.txt').exists()


@pytest.mark.parametrize('saisie, attendu', [('16', 16), (10, 10), (None, None), ('', None), ('12', None), ('abc', None)])
def test_pn_lue_dans_les_reglages(saisie, attendu):
    assert lire_pn(saisie) == attendu
    assert construire_config({'pressionNominale': saisie})['pn_bar'] == attendu


def test_pression_impossible_d_une_pompe_a_puissance_seule(modele):
    """Puissance constante et débit très faible : la hauteur d'EPANET s'envole ; on ne conseille pas de relever la limite."""
    contenu = MODELE.format(cote3=100, sup='', conduite='').replace('HEAD 1', 'POWER 20').replace(' C1 NR R2 500 200 130 0 Open\n', '')
    contenu = contenu.replace(' V1 NR N2 200 PRV 90 0\n', '').replace('[PIPES]\n', '[PIPES]\n C4 NR N2 10 200 130 0 Open\n')
    contenu = contenu.replace(' N3 100 5', ' N3 100 0.1').replace(' N4 150 2', ' N4 150 0.1')
    bloc = controler_pressions(modele(contenu=contenu), 70)
    avis = {a['code']: a for a in bloc['avertissements']}
    assert bloc['impossible']['max_m'] > 1020 and bloc['impossible']['pompes_puissance'] == ['P1']
    assert avis['impossible']['etat'] == 'crit' and 'La pompe P1 est décrite par une puissance seule' in avis['impossible']['texte']
    assert 'modifiez la pression maximale' not in avis['service']['texte']


def test_pression_normale_sans_avertissement_impossible(modele):
    bloc = controler_pressions(modele(), 70)
    assert 'impossible' not in bloc and 'impossible' not in {a['code'] for a in bloc['avertissements']}

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Modification de débit (ADR 0011) : EPANET additionne lui-même les demandes d'un nœud, profil et
        unités respectés, gros consommateurs mesurés épargnés, retraits impossibles refusés, routes.
"""

import shutil
import uuid
from pathlib import Path

import pytest

from app import app
from core import calage_terrain as calage
from core import donnees_terrain as terrain
from core import modification_debit as md
from web_core.config_simulation import construire_config

INP = """[JUNCTIONS]
 N1 10 10
 N2 12 5
 N3 11
[RESERVOIRS]
 R1 60
[PIPES]
 C1 R1 N1 100 300 130 0 Open
 C2 N1 N2 100 200 130 0 Open
 C3 N1 N3 100 200 130 0 Open
{demandes}[PATTERNS]
 1 1 2 0.5 0.5
 FIXE 1
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Pattern Timestep 1:00
 Report Timestep 1:00
[OPTIONS]
 Units {unite}
 Headloss H-W
[END]
"""
SEUILS = {'seuil': 20, 'seuil_max': 70, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2}


@pytest.fixture
def modele(tmp_path):
    def ecrire(demandes='', unite='LPS'):
        chemin = tmp_path / 'reseau.inp'
        chemin.write_text(INP.format(demandes=f'[DEMANDS]\n{demandes}\n' if demandes else '', unite=unite), encoding='utf-8')
        return chemin
    return ecrire


def _bilan(inp, noeud, debit, facteur=1.0, **corps):
    donnees = terrain.valider(corps, terrain.types_elements(inp))
    modification = {'noeud': noeud, 'debit_ls': debit}
    with calage.ModeleTerrain(inp, donnees, facteur, modification=modification) as m:
        return md.bilan_modification(modification, m.avant, m.apres, SEUILS), m.avant, m.apres


@pytest.mark.parametrize('demandes, avant', [('', 5), (' N2 3\n N2 4 FIXE', 7)])
def test_epanet_additionne_le_debit_ajoute_a_un_noeud(modele, demandes, avant):
    bilan, sim_avant, sim_apres = _bilan(modele(demandes), 'N2', 2)
    assert bilan['avant']['demande_noeud'] == pytest.approx(avant, rel=1e-3)
    assert bilan['apres']['demande_noeud'] == pytest.approx(avant + 2, rel=1e-3)
    # Les autres nœuds ne changent pas ; la source fournit le supplément ; la pression baisse.
    assert sim_apres['demande']['N1'] == pytest.approx(sim_avant['demande']['N1'], rel=1e-3)
    assert bilan['apres']['sources']['R1'] - bilan['avant']['sources']['R1'] == pytest.approx(2, rel=1e-3)
    assert bilan['apres']['pression_noeud'] < bilan['avant']['pression_noeud']


def test_debit_ajoute_suit_le_profil(modele):
    _, avant, apres = _bilan(modele(), 'N2', 2)
    ajout = [b - a for a, b in zip(avant['demande']['N2'][:4], apres['demande']['N2'][:4], strict=True)]
    assert ajout == pytest.approx([2, 4, 1, 1], rel=1e-3)


def test_noeud_sans_demande(modele):
    bilan, *_ = _bilan(modele(), 'N3', 1.5)
    assert (bilan['avant']['demande_noeud'], bilan['apres']['demande_noeud']) == pytest.approx((0, 1.5), rel=1e-3)


@pytest.mark.parametrize('unite, par_ls', [('LPS', 1), ('CMH', 3.6), ('GPM', 15.850323)])
@pytest.mark.parametrize('noeud', [None, 'N2'])
def test_debit_en_ls_quelle_que_soit_l_unite_du_modele(modele, unite, par_ls, noeud):
    bilan, *_ = _bilan(modele(unite=unite), noeud, 3)
    assert bilan['avant']['demande'] == pytest.approx(15 / par_ls, rel=2e-3)
    assert bilan['apres']['demande'] == pytest.approx(15 / par_ls + 3, rel=2e-3)


def test_tout_le_reseau_garde_les_parts_et_les_gros_consommateurs(modele):
    bilan, avant, apres = _bilan(modele(), None, 6, consommateurs=[{'noeud': 'N1', 'debit_ls': 4}])
    assert bilan['apres']['demande'] - bilan['avant']['demande'] == pytest.approx(6, rel=1e-3)
    assert apres['demande']['N1'] == pytest.approx(avant['demande']['N1'], rel=1e-3)


def test_ajout_independant_du_facteur_de_scenario(modele):
    bilan, *_ = _bilan(modele(), None, 6, facteur=1.5)
    assert (bilan['avant']['demande'], bilan['apres']['demande']) == pytest.approx((22.5, 28.5), rel=1e-3)


def test_retrait(modele):
    assert _bilan(modele(), 'N2', -2)[0]['apres']['demande_noeud'] == pytest.approx(3, rel=1e-3)
    assert _bilan(modele(), 'N2', -5)[0]['apres']['demande_noeud'] == pytest.approx(0, abs=1e-3)


@pytest.mark.parametrize('noeud, debit, extrait', [
    ('N2', -6, 'consomme 5 l/s'), (None, -15, 'consomme 15 l/s'), ('R1', 2, 'une source'), ('ABSENT', 2, "n'existe pas")])
def test_modification_impossible_refusee(modele, noeud, debit, extrait):
    with pytest.raises(md.ModificationImpossible, match=extrait):
        _bilan(modele(), noeud, debit)


def test_lecture_des_reglages():
    assert construire_config({})['modification_debit'] is None
    assert construire_config({'modification_debit': {'noeud': None, 'debit_ls': 0}})['modification_debit'] is None
    lu = construire_config({'config_overrides': {'modification_debit': {'noeud': ' N1 ', 'debit_ls': '2,5'}}})
    assert lu['modification_debit'] == {'noeud': 'N1', 'debit_ls': 2.5}
    for faux in ({'noeud': '', 'debit_ls': 1}, {'debit_ls': None}, {'debit_ls': 'nan'}, 'texte'):
        with pytest.raises(md.ModificationImpossible):
            construire_config({'modification_debit': faux})


@pytest.fixture
def projet(modele):
    identifiant = f'_test_debit_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    (dossier / 'data').mkdir(parents=True)
    shutil.copy(modele(), dossier / 'data' / 'reseau.inp')
    yield identifiant
    shutil.rmtree(dossier, ignore_errors=True)


def test_apercu(connecter, projet):
    client = connecter(app)

    def apercu(noeud, debit, identifiant=projet):
        return client.post(f'/modification_debit/{identifiant}/apercu',
                           json={'scenario': 'normal', 'duration': 24, 'modification_debit': {'noeud': noeud, 'debit_ls': debit}})
    recu = apercu('N2', 2).get_json()
    assert recu['success'] and recu['apres']['demande'] == pytest.approx(17, rel=1e-3)
    refus = apercu('N2', -50)
    assert refus.status_code == 200 and 'consomme' in refus.get_json()['refus'] and not refus.get_json()['success']
    assert apercu(None, 'abc').status_code == 400
    assert apercu(None, 2, 'projet-inexistant').status_code == 404
    lancement = client.post('/run_simulation', json={'project_id': projet, 'config_overrides': {'modification_debit': {'debit_ls': 'x'}}})
    assert lancement.status_code == 400 and 'l/s' in lancement.get_json()['error']

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Limite physique des pressions négatives selon l'altitude du réseau (ADR 0020) : même valeur sur le serveur, dans
        les figures et dans les pages.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core import pression_vapeur as pv
from core.plot_layout import NOTE_DEMANDE_NON_SATISFAITE, NOTE_DEPRESSION, notes_pression_negatives

RACINE = Path(__file__).resolve().parent.parent


def _modele(tmp_path, cotes, unites='LPS'):
    lignes = '\n'.join(f' J{i} {z} 1' for i, z in enumerate(cotes))
    fichier = tmp_path / 'essai.inp'
    fichier.write_text(f'[JUNCTIONS]\n{lignes}\n[OPTIONS]\n UNITS {unites}\n[END]\n', encoding='utf-8')
    return fichier


@pytest.fixture(autouse=True)
def limite_retablie():
    yield
    pv.adopter(None)


@pytest.mark.parametrize('altitude, limite', [(0, -10.1), (150, -9.9), (800, -9.2), (1800, -8.1)])
def test_limite_selon_l_altitude(altitude, limite):
    assert pv.seuil_a_l_altitude(altitude) == limite   # 1 800 m : 81,8 kPa, exemple de la FAO


def test_altitude_mediane_du_modele(tmp_path):
    assert pv.seuil_du_modele(_modele(tmp_path, [790, 800, 5000])) == -9.2
    assert pv.seuil_du_modele(_modele(tmp_path, [800, 0, 0, 0])) == -9.2   # nœuds à 0 m oubliés dans le fichier
    assert pv.seuil_du_modele(_modele(tmp_path, [2624.7], 'GPM')) == -9.2   # pieds
    assert pv.seuil_du_modele(_modele(tmp_path, [])) == -10.1
    assert pv.seuil_du_modele(_modele(tmp_path, [99999])) == pv.SEUIL_DEFAUT_M
    assert pv.seuil_du_modele(tmp_path / 'absent.inp') == pv.SEUIL_DEFAUT_M


def test_les_figures_suivent_le_modele(tmp_path):
    assert notes_pression_negatives([-9.5]) == [NOTE_DEPRESSION]
    pv.adopter(_modele(tmp_path, [800]))
    assert notes_pression_negatives([-9.5]) == [NOTE_DEMANDE_NON_SATISFAITE]


def test_le_plan_transmet_la_limite(connecter):
    from app import app
    reponse = connecter(app).get('/network_data/Test').get_json()
    assert reponse['pression_vapeur_m'] == pv.seuil_du_modele(RACINE / 'projects' / 'Test' / 'data' / 'Test.inp')


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_les_pages_emploient_la_limite_du_serveur():
    js = RACINE / 'static' / 'js'
    script = f"""
global.window = {{ matchMedia: () => ({{}}) }}; global.document = {{ documentElement: {{}}, addEventListener() {{}} }};
for (const f of ['hp-analyse.js', 'hp-plans.js', 'hp-lecture.js']) require({json.dumps(str(js))} + '/' + f);
const P = window.HPPlans, avant = P.libellePression(-9.5);
P.adopter({{ pression_vapeur_m: -9.2 }});
const apres = P.libellePression(-9.5); P.adopter({{}});
const reseau = {{ pression_vapeur_m: -9.2, nodes: [{{ id: 'A', type: 'junction' }}] }};
const res = {{ params_used: {{ seuil: 10, seuil_max: 60 }}, simulation: {{ time_hours: [0, 1], node_pressure_ts: {{ A: [-9.5, 3] }} }} }};
const lire = r => JSON.stringify(window.HPLecture.pression(window.HPLecture.preparer(r, res), 'A'));
process.stdout.write(JSON.stringify([avant, apres, P.libellePression(-9.5), lire(reseau), lire({{ nodes: reseau.nodes }})]));
"""
    sortie = subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8', timeout=30).stdout
    avant, apres, ensuite, avec, sans = json.loads(sortie)
    assert avant == ensuite == 'dépression −9,5 m' and apres == 'demande non satisfaite'
    assert 'Sous −9,2 m, ce fonctionnement est impossible' in avec.replace('-9,2', '−9,2') and 'impossible' not in sans

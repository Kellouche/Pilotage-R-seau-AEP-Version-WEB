"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-19
Date de modification : 2026-12-24
Objet : Tests de la demande dépendante de la pression (PDA, ADR 0009) pour les scénarios
        source seule : débit livré, déficit, mode DDA/PDA et raison sans seuil de projet.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.limites_pression import parametres_pda
from core.profils_critiques import _simulate_profiles_for_sources, _write_inp_with_closed_links
from scripts.visualize_branches_critiques import create_map

PDA_PARAMS = {"pmin": 0.0, "preq": 20.0, "pexp": 0.5}

# Deux réservoirs, six jonctions de demande : R1 alimente correctement le réseau,
# R2 ne dispose que d'une conduite DN 40 de 2 000 m (source volontairement faible).
RESEAU_INP = """
[TITLE]
Reseau de test PDA

[JUNCTIONS]
 J1  0  10
 J2  0  10
 J3  0  10
 J4  0  10
 J5  0  10
 J6  0  10

[RESERVOIRS]
 R1  100
 R2  100

[PIPES]
 P1  R1  J1  500   300  100  0  Open
 P2  R2  J1  2000  40   100  0  Open
 P12 J1  J2  300   200  100  0  Open
 P23 J2  J3  300   200  100  0  Open
 P34 J3  J4  300   200  100  0  Open
 P45 J4  J5  300   200  100  0  Open
 P56 J5  J6  300   200  100  0  Open

[DEMANDS]
 J1  10
 J2  10
 J3  10
 J4  10
 J5  10
 J6  10

[COORDINATES]
 R1  0    100
 R2  0    300
 J1  100  200
 J2  200  200
 J3  300  200
 J4  400  200
 J5  500  200
 J6  600  200

[OPTIONS]
 Units  LPS
 Headloss  H-W

[END]
"""


def _ecrire_reseau(tmp_path: Path) -> Path:
    data = tmp_path / "projet" / "data"
    data.mkdir(parents=True)
    inp = data / "reseau.inp"
    inp.write_text(RESEAU_INP, encoding="utf-8")
    return inp


def _reseau_source_faible(tmp_path: Path, inp: Path) -> Path:
    """Copie du réseau où la conduite P1 de R1 est fermée : R2 seule alimente."""
    sortie = tmp_path / "reseau_source_faible.inp"
    _write_inp_with_closed_links(inp, sortie, {"P1"})
    return sortie


def test_pda_debit_livre_inferieur_ou_egal_demande(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan: dict = {}
    _simulate_profiles_for_sources(
        faible, ["R2"], bilan=bilan, demande_pression=PDA_PARAMS
    )

    demande = bilan["demande"]
    assert demande["mode"] == "PDA"
    assert bilan["unite_debit"] == "LPS"
    assert demande["debit_livre"] <= demande["debit_demande"]
    assert abs(demande["debit_demande"] - demande["debit_livre"] - demande["deficit"]) < 0.01
    assert demande["deficit"] > 0
    assert demande["deficit_pct"] > 0


def test_source_faible_deficit_pda_et_avertissement_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan_pda: dict = {}
    _simulate_profiles_for_sources(
        faible, ["R2"], bilan=bilan_pda, demande_pression=PDA_PARAMS
    )
    assert bilan_pda["demande"]["deficit_pct"] > 0
    assert bilan_pda["demande"]["pmin"] == 0.0
    assert bilan_pda["demande"]["preq"] == 20.0
    assert bilan_pda["demande"]["pexp"] == 0.5

    bilan_dda: dict = {}
    _simulate_profiles_for_sources(faible, ["R2"], bilan=bilan_dda)
    assert any(
        "negative pressures" in message.lower()
        for message in bilan_dda["avertissements"]
    )


def test_sans_demande_pression_reste_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan: dict = {}
    _simulate_profiles_for_sources(faible, ["R2"], bilan=bilan)

    demande = bilan["demande"]
    assert demande["mode"] == "DDA"
    assert demande["pmin"] is None
    assert demande["preq"] is None
    assert demande["pexp"] is None
    assert demande["debit_livre"] == demande["debit_demande"]
    assert demande["deficit"] == 0


def test_create_map_sans_seuil_indique_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    project_path = inp.parent.parent
    output_dir = tmp_path / "cartes"

    assert create_map(project_path, output_dir, seuil_service=None)

    bilan_path = (
        project_path / "outputs" / "courbes" / "pression_vitesse" / "profils_bilan_epanet.json"
    )
    bilan = json.loads(bilan_path.read_text(encoding="utf-8"))

    source_only = {k: v for k, v in bilan.items() if k.startswith("source_only:")}
    assert source_only
    for entree in source_only.values():
        assert entree["demande"]["mode"] == "DDA"
        assert entree["demande"]["raison"] == "seuil de pression du projet non défini"
    assert bilan["ensemble"]["demande"]["mode"] == "DDA"


def test_sources_seules_a_la_demande(tmp_path):
    """Sans l'option (ADR 0017), seul le réseau complet est analysé et les anciennes cartes par source sont retirées."""
    project_path = tmp_path / "projet"
    (project_path / "data").mkdir(parents=True)
    (project_path / "data" / "reseau.inp").write_text(RESEAU_INP, encoding="utf-8")
    cartes = project_path / "outputs" / "cartes"
    courbes = project_path / "outputs" / "courbes" / "pression_vitesse"

    assert create_map(project_path, cartes, seuil_service=20.0)
    assert (cartes / "branches_critiques_projet_source_R1.png").exists()
    ensemble = (courbes / "profils_chute_pression_ensemble.csv").read_text(encoding="utf-8")
    (cartes / "carte_profils_chute_pression_R1.png").write_bytes(b"ancienne")

    assert create_map(project_path, cartes, seuil_service=20.0, sources_seules=False)
    assert not list(cartes.glob("*source_*")) and not list(cartes.glob("carte_profils_*"))
    assert not list(courbes.glob("*source_*"))
    bilan = json.loads((courbes / "profils_bilan_epanet.json").read_text(encoding="utf-8"))
    assert list(bilan) == ["ensemble"]
    # L'analyse du réseau complet ne change pas.
    assert (courbes / "profils_chute_pression_ensemble.csv").read_text(encoding="utf-8") == ensemble


@pytest.mark.parametrize('options, seuil, attendu', [
    (' Units LPS', 20, (0, 20, 0.5, [], '')),
    (' Units LPS\n Minimum Pressure 5\n Pressure Exponent 0.6', 20, (5, 20, 0.6, ['pmin', 'pexp'], '')),
    (' Units GPM\n MINIMUM PRESSURE 10', 20, (7.03, 20, 0.5, ['pmin'], '')),          # psi
    (' Units LPS\n Minimum Pressure 20', 20, (0, 20, 0.5, [], 'atteint celle du projet')),
    (' Units LPS', 0, (0, 0.1, 0.5, [], 'plus petit écart admis par EPANET')),
])
def test_parametres_du_fichier_ou_d_epanet(tmp_path, options, seuil, attendu):
    """ADR 0019 : Pmin et exposant du fichier, sinon ceux d'EPANET ; jamais un couple qu'il refuserait."""
    inp = tmp_path / 'm.inp'
    inp.write_text(f'[JUNCTIONS]\n J1 10 5\n[OPTIONS]\n{options}\n[END]\n', encoding='utf-8')
    p = parametres_pda(inp, seuil)
    assert (p['pmin'], p['preq'], p['pexp'], p['du_modele']) == attendu[:4]
    assert attendu[4] in (p['note'] or '') and bool(p['note']) == bool(attendu[4])
    assert p['preq'] - p['pmin'] >= 0.1


def _livre(faible, parametres):
    bilan: dict = {}
    _simulate_profiles_for_sources(faible, ['R2'], bilan=bilan, demande_pression=parametres)
    return bilan['demande']


def test_les_parametres_agissent_dans_epanet(tmp_path):
    faible = _reseau_source_faible(tmp_path, _ecrire_reseau(tmp_path))
    base, zero = _livre(faible, PDA_PARAMS), _livre(faible, parametres_pda(faible, 0))
    assert zero['mode'] == 'PDA' and zero['debit_livre'] < zero['debit_demande']   # seuil 0 : plus de repli muet en demande imposée
    assert _livre(faible, {**PDA_PARAMS, 'pmin': 10.0})['debit_livre'] < base['debit_livre']
    with pytest.raises(ValueError, match='EPANET refuse'), pytest.warns(UserWarning, match='208'):
        _livre(faible, {**PDA_PARAMS, 'preq': 0.0})


def test_mode_demande_par_le_fichier_lui_meme(tmp_path):
    faible = _reseau_source_faible(tmp_path, _ecrire_reseau(tmp_path))
    faible.write_text(faible.read_text(encoding='utf-8').replace(' Headloss  H-W', ' Headloss  H-W\n Demand Model PDA\n Required Pressure 15'), encoding='utf-8')
    demande = _livre(faible, None)
    assert demande['mode'] == 'PDA' and round(demande['preq'], 3) == 15 and demande['deficit'] > 0


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_origine_des_parametres_affichee():
    js = Path(__file__).resolve().parents[1] / 'static' / 'js'
    demande = {'mode': 'PDA', 'pmin': 5, 'preq': 20, 'pexp': 0.6, 'du_modele': ['pmin', 'pexp'], 'note': None}
    script = f"""
global.window = {{ HPPlans: {{}}, HPCarte: {{}} }};
require({json.dumps(str(js / 'hp-analyse.js'))}); require({json.dumps(str(js / 'hp-galerie-profil.js'))});
const T = window.HPGalerieProfil.texteDemande, d = {json.dumps(demande)};
console.log(JSON.stringify([T(d), T({{ ...d, du_modele: [], note: 'Remarque.' }}), T({{ mode: 'PDA', pmin: 0, preq: 20, pexp: 0.5 }})]));
"""
    textes = json.loads(subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8', timeout=30).stdout)
    assert textes[0].count('(fichier EPANET)') == 2 and 'Remarque' not in textes[0]
    assert textes[1].endswith('Remarque.') and '(fichier EPANET)' not in textes[1]
    assert '(fichier EPANET)' not in textes[2]      # bilan d'un calcul antérieur

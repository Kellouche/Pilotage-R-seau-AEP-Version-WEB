"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Les réglages de l'atelier (scénario, durée, profil) sont réellement appliqués au modèle EPANET.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest

from app import app
from core.calage_terrain import ModeleTerrain
from core.donnees_terrain import inp_du_projet, sections_inp
from core.epanet_patterns import facteur_demande, get_available_scenarios, profil_type
from core.modele_inp import (
    MODELE_CALCUL,
    conserver_modele_calcul,
    duree_du_modele,
    duree_proposee,
    inp_avec_duree,
    inp_avec_pattern_horaire,
    modele_du_calcul,
    profil_du_modele,
)
from web_core.config_simulation import construire_config

INP = """[TITLE]
Mini
[JUNCTIONS]
 N1 10 5 1
[RESERVOIRS]
 R1 60
[PIPES]
 C1 R1 N1 1000 100 130 0 Open
[PATTERNS]
 1 1 2 0.5 0.5
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
{temps}
[OPTIONS]
 Units LPS
 Headloss H-W
 Pattern 1
[END]
"""
SANS_DONNEES = {'mesures': [], 'consommateurs': [], 'profil': [], 'caler': False}


@pytest.fixture
def modele(tmp_path):
    def ecrire(temps=''):
        chemin = tmp_path / 'mini.inp'
        chemin.write_text(INP.format(temps=temps), encoding='utf-8')
        return chemin
    return ecrire


def _pressions(chemin):
    from epyt import epanet
    reseau = epanet(str(chemin))
    try:
        resultat = reseau.getComputedHydraulicTimeSeries()
        noeud = reseau.getNodeIndex('N1') - 1
        return [ligne[noeud] for ligne in resultat.Demand], [t / 3600 for t in resultat.Time]
    finally:
        reseau.unload()


def test_facteur_selon_le_scenario():
    assert [facteur_demande(s) for s in ('normal', 'POINTE', 'nuit', None, 'INCONNU')] == [1, 1.5, 0.5, 1, 1]


def test_scenarios_non_simules_absents_du_choix():
    assert not {'PANNE_POMPE', 'SECHERESSE', 'INCENDIE'} & set(get_available_scenarios())


@pytest.mark.parametrize('profil', ['CONSTANT', 'DOMESTIQUE', 'INDUSTRIEL', 'COMMERCIAL'])
def test_profil_type_garde_le_volume_journalier(profil):
    assert sum(profil_type(profil)) / 24 == pytest.approx(1)


@pytest.mark.parametrize('profil', ['MODELE', 'DEFAUT', '', None])
def test_profil_du_modele_par_defaut(profil):
    assert profil_type(profil) is None


@pytest.mark.parametrize('temps', ['', ' Pattern Timestep 2:00', ' Pattern Timestep 0:30\n Start ClockTime 6 AM',
                                   ' Pattern Start 3:00', ' Start ClockTime 12 AM\n Pattern Timestep 1:30'])
def test_profil_horaire_au_pas_du_modele(modele, temps):
    """Le facteur de 8 h s'applique bien à 8 h, quels que soient le pas et l'heure de départ."""
    inp = modele(temps)
    voulu = [0.5] * 8 + [2.0] * 4 + [0.75] * 12
    chemin = inp_avec_pattern_horaire(inp, voulu)
    try:
        assert sections_inp(chemin)['TIMES'] == sections_inp(inp)['TIMES']
        relu = profil_du_modele(chemin)['valeurs']
    finally:
        Path(chemin).unlink()
    if '1:30' in temps:  # périodes à cheval sur deux heures : moyenne, donc volume conservé
        assert relu[0] == 0.5 and relu[9] == 2.0 and relu[20] == 0.75
    else:
        assert relu == pytest.approx(voulu)


def test_profil_horaire_verifie_par_epanet(modele):
    """L'heure d'horloge lue dans le modèle est celle qu'EPANET applique."""
    inp = modele(' Start ClockTime 6 AM\n Pattern Timestep 2:00\n Pattern Start 2:00')
    attendu = profil_du_modele(inp)['valeurs']
    demandes, heures = _pressions(inp)
    for demande, heure in list(zip(demandes, heures))[:24]:
        assert demande == pytest.approx(5 * attendu[int(heure + 6) % 24], abs=1e-3)


def test_duree_remplacee_ou_ajoutee(modele, tmp_path):
    for inp in (modele(), tmp_path / 'sans.inp'):
        if not inp.exists():
            inp.write_text('[JUNCTIONS]\n J1 1 1\n[END]\n', encoding='utf-8')
        chemin = inp_avec_duree(inp, 48)
        try:
            assert duree_du_modele(chemin) == 48
            assert Path(chemin).read_text(encoding='utf-8').upper().count(' DURATION') == 1
        finally:
            Path(chemin).unlink()


def test_modele_applique_scenario_et_duree(modele):
    inp = modele()
    with ModeleTerrain(inp, dict(SANS_DONNEES), 1.0, duree_h=24) as calcul:
        assert Path(calcul.chemin) == inp
    with ModeleTerrain(inp, dict(SANS_DONNEES), 1.5, duree_h=48) as calcul:
        demandes, heures = _pressions(calcul.chemin)
    assert heures[-1] == 48
    assert demandes[0] == pytest.approx(7.5) and demandes[1] == pytest.approx(15)


def test_modele_du_calcul(tmp_path, modele):
    projet = tmp_path / 'projet'
    (projet / 'data').mkdir(parents=True)
    origine = projet / 'data' / 'reseau.inp'
    shutil.copyfile(modele(), origine)
    assert modele_du_calcul(projet) == inp_du_projet(projet)
    conserver_modele_calcul(projet, modele(' Pattern Start 1:00'), origine)
    assert modele_du_calcul(projet) == projet / MODELE_CALCUL
    conserver_modele_calcul(projet, origine, origine)
    assert modele_du_calcul(projet) == inp_du_projet(projet)


def test_configuration_commune():
    config = construire_config({'config_overrides': {
        'scenario': 'POINTE', 'demand_profile': 'DOMESTIQUE', 'duration': 48, 'pressureMin': '22,5', 'pressureMax': None}})
    assert (config['scenario'], config['profile'], config['duree_h'], config['seuil'], config['seuil_max']) == (
        'POINTE', 'DOMESTIQUE', 48, 22.5, 70)
    assert construire_config({})['profile'] == 'MODELE'
    assert [construire_config({'duration': d})['duree_h'] for d in (None, 'nan', -1, 9999)] == [None, None, None, 168]


@pytest.fixture
def client(connecter):
    return connecter(app)


@pytest.fixture
def projet(modele):
    identifiant = f'_test_reglages_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    (dossier / 'data').mkdir(parents=True)
    shutil.copyfile(modele(' Duration 12:00'), dossier / 'data' / 'reseau.inp')
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


def test_profils_proposes(client, projet):
    identifiant, _ = projet
    recu = client.get(f'/get_simulation_profiles?project_id={identifiant}').get_json()
    assert set(recu['profiles']) == {'MODELE', 'CONSTANT', 'DOMESTIQUE', 'INDUSTRIEL', 'COMMERCIAL'}
    assert recu['duree_modele_h'] == 12
    assert recu['duree_proposee'] is None
    assert recu['pression_requise'] is None


@pytest.mark.parametrize('duree, motif, cuves, proposee', [
    ('0', '0.33 1.75', '', True), ('0', '1 1', ' R1 40 2 0 4 10 0', True), ('0', '1 1', '', False), ('24:00', '0.33 1.75', '', False),
])
def test_duree_proposee_si_le_fichier_ne_prevoit_qu_un_instant(tmp_path, duree, motif, cuves, proposee):
    inp = tmp_path / 'm.inp'
    inp.write_text(f'[JUNCTIONS]\n J1 10 5\n[TANKS]\n{cuves}\n[PATTERNS]\n 1 {motif}\n[TIMES]\n Duration {duree}\n[END]\n', encoding='utf-8')
    recu = duree_proposee(inp)
    assert (recu is not None) is proposee
    if proposee:
        assert recu['heures'] == 24 and ('0,33 à 1,75' in recu['raison'] or '1 réservoir ' in recu['raison'])


@pytest.mark.parametrize('options, attendu', [
    (' Units LPS', None),
    (' Units LPS\n Demand Model PDA\n Required Pressure 0.1', None),
    (' Units LPS\n Pressure Exponent 0.5\n Minimum Pressure 5\n Required Pressure 40', (40, '40 m')),
    (' Units GPM\n REQUIRED PRESSURE 40', (28.1, '28,1 m (40 psi)')),
    (' Units LPS\n PRESSURE KPA\n Required Pressure 250', (25.5, '25,5 m (250 kPa)')),
    (' Units GPM\n Required Pressure 2.5\n Pressure Bar', (25.5, '25,5 m (2,5 bar)')),
    (' Units LPS\n Required Pressure', None),
])
def test_pression_requise_lue_dans_le_fichier(tmp_path, options, attendu):
    """Mêmes unités qu'EPANET ; 0,1 est la valeur qu'il écrit quand l'auteur n'a rien choisi."""
    from core.limites_pression import pression_requise_du_modele
    inp = tmp_path / 'm.inp'
    inp.write_text(f'[JUNCTIONS]\n J1 10 5\n[OPTIONS]\n{options}\n[END]\n', encoding='utf-8')
    recu = pression_requise_du_modele(inp)
    assert (recu and (recu['metres'], recu['texte'])) == attendu


def test_scenario_retenu_hors_comparaison_refuse(client, projet, monkeypatch):
    identifiant, dossier = projet
    (dossier / 'workflow_auto_pending.json').write_text(json.dumps({
        'inp_path': str(dossier / 'data' / 'reseau.inp'), 'worst_scenario': 'NORMAL', 'base_config': {},
        'screening_summary': [{'scenario': 'NORMAL'}, {'scenario': 'POINTE'}]}), encoding='utf-8')
    lances = []
    import web_core.web_routes_workflow as routes
    monkeypatch.setattr(routes, 'lancer_en_arriere_plan', lambda *a, **k: lances.append(k['arguments']) or 'job')
    refus = client.post('/run_auto_workflow_continue', json={'project_id': identifiant, 'selected_scenario': 'INCENDIE'})
    assert refus.status_code == 400 and lances == []
    accord = client.post('/run_auto_workflow_continue', json={'project_id': identifiant, 'selected_scenario': 'pointe'})
    assert accord.status_code == 200, accord.get_json()
    assert lances[0]['scenario'] == 'POINTE'


def test_sources_seules_decochees_par_defaut():
    """Une simulation normale ne relance pas EPANET source par source (ADR 0017)."""
    assert construire_config({})['sources_seules'] is False
    assert construire_config({'sources_seules': True})['sources_seules'] is True

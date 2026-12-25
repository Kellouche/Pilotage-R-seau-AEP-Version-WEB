"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-21
Date de modification : 2026-12-25
Objet : Données terrain (ADR 0010) : routes /donnees_terrain (validation, enregistrement, aperçu,
        import, 404 discret), copies temporaires du .inp et calage physique avec EPANET (coefficient,
        gros consommateur mesuré, un seul modèle pour tout le calcul).
"""

import io
import shutil
import uuid
from pathlib import Path

import pytest

from app import app
from core import calage_terrain as calage
from core import donnees_terrain as terrain
from core.modele_inp import inp_avec_consommateurs, inp_avec_facteur_demande, inp_avec_pattern_horaire, profil_du_modele
from web_core.web_simulation_pipeline import lire_pattern_horaire

INP = """[JUNCTIONS]
 N1 10 10
 N2 12 5
[RESERVOIRS]
 R1 60
[PIPES]
 C1 R1 N1 100 300 130 0 Open
 N2 N1 N2 100 200 130 0 Open
[PATTERNS]
 1 1 2 0.5 0.5
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Pattern Timestep 1:00
 Report Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


@pytest.fixture
def client(connecter):
    return connecter(app)


@pytest.fixture
def projet():
    identifiant = f'_test_mesures_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    (dossier / 'data').mkdir(parents=True)
    (dossier / 'data' / 'reseau.inp').write_text(INP, encoding='utf-8')
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


@pytest.fixture
def inp(tmp_path):
    chemin = tmp_path / 'reseau.inp'
    chemin.write_text(INP, encoding='utf-8')
    return chemin


def _mesure(element, heure, valeur, **autres):
    return {'element': element, 'date_heure': f'2026-12-21T{heure}', 'valeur': valeur, **autres}


def _donnees(inp, **corps):
    return terrain.valider(corps, terrain.types_elements(inp))


# ---------- Routes ----------
def test_enregistre_et_relit_chaque_grandeur(client, projet):
    identifiant, dossier = projet
    corps = {'mesures': [_mesure('N1', '06:00', '45,5'), _mesure('C1', '06:00', 12), _mesure('R1', '06:00', 14)],
             'consommateurs': [{'noeud': 'N1', 'debit_ls': '3,5', 'repartition': 'profil'}], 'profil': [1.0] * 24}
    assert client.post(f'/donnees_terrain/{identifiant}', json=corps).status_code == 200
    lu = client.get(f'/donnees_terrain/{identifiant}').get_json()
    assert {(m['element'], m['grandeur'], m['valeur']) for m in lu['mesures']} == {
        ('N1', 'pression', 45.5), ('C1', 'debit', 12.0), ('R1', 'debit_entrant', 14.0)}
    assert lu['consommateurs'] == [{'noeud': 'N1', 'debit_ls': 3.5, 'repartition': 'profil'}]
    assert len(lu['profil']) == 24 and lu['caler'] is False
    # Le débit est stocké en m³/h : 14 l/s = 50,4 m³/h.
    ligne = (dossier / 'inputs' / 'daily' / 'inlet_flow_timeseries.csv').read_text(encoding='utf-8').splitlines()[1]
    assert ligne.split(';')[2] == '50.4000'


@pytest.mark.parametrize('corps, extrait', [
    ({'mesures': [_mesure('INCONNU', '06:00', 1)]}, "n'existe pas"),
    ({'mesures': [_mesure('N1', '06:00', '')]}, 'numérique'),
    ({'mesures': [_mesure('N1', '06:00', 'nan')]}, 'numérique'),
    ({'mesures': [{'element': 'N1', 'date_heure': '', 'valeur': 1}]}, 'date et heure'),
    ({'mesures': [_mesure('N1', '06:00', 1), _mesure('N1', '06:00', 2)]}, 'même heure'),
    ({'mesures': [_mesure('N1', '06:00', -1)]}, 'négative'),
    ({'mesures': [_mesure('N2', '06:00', 1)]}, 'précisez la grandeur'),
    ({'consommateurs': [{'noeud': 'C1', 'debit_ls': 1}]}, 'nœud de consommation'),
    ({'consommateurs': [{'noeud': 'N1', 'debit_ls': 0}]}, 'positive'),
    ({'profil': [1.0] * 23}, '24 facteurs'),
    ({'profil': [1.0] * 23 + [-0.5]}, '24 facteurs'),
])
def test_refuse_une_saisie_fausse_sans_rien_ecrire(client, projet, corps, extrait):
    identifiant, dossier = projet
    reponse = client.post(f'/donnees_terrain/{identifiant}', json=corps)
    assert reponse.status_code == 400
    assert extrait in reponse.get_json()['error']
    assert not (dossier / 'inputs').exists()


def test_calage_impossible_garde_les_releves(client, projet):
    """Un débit saisi sans rapport avec le modèle ne fait plus perdre la saisie ; le refus est chiffré."""
    identifiant, _ = projet
    corps = {'mesures': [_mesure('R1', '00:00', 0.3)], 'caler': True}
    reponse = client.post(f'/donnees_terrain/{identifiant}', json=corps)
    raison = reponse.get_json()['calage_refuse']
    assert reponse.status_code == 200
    assert '15,0 l/s' in raison and 'entre 1,5 et 45,0 l/s' in raison
    lu = client.get(f'/donnees_terrain/{identifiant}').get_json()
    assert [m['valeur'] for m in lu['mesures']] == [0.3] and lu['caler'] is False


def test_apercu_donne_l_ordre_de_grandeur_avant_la_saisie(client, projet):
    identifiant, _ = projet
    url = f'/donnees_terrain/{identifiant}/apercu'
    d = client.post(url, json={'repere': {'element': 'R1', 'grandeur': 'debit_entrant'}}).get_json()
    assert d['success'] and d['groupes'] == {}
    assert d['series']['debit_entrant:R1'][:2] == pytest.approx([15, 30], rel=1e-3)
    inconnu = client.post(url, json={'repere': {'element': 'X', 'grandeur': 'debit_entrant'}}).get_json()
    assert inconnu['success'] and inconnu['series'] == {}


def test_profil_seul_accepte_puis_retire(client, projet):
    identifiant, dossier = projet
    fichier = dossier / 'inputs' / 'daily' / 'hourly_demand_pattern.csv'
    assert client.post(f'/donnees_terrain/{identifiant}', json={'profil': [1.0] * 24}).status_code == 200
    assert fichier.exists()
    assert client.post(f'/donnees_terrain/{identifiant}', json={'profil': []}).status_code == 200
    assert not fichier.exists()


@pytest.mark.parametrize('suffixe', ['', '/apercu', '/importer'])
def test_projet_inconnu_404(client, suffixe):
    assert client.post(f'/donnees_terrain/inconnu{suffixe}', json={}).status_code == 404


def test_anciens_debits_saisis_a_un_noeud_ignores_et_signales(client, projet):
    identifiant, dossier = projet
    quotidien = dossier / 'inputs' / 'daily'
    quotidien.mkdir(parents=True)
    (quotidien / 'inlet_flow_timeseries.csv').write_text(
        'date_heure;point_id;debit_m3_h;source;qualite\n2026-12-21 06:00:00;N1;45;manual_entry;ok\n', encoding='utf-8')
    lu = client.get(f'/donnees_terrain/{identifiant}').get_json()
    assert lu['mesures'] == [] and len(lu['ignorees']) == 1


def test_import_csv_et_excel(client, projet):
    from openpyxl import Workbook
    identifiant, dossier = projet
    texte = 'Élément;Date_heure;Valeur\nN1;21/12/2026 06:00;45,5\nX9;21/12/2026 06:00;1\n'
    classeur, tampon = Workbook(), io.BytesIO()
    for ligne in (['element', 'date', 'heure', 'valeur'], ['N1', '2026-12-21', '06:00', 45.5], ['X9', '2026-12-21', '06:00', 1]):
        classeur.active.append(ligne)
    classeur.save(tampon)
    for nom, contenu in (('r.csv', texte.encode('cp1252')), ('r.xlsx', tampon.getvalue())):
        d = client.post(f'/donnees_terrain/{identifiant}/importer', data={'fichier': (io.BytesIO(contenu), nom)}).get_json()
        assert [(m['element'], m['date_heure'], m['valeur']) for m in d['mesures']] == [('N1', '2026-12-21 06:00:00', 45.5)]
        assert d['erreurs'][0]['ligne'] == 3
    refus = client.post(f'/donnees_terrain/{identifiant}/importer', data={'fichier': (io.BytesIO(b'a;b\n1;2'), 'r.csv')})
    assert refus.status_code == 400
    assert not (dossier / 'inputs').exists()


def test_apercu_compare_sans_enregistrer(client, projet):
    identifiant, dossier = projet
    d = client.post(f'/donnees_terrain/{identifiant}/apercu', json={'mesures': [_mesure('N1', '00:00', 80)]}).get_json()
    assert d['alertes'][0]['maximum'] == pytest.approx(50)
    assert d['groupes']['pression']['conforme'] is False
    assert not (dossier / 'inputs').exists()


def test_apercu_independant_d_un_reseau_deja_ouvert(client, projet, inp):
    # EPANET n'a qu'un réseau ouvert par processus : l'aperçu ne doit pas toucher celui du serveur.
    from core.epanet_interface import charger_reseau
    identifiant, _ = projet
    ouvert = charger_reseau(str(inp))
    try:
        assert client.post(f'/donnees_terrain/{identifiant}/apercu', json={'mesures': [_mesure('N1', '00:00', 40)]}).status_code == 200
        assert list(ouvert.getNodeNameID()) == ['N1', 'N2', 'R1']
    finally:
        ouvert.unload()


def test_anciennes_routes_retirees(client):
    # /apply_extraction_to_daily_inputs écrivait des valeurs inventées quand le document n'en contenait pas.
    for route in ('/save_daily_inputs/x', '/apply_extraction_to_daily_inputs'):
        assert client.post(route, json={}).status_code == 404


# ---------- Mode décisionnel ----------
@pytest.mark.parametrize('pression, debits, attendu, extrait', [
    (0.0, {'R1': 1.0}, 'admissible_exploitation', 'dans les tolérances'),
    (5.0, {'R1': 1.0}, 'indicatif_uniquement', 'pressions hors tolérances'),
    (0.0, {'R1': 1.2}, 'indicatif_uniquement', 'débits hors tolérances'),
])
def test_mode_decisionnel_exige_l_accord(client, projet, inp, pression, debits, attendu, extrait):
    from core.decision_readiness import evaluate_data_readiness
    identifiant, dossier = projet
    sim = calage.simuler(inp)
    mesures = [_mesure('N1', f'{h:02d}:00', sim['pression']['N1'][h] + pression) for h in (0, 1, 2)]
    mesures += [_mesure('R1', f'{h:02d}:00', sim['fourni']['R1'][h] * debits['R1']) for h in (0, 1, 2)]
    assert client.post(f'/donnees_terrain/{identifiant}', json={'mesures': mesures}).status_code == 200
    etat = evaluate_data_readiness(project_dir=dossier)
    assert etat['status'] == attendu and extrait in etat['checks']['releves_concordants']['detail']
    # Le verdict suit les données : sans relevé, l'ancien résultat gardé ne sert plus.
    assert client.post(f'/donnees_terrain/{identifiant}', json={}).status_code == 200
    assert calage.concordance(dossier)['ok'] is False


def test_accord_non_evalue_si_des_donnees_manquent(projet):
    from core.decision_readiness import evaluate_data_readiness
    etat = evaluate_data_readiness(project_dir=projet[1])
    assert 'releves_concordants' not in etat['checks'] and 'releves_concordants' not in etat['missing_inputs']


# ---------- Calage avec EPANET ----------
def test_un_releve_ne_modifie_jamais_le_modele(inp):
    donnees = _donnees(inp, mesures=[_mesure('R1', '00:00', 7.5), _mesure('N1', '00:00', 40)])
    with calage.ModeleTerrain(inp, donnees) as modele:
        assert modele.chemin == str(inp) and modele.coefficient == 1.0


def test_calage_reproduit_le_debit_entrant(inp):
    # Demande du modèle à 0 h : 15 l/s ; à 1 h : 30 l/s.
    donnees = _donnees(inp, mesures=[_mesure('R1', '00:00', 7.5), _mesure('R1', '01:00', 15)], caler=True)
    with calage.ModeleTerrain(inp, donnees, 1.5) as modele:
        temporaire = Path(modele.chemin)
        assert modele.coefficient == pytest.approx(0.5, rel=1e-4)
        assert calage.simuler(modele.chemin)['fourni']['R1'][:2] == pytest.approx([11.25, 22.5], rel=1e-3)
    assert not temporaire.exists()


def test_gros_consommateur_fixe_malgre_calage_et_scenario(inp):
    donnees = _donnees(inp, mesures=[_mesure('R1', '00:00', 9)], consommateurs=[{'noeud': 'N1', 'debit_ls': 4}], caler=True)
    with calage.ModeleTerrain(inp, donnees, 1.5) as modele:
        assert modele.coefficient == pytest.approx(1.0, rel=1e-3)   # (9 − 4) / 5
        demande = calage.simuler(modele.chemin)['demande']
    assert demande['N1'][:4] == pytest.approx([4, 4, 4, 4], rel=1e-3)
    assert demande['N2'][:2] == pytest.approx([7.5, 15], rel=1e-3)


@pytest.mark.parametrize('unite, par_ls', [('CMH', 3.6), ('GPM', 15.850323)])
def test_gros_consommateur_dans_l_unite_du_modele(inp, unite, par_ls):
    inp.write_text(INP.replace('Units LPS', f'Units {unite}').replace('[END]', '[DEMANDS]\n N1 6 1\n N1 4 1\n[END]'), encoding='utf-8')
    chemin = inp_avec_consommateurs(inp, [{'noeud': 'N1', 'debit_ls': 2, 'repartition': 'profil'}])
    try:
        ligne = next(x for x in terrain.sections_inp(chemin)['JUNCTIONS'] if x[0] == 'N1')
        assert float(ligne[2]) * 1.0 == pytest.approx(2 * par_ls, rel=1e-6)   # pattern 1 : moyenne 1,0
        assert terrain.sections_inp(chemin)['DEMANDS'] == []
        serie = calage.simuler(chemin)['demande']['N1']
        assert sum(serie[:24]) / 24 == pytest.approx(2, rel=1e-3)
    finally:
        Path(chemin).unlink()


@pytest.mark.parametrize('valeur, extrait', [(0.3, 'trop grand'), (3, 'gros consommateurs')])
def test_calage_refuse_plutot_que_borne(inp, valeur, extrait):
    consommateurs = [{'noeud': 'N1', 'debit_ls': 4}] if valeur == 3 else []
    donnees = _donnees(inp, mesures=[_mesure('R1', '00:00', valeur)], consommateurs=consommateurs, caler=True)
    with pytest.raises(calage.CalageImpossible, match=extrait), calage.ModeleTerrain(inp, donnees):
        pass


def test_bilan_dit_si_les_releves_ont_modifie_le_calcul(inp):
    assert calage.bilan_releves(inp, _donnees(inp)) is None
    # Relevé sans commune mesure avec le modèle : refus motivé, relevé et calcul côte à côte.
    refuse = calage.bilan_releves(inp, _donnees(inp, mesures=[_mesure('R1', '00:00', 1)]))
    assert refuse['calage']['possible'] is False and 'écart trop grand' in refuse['calage']['raison']
    assert refuse['lignes'][0]['valeur'] == 1 and refuse['lignes'][0]['calcule'] == pytest.approx(15, rel=1e-3)
    # Relevé plausible : utilisé seulement si le calage est demandé.
    mesures = [_mesure('R1', '00:00', 12)]
    assert calage.bilan_releves(inp, _donnees(inp, mesures=mesures))['calage']['applique'] is False
    applique = calage.bilan_releves(inp, _donnees(inp, mesures=mesures, caler=True))
    assert applique['calage']['applique'] is True
    assert applique['lignes'][0]['calcule'] == pytest.approx(12, rel=1e-3)


def test_verdict_selon_les_tolerances():
    couples = [(20, 20.5)] * 17 + [(20, 21.5)] * 3
    assert calage._verdict(couples, calage.TOLERANCES['pression'], False)['conforme'] is True
    assert calage._verdict(couples + [(20, 23)], calage.TOLERANCES['pression'], False)['conforme'] is False
    assert calage._verdict([(10, 10.4)] * 9 + [(10, 10.8)], calage.TOLERANCES['debit'], True)['conforme'] is True


def test_interpolation_entre_deux_pas():
    assert calage.valeur_a([10, 20], [0, 1], 0.25) == pytest.approx(12.5)
    assert calage.valeur_a([10, 20], [0, 1], 2) is None


def test_profil_du_modele(inp):
    assert profil_du_modele(inp) == {'id': '1', 'motifs': 1, 'valeurs': [1, 2, 0.5, 0.5] * 6}


def test_lire_pattern_horaire(tmp_path):
    projet = tmp_path / 'projet'
    dossier = projet / 'inputs' / 'daily'
    dossier.mkdir(parents=True)
    fichier = dossier / 'hourly_demand_pattern.csv'
    fichier.write_text('hour;multiplier;source;qualite\n00;1.0;x;y\n', encoding='utf-8')
    assert lire_pattern_horaire(projet) == []

    lignes = ['hour;multiplier;source;qualite'] + [f'{h:02d};1.000;x;y' for h in range(24)]
    fichier.write_text('\n'.join(lignes), encoding='utf-8')
    assert len(lire_pattern_horaire(projet)) == 24


def test_inp_avec_pattern_horaire(tmp_path):
    inp = tmp_path / 'mini.inp'
    inp.write_text("""[JUNCTIONS]
 J1 100 5 ANCIEN
 J2 90 3
[DEMANDS]
 J1 5 ANCIEN
[PATTERNS]
 ANCIEN 1 2 3
 HP_HORAIRE 9 9
[OPTIONS]
 Units LPS
 Pattern ANCIEN
[END]
""", encoding='utf-8')
    valeurs = [round(0.5 + i / 24, 3) for i in range(24)]

    chemin = inp_avec_pattern_horaire(inp, valeurs)
    try:
        texte = Path(chemin).read_text(encoding='utf-8')
        assert 'J1 100 5 HP_HORAIRE' in texte
        assert 'J2 90 3 HP_HORAIRE' in texte
        assert 'J1 5 HP_HORAIRE' in texte
        assert ' Pattern HP_HORAIRE' in texte and ' Pattern ANCIEN' not in texte
        assert 'ANCIEN 1 2 3' in texte
        ecrites = [float(x) for ligne in texte.splitlines() if ligne.startswith('HP_HORAIRE') for x in ligne.split()[1:]]
        assert len(ecrites) == 24
    finally:
        Path(chemin).unlink()


def test_inp_avec_facteur_demande(tmp_path):
    inp = tmp_path / 'mini.inp'
    inp.write_text('[JUNCTIONS]\n J1 100 4\n J2 90 0\n[DEMANDS]\n J1 2\n[END]\n', encoding='utf-8')
    chemin = inp_avec_facteur_demande(inp, 1.5)
    try:
        texte = Path(chemin).read_text(encoding='utf-8')
        assert 'J1 100 6' in texte
        assert 'J1 3' in texte
        assert 'J2 90 0' in texte
    finally:
        Path(chemin).unlink()


def test_facteur_de_demande_transmis_au_calcul(tmp_path, monkeypatch):
    from web_core import web_simulation_pipeline as w

    inp = tmp_path / 'mini.inp'
    inp.write_text('[JUNCTIONS]\n J1 100 4\n[END]\n', encoding='utf-8')
    vus = {}

    def faux_execute(args, progress_cb=None):
        vus['inp'] = args.inp
        vus['texte'] = Path(args.inp).read_text(encoding='utf-8')
        raise RuntimeError('arrêt du test')

    monkeypatch.setattr(w, 'execute_simulation', faux_execute)
    pipeline = w.WebSimulationPipeline('_test_projet', str(inp))
    pipeline.project_path = tmp_path
    with pytest.raises(RuntimeError):
        pipeline.run_web_simulation(config_overrides={'demande': {'nom': 'Essai', 'multiplicateur': 1.5, 'courbe': None}})
    assert vus['inp'] != str(inp)
    assert 'J1 100 6' in vus['texte']

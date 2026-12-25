"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Réglages enregistrés de l'atelier : aucun paramètre du calcul perdu entre l'enregistrement et le chargement
        (static/js/hp-reglages.js et web_core/web_routes_projects.py).
"""

import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from app import app
from web_core.web_routes_projects import CLES_REGLAGES

RACINE = Path(__file__).resolve().parents[1]


def champs():
    """[(clé enregistrée, identifiant du champ, nature)] lus dans la table du script."""
    source = (RACINE / 'static/js/hp-reglages.js').read_text(encoding='utf-8')
    table = source[source.index('var CHAMPS = ['):source.index('];')]
    return re.findall(r"\['(\w+)', '(\w+)', '(\w+)'\]", table)


def test_le_serveur_accepte_chaque_reglage_de_l_atelier():
    assert len(champs()) == 21      # la demande et le débit, lus par leur propre module, s'y ajoutent
    assert [cle for cle in [c for c, _, _ in champs()] + ['demande', 'modification_debit'] if cle not in CLES_REGLAGES] == []


def test_chaque_parametre_du_calcul_est_enregistrable():
    """Tout champ lu pour lancer un calcul figure dans la table ; la demande et le débit passent par HPDemande et HPDebit, testés plus bas."""
    source = (RACINE / 'static/js/hp-simulation-6-comparaison.js').read_text(encoding='utf-8')
    debut = source.index('function getSimulationConfig()')
    lus = set(re.findall(r"getElementById\('(\w+)'\)", source[debut:source.index('};', debut)]))
    assert lus and lus - {identifiant for _, identifiant, _ in champs()} == set()


def test_aller_retour_sans_perte(connecter):
    projet, nom = f'_test_reglages_{uuid.uuid4().hex[:8]}', 'Pointe été'
    dossier = Path('projects') / projet
    (dossier / 'data').mkdir(parents=True)
    try:
        client = connecter(app)
        verifier_aller_retour(client, projet, nom)
    finally:
        shutil.rmtree(dossier)


def verifier_aller_retour(client, projet, nom):
    envoyes = {cle: {'case': True, 'nombre': 0, 'facultatif': '', 'liste': '0.25'}[nature] for cle, _, nature in champs()}
    envoyes['modification_debit'] = {'noeud': 'J-10', 'debit_ls': -2.5}
    envoyes['demande'] = {'nom': 'Jour de marché', 'multiplicateur': 1.5, 'courbe': [0.0] + [1.2] * 23}
    reponse = client.post(f'/save_scenario/{projet}', json={'name': nom, 'inconnu': 1, **envoyes})
    assert reponse.get_json()['success'] is True
    recu = next(x for x in client.get(f'/list_scenarios/{projet}').get_json() if x['name'] == nom)
    assert recu['config'] == envoyes      # le zéro et la valeur vide sont conservés, la clé inconnue écartée


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_la_demande_et_le_debit_suivent_les_reglages():
    """Lue, reposée à l'identique ; une saisie incomplète n'est pas enregistrée ; un ancien enregistrement garde l'écran."""
    script = """
const champs = {}, alertes = [], envois = [], ecouteurs = {};
const champ = id => champs[id] = champs[id] || { id, value: '', checked: false, hidden: false, dataset: { url: '/apercu', projet: 'p' }, options: [], textContent: '',
    classList: { toggle() {} }, setAttribute() {}, replaceChildren() {}, append() {}, dispatchEvent() {}, addEventListener() {} };
['blocDebit', 'configPane', 'debitPortee', 'debitNoeud', 'debitValeur', 'debitSens', 'debitSaisie', 'debitChampNoeud', 'debitEffet', 'debitNoeuds', 'debitNoeudErreur', 'debitValeurErreur'].forEach(champ);
champs.debitPortee.value = 'aucun'; champs.debitSens.value = '1';
global.Event = global.CustomEvent = class { constructor(type) { this.type = type; } };
global.window = { addEventListener() {}, clearTimeout() {}, setTimeout() {}, getSimulationConfig: () => ({}) };
global.document = { getElementById: id => champs[id] || null, querySelector: () => champs.blocDebit, dispatchEvent() {}, createDocumentFragment: () => ({ append() {} }),
    createElement: () => ({ append() {} }), addEventListener: (t, f) => { ecouteurs[t] = f; } };
global.alert = m => alertes.push(m);
global.fetch = (url, o) => { if (o) { envois.push(JSON.parse(o.body)); } return Promise.resolve({ json: () => Promise.resolve(o ? { success: true } : [{ name: 'ancien', config: { pressure_min: 20 } }]) }); };
window.hpAtelier = { rafraichir() {}, demanderReglages: () => Promise.resolve({ nom: 'x' }), choisir: () => Promise.resolve('ancien') };
let demande = null, fauteDemande = null;
window.HPDemande = { lire: () => demande, poser: d => { demande = d; }, erreur: () => fauteDemande };
require(%s); require(%s);
const R = window.HPReglages, D = window.HPDebit, sortie = {};
(async () => {
    ecouteurs['hp:reseau']({ detail: { nodes: [{ id: 'J-10', type: 'junction' }] } });
    sortie.aucun = R.lire().modification_debit;
    sortie.retours = [{ noeud: 'J-10', debit_ls: -2.5 }, { noeud: null, debit_ls: 4 }, null].map(m => { R.poser({ modification_debit: m }); return R.lire().modification_debit; });
    champs.debitPortee.value = 'noeud'; await R.enregistrer();
    sortie.refuse = [envois.length, alertes.pop()];
    R.poser({ modification_debit: { noeud: 'J-10', debit_ls: 1.5 }, demande: { nom: 'Marché', multiplicateur: 2, courbe: null } });
    fauteDemande = { message: 'multiplicateur impossible' }; await R.enregistrer(); sortie.demandeRefusee = [envois.length, alertes.pop()]; fauteDemande = null;
    await R.enregistrer();
    sortie.envoye = envois[0].modification_debit; sortie.demande = envois[0].demande;
    await R.charger(); sortie.ancien = [D.lire(), alertes.pop()]; R.poser({ demande: null }); sortie.modele = R.lire().demande;
    R.poser({ modification_debit: { noeud: 'DISPARU', debit_ls: 1 } }); sortie.disparu = D.erreur().message;
    console.log(JSON.stringify(sortie));
})();
""" % tuple(json.dumps(str(RACINE / 'static/js' / f)) for f in ('hp-debit.js', 'hp-reglages.js'))
    r = json.loads(subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8', timeout=30).stdout)
    assert r['aucun'] is None
    assert r['retours'] == [{'noeud': 'J-10', 'debit_ls': -2.5}, {'noeud': None, 'debit_ls': 4}, None]
    assert r['refuse'][0] == 0 and 'Choisissez un nœud' in r['refuse'][1]
    assert r['demandeRefusee'][0] == 0 and 'multiplicateur impossible' in r['demandeRefusee'][1]
    assert r['envoye'] == {'noeud': 'J-10', 'debit_ls': 1.5} and r['demande'] == {'nom': 'Marché', 'multiplicateur': 2, 'courbe': None}
    assert r['modele'] is None      # « Celui du modèle »
    assert r['ancien'][0] == {'noeud': 'J-10', 'debit_ls': 1.5} and 'conservée' in r['ancien'][1]
    assert 'DISPARU' in r['disparu']


def test_port_de_lancement_direct():
    """« python app.py » écoute sur PORT, 5000 sans elle."""
    source = (RACINE / 'app.py').read_text(encoding='utf-8')
    assert "port = int(os.environ.get('PORT') or 5000)" in source

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-26
Objet : Les listes de projets lisent le statut et la date au début du fichier de résultats, sans le charger en entier.
"""

import json

import pytest

from core import results_manager
from core.results_manager import ResultsNotFoundError, load_results_summary, resume_du_debut
from core.results_manager_saas import ResultsManagerSaaS
from core.storage import LocalStore

RESULTATS = {
    'project_info': {'name': 'Réseau d\'été', 'timestamp': '2026-12-24T13:00:00'},
    'params_used': {'seuil': 20.0, 'pn': None, 'liste': [1, {'a': '}'}]},
    'summary': {'overall_status': 'CRITIQUE'},
    'simulation': {'pressions': list(range(40000))},
}


def _sans_lecture_complete(monkeypatch):
    def interdit(*_args, **_kwargs):
        raise AssertionError('le fichier entier ne doit pas être lu')
    monkeypatch.setattr(results_manager, 'load_results', interdit)
    monkeypatch.setattr(ResultsManagerSaaS, 'load_results_core', interdit)


@pytest.mark.parametrize('retrait', [None, 2])
def test_resume_lu_au_debut(tmp_path, monkeypatch, retrait):
    (tmp_path / 'results_core.json').write_text(json.dumps(RESULTATS, ensure_ascii=False, indent=retrait), encoding='utf-8')
    _sans_lecture_complete(monkeypatch)
    assert load_results_summary(tmp_path) == {c: RESULTATS[c] for c in ('project_info', 'summary')}


def test_resume_loin_du_debut_ou_absent(tmp_path):
    """Ordre inhabituel : le fichier entier est lu. Aucun fichier : même erreur qu'avant."""
    with pytest.raises(ResultsNotFoundError):
        load_results_summary(tmp_path)
    inverse = dict(reversed(RESULTATS.items()))
    assert resume_du_debut(json.dumps(inverse)[:results_manager.TAILLE_DEBUT]) is None
    (tmp_path / 'results_core.json').write_text(json.dumps(inverse), encoding='utf-8')
    assert load_results_summary(tmp_path)['summary'] == RESULTATS['summary']


def test_resume_depuis_le_stockage(tmp_path, monkeypatch):
    gestion = ResultsManagerSaaS(LocalStore(tmp_path))
    with pytest.raises(ResultsNotFoundError):
        gestion.load_results_summary('org-a', 'reseau')
    cle = gestion._build_results_key('org-a', 'reseau', 'results_core.json')
    gestion.storage.put_bytes(cle, json.dumps(RESULTATS).encode('utf-8'))
    _sans_lecture_complete(monkeypatch)
    assert gestion.load_results_summary('org-a', 'reseau')['summary'] == RESULTATS['summary']


def test_resultats_ecrits_sans_mise_en_forme(tmp_path):
    """Un fichier de résultats tient sur une ligne, en local comme dans le stockage, et se relit à l'identique."""
    complet = {**RESULTATS, 'simulation': {'pressions': [1.5, None], 'node_series': {'é': [1]}}}
    results_manager.write_split_results(tmp_path, complet)
    gestion = ResultsManagerSaaS(LocalStore(tmp_path / 'stockage'))
    cle, _ = gestion.write_split_results('org-a', 'reseau', complet)
    ecrit = (tmp_path / 'results_core.json').read_bytes()
    assert ecrit == gestion.storage.get_bytes(cle) and b'\n' not in ecrit and b'": ' not in ecrit
    assert results_manager.load_results(tmp_path, load_export=True) == gestion.load_results('org-a', 'reseau', load_export=True) == complet

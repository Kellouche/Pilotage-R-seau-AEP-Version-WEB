"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Les rapports texte nomment le fichier du client, jamais la copie temporaire calculée ni un chemin du serveur.
"""

import re
import shutil
from pathlib import Path

from tests.test_pas_de_calcul import CYCLES
from web_core.config_simulation import construire_config
from web_core.web_simulation_pipeline import run_web_simulation

RACINE = Path(__file__).resolve().parent.parent


def test_rapports_au_nom_du_fichier_du_client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(RACINE / 'config', tmp_path / 'config')
    projet = tmp_path / 'projects' / 'p'
    (projet / 'data').mkdir(parents=True)
    inp = projet / 'data' / 'reseau_client.inp'
    inp.write_text(CYCLES, encoding='utf-8')
    # Une durée différente de celle du fichier oblige à calculer une copie temporaire.
    run_web_simulation('p', str(inp), config_overrides={**construire_config({}), 'duree_h': 6, 'skip_courbes': True})
    rapports = [*projet.rglob('decision_report*.txt'), *projet.rglob('audit_hydraulique*.txt'), *projet.rglob('synthesis*.txt')]
    assert len(rapports) >= 2
    for rapport in rapports:
        texte = rapport.read_text(encoding='utf-8')
        assert 'reseau_client' in texte, rapport.name
        assert not re.search(r'\btmp\w{6,}|[A-Za-z]:\\|' + re.escape(tmp_path.as_posix()), texte), rapport.name
    synthese = next(projet.rglob('synthesis*.txt')).read_text(encoding='utf-8')
    assert 'N/A' not in synthese.replace('Variante retenue: N/A', '') and 'Points analysés: 0' not in synthese
    assert '- Profil: celui du modèle' in next(projet.rglob('decision_report*.txt')).read_text(encoding='utf-8')

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : La suite de tests n'écrit jamais dans la base de développement (tests/conftest.py), même après l'import de app.py,
        qui relit le fichier .env, et même depuis un processus lancé par un test.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import app as application
from core.database import get_db_engine
from core.processus_epanet import _env_sous_processus

RACINE = Path(__file__).resolve().parent.parent


def test_base_propre_a_la_session(pytestconfig):
    assert application.app is not None
    base = Path(get_db_engine().url.database).resolve()
    assert base == (pytestconfig.dossier_base / 'tests.db').resolve()
    assert Path(tempfile.gettempdir()).resolve() in base.parents and base.name != 'hydropilot_local.db'


def test_un_calcul_garde_la_base_du_serveur(monkeypatch, tmp_path):
    """Un fichier .env présent à la racine ne remplace pas la base transmise au processus de calcul."""
    shutil.copytree(RACINE / 'core', tmp_path / 'core', ignore=shutil.ignore_patterns('__pycache__'))
    (tmp_path / '.env').write_text('DATABASE_URL=sqlite:///autre.db\n', encoding='utf-8')
    code = "import os, core.app_config; print(os.environ['DATABASE_URL'])"

    def lire(env):
        return subprocess.run([sys.executable, '-c', code], cwd=tmp_path, env={**env, 'PYTHONPATH': str(tmp_path)},
                              check=True, capture_output=True, text=True).stdout.strip()
    env = _env_sous_processus()
    assert lire(env) == os.environ['DATABASE_URL']
    env.pop('HYDROPILOT_ENV_CHARGE')
    assert lire(env) == 'sqlite:///autre.db'   # sans ce repère, .env l'emporterait

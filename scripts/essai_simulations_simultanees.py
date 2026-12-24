#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Essai du jalon de la phase 2 « 5 simulations concurrentes d'organisations distinctes s'exécutent
        sans interférence ». Cinq organisations copient la démonstration SC2026-Base et la calculent chacune
        avec sa propre durée (24 à 72 h), d'abord seules (référence), puis toutes en même temps. Chaque
        calcul simultané doit rendre exactement les métriques de sa référence (extraction du Golden Master)
        et sa propre durée. Tout se passe dans un dossier temporaire avec sa propre base : aucun projet réel
        n'est touché. Les calculs sont faits par EPANET, comme dans l'application.

Usage : .venv/Scripts/python scripts/essai_simulations_simultanees.py [--places N]
        --places : simulations simultanées par processus serveur (SIMULATIONS_PROCESSUS_MAX, 1 par défaut).
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DUREES_H = [24, 36, 48, 60, 72]
MOT_DE_PASSE = 'Essai-simultane-2026!'


def preparer(places: int) -> Path:
    """Dossier temporaire, base propre et réglage des places, avant tout import de l'application."""
    dossier = Path(tempfile.mkdtemp(prefix='hp_simultanes_'))
    (dossier / 'projects' / 'SC2026-Base' / 'data').mkdir(parents=True)
    (dossier / 'uploads').mkdir()
    shutil.copytree(RACINE / 'config', dossier / 'config')   # règles de décision lues depuis le dossier courant
    shutil.copy2(RACINE / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp',
                 dossier / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp')
    os.environ.update(DATABASE_URL=f"sqlite:///{(dossier / 'base.db').as_posix()}", FLASK_ENV='testing',
                      SIMULATIONS_PROCESSUS_MAX=str(places), SECRET_KEY='essai-simultanes-cle-locale')
    sys.path.insert(0, str(RACINE))
    sys.path.insert(0, str(RACINE / 'tests'))
    os.chdir(dossier)
    return dossier


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__.split('Usage')[0])
    options.add_argument('--places', type=int, default=1)
    places = options.parse_args().places
    dossier = preparer(places)
    try:
        from compare_golden_master import extract_metrics, extract_run_config
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import core.database
        from core.auth import create_user_with_org
        from core.models import Base
        from hydropilot import create_app

        moteur = create_engine(os.environ['DATABASE_URL'], connect_args={'check_same_thread': False})
        Base.metadata.create_all(moteur)
        fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
        core.database._engine, core.database._session_factory = moteur, fabrique
        app = create_app('testing')
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)

        clients = []
        with fabrique() as session:
            for i, duree in enumerate(DUREES_H):
                courriel = f'essai{i}@regie-eaux.test'
                create_user_with_org(session=session, email=courriel, password=MOT_DE_PASSE,
                                     org_name=f'Régie essai {i}', role='owner', billing_plan='exploitation')
                client = app.test_client()
                assert client.post('/login', data={'email': courriel, 'password': MOT_DE_PASSE}).status_code in (200, 302)
                reponse = client.post('/projets/SC2026-Base/copier')
                assert reponse.status_code == 201, reponse.get_data(as_text=True)
                clients.append((client, reponse.get_json()['project_id'], duree))

        def calculer(element):
            client, projet, duree = element
            debut = time.monotonic()
            reponse = client.post('/run_simulation', json={'project_id': projet, 'config': {'duration': duree}})
            assert reponse.status_code == 200, (projet, reponse.status_code, reponse.get_data(as_text=True)[:300])
            while True:
                etat = client.get(f'/simulation_status/{projet}').get_json()
                if etat.get('status') not in ('running', 'pending'):
                    break
                time.sleep(1)
            duree_s = time.monotonic() - debut
            if etat.get('status') != 'completed':
                return projet, duree, duree_s, None, etat.get('status'), etat.get('message')
            donnees = json.loads((dossier / 'projects' / projet / 'results_core.json').read_text(encoding='utf-8'))
            empreinte = {'metriques': extract_metrics(donnees), 'config': extract_run_config(donnees),
                         'duree_h': ((donnees.get('simulation_metadata') or {}).get('time_variation') or {}).get('hours')}
            return projet, duree, duree_s, empreinte, 'completed', ''

        print(f"Places de simulation par processus serveur : {places}")
        references = {}
        for element in clients:
            projet, duree, duree_s, empreinte, statut, message = calculer(element)
            assert empreinte, f"référence {projet} : {statut} {message}"
            assert float(empreinte['duree_h']) == duree, (projet, empreinte['duree_h'], duree)
            references[projet] = empreinte
            print(f"  seul      {projet} {duree:>3} h : {duree_s:6.1f} s, durée calculée {empreinte['duree_h']} h")

        debut = time.monotonic()
        with ThreadPoolExecutor(max_workers=len(clients)) as groupe:
            resultats = list(groupe.map(calculer, clients))
        total_s = time.monotonic() - debut

        ecarts = 0
        for projet, duree, duree_s, empreinte, statut, message in resultats:
            identique = empreinte is not None and empreinte == references[projet]
            ecarts += not identique
            print(f"  ensemble  {projet} {duree:>3} h : {duree_s:6.1f} s, {statut}, "
                  f"{'identique à sa référence' if identique else 'DIFFÉRENT ' + str(message)}")
        distinctes = len({json.dumps(r['metriques'], sort_keys=True) for r in references.values()})
        print(f"Cinq calculs simultanés en {total_s:.1f} s ; références distinctes : {distinctes}/5 ; écarts : {ecarts}")
        print("RÉSULTAT :", "PASS" if ecarts == 0 and distinctes == 5 else "ÉCHEC")
        # Les annexes (cartes PDF) se publient après l'annonce de la fin : attendre avant d'effacer le dossier.
        limite = time.monotonic() + 300
        while threading.active_count() > 1 and time.monotonic() < limite:
            time.sleep(1)
        return 0 if ecarts == 0 and distinctes == 5 else 1
    finally:
        os.chdir(RACINE)
        shutil.rmtree(dossier, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())

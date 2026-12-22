"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Exécution isolée des tâches EPANET / matplotlib dans un sous-processus Python
        séparé (python -m core.processus_epanet). La bibliothèque EPANET ne tolère qu'un
        réseau ouvert par processus : deux chargements simultanés provoquent un plantage
        natif (0xC0000005 / 0xC0000409). Les arguments passent en JSON sur stdin, le
        résultat passe par un fichier JSON temporaire supprimé dans finally.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from core.app_config import BaseConfig

logger = logging.getLogger(__name__)

ATTENTE_MAX_S = 60.0
DELAI_DEFAUT_S = 90.0

_verrou_sem = threading.Lock()
_semaphore_actif: threading.BoundedSemaphore | None = None
_limite_semaphore: int | None = None


class ServeurOccupe(RuntimeError):
    """Aucun emplacement de processus EPANET n'est disponible avant la fin de l'attente."""


class ProcessusInterrompu(RuntimeError):
    """Le sous-processus EPANET a planté, dépassé le délai ou produit un résultat illisible."""


class ErreurTache(RuntimeError):
    """Exception Python levée normalement par la tâche dans le sous-processus."""

    def __init__(self, type_erreur: str, message_erreur: str):
        self.type_erreur = type_erreur
        self.message_erreur = message_erreur
        super().__init__(f"{type_erreur}: {message_erreur}")


def _limite_processus() -> int:
    try:
        from flask import current_app
        if current_app:
            return max(1, int(current_app.config.get('EPANET_PROCESSUS_MAX', BaseConfig.EPANET_PROCESSUS_MAX)))
    except Exception:
        pass
    return max(1, int(BaseConfig.EPANET_PROCESSUS_MAX))


def _obtenir_semaphore() -> threading.BoundedSemaphore:
    global _semaphore_actif, _limite_semaphore
    limite = _limite_processus()
    with _verrou_sem:
        if _semaphore_actif is None or _limite_semaphore != limite:
            _semaphore_actif = threading.BoundedSemaphore(limite)
            _limite_semaphore = limite
        return _semaphore_actif


def _tache_apercu_terrain(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.calage_terrain import apercu
    return apercu(arguments['inp'], arguments['donnees'])


def _tache_preparer_projet(arguments: dict[str, Any]) -> dict[str, Any]:
    """Prépare un projet (profils réseau + dossier disque et carte initiale) dans un seul processus."""
    inp_source = Path(arguments['inp_source'])
    project_id = arguments.get('project_id')
    creer_disque = bool(arguments.get('creer_disque', True))
    generer_profils = bool(arguments.get('generer_profils', True))

    resultat: dict[str, Any] = {
        'project_id': project_id,
        'network_profile': None,
        'mapping': None,
        'avertissement_profils': None,
        'avertissement_disque': None,
    }

    if generer_profils:
        try:
            from core.project_manager_saas import ProjectManagerSaaS
            gestionnaire = ProjectManagerSaaS.__new__(ProjectManagerSaaS)
            profile, mapping = gestionnaire._generate_network_profiles(inp_source)
            resultat['network_profile'] = profile
            resultat['mapping'] = mapping
        except Exception as exc:
            resultat['avertissement_profils'] = f"{type(exc).__name__}: {exc}"

    if creer_disque and project_id:
        try:
            from core.project_manager import create_project
            dossier = create_project(project_id, str(inp_source), dossier_reserve=True)
            resultat['project_id'] = dossier.name
        except Exception as exc:
            resultat['avertissement_disque'] = f"{type(exc).__name__}: {exc}"

    return resultat


# Liste fermée des tâches accessibles en fonctionnement normal.
TACHES: dict[str, Callable[[dict[str, Any]], Any]] = {
    'apercu_terrain': _tache_apercu_terrain,
    'preparer_projet': _tache_preparer_projet,
}


def _obtenir_tache(nom: str) -> Callable[[dict[str, Any]], Any]:
    if nom in TACHES:
        return TACHES[nom]
    # Tâches réservées aux tests automatisés (jamais actives en fonctionnement normal).
    if os.environ.get('HYDROPILOT_TACHES_TEST') == '1':
        if nom == '_test_ok':
            return lambda args: {'echo': args}
        if nom == '_test_erreur':
            def _lever(args):
                raise ValueError(str(args.get('message', 'erreur test')))
            return _lever
        if nom == '_test_crash':
            return lambda _args: os._exit(139)
        if nom == '_test_lent':
            def _dormir(args):
                time.sleep(float(args.get('secondes', 10)))
                return {'fini': True}
            return _dormir
    raise ValueError(f"Tâche inconnue : {nom}")


def _env_sous_processus() -> dict[str, str]:
    env = os.environ.copy()
    racine = str(Path(__file__).resolve().parent.parent)
    existant = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = racine if not existant else f"{racine}{os.pathsep}{existant}"
    return env


def executer(
    tache: str,
    arguments: dict[str, Any],
    delai_s: float = DELAI_DEFAUT_S,
    attente_max_s: float | None = None,
) -> Any:
    """Exécute ``tache`` dans un sous-processus isolé et retourne son résultat JSON."""
    if tache not in TACHES and not (
        os.environ.get('HYDROPILOT_TACHES_TEST') == '1'
        and tache in {'_test_ok', '_test_erreur', '_test_crash', '_test_lent'}
    ):
        raise ValueError(f"Tâche EPANET non autorisée : {tache}")

    attente = ATTENTE_MAX_S if attente_max_s is None else float(attente_max_s)
    semaphore = _obtenir_semaphore()
    if not semaphore.acquire(timeout=attente):
        logger.warning("Limite de processus EPANET atteinte (%s) pour la tâche %s", _limite_processus(), tache)
        raise ServeurOccupe("Le serveur traite déjà plusieurs réseaux. Réessayez dans une minute.")

    fd, chemin_resultat = tempfile.mkstemp(prefix='hp_epanet_', suffix='.json')
    os.close(fd)
    proc: subprocess.Popen | None = None
    try:
        entree = json.dumps(arguments, ensure_ascii=False)
        commande = [sys.executable, '-W', 'ignore', '-m', 'core.processus_epanet', tache, '--resultat', chemin_resultat]
        proc = subprocess.Popen(
            commande,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace',
            cwd=os.getcwd(),
            env=_env_sous_processus(),
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        try:
            _, stderr = proc.communicate(input=entree, timeout=delai_s)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
            logger.error("Délai dépassé (%ss) pour le sous-processus EPANET (%s).", delai_s, tache)
            raise ProcessusInterrompu("Délai dépassé lors du traitement EPANET.") from exc

        if proc.returncode != 0:
            logger.error(
                "Sous-processus EPANET interrompu (tâche=%s, code=%s) : %s",
                tache, proc.returncode, (stderr or '')[-500:],
            )
            raise ProcessusInterrompu(f"Sous-processus interrompu (code {proc.returncode}).")

        try:
            contenu = Path(chemin_resultat).read_text(encoding='utf-8')
            payload = json.loads(contenu)
        except Exception as exc:
            logger.error("Résultat JSON invalide pour la tâche EPANET %s : %s", tache, exc)
            raise ProcessusInterrompu("Résultat du sous-processus EPANET illisible.") from exc

        if not isinstance(payload, dict):
            raise ProcessusInterrompu("Format de résultat du sous-processus EPANET invalide.")
        if payload.get('ok'):
            return payload.get('resultat')

        type_err = str(payload.get('type') or 'Exception')
        msg_err = str(payload.get('message') or '')
        logger.warning("Erreur dans la tâche EPANET %s (%s) : %s", tache, type_err, msg_err)
        raise ErreurTache(type_err, msg_err)
    finally:
        Path(chemin_resultat).unlink(missing_ok=True)
        semaphore.release()


def _main() -> int:
    parser = argparse.ArgumentParser(description="Exécution isolée d'une tâche EPANET.")
    parser.add_argument('tache')
    parser.add_argument('--resultat', required=True)
    opts = parser.parse_args()

    sortie = Path(opts.resultat)
    try:
        arguments = json.loads(sys.stdin.buffer.read().decode('utf-8') or '{}')
        fonction = _obtenir_tache(opts.tache)
        resultat = fonction(arguments)
        payload = {'ok': True, 'resultat': resultat}
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        payload = {'ok': False, 'type': type(exc).__name__, 'message': str(exc)}
    sortie.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(_main())

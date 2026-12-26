"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-26
Objet : Exécution isolée des tâches EPANET / matplotlib dans un sous-processus Python
        séparé (python -m core.processus_epanet). La bibliothèque EPANET ne tolère qu'un
        réseau ouvert par processus : deux chargements simultanés provoquent un plantage
        natif (0xC0000005 / 0xC0000409). Les arguments passent en JSON sur stdin, le
        résultat passe par un fichier JSON temporaire supprimé dans finally.
        ``executer`` : travaux courts (imports, aperçus, figures). ``executer_suivi`` : simulations,
        avec progression, attente d'une place, arrêt réel et dossier temporaire propre.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from core.app_config import BaseConfig
from core.etat_calcul import RAPPEL_SUIVI_S

logger = logging.getLogger(__name__)

ATTENTE_MAX_S = 60.0
DELAI_DEFAUT_S = 90.0
PAS_SUIVI_S = 0.5
MESSAGE_ATTENTE = "En attente : un autre calcul est en cours."

_verrou_sem = threading.Lock()
_semaphore_actif: threading.BoundedSemaphore | None = None
_limite_semaphore: int | None = None
_places_simulation: threading.BoundedSemaphore | None = None
_limite_places_simulation: int | None = None


class ServeurOccupe(RuntimeError):
    """Aucun emplacement de processus EPANET n'est disponible avant la fin de l'attente."""


class ProcessusInterrompu(RuntimeError):
    """Le sous-processus EPANET a planté, dépassé le délai ou produit un résultat illisible."""


class CalculAnnule(RuntimeError):
    """L'arrêt du calcul a été demandé ; le sous-processus et ses descendants sont arrêtés."""


class ErreurTache(RuntimeError):
    """Exception Python levée normalement par la tâche dans le sous-processus."""

    def __init__(self, type_erreur: str, message_erreur: str):
        self.type_erreur = type_erreur
        self.message_erreur = message_erreur
        super().__init__(f"{type_erreur}: {message_erreur}")


def _reglage(nom: str) -> Any:
    try:
        from flask import current_app
        if current_app:
            return current_app.config.get(nom, getattr(BaseConfig, nom))
    except Exception:
        pass
    return getattr(BaseConfig, nom)


def _limite_processus() -> int:
    return max(1, int(_reglage('EPANET_PROCESSUS_MAX')))


def _obtenir_semaphore() -> threading.BoundedSemaphore:
    global _semaphore_actif, _limite_semaphore
    limite = _limite_processus()
    with _verrou_sem:
        if _semaphore_actif is None or _limite_semaphore != limite:
            _semaphore_actif = threading.BoundedSemaphore(limite)
            _limite_semaphore = limite
        return _semaphore_actif


def _obtenir_places_simulation() -> threading.BoundedSemaphore:
    global _places_simulation, _limite_places_simulation
    # Toujours lue dans BaseConfig : les calculs partent d'un thread sans contexte Flask.
    limite = max(1, int(BaseConfig.SIMULATIONS_PROCESSUS_MAX))
    with _verrou_sem:
        if _places_simulation is None or _limite_places_simulation != limite:
            _places_simulation = threading.BoundedSemaphore(limite)
            _limite_places_simulation = limite
        return _places_simulation


def _tache_apercu_terrain(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.calage_terrain import apercu
    return apercu(arguments['inp'], arguments['donnees'])


def _tache_apercu_debit(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.modification_debit import ModificationImpossible
    from web_core.web_simulation_pipeline import WebSimulationPipeline
    config = arguments['config']
    calcul = WebSimulationPipeline(arguments['project_id'], arguments['inp'])
    try:
        return {'bilan': calcul.apercu_debit(config.get('scenario') or 'normal', config)}
    except ModificationImpossible as exc:
        return {'refus': str(exc)}


def _tache_arret_ouvrage(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.arret_ouvrage import comparer
    return comparer(arguments)


def _tache_incendie(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.incendie import verifier
    return verifier(arguments)


def _tache_secheresse(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.secheresse import calculer
    return calculer(arguments)


def _tache_secheresse_sources(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.secheresse import lire_sources
    return lire_sources(arguments)


def _tache_controler_modele(arguments: dict[str, Any]) -> dict[str, Any]:
    """Lève ModeleRefuse, avec les lignes en cause, si EPANET ne peut pas calculer ce modèle."""
    from core.controle_modele import ModeleRefuse, message_refus, refus_epanet
    raisons = refus_epanet(arguments['chemin'])
    if raisons:
        raise ModeleRefuse(message_refus(raisons))
    return {'accepte': True}


def _tache_preparer_projet(arguments: dict[str, Any]) -> dict[str, Any]:
    """Prépare un projet (dossier disque et profils réseau) en ouvrant le modèle une seule fois."""
    inp_source = Path(arguments['inp_source'])
    project_id = arguments.get('project_id')
    creer_disque = bool(arguments.get('creer_disque', True))
    generer_profils = bool(arguments.get('generer_profils', True))

    _tache_controler_modele({'chemin': str(inp_source)})
    resultat: dict[str, Any] = {
        'project_id': project_id,
        'network_profile': None,
        'mapping': None,
        'avertissement_profils': None,
        'avertissement_disque': None,
    }

    if creer_disque and project_id:
        try:
            from core.project_manager import create_project
            # Le plan initial est dessiné ensuite (carte_initiale) : l'utilisateur ne l'attend pas.
            dossier = create_project(project_id, str(inp_source), dossier_reserve=True, carte_initiale=False)
            resultat['project_id'] = dossier.name
            if generer_profils:
                config = dossier / 'config'
                resultat['network_profile'] = json.loads((config / 'network_profile.json').read_text(encoding='utf-8'))
                resultat['mapping'] = json.loads((config / 'mapping.json').read_text(encoding='utf-8'))
        except Exception as exc:
            resultat['avertissement_disque'] = f"{type(exc).__name__}: {exc}"

    elif generer_profils:
        try:
            from core.project_manager_saas import ProjectManagerSaaS
            gestionnaire = ProjectManagerSaaS.__new__(ProjectManagerSaaS)
            profile, mapping = gestionnaire._generate_network_profiles(inp_source)
            resultat['network_profile'] = profile
            resultat['mapping'] = mapping
        except Exception as exc:
            resultat['avertissement_profils'] = f"{type(exc).__name__}: {exc}"

    return resultat


def _tache_carte_initiale(arguments: dict[str, Any]) -> dict[str, Any]:
    from core.project_manager import deposer_carte_initiale
    return {'image': deposer_carte_initiale(arguments['dossier'])}


def _en_memoire(tache: Callable[..., Any]) -> Callable[..., Any]:
    """Un même calcul d'EPANET demandé plusieurs fois par la tâche n'est fait qu'une fois."""
    def executer(arguments: dict[str, Any], sur_progression: Callable[[int, str], None]) -> Any:
        from core.memoire_calculs import calculs_en_memoire
        with calculs_en_memoire():
            return tache(arguments, sur_progression)
    return executer


def _tache_simulation(arguments: dict[str, Any], sur_progression: Callable[[int, str], None]) -> Any:
    from web_core.web_simulation_pipeline import run_web_simulation, set_progress_callback
    set_progress_callback(sur_progression)
    resultats = run_web_simulation(
        project_id=arguments['project_id'],
        inp_path=arguments['inp_path'],
        scenario=arguments.get('scenario') or 'normal',
        config_overrides=arguments.get('config_overrides') or {},
    )
    # Les résultats sont déjà écrits dans le projet. Les renvoyer entiers au serveur (plus de 100 Mo sur un
    # gros réseau) l'obligeait à les décoder d'un bloc, ce qui gelait ses autres requêtes pendant des secondes.
    return {'project_id': arguments['project_id'],
            'summary': resultats.get('summary') if isinstance(resultats, dict) else None}


def _tache_comparaison(arguments: dict[str, Any], sur_progression: Callable[[int, str], None]) -> Any:
    from core.comparaison_scenarios import comparer
    return comparer(arguments, sur_progression)


def _tache_calcul_detaille(arguments: dict[str, Any], sur_progression: Callable[[int, str], None]) -> Any:
    from core.calcul_detaille import calculer
    return calculer(arguments, sur_progression)


def _tache_figure(nom: str) -> Callable[[dict[str, Any]], Any]:
    def executer_figure(arguments: dict[str, Any]) -> Any:
        from core import figures_demande
        figures_demande.adopter_limite_physique(arguments)
        return getattr(figures_demande, nom)(arguments)
    return executer_figure


# Liste fermée des tâches accessibles en fonctionnement normal.
TACHES: dict[str, Callable[[dict[str, Any]], Any]] = {
    'apercu_terrain': _tache_apercu_terrain,
    'apercu_debit': _tache_apercu_debit,
    'arret_ouvrage': _tache_arret_ouvrage,
    'incendie': _tache_incendie,
    'secheresse': _tache_secheresse,
    'secheresse_sources': _tache_secheresse_sources,
    'controler_modele': _tache_controler_modele,
    'preparer_projet': _tache_preparer_projet,
    'carte_initiale': _tache_carte_initiale,
    'figure_avec_style': _tache_figure('figure_avec_style'),
    'figures_300_dpi': _tache_figure('figures_300_dpi'),
    'profils_perte_de_charge': _tache_figure('profils_perte_de_charge'),
}


# Tâches longues, réservées à executer_suivi : elles reçoivent en plus la fonction de progression.
TACHES_SUIVIES: dict[str, Callable[[dict[str, Any], Callable[[int, str], None]], Any]] = {
    'simulation': _en_memoire(_tache_simulation),
    'comparaison': _en_memoire(_tache_comparaison),
    'calcul_detaille': _en_memoire(_tache_calcul_detaille),
}


def _test_suivi_bavard(arguments, _sur_progression):
    morceau = 'x' * 1023 + '\n'
    for _ in range(int(arguments['octets']) // 1024):
        sys.stdout.write(morceau)
    return {'fini': True}


def _test_suivi_descendant(arguments, sur_progression):
    enfant = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
    Path(tempfile.gettempdir(), 'modele_temporaire.inp').write_text('x', encoding='utf-8')
    sur_progression(40, json.dumps([os.getpid(), enfant.pid]))
    time.sleep(300)


def _test_suivi_crash(_arguments, sur_progression):
    sur_progression(40, 'Avant le plantage')
    os._exit(139)


TACHES_SUIVIES_TEST = {
    '_test_suivi_bavard': _test_suivi_bavard,
    '_test_suivi_descendant': _test_suivi_descendant,
    '_test_suivi_crash': _test_suivi_crash,
}


def _obtenir_tache_suivie(nom: str) -> Callable[..., Any] | None:
    if nom in TACHES_SUIVIES:
        return TACHES_SUIVIES[nom]
    if os.environ.get('HYDROPILOT_TACHES_TEST') == '1':
        return TACHES_SUIVIES_TEST.get(nom)
    return None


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
    base = sys.modules.get('core.database')   # déjà chargé par le serveur ; ne pas l'importer pour un simple calcul
    repli = base.url_de_repli() if base else None
    if repli:
        env['DATABASE_URL'] = repli
    env['HYDROPILOT_ENV_CHARGE'] = '1'   # core/app_config.py ne relit pas .env : il écraserait ces valeurs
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


def _arreter_arbre(proc: subprocess.Popen) -> None:
    """Arrête le sous-processus et tous ses descendants (sous Windows, le venv ajoute un lanceur)."""
    if os.name == 'nt':
        try:
            subprocess.run(
                ['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                capture_output=True, timeout=15, check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.warning("taskkill a échoué pour le processus %s : %s", proc.pid, exc)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        logger.error("Le processus de calcul %s ne s'arrête pas.", proc.pid)


def _supprimer_dossier(dossier: Path) -> None:
    # Windows libère les fichiers d'un processus tué avec un léger retard.
    for tentative in range(10):
        shutil.rmtree(dossier, ignore_errors=True)
        if not dossier.exists():
            return
        time.sleep(0.1 * (tentative + 1))
    logger.warning("Dossier temporaire de calcul non supprimé : %s", dossier)


def _lire_progression(fichier: Path) -> tuple[int, str] | None:
    try:
        contenu = json.loads(fichier.read_text(encoding='utf-8'))
        return int(contenu['progress']), str(contenu['message'])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _fin_journal(fichier: Path, taille: int = 2000) -> str:
    try:
        with fichier.open('rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - taille))
            return f.read().decode('utf-8', errors='replace')
    except OSError:
        return ''


def _attendre_place(places, sur_progression, annule) -> None:
    dernier_rappel = None
    while not places.acquire(timeout=0 if dernier_rappel is None else PAS_SUIVI_S):
        if annule():
            raise CalculAnnule("Calcul annulé pendant l'attente.")
        maintenant = time.monotonic()
        if dernier_rappel is None or maintenant - dernier_rappel >= RAPPEL_SUIVI_S:
            sur_progression(0, MESSAGE_ATTENTE)
            dernier_rappel = maintenant


def executer_suivi(
    tache: str,
    arguments: dict[str, Any],
    sur_progression: Callable[[int, str], None],
    annule: Callable[[], bool],
    delai_s: float | None = None,
) -> Any:
    """
    Exécute une tâche longue dans un sous-processus, en relayant sa progression.

    Sans place libre, le calcul attend. ``annule`` est interrogée toutes les 0,5 s : si elle répond
    vrai, le sous-processus et ses descendants sont tués et CalculAnnule est levée.
    """
    if _obtenir_tache_suivie(tache) is None:
        raise ValueError(f"Tâche de calcul non autorisée : {tache}")
    delai = float(BaseConfig.DELAI_SIMULATION_S if delai_s is None else delai_s)

    places = _obtenir_places_simulation()
    _attendre_place(places, sur_progression, annule)
    dossier: Path | None = None
    proc: subprocess.Popen | None = None
    try:
        dossier = Path(tempfile.mkdtemp(prefix='hp_calcul_'))
        fichier_arguments = dossier / 'arguments.json'
        fichier_resultat = dossier / 'resultat.json'
        fichier_progression = dossier / 'progression.json'
        fichier_journal = dossier / 'journal.txt'
        travail = dossier / 'tmp'
        travail.mkdir()
        fichier_arguments.write_text(json.dumps(arguments, ensure_ascii=False), encoding='utf-8')
        env = _env_sous_processus()
        # Les fichiers temporaires du calcul (modèle .inp effectif) disparaissent avec lui, même tué.
        env.update(TMP=str(travail), TEMP=str(travail), TMPDIR=str(travail), PYTHONIOENCODING='utf-8')
        # Certains textes citent des nœuds tirés d'un ensemble : graine fixe, pour un résultat reproductible.
        env['PYTHONHASHSEED'] = '0'

        if annule():
            raise CalculAnnule("Calcul annulé avant son démarrage.")
        with fichier_journal.open('wb') as journal:
            proc = subprocess.Popen(
                [sys.executable, '-W', 'ignore', '-m', 'core.processus_epanet', tache,
                 '--resultat', str(fichier_resultat), '--arguments', str(fichier_arguments),
                 '--progression', str(fichier_progression), '--parent', str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=journal, stderr=subprocess.STDOUT,
                cwd=os.getcwd(), env=env,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                start_new_session=os.name != 'nt',
            )
        debut = dernier_envoi = time.monotonic()
        derniere = (0, "Démarrage du calcul...")
        while True:
            try:
                proc.wait(timeout=PAS_SUIVI_S)
            except subprocess.TimeoutExpired:
                pass
            maintenant = time.monotonic()
            recue = _lire_progression(fichier_progression) or derniere
            if recue != derniere or maintenant - dernier_envoi >= RAPPEL_SUIVI_S:
                derniere, dernier_envoi = recue, maintenant
                sur_progression(*recue)
            if proc.poll() is not None:
                break
            if annule():
                raise CalculAnnule("Calcul arrêté à la demande.")
            if maintenant - debut > delai:
                logger.error("Délai dépassé (%s s) pour le calcul %s : %s", delai, tache, _fin_journal(fichier_journal))
                raise ProcessusInterrompu("Le calcul a dépassé la durée maximale autorisée.")

        try:
            payload = json.loads(fichier_resultat.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            payload = None
        if proc.returncode != 0 or not isinstance(payload, dict):
            logger.error("Calcul %s interrompu (code %s) : %s", tache, proc.returncode, _fin_journal(fichier_journal))
            raise ProcessusInterrompu("Le calcul s'est arrêté de façon inattendue. Relancez la simulation.")
        if not payload.get('ok'):
            logger.error("Erreur dans le calcul %s : %s", tache, _fin_journal(fichier_journal))
            raise ErreurTache(str(payload.get('type') or 'Exception'), str(payload.get('message') or ''))
        return payload.get('resultat')
    finally:
        if proc is not None and proc.poll() is None:
            _arreter_arbre(proc)
        if dossier is not None:
            _supprimer_dossier(dossier)
        places.release()


def _surveiller_parent(pid_parent: int) -> None:
    """Arrête ce calcul si le serveur qui l'a lancé disparaît (sinon il écrirait encore dans le projet)."""
    if os.name == 'nt':
        import ctypes
        noyau = ctypes.WinDLL('kernel32', use_last_error=True)
        noyau.OpenProcess.restype = ctypes.c_void_p
        noyau.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        poignee = noyau.OpenProcess(0x00100000, False, pid_parent)  # SYNCHRONIZE
        if not poignee:
            if ctypes.get_last_error() == 87:  # ce processus n'existe plus
                os._exit(3)
            return
        noyau.WaitForSingleObject(poignee, 0xFFFFFFFF)
        subprocess.run(['taskkill', '/PID', str(os.getpid()), '/T', '/F'], capture_output=True, check=False)
    else:
        while os.getppid() == pid_parent:
            time.sleep(1)
        os.killpg(0, signal.SIGKILL)
    os._exit(3)


def _ecrire_progression(fichier: Path) -> Callable[[int, str], None]:
    temporaire = fichier.with_suffix('.tmp')

    def ecrire(progress: int, message: str) -> None:
        temporaire.write_text(json.dumps({'progress': int(progress), 'message': str(message)}), encoding='utf-8')
        for _ in range(5):
            try:
                os.replace(temporaire, fichier)
                return
            except PermissionError:  # Windows : fichier ouvert en lecture par le serveur
                time.sleep(0.02)

    return ecrire


def _adopter_limite_physique(arguments: dict[str, Any]) -> None:
    if arguments.get('inp_path'):
        from core.pression_vapeur import adopter
        adopter(arguments['inp_path'])


def _main() -> int:
    parser = argparse.ArgumentParser(description="Exécution isolée d'une tâche EPANET.")
    parser.add_argument('tache')
    parser.add_argument('--resultat', required=True)
    parser.add_argument('--arguments')
    parser.add_argument('--progression')
    parser.add_argument('--parent', type=int)
    opts = parser.parse_args()
    if opts.parent:
        threading.Thread(target=_surveiller_parent, args=(opts.parent,), daemon=True).start()

    sortie = Path(opts.resultat)
    try:
        if opts.progression:
            arguments = json.loads(Path(opts.arguments).read_text(encoding='utf-8'))
            fonction_suivie = _obtenir_tache_suivie(opts.tache)
            if fonction_suivie is None:
                raise ValueError(f"Tâche inconnue : {opts.tache}")
            _adopter_limite_physique(arguments)
            resultat = fonction_suivie(arguments, _ecrire_progression(Path(opts.progression)))
        else:
            arguments = json.loads(sys.stdin.buffer.read().decode('utf-8') or '{}')
            _adopter_limite_physique(arguments)
            resultat = _obtenir_tache(opts.tache)(arguments)
        payload = {'ok': True, 'resultat': resultat}
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        if opts.progression:
            traceback.print_exc()  # repris dans le journal du serveur
        payload = {'ok': False, 'type': type(exc).__name__, 'message': str(exc)}
    sortie.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(_main())

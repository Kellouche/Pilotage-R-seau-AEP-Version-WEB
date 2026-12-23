"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Calcule avec EPANET les projets de démonstration dont le modèle est présent, pendant la
        construction de l'image Docker : résultats, figures et tableaux viennent du même calcul.
        Modèle absent : signalé et ignoré. Calcul en échec : code de sortie 1, la construction s'arrête.
Usage : python -m scripts.preparer_demonstrations (depuis le dossier qui contient projects/)
"""

from __future__ import annotations

import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from core.acces_projet import PROJETS_DEMONSTRATION
from core.demonstrations import obtenir_demonstration
from core.etat_calcul import ecrire_etat
from core.processus_epanet import executer_suivi
from core.results_manager import load_results

logger = logging.getLogger('hydropilot.demonstrations')


def calculer_demonstration(demo: dict[str, Any]) -> None:
    """Scénario normal, réglages par défaut ; les résultats sont relus avant d'annoncer la fin."""
    executer_suivi('simulation', {
        'project_id': demo['id'],
        'inp_path': demo['chemin_modele'].as_posix(),
        'scenario': 'normal',
        'config_overrides': {},
    }, sur_progression=lambda p, m: logger.info("%s : %s %% %s", demo['id'], p, m), annule=lambda: False)
    if not load_results(demo['dossier'], load_export=False).get('summary'):
        raise RuntimeError("résultats sans synthèse")
    ecrire_etat(demo['dossier'], {
        'status': 'completed', 'progress': 100, 'message': 'Simulation terminée avec succès !',
        'error': None, 'updated_at': datetime.now(timezone.utc).isoformat(),
    })


def preparer() -> int:
    presentes = []
    for demo_id in PROJETS_DEMONSTRATION:
        demo = obtenir_demonstration(demo_id)
        if demo:
            presentes.append(demo)
        else:
            logger.warning("%s : modèle absent, démonstration non livrée", demo_id)

    echecs = 0
    with ThreadPoolExecutor(max_workers=max(1, len(presentes))) as executeur:
        travaux = [(demo['id'], executeur.submit(calculer_demonstration, demo)) for demo in presentes]
        for demo_id, travail in travaux:
            try:
                travail.result()
                logger.info("%s : démonstration prête", demo_id)
            except Exception as exc:
                echecs += 1
                logger.error("%s : calcul en échec (%s)", demo_id, exc)
    return 1 if echecs else 0


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    sys.exit(preparer())

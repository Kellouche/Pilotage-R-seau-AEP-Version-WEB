"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Métriques métier minimales de la plateforme (phase 4), au format texte de Prometheus : simulations
        par état (depuis l'origine et sur 30 jours), durée médiane des simulations abouties sur 30 jours,
        artefacts présents dans le stockage. Uniquement des comptes lus dans la base et le stockage : une
        valeur qui ne peut pas être mesurée (aucune simulation aboutie, stockage illisible) n'est pas publiée.
        Les comparaisons de scénarios et calculs détaillés, sans travail en base, n'y figurent pas.
        Aucun calcul hydraulique ici.
"""

import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select

from core.models import Job

FENETRE_JOURS = 30


def _utc(instant: datetime) -> datetime:
    return instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)   # SQLite : sans fuseau


def mesurer(session, stockage=None, maintenant: Optional[datetime] = None) -> dict[str, Any]:
    """Comptes et durée médiane des simulations ; nombre d'artefacts stockés si le stockage est lisible."""
    maintenant = maintenant or datetime.now(timezone.utc)
    depuis = maintenant - timedelta(days=FENETRE_JOURS)
    simulations = select(Job.status, func.count(Job.id)).where(Job.job_type == "simulation").group_by(Job.status)
    mesures: dict[str, Any] = {
        "par_etat": dict(session.execute(simulations).all()),
        "par_etat_30j": dict(session.execute(simulations.where(Job.created_at >= depuis)).all()),
    }
    abouties = session.execute(
        select(Job.created_at, Job.updated_at).where(
            Job.job_type == "simulation", Job.status == "completed", Job.created_at >= depuis)
    ).all()
    durees = [(_utc(fin) - _utc(debut)).total_seconds() for debut, fin in abouties if debut and fin]
    if durees:
        mesures["duree_mediane_s"] = statistics.median(durees)
        mesures["abouties_mesurees"] = len(durees)
    if stockage is not None:
        try:
            mesures["artefacts"] = len(stockage.list_keys(""))
        except Exception:
            pass   # stockage injoignable : la métrique est omise plutôt qu'inventée
    return mesures


def _etiquette(valeur: str) -> str:
    return str(valeur).replace("\\", "\\\\").replace('"', '\\"')


def format_prometheus(mesures: dict[str, Any]) -> str:
    """Texte d'exposition de Prometheus (version 0.0.4)."""
    lignes = [
        "# HELP hydropilot_simulations_total Simulations enregistrées, par état, depuis l'origine.",
        "# TYPE hydropilot_simulations_total gauge",
    ]
    lignes += [f'hydropilot_simulations_total{{etat="{_etiquette(etat)}"}} {nombre}'
               for etat, nombre in sorted(mesures["par_etat"].items())]
    lignes += [
        f"# HELP hydropilot_simulations_30j_total Simulations lancées sur les {FENETRE_JOURS} derniers jours, par état.",
        "# TYPE hydropilot_simulations_30j_total gauge",
    ]
    lignes += [f'hydropilot_simulations_30j_total{{etat="{_etiquette(etat)}"}} {nombre}'
               for etat, nombre in sorted(mesures["par_etat_30j"].items())]
    if "duree_mediane_s" in mesures:
        lignes += [
            f"# HELP hydropilot_simulation_duree_mediane_secondes Durée médiane d'une simulation aboutie "
            f"({FENETRE_JOURS} jours, du lancement à la fin ; {mesures['abouties_mesurees']} mesurées).",
            "# TYPE hydropilot_simulation_duree_mediane_secondes gauge",
            f"hydropilot_simulation_duree_mediane_secondes {mesures['duree_mediane_s']:.1f}",
        ]
    if "artefacts" in mesures:
        lignes += [
            "# HELP hydropilot_artefacts_stockes Objets présents dans le stockage des organisations.",
            "# TYPE hydropilot_artefacts_stockes gauge",
            f"hydropilot_artefacts_stockes {mesures['artefacts']}",
        ]
    return "\n".join(lignes) + "\n"

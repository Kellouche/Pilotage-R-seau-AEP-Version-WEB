"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Métriques métier minimales de la plateforme (phase 4), au format texte de Prometheus : simulations
        par état (depuis l'origine et sur 30 jours), durée médiane des simulations abouties sur 30 jours,
        artefacts présents dans le stockage, espace du disque de travail, taille de la base, âge de la
        dernière sauvegarde, plus longue attente dans la file du worker. Uniquement des mesures : une valeur qui ne peut pas être mesurée (aucune simulation aboutie, stockage illisible) n'est pas publiée.
        Les comparaisons de scénarios et calculs détaillés ne sont comptés que dans l'attente.
        Aucun calcul hydraulique ici.
"""

import os
import shutil
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select, text

from core.models import Job

FENETRE_JOURS = 30


def _utc(instant: datetime) -> datetime:
    return instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)   # SQLite : sans fuseau


def _taille_base(session) -> Optional[int]:
    """Taille de la base en octets, demandée au moteur ; None s'il ne sait pas la donner."""
    requetes = {
        "postgresql": "SELECT pg_database_size(current_database())",
        "sqlite": "SELECT page_count * page_size FROM pragma_page_count(), pragma_page_size()",
    }
    requete = requetes.get(session.get_bind().dialect.name)
    return int(session.execute(text(requete)).scalar_one()) if requete else None


def mesurer(session, stockage=None, maintenant: Optional[datetime] = None, dossier_travail: str = ".") -> dict[str, Any]:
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
    plus_ancien = session.execute(select(func.min(Job.created_at)).where(Job.status == "pending")).scalar()
    mesures["attente_max_s"] = round((maintenant - _utc(plus_ancien)).total_seconds()) if plus_ancien else 0
    try:
        disque = shutil.disk_usage(dossier_travail)
        mesures["disque_libre"], mesures["disque_total"] = disque.free, disque.total
    except OSError:
        pass
    mesures["base_octets"] = _taille_base(session)
    if os.environ.get("SAUVEGARDE_DOSSIER"):
        from core.sauvegarde import age_derniere
        try:
            mesures["sauvegarde_age_s"] = age_derniere(Path(os.environ["SAUVEGARDE_DOSSIER"]))
        except OSError:
            pass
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
    for cle, nom, aide in (
        ("attente_max_s", "hydropilot_attente_calcul_max_secondes", "Plus longue attente en cours dans la file du worker, 0 si elle est vide."),
        ("disque_libre", "hydropilot_disque_libre_octets", "Espace libre du disque où tournent les calculs."),
        ("disque_total", "hydropilot_disque_total_octets", "Taille du disque où tournent les calculs."),
        ("base_octets", "hydropilot_base_octets", "Taille de la base de données."),
        ("sauvegarde_age_s", "hydropilot_derniere_sauvegarde_age_secondes", "Temps écoulé depuis la dernière sauvegarde terminée."),
    ):
        if mesures.get(cle) is not None:
            lignes += [f"# HELP {nom} {aide}", f"# TYPE {nom} gauge", f"{nom} {mesures[cle]}"]
    return "\n".join(lignes) + "\n"

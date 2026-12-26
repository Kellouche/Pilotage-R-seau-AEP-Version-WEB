"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-26
Objet : Limite de demandes par compte sur les actions coûteuses (calculs, exports, imports). Elle arrête un programme qui
        s'emballe, pas une personne qui travaille ; le nombre de calculs simultanés reste réglé par la formule (core/quotas).
"""

from __future__ import annotations

from flask import Flask, jsonify, request
from flask_login import current_user

from core.limite_tentatives import LimiteTentatives

FENETRE_S = 600
CALCULS = frozenset({
    "workflow.run_simulation", "workflow.run_auto_workflow", "workflow.run_auto_workflow_continue",
    "simulation.apply_variant", "arret.comparer_arret", "arret.creneaux_arret", "incendie.verifier_poteaux",
    "secheresse.calculer_secheresse",
})
FICHIERS = frozenset({
    "export.generate_high_res_single", "export.generate_all_high_res",
    "workflow.extract_simulation_document", "projects.upload_file", "projects.copier_demonstration",
    "terrain.importer_donnees",
})


def _demandeur() -> str:
    """Le compte connecté ; à défaut, le poste."""
    if current_user and current_user.is_authenticated:
        return f"compte:{current_user.get_id()}"
    return f"poste:{request.remote_addr}"


def installer_limite_actions(app: Flask) -> None:
    """À appeler après la garde d'accès : une demande refusée faute de connexion n'est pas comptée."""
    limites = ((CALCULS, LimiteTentatives(int(app.config["CALCULS_PAR_10_MIN"]), FENETRE_S)),
               (FICHIERS, LimiteTentatives(int(app.config["FICHIERS_PAR_10_MIN"]), FENETRE_S)))

    @app.before_request
    def _limiter():
        if request.method != "POST":
            return None
        for actions, limite in limites:
            if request.endpoint in actions:
                qui = _demandeur()
                attente = limite.attente(qui)
                if attente:
                    minutes = -(-attente // 60)
                    app.logger.warning("Limite de demandes atteinte : %s, %s", request.endpoint, qui)
                    reponse = jsonify({"success": False, "error": (
                        f"Trop de demandes en peu de temps. Réessayez dans {minutes} minute{'s' if minutes > 1 else ''}.")})
                    reponse.status_code = 429
                    reponse.headers["Retry-After"] = str(attente)
                    return reponse
                limite.noter(qui)
        return None

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Confirmation d'une nouvelle adresse de connexion (règles dans core/changement_adresse.py). Le lien ouvre une page ;
        le changement ne se fait qu'au clic, car des messageries ouvrent d'elles-mêmes les liens reçus.
"""

import logging

from flask import flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user

from core.adresse_site import lien_courriel
from core.changement_adresse import adresse_prise, creer_jeton, envoyer_confirmation, lire_jeton, prevenir_ancienne
from core.database import get_db_session
from core.limite_tentatives import COURRIELS
from web_core.web_routes_auth import _jeton_visible, bp_auth

logger = logging.getLogger(__name__)


def demander_changement(user, nouvelle: str) -> None:
    """Envoie le lien à la nouvelle adresse et dit à l'utilisateur ce qui se passe ; rien ne change encore."""
    cle = f"adresse|{user.id}"
    if COURRIELS.attente(cle):
        flash("Trop de demandes de changement d'adresse. Réessayez dans une heure.", "warning")
        return
    COURRIELS.noter(cle)
    lien = lien_courriel("auth.confirmer_adresse", jeton=creer_jeton(user, nouvelle))
    envoye, statut = envoyer_confirmation(user.full_name or "", nouvelle, lien)
    if not envoye:
        logger.warning("Lien de confirmation d'adresse non envoyé (statut : %s)", statut)
        flash("Le message de confirmation n'a pas pu être envoyé : votre adresse de connexion n'a pas changé.", "danger")
        return
    flash(f"Un lien de confirmation a été envoyé à {nouvelle}. D'ici là, connectez-vous avec {user.email}.", "info")
    if _jeton_visible():
        flash(f"Lien affiché en développement seulement : {lien}", "info")


@bp_auth.route("/profile/confirmer-adresse/<jeton>", methods=["GET", "POST"])
def confirmer_adresse(jeton):
    """Page ouverte par le lien (GET), puis changement d'adresse (POST)."""
    suite = url_for("auth.profile_settings" if current_user.is_authenticated else "auth.login")
    with get_db_session() as session:
        trouve = lire_jeton(session, jeton)
        if not trouve:
            flash("Ce lien de confirmation est invalide, expiré ou déjà utilisé.", "warning")
            return redirect(suite)
        user, nouvelle = trouve
        if adresse_prise(session, nouvelle, user.id):
            flash("Cette adresse est maintenant utilisée par un autre compte : la vôtre n'a pas changé.", "danger")
            return redirect(suite)
        if request.method == "GET":
            reponse = make_response(render_template("auth/confirmer_adresse.html", jeton=jeton, ancienne=user.email, nouvelle=nouvelle))
            reponse.headers["Referrer-Policy"] = "no-referrer"
            reponse.headers["Cache-Control"] = "no-store"
            return reponse
        ancienne, nom, user.email, user.email_verified = user.email, user.full_name or "", nouvelle, True
        session.commit()
    prevenir_ancienne(nom, ancienne, nouvelle)
    flash(f"Votre adresse de connexion est maintenant {nouvelle}.", "success")
    return redirect(suite)

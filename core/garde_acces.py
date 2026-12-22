"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Garde d'accès globale de l'application. Toute route dont l'endpoint n'est pas public
        exige un acteur authentifié, par session Flask-Login ou par clé d'API. La décision se
        prend sur request.endpoint, jamais sur un préfixe d'adresse : une route de projet servie
        sous /static/ reste protégée. Aucune logique métier ici.
"""

from __future__ import annotations

from flask import jsonify, redirect, request, url_for

ENDPOINTS_PUBLICS = frozenset({
    'static',
    'misc.index',
    'misc.pricing',
    'misc.health',
    'misc.ready',
    'misc.favicon',
    'auth.login',
    'auth.logout',
    'auth.register',
    'auth.verify_notice',
    'auth.verify_email',
    'auth.resend_verification',
    'auth.cancel_registration',
    'auth.forgot_password',
    'auth.reset_password',
})


def installer_garde(app) -> None:
    """Enregistre la garde d'accès avant chaque requête."""

    @app.before_request
    def _exiger_connexion():
        if not app.config.get('AUTH_REQUIRED', True):
            return None
        endpoint = request.endpoint
        if endpoint is None:
            # Adresse inconnue : laisser Flask répondre 404.
            return None
        if endpoint in ENDPOINTS_PUBLICS:
            return None

        from core.auth_decorators import _wants_json, resolve_actor
        acteur, _organisation, _role = resolve_actor()
        if acteur:
            return None

        mode = request.headers.get('Sec-Fetch-Mode')
        navigation = mode is None or mode == 'navigate'
        if request.method in ('GET', 'HEAD') and not _wants_json() and navigation:
            return redirect(url_for('auth.login', next=request.full_path))
        return jsonify({'error': 'Non authentifié.'}), 401

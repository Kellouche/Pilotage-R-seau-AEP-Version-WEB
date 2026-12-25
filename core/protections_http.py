"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Protections HTTP communes à toutes les pages : écritures déclenchées depuis un autre site refusées, en-têtes de
        sécurité, adresse réelle du visiteur derrière un mandataire déclaré (NB_PROXYS).
"""

from __future__ import annotations

from flask import abort, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

ENTETES = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
# Un script écrit dans une page ou un attribut (onclick) ne s'exécute pas : seuls les fichiers du site, data-action sinon
# (static/js/hp-actions.js). Rien ne vient d'ailleurs et rien n'y part.
POLITIQUE_PAGE = "; ".join((
    "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:", "font-src 'self' data:", "connect-src 'self' data: blob:", "frame-src 'self' blob:",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'self'",
))


def installer_protections(app) -> None:
    """À appeler avant la garde d'accès : une écriture venue d'un autre site est refusée avant toute lecture de session."""
    nb = int(app.config.get("NB_PROXYS") or 0)
    if nb > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=nb, x_proto=nb)

    @app.before_request
    def _refuser_autre_site():
        # Sec-Fetch-Site est posé par le navigateur, jamais par la page. Une clé d'API ne vient pas d'un cookie : non concernée.
        if (request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("Sec-Fetch-Site") == "cross-site"
                and not request.headers.get("Authorization")):
            from core.auth_decorators import _wants_json
            if _wants_json():
                return jsonify({"error": "Requête refusée : elle vient d'un autre site."}), 403
            abort(403)
        return None

    @app.after_request
    def _entetes(reponse):
        for nom, valeur in ENTETES.items():
            reponse.headers.setdefault(nom, valeur)
        if str(reponse.headers.get("Content-Type", "")).lower().startswith("text/html"):
            reponse.headers.setdefault("Content-Security-Policy", POLITIQUE_PAGE)
        if request.is_secure and app.config.get("ENVIRONMENT") == "production":
            reponse.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return reponse

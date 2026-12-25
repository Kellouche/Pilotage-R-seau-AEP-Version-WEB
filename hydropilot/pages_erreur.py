"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Pages d'erreur en français (templates/erreur.html) à la place des pages anglaises de Flask. Un appel de
        programme (JSON, clé d'API) reçoit la même phrase en JSON. La page 404 est la même pour une adresse
        inexistante et une ressource d'une autre organisation : aucune existence n'est révélée (ADR 0002).
"""

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

TEXTES = {
    400: ('Demande incomplète', 'La demande reçue est incomplète ou mal formée. Revenez en arrière et recommencez.'),
    403: ('Action non autorisée', 'Votre rôle dans l\'organisation ne permet pas cette action. Demandez à un responsable de l\'organisation.'),
    404: ('Page introuvable', 'Cette adresse n\'existe pas, ou le projet demandé n\'est pas accessible depuis votre espace de travail.'),
    405: ('Action impossible ici', 'Cette adresse ne s\'ouvre pas directement. Revenez à vos projets.'),
    413: ('Fichier trop volumineux', 'Le fichier envoyé dépasse la taille acceptée.'),
    429: ('Trop de demandes', 'Trop de demandes ont été envoyées en peu de temps. Attendez une minute, puis réessayez.'),
    500: ('Erreur du serveur', 'Le serveur a rencontré une erreur, consignée dans son journal. Réessayez dans un instant.'),
    503: ('Service occupé', 'Le serveur ne peut pas répondre pour le moment. Réessayez dans un instant.'),
}


def installer_pages_erreur(app: Flask) -> None:
    """Remplace les pages d'erreur par défaut ; code et en-têtes HTTP sont conservés."""

    @app.errorhandler(HTTPException)
    def page_erreur(erreur: HTTPException):
        code = erreur.code or 500
        if erreur.response is not None or code < 400 or request.endpoint == 'static':
            return erreur   # réponse déjà préparée, redirection, ou fichier absent demandé par une page
        titre, texte = TEXTES.get(code, ('Demande refusée', 'Le serveur n\'a pas pu traiter cette demande.'))
        from core.auth_decorators import _wants_json
        if _wants_json():
            reponse = jsonify({'success': False, 'error': texte})
        else:
            try:
                reponse = app.make_response(render_template('erreur.html', code=code, titre=titre, texte=texte))
            except Exception:   # la page elle-même ne peut pas être dessinée : la phrase suffit
                app.logger.exception("Page d'erreur %s impossible à dessiner", code)
                reponse = app.make_response((f'{titre}. {texte}', code, {'Content-Type': 'text/plain; charset=utf-8'}))
        reponse.status_code = code
        for nom, valeur in erreur.get_headers():
            if nom.lower() not in ('content-type', 'content-length'):
                reponse.headers[nom] = valeur
        return reponse

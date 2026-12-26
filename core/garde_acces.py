"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-26
Objet : Garde d'accès globale de l'application. Toute route dont l'endpoint n'est pas public
        exige un acteur authentifié, par session Flask-Login ou par clé d'API. La décision se
        prend sur request.endpoint, jamais sur un préfixe d'adresse : une route de projet servie
        sous /static/ reste protégée. Après la connexion, chaque project_id de la requête est
        soumis à la décision d'accès (propriétaire, démonstration ou refus), et les routes à
        job_id vérifient l'organisation du job. Aucune logique métier ici.
"""

from __future__ import annotations

from flask import abort, jsonify, redirect, request, url_for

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
    'auth.confirmer_adresse',  # ouvert depuis la messagerie, protégé par un jeton signé
})

# POST qui ne font que lire ou retourner des données déjà présentes (aucune écriture du projet).
ENDPOINTS_POST_LECTURE = frozenset({
    'arret.comparer_arret',  # calcule sans et avec un arrêt, sans rien enregistrer
    'arret.creneaux_arret',
    'incendie.verifier_poteaux',  # idem pour un incendie
    'secheresse.sources_du_projet',  # idem pour une sécheresse
    'secheresse.calculer_secheresse',
    'projects.copier_demonstration',  # lit le modèle d'une démonstration sans la modifier
    'terrain.apercu_donnees',  # compare des relevés au calcul, sans rien enregistrer
    'terrain.apercu_modification_debit',  # avant et après un débit ajouté, sans rien enregistrer
    'terrain.importer_donnees',  # lit le fichier envoyé et rend les relevés, sans les enregistrer
})

# GET qui écrivent dans le projet : ils suivent les règles des écritures (rôle engineer,
# démonstration en lecture seule).
ENDPOINTS_GET_ECRITURE = frozenset({
    'outputs.generate_pressure_loss_profiles',  # génère et enregistre les cartes de perte de charge
})


def _ids_projet():
    """Tous les project_id de la requête : adresse, paramètres, formulaire et JSON."""
    ids = []
    projet = (request.view_args or {}).get('project_id')
    if projet:
        ids.append(str(projet))
    ids.extend(str(x) for x in request.args.getlist('project_id') if x)
    ids.extend(str(x) for x in request.form.getlist('project_id') if x)
    corps = request.get_json(silent=True)
    if isinstance(corps, dict):
        for cle in ('project_id', 'projectId'):
            if cle not in corps:
                continue
            valeur = corps[cle]
            if valeur is None or valeur == '':
                continue
            ids.append(valeur)
    return ids


def _refuser():
    """404 uniforme : même réponse pour « autre organisation » et « inexistant »."""
    from core.auth_decorators import _wants_json
    if _wants_json():
        return jsonify({'error': 'Ressource introuvable.'}), 404
    abort(404)


def _job_autorise(job_id, org) -> bool:
    """Job lisible seulement par son organisation, ou par celle de son projet."""
    from core.acces_projet import decision_acces_projet
    from core.jobs import get_job_info
    job = get_job_info(job_id)
    if not job:
        return False
    org_id = job.get('org_id')
    if org_id:
        return org is not None and str(org_id) == str(org.id)
    projet = job.get('project_id')
    if not projet:
        return False
    return decision_acces_projet(str(projet), org) in ('proprietaire', 'demonstration')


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

        from core.auth_decorators import _wants_json, has_sufficient_role, resolve_actor
        acteur, org, role = resolve_actor()
        if not acteur:
            mode = request.headers.get('Sec-Fetch-Mode')
            navigation = mode is None or mode == 'navigate'
            if request.method in ('GET', 'HEAD') and not _wants_json() and navigation:
                return redirect(url_for('auth.login', next=request.full_path))
            return jsonify({'error': 'Non authentifié.'}), 401

        job_id = (request.view_args or {}).get('job_id')
        if job_id and not _job_autorise(job_id, org):
            return _refuser()

        from core.acces_projet import decision_acces_projet
        for project_id in _ids_projet():
            decision = decision_acces_projet(project_id, org)
            if decision is None:
                return _refuser()
            ecriture = request.method not in ('GET', 'HEAD') or endpoint in ENDPOINTS_GET_ECRITURE
            if ecriture and endpoint in ENDPOINTS_POST_LECTURE:
                continue
            if decision == 'demonstration':
                if ecriture:
                    return jsonify({'error': 'Projet de démonstration en lecture seule.'}), 403
            elif ecriture and not has_sufficient_role(role or '', 'engineer'):
                if _wants_json():
                    return jsonify({'error': 'Droits insuffisants.'}), 403
                abort(403)
        return None

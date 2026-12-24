"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-24
Objet : Routes du rapport (Blueprint) : note de résultats (/report/<projet>), retours terrain,
        export du journal d'audit, rapports texte du calcul. La note lit elle-même les résultats
        (js/hp-note.js) : la route ne transmet que les rapports texte et les retours terrain.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from flask import Blueprint, Response, jsonify, redirect, render_template, request, url_for

from core.decision_intelligence import append_field_feedback
from web_core.etat_resultats import sans_resultats

logger = logging.getLogger(__name__)

bp_report = Blueprint('report', __name__)


@bp_report.route('/dashboard/<project_id>')
def dashboard(project_id):
    """Ancien tableau de bord simple : fusionné dans la page de résultats (phase 6a).

    La page de résultats applique le filtrage par organisation (stealth 404).
    """
    return redirect(url_for('simulation.simulation_resultats', project_id=project_id))


@bp_report.route('/project_dashboard/<project_id>')
def project_dashboard(project_id):
    """Ancien tableau de bord avancé : fusionné dans la page de résultats (phase 6a)."""
    return redirect(url_for('simulation.simulation_resultats', project_id=project_id))


@bp_report.route('/report/<project_id>')
def report(project_id):
    """Note de résultats : la page lit elle-même les résultats (js/hp-note.js) ; le serveur fournit
    les rapports texte du calcul et les retours terrain enregistrés."""
    project_path = Path('projects') / project_id

    reports_dir = project_path / 'reports' / 'rapports'
    report_files = []
    if reports_dir.is_dir():
        for txt_file in sorted(reports_dir.glob('*.txt'), key=lambda p: p.stat().st_mtime, reverse=True):
            lower_name = txt_file.name.lower()
            if 'audit' in lower_name:
                report_kind = 'audit'
            elif 'decision' in lower_name:
                report_kind = 'decision'
            else:
                report_kind = 'autre'
            report_files.append(
                {
                    'name': txt_file.name,
                    'kind': report_kind,
                    'mtime': datetime.fromtimestamp(txt_file.stat().st_mtime).strftime('%d/%m/%Y %H:%M'),
                }
            )

    feedback_file = reports_dir / 'field_feedback_log.jsonl'
    feedback_items = []
    if feedback_file.exists():
        try:
            with feedback_file.open('r', encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        feedback_items.append(json.loads(line))
        except (OSError, ValueError):
            feedback_items = []

    return render_template(
        'report.html',
        project_id=project_id,
        report_files=report_files,
        feedback_items=feedback_items,
        sans_resultats=sans_resultats(project_id),
    )


@bp_report.route('/project/<project_id>/feedback', methods=['POST'])
def project_feedback(project_id):
    """Enregistre un retour terrain pour améliorer les prochaines recommandations."""
    project_path = Path('projects') / project_id
    if not project_path.exists():
        return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

    data = request.get_json(silent=True) or {}
    item = {
        'project_id': project_id,
        'action': str(data.get('action', '')).strip(),
        'observed_result': str(data.get('observed_result', '')).strip(),
        'effectiveness': str(data.get('effectiveness', 'non_renseigne')).strip(),
        'operator': str(data.get('operator', 'terrain')).strip(),
        'notes': str(data.get('notes', '')).strip(),
    }
    if not item['action']:
        return jsonify({'success': False, 'error': 'Champ action requis'}), 400

    log_path = append_field_feedback(str(project_path), item)
    return jsonify({'success': True, 'log_path': log_path, 'item': item})


@bp_report.route('/project/<project_id>/decision_audit_export')
def decision_audit_export(project_id):
    """Télécharge le dernier journal d'audit décisionnel (TXT synthétique)."""
    project_path = Path('projects') / project_id
    reports_dir = project_path / 'reports' / 'rapports'
    if not reports_dir.exists():
        return "Aucun journal d'audit disponible", 404

    export_format = str(request.args.get('format', 'txt')).strip().lower()
    if export_format not in {'', 'txt', 'json'}:
        return "Format non supporté (utiliser txt)", 400
    if export_format == 'json':
        return "Export JSON désactivé: seul le format TXT synthétique est disponible.", 400

    audit_files = sorted(reports_dir.glob('decision_audit_*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    if not audit_files:
        return "Aucun journal d'audit disponible", 404

    latest_file = audit_files[0]

    with latest_file.open('r', encoding='utf-8') as f:
        payload = json.load(f)

    def _to_str(value):
        if value is None:
            return '-'
        text = str(value).replace('\n', ' ').strip()
        return text or '-'

    def _bullet_section_for_horizon(actions):
        lines = []
        for idx, action in enumerate(actions, start=1):
            item = action if isinstance(action, dict) else {}
            agent = _to_str(item.get('agent_source'))
            action_text = _to_str(item.get('action'))
            impact_text = _to_str(item.get('expected_impact'))
            trigger_text = _to_str(item.get('trigger_threshold'))
            lines.append(f"- [{idx}] ({agent}) {action_text}")
            lines.append(f"  - Expected impact: {impact_text}")
            lines.append(f"  - Trigger threshold: {trigger_text}")
        return lines

    horizon_labels = {
        'immediat_0_24h': 'Immédiat (0-24h)',
        'court_terme_1_7j': 'Court terme (1-7 jours)',
        'structurel_plus_7j': 'Structurel (> 7 jours)',
    }
    ordered_horizons = ['immediat_0_24h', 'court_terme_1_7j', 'structurel_plus_7j']
    actions_by_horizon = payload.get('actions_by_horizon', {}) or {}
    decision_confidence = payload.get('decision_confidence', {}) or {}
    contradictions = payload.get('contradictions', {}) or {}
    missing_inputs = (payload.get('data_readiness', {}) or {}).get('missing_inputs', []) or []

    header = [
        "JOURNAL D'AUDIT DÉCISIONNEL - SYNTHÈSE",
        f"Projet: {project_id}",
        f"Scénario: {_to_str(payload.get('scenario'))}",
        f"Horodatage audit source: {_to_str(payload.get('timestamp'))}",
        f"Confiance décision: score={_to_str(decision_confidence.get('score'))} / niveau={_to_str(decision_confidence.get('level'))}",
        f"Données manquantes: {len(missing_inputs)} | Contradictions: {_to_str(contradictions.get('count'))}",
        "",
        f"Décision coordonnateur: {_to_str(payload.get('coordinator_decision'))}",
        "",
    ]

    sections = []
    for horizon_key in ordered_horizons:
        horizon_title = horizon_labels.get(horizon_key, horizon_key)
        actions = actions_by_horizon.get(horizon_key, []) or []
        sections.append(f"=== {horizon_title} ===")
        sections.append(f"Nombre d'actions: {len(actions)}")
        if actions:
            sections.extend(_bullet_section_for_horizon(actions))
        else:
            sections.append("Aucune action recommandée pour cet horizon.")
        sections.append("")

    if missing_inputs:
        sections.append("=== Données à compléter en priorité ===")
        for item in missing_inputs:
            sections.append(f"- {_to_str(item)}")
        sections.append("")

    text_body = '\n'.join(header + sections).strip() + '\n'
    download_name = f"{latest_file.stem}.txt"
    return Response(
        text_body,
        mimetype='text/plain; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{download_name}"'},
    )


@bp_report.route('/report_text/<project_id>')
@bp_report.route('/report/<project_id>/rapports/<path:filename>')
def view_text_report(project_id, filename=None):
    """Ouvrir un rapport texte en lecture seule avec retour vers la page rapport."""
    project_root = Path('projects') / project_id
    reports_dir = (project_root / 'reports' / 'rapports').resolve()
    if not reports_dir.exists():
        return 'Dossier de rapports introuvable', 404

    if filename is None:
        txt_files = sorted(reports_dir.glob('*.txt'), key=lambda p: p.stat().st_mtime, reverse=True)
        if txt_files:
            filename = txt_files[0].name
        else:
            return redirect(url_for('report.report', project_id=project_id))

    if not filename.lower().endswith('.txt'):
        return 'Type de fichier non supporté', 400

    target = (reports_dir / filename).resolve()
    if reports_dir not in target.parents and target != reports_dir:
        return 'Accès refusé', 403
    if not target.exists() or not target.is_file():
        return 'Fichier non trouvé', 404

    lower_name = target.name.lower()
    if 'audit' in lower_name:
        report_kind = 'audit'
    elif 'decision' in lower_name:
        report_kind = 'decision'
    else:
        report_kind = 'autre'

    with target.open('r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    return render_template(
        'report_text_viewer.html',
        project_id=project_id,
        filename=target.name,
        report_kind=report_kind,
        content=content,
    )


@bp_report.route('/report_files/<project_id>')
def report_files(project_id):
    """Retourne la liste des rapports texte (audit/décision) d'un projet."""
    project_path = Path('projects') / project_id
    reports_dir = project_path / 'reports' / 'rapports'
    if not reports_dir.exists() or not reports_dir.is_dir():
        return jsonify([])

    files = []
    for txt_file in sorted(reports_dir.glob('*.txt'), key=lambda p: p.stat().st_mtime, reverse=True):
        lower_name = txt_file.name.lower()
        if 'audit' in lower_name:
            kind = 'audit'
        elif 'decision' in lower_name:
            kind = 'decision'
        else:
            kind = 'autre'

        files.append(
            {
                'name': txt_file.name,
                'kind': kind,
                'mtime': datetime.fromtimestamp(txt_file.stat().st_mtime).strftime('%d/%m/%Y %H:%M'),
                'view_url': url_for('report.view_text_report', project_id=project_id, filename=txt_file.name),
            }
        )

    return jsonify(files)


def register_report_routes(app):
    """Enregistre le blueprint des rapports (compatibilité descendante)."""
    if 'report' not in app.blueprints:
        app.register_blueprint(bp_report)

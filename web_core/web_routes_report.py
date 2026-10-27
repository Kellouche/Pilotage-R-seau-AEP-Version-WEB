from datetime import datetime
from pathlib import Path
import json
import logging

from flask import Blueprint, Response, current_app, jsonify, render_template, request, send_file, url_for
from sqlalchemy import select

from core.decision_intelligence import append_field_feedback
from core.results_manager import load_results, ResultsNotFoundError
from core.auth_decorators import resolve_actor
from core.results_manager_saas import get_results_manager_saas
from core.database import get_db_session
from core.models import Project

logger = logging.getLogger(__name__)

bp_report = Blueprint('report', __name__)


def _load_project_results(project_id: str, load_export: bool = False):
    """Charge les résultats depuis ArtifactStore avec fallback sur le filesystem."""
    actor, org, role = resolve_actor()
    res_mgr = get_results_manager_saas()

    target_org_id = str(org.id) if org and getattr(org, 'id', None) else None
    if not target_org_id:
        try:
            with get_db_session() as session:
                proj = session.execute(
                    select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                ).scalar_one_or_none()
                if proj and proj.org_id:
                    target_org_id = str(proj.org_id)
        except Exception:
            pass

    if target_org_id:
        try:
            return res_mgr.load_results(target_org_id, project_id, load_export=load_export)
        except ResultsNotFoundError:
            pass
        except Exception as e:
            logger.warning("Échec lecture ArtifactStore (%s/%s) : %s", target_org_id, project_id, e)

    # Fallback filesystem
    project_path = Path(f'projects/{project_id}')
    if project_path.exists():
        return load_results(project_path, load_export=load_export)

    raise ResultsNotFoundError(f"Résultats introuvables pour {project_id}")


@bp_report.route('/dashboard/<project_id>')
def dashboard(project_id):
    """Tableau de bord pour un projet analysé (ArtifactStore avec fallback)."""
    try:
        results = _load_project_results(project_id, load_export=False)
    except ResultsNotFoundError:
        return render_template('dashboard.html', results={}, project_id=project_id)
    except Exception as e:
        logger.warning("Erreur dashboard projet %s: %s", project_id, e)
        return render_template('dashboard.html', results={}, project_id=project_id)

    return render_template('dashboard.html', results=results, project_id=project_id)


@bp_report.route('/project_dashboard/<project_id>')
def project_dashboard(project_id):
    """Tableau de bord KPI avancé pour un projet."""
    return render_template('project_dashboard.html', project_id=project_id)


@bp_report.route('/report/<project_id>')
def report(project_id):
    """Rapport unifié pour un projet (ArtifactStore avec fallback)."""
    try:
        results = _load_project_results(project_id, load_export=False)
    except ResultsNotFoundError:
        results = {}
    except Exception as e:
        logger.warning("Erreur rapport projet %s: %s", project_id, e)
        results = {}

    project_path = f'projects/{project_id}'

    reports_dir = Path(project_path) / 'reports' / 'rapports'
    report_files = []
    if reports_dir.exists() and reports_dir.is_dir():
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

    curves_dir = Path(project_path) / 'outputs' / 'courbes' / 'pression_vitesse'
    desktop_curves = {
        'pressure': {
            'path': 'pressure_time_series.png',
            'title': 'Pressure time series',
        },
        'velocity': {
            'path': 'velocity_time_series.png',
            'title': 'Velocity time series',
        },
    }
    for item in desktop_curves.values():
        rel_path = item['path']
        file_path = curves_dir / rel_path
        item['exists'] = file_path.exists()
        item['url'] = f"/projects/{project_id}/outputs/courbes/pression_vitesse/{rel_path}"

    workflow_auto = dict(results.get('workflow_auto', {}) or {})
    workflow_maps = dict(workflow_auto.get('maps', {}) or {})

    def _normalize_web_map(raw_url):
        if not raw_url:
            return ''
        text = str(raw_url).strip().replace('\\', '/')
        if not text:
            return ''
        return text if text.startswith('/') else f"/{text}"

    def _build_map_entry(title, raw_url):
        web_url = _normalize_web_map(raw_url)
        if not web_url:
            return {'title': title, 'url': '', 'exists': False}
        local_path = Path(web_url.lstrip('/'))
        return {
            'title': title,
            'url': web_url,
            'exists': local_path.exists(),
        }

    outputs_maps = dict((results.get('outputs', {}) or {}).get('maps', {}) or {})
    future_map_url = (
        workflow_maps.get('future_map')
        or workflow_maps.get('selected_visual_map')
        or outputs_maps.get('future')
    )
    ensemble_fallback = f"/projects/{project_id}/outputs/cartes/branches_critiques_{project_id}_ensemble.png"
    raw_ensemble = workflow_maps.get('critical_branches_map_ensemble') or ''
    raw_branches = workflow_maps.get('critical_branches_map') or ''
    if raw_ensemble and raw_ensemble.startswith('/projects/'):
        branches_ensemble_url = raw_ensemble
    elif raw_branches and raw_branches.startswith('/projects/'):
        branches_ensemble_url = raw_branches
    else:
        branches_ensemble_url = ensemble_fallback

    source_maps_payload = list(workflow_maps.get('critical_branches_source_maps', []) or [])
    if not source_maps_payload:
        cartes_dir = Path(project_path) / 'outputs' / 'cartes'
        for source_png in sorted(cartes_dir.glob(f'branches_critiques_{project_id}_source_*.png')):
            source_suffix = source_png.stem.replace(f'branches_critiques_{project_id}_source_', '')
            source_maps_payload.append(
                {
                    'source': source_suffix,
                    'label': f"Source {source_suffix.replace('_', ' ')}",
                    'url': f"/{source_png.as_posix()}",
                }
            )

    source_maps = []
    for item in source_maps_payload:
        if isinstance(item, dict):
            source_name = str(item.get('source') or item.get('label') or '').strip()
            source_url = item.get('url') or item.get('src') or ''
        else:
            source_name = ''
            source_url = item
        source_label = source_name.replace('_', ' ').strip() if source_name else 'isolée'
        entry = _build_map_entry(f"Branches critiques - Source {source_label}", source_url)
        entry['source'] = source_name
        source_maps.append(entry)

    if not source_maps:
        for source_name in ('wNode_7', 'wNode_1'):
            fallback_url = f"/projects/{project_id}/outputs/cartes/branches_critiques_{project_id}_source_{source_name}.png"
            entry = _build_map_entry(f"Branches critiques - Source {source_name.replace('_', ' ')}", fallback_url)
            entry['source'] = source_name
            source_maps.append(entry)

    desktop_maps = {
        'future': _build_map_entry('Carte des interventions / scénario futur', future_map_url),
        'branches_ensemble': _build_map_entry('Branches critiques - Ensemble', branches_ensemble_url),
        'branches_sources': source_maps,
    }

    decision_intelligence = dict(results.get('decision_intelligence', {}) or {})
    decision_confidence = dict(decision_intelligence.get('confidence', {}) or {})
    decision_contradictions = dict(decision_intelligence.get('contradictions', {}) or {})
    curve_robustness = dict(decision_intelligence.get('curve_robustness', {}) or {})
    actions_by_horizon = dict(decision_intelligence.get('actions_by_horizon', {}) or {})

    feedback_file = Path(project_path) / 'reports' / 'rapports' / 'field_feedback_log.jsonl'
    feedback_items = []
    if feedback_file.exists():
        try:
            with feedback_file.open('r', encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    feedback_items.append(json.loads(line))
        except Exception:
            feedback_items = []

    return render_template(
        'report.html',
        results=results,
        project_id=project_id,
        report_files=report_files,
        desktop_curves=desktop_curves,
        desktop_maps=desktop_maps,
        decision_confidence=decision_confidence,
        decision_contradictions=decision_contradictions,
        curve_robustness=curve_robustness,
        actions_by_horizon=actions_by_horizon,
        feedback_items=feedback_items,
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

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-31
Date de modification : 2026-12-23
Objet : Routes d'export : styles, figures en haute résolution et données CSV. Les figures sont
        tracées dans un processus à part (core.figures_demande).
"""

import copy
import json
import logging
from pathlib import Path

from flask import Blueprint, Response, jsonify, request
from sqlalchemy import select

from core.auth_decorators import resolve_actor
from core.database import get_db_session
from core.erreurs_publiques import detail_public
from core.figures_demande import DPI_MAX, DPI_MIN, TEXTE_MAX, TEXTE_MIN
from core.galerie_sorties import chemin_sur
from core.models import Project
from core.processus_epanet import ErreurTache, ProcessusInterrompu, ServeurOccupe, executer
from core.results_manager import RESULTS_CORE_FILE, load_results
from core.results_manager_saas import get_results_manager_saas
from web_core.garde_simulation import simulation_en_cours

logger = logging.getLogger(__name__)

bp_export = Blueprint('export', __name__)

DELAI_FIGURES_S = 180
MESSAGE_CALCUL_EN_COURS = "Un calcul est en cours sur ce projet. Réessayez quand il sera terminé."


def executer_figures(tache, arguments):
    """(résultat, None), ou (None, réponse d'erreur) si les figures n'ont pas pu être tracées."""
    try:
        return executer(tache, arguments, delai_s=DELAI_FIGURES_S), None
    except ServeurOccupe as exc:
        return None, (jsonify({'success': False, 'error': str(exc)}), 503)
    except (ProcessusInterrompu, ErreurTache):
        logger.exception("Figures non générées (tâche %s)", tache)
        return None, (jsonify({'success': False, 'error': "Les figures n'ont pas pu être générées."}), 500)


@bp_export.route('/get_export_styles')
def get_export_styles():
    """Retourne la liste des styles d'export disponibles."""
    try:
        from core.export_apply import load_all_styles
        all_styles = load_all_styles()
        styles_list = []
        for name, cfg in all_styles.items():
            if name.startswith("_"):
                continue
            styles_list.append({
                'id': name,
                'label': cfg.get('_label', name),
                'description': cfg.get('_description', ''),
                'dpi': cfg['image_quality']['dpi'],
                'locale': cfg.get('language', {}).get('locale', 'fr'),
            })
        result = {'success': True, 'styles': styles_list}
        if request.args.get('full') == '1':
            full_config = {}
            for name, cfg in all_styles.items():
                if name.startswith("_"):
                    continue
                full_config[name] = cfg
            result['full_config'] = full_config
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_export.route('/generate_high_res/<project_id>', methods=['POST'])
def generate_high_res_single(project_id):
    """Génère un graphique avec le style choisi (DPI, palette, etc.)"""
    try:
        data = request.get_json() or {}
        file_path = data.get('file_path', '')
        style_name = data.get('style', 'publication')
        style_overrides = data.get('style_overrides', {})

        if not file_path:
            return jsonify({'success': False, 'error': 'Chemin de fichier requis'}), 400
        if not chemin_sur(str(file_path)):
            return jsonify({'success': False, 'error': 'Fichier source non trouvé'}), 404

        try:
            from core.export_apply import load_style
            style = load_style(style_name)
        except (ValueError, FileNotFoundError) as e:
            return jsonify({'success': False, 'error': f'Style invalide: {e}'}), 400

        if style_overrides:
            style = copy.deepcopy(style)
            for key, value in style_overrides.items():
                if key in style and isinstance(style[key], dict) and isinstance(value, dict):
                    style[key].update(value)
                else:
                    style[key] = value

        try:
            effective_dpi = int(style["image_quality"]["dpi"])
        except (TypeError, ValueError):
            effective_dpi = 0
        if not DPI_MIN <= effective_dpi <= DPI_MAX:
            return jsonify({'success': False, 'error': f'Résolution attendue : {DPI_MIN} à {DPI_MAX} DPI.'}), 400
        style["image_quality"]["dpi"] = effective_dpi
        tailles = [v for cle, v in style["fonts"].items() if cle.endswith("_size")]
        if not all(isinstance(v, (int, float)) and TEXTE_MIN <= v <= TEXTE_MAX for v in tailles):
            return jsonify({'success': False, 'error': f'Taille de texte attendue : {TEXTE_MIN} à {TEXTE_MAX} points.'}), 400
        output_suffix = f"_{style_name}"

        project_path = f'projects/{project_id}'
        outputs_dir = Path(project_path) / 'outputs'
        styled_dir = outputs_dir / 'graphiques_300_dpi'
        source_file = outputs_dir / file_path
        if not source_file.is_file():
            return jsonify({'success': False, 'error': 'Fichier source non trouvé'}), 404
        styled_dir.mkdir(parents=True, exist_ok=True)

        stem = source_file.stem
        if stem.endswith(output_suffix):
            dest_name = source_file.name
        else:
            dest_name = f"{stem}{output_suffix}{source_file.suffix}"
        dest_file = styled_dir / dest_name

        regenerated = False
        if style_overrides:
            retour, refus = executer_figures('figure_avec_style', {
                'project_id': project_id, 'nom': stem, 'cible': str(dest_file), 'style': style})
            if refus:
                return refus
            regenerated = retour['regeneree']

        if not regenerated:
            try:
                from PIL import Image
                with Image.open(source_file) as img:
                    img.save(dest_file, format="PNG", dpi=(effective_dpi, effective_dpi))
            except ImportError:
                import shutil
                shutil.copy2(source_file, dest_file)

        style_label = style.get("_label", style_name)
        return jsonify({
            'success': True,
            'message': f'Style "{style_label}" appliqué ({effective_dpi} DPI)',
            'style': style_name,
            'dpi': effective_dpi,
            'download_url': f'/outputs/{project_id}/graphiques_300_dpi/{dest_name}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_export.route('/export_csv/<project_id>', methods=['POST'])
def export_csv_data(project_id):
    """Extrait les données brutes d'une courbe et les renvoie en CSV."""
    try:
        data = request.get_json() or {}
        file_path = data.get('file_path', '')
        if not file_path:
            return jsonify({'success': False, 'error': 'Chemin requis'}), 400

        actor, org, role = resolve_actor()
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

        results = None
        if target_org_id:
            try:
                res_mgr = get_results_manager_saas()
                results = res_mgr.load_results(target_org_id, project_id, load_export=True)
            except Exception:
                results = None

        project_path = Path(f'projects/{project_id}')
        if not results:
            results_file = project_path / RESULTS_CORE_FILE
            if not results_file.exists():
                results_file = project_path / 'results.json'
                if not results_file.exists():
                    return jsonify({'success': False, 'error': 'Résultats non trouvés'}), 404
            results = load_results(project_path, load_export=True)

        trace_file = project_path / 'graphiques_300_dpi' / 'graph_trace.json'
        sim = results.get('simulation', {})
        analysis = results.get('analysis', {})
        filename_only = Path(file_path).name
        stem = Path(filename_only).stem
        csv_data = ""
        filename = f"export_{stem}.csv"

        # PRIORITÉ 1 : CSV pré-généré dans outputs/courbes/
        if not csv_data:
            courbes_dir = project_path / 'outputs' / 'courbes'
            for csv_file in courbes_dir.rglob(f'{stem}.csv'):
                try:
                    csv_data = csv_file.read_text(encoding='utf-8')
                    break
                except Exception:
                    pass

        if not csv_data:
            courbes_dir = project_path / 'outputs' / 'courbes'
            for csv_file in courbes_dir.rglob('*.csv'):
                if stem in csv_file.stem:
                    try:
                        csv_data = csv_file.read_text(encoding='utf-8')
                        break
                    except Exception:
                        pass

        # PRIORITÉ 2 : Système de trace
        if not csv_data and trace_file.exists():
            try:
                with open(trace_file, 'r', encoding='utf-8') as f:
                    trace_data = json.load(f)
                    trace_entry = trace_data.get(stem)
            except Exception:
                trace_entry = None

            if trace_entry:
                source_type = trace_entry.get('source_type')
                source_ids = trace_entry.get('source_ids')

                if source_type == 'node_pressure_ts':
                    ts = sim.get('node_pressure_ts', {})
                    hours = sim.get('time_hours', [])
                    ids = source_ids or sorted(ts.keys())
                    header = ["Heure (h)"] + ids
                    rows = [header]
                    for i, h in enumerate(hours):
                        rows.append([f"{h:.2f}"] + [str(ts.get(nid, [])[i] if i < len(ts.get(nid, [])) else "") for nid in ids])
                    csv_data = "\n".join([";".join(r) for r in rows])

                elif source_type == 'link_velocity_ts':
                    ts = sim.get('link_velocity_ts', {})
                    hours = sim.get('time_hours', [])
                    ids = source_ids or sorted(ts.keys())
                    header = ["Heure (h)"] + ids
                    rows = [header]
                    for i, h in enumerate(hours):
                        rows.append([f"{h:.2f}"] + [str(abs(ts.get(lid, [])[i]) if i < len(ts.get(lid, [])) else "") for lid in ids])
                    csv_data = "\n".join([";".join(r) for r in rows])

                elif source_type == 'node_pressure_stats':
                    stats = sim.get('node_pressure_stats', {})
                    ids = source_ids or sorted(stats.keys())
                    header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                    rows = [header] + [[n, str(stats.get(n, {}).get('min', '')), str(stats.get(n, {}).get('max', '')), str(stats.get(n, {}).get('avg', ''))] for n in ids]
                    csv_data = "\n".join([";".join(r) for r in rows])

        # PRIORITÉ 3 : Fallback étendu par pattern
        if not csv_data:
            if 'pressure_time_series' in stem:
                ts = sim.get('node_pressure_ts', {})
                hours = sim.get('time_hours', [])
                if ts and hours:
                    nodes = sorted(ts.keys())
                    header = ["Heure (h)"] + nodes
                    rows = [[f"{h:.2f}"] + [str(ts[n][i] if i < len(ts[n]) else "") for n in nodes] for i, h in enumerate(hours)]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])

            elif 'velocity_time_series' in stem:
                ts = sim.get('link_velocity_ts', {})
                hours = sim.get('time_hours', [])
                if ts and hours:
                    links = sorted(ts.keys())
                    header = ["Heure (h)"] + links
                    rows = [[f"{h:.2f}"] + [str(abs(float(ts[l][i])) if i < len(ts[l]) else "") for l in links] for i, h in enumerate(hours)]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])

            elif 'comparatif_pression' in stem:
                node_ids = sim.get('pressure_node_ids', [])
                pressures = sim.get('pressures', [])
                if node_ids and pressures:
                    header = ["ID Noeud", "Pression (m)"]
                    rows = [header] + [[nid, f"{p:.2f}"] for nid, p in zip(node_ids, pressures)]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'comparatif_vitesse' in stem:
                link_ids = sim.get('velocity_link_ids', [])
                velocities = sim.get('velocities', [])
                if link_ids and velocities:
                    header = ["ID Conduite", "Vitesse (m/s)"]
                    rows = [header] + [[lid, f"{v:.4f}"] for lid, v in zip(link_ids, velocities)]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'pdc_' in stem or 'pressure_loss' in stem or 'profil_pdc' in stem:
                cpa = sim.get('critical_paths_analysis', {})
                if cpa:
                    header = ["Conduite", "Source", "Cible", "Longueur (m)", "Perte charge (m)", "Bottleneck"]
                    rows = [header]
                    for pipe_id, cp in cpa.items():
                        rows.append([
                            pipe_id,
                            str(cp.get('source', '')),
                            str(cp.get('target', '')),
                            f"{cp.get('path_length_m', 0):.1f}",
                            f"{cp.get('total_head_loss_m', 0):.2f}",
                            str(cp.get('bottleneck_pipe', ''))
                        ])
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'statistiques' in stem or 'performance' in stem:
                stats = sim.get('node_pressure_stats', {})
                if stats:
                    header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                    rows = [[nid, str(s.get('min', '')), str(s.get('max', '')), str(s.get('avg', ''))] for nid, s in sorted(stats.items())]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])

            elif 'top_noeuds' in stem or 'top_nodes' in stem or 'noeuds_critiques' in stem:
                stats = sim.get('node_pressure_stats', {})
                if stats:
                    sorted_nodes = sorted(stats.items(), key=lambda x: x[1].get('min', 999))
                    header = ["ID Noeud", "Pression Min (m)", "Pression Max (m)", "Pression Moy. (m)"]
                    rows = [header] + [[nid, f"{s.get('min', 0):.2f}", f"{s.get('max', 0):.2f}", f"{s.get('avg', 0):.2f}"] for nid, s in sorted_nodes[:50]]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'equilibre' in stem or 'zones_pression' in stem:
                node_ids = sim.get('pressure_node_ids', [])
                pressures = sim.get('pressures', [])
                vel_link_ids = sim.get('velocity_link_ids', [])
                velocities = sim.get('velocities', [])
                if node_ids and pressures:
                    header = ["ID Noeud", "Pression (m)", "Vitesse (m/s)"]
                    rows = [header]
                    for i, (nid, p) in enumerate(zip(node_ids, pressures)):
                        v = velocities[i] if i < len(velocities) else ""
                        rows.append([nid, f"{p:.2f}", f"{float(v):.4f}" if v != "" else ""])
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'croisement' in stem or 'crossing' in stem:
                crossing = analysis.get('crossing', {}).get('temporal_spatial_crossing', {})
                results_list = crossing.get('crossing_results', [])
                if results_list:
                    header = ["Heure", "Segment", "Delta P (m)", "Noeuds affectés", "Diagnostic", "Priorité"]
                    rows = [header]
                    for cr in results_list:
                        diag = cr.get('diagnosis', {})
                        rows.append([
                            f"{cr.get('hour', 0):.1f}",
                            str(cr.get('segment_id', '')),
                            f"{cr.get('segment_delta_p', 0):.2f}",
                            str(cr.get('affected_nodes_count', '')),
                            str(diag.get('diagnosis', '')),
                            str(cr.get('action_priority', ''))
                        ])
                    csv_data = "\n".join([";".join(r) for r in rows])

        if not csv_data:
            return jsonify({'success': False, 'error': 'Aucune donnée extractible pour ce fichier'}), 404

        return Response(csv_data, mimetype="text/csv", headers={"Content-disposition": f"attachment; filename={filename}"})

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_export.route('/generate_all_high_res/<project_id>', methods=['POST'])
def generate_all_high_res(project_id):
    """Retrace toutes les figures à 300 DPI depuis le dernier calcul enregistré."""
    projet = Path('projects') / project_id
    if not any((projet / nom).exists() for nom in (RESULTS_CORE_FILE, 'results.json')):
        return jsonify({'success': False, 'error': 'Résultats non trouvés'}), 404
    if simulation_en_cours(projet):
        return jsonify({'success': False, 'error': MESSAGE_CALCUL_EN_COURS}), 409
    lot, refus = executer_figures('figures_300_dpi', {'project_id': project_id})
    if refus:
        return refus
    return jsonify({
        'success': True,
        'message': f"{lot['nombre']} figures générées à 300 DPI",
        'files_count': lot['nombre'],
        'output_dir': lot['dossier'],
    })


def register_export_routes(app):
    """Enregistre le blueprint d'export (compatibilité descendante)."""
    if 'export' not in app.blueprints:
        app.register_blueprint(bp_export)

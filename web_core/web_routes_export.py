#!/usr/bin/env python3
"""
Routes Flask pour l'export (styles, high-res, CSV) (Blueprint).
"""

import copy
import json
import os
from pathlib import Path

from flask import Blueprint, jsonify, request, Response

from core.results_manager import load_results, ResultsNotFoundError, RESULTS_CORE_FILE
from core.auth_decorators import resolve_actor
from core.results_manager_saas import get_results_manager_saas
from core.project_manager_saas import get_project_manager_saas
from core.database import get_db_session
from core.models import Project
from sqlalchemy import select

bp_export = Blueprint('export', __name__)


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
        return jsonify({'success': False, 'error': str(e)}), 500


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

        effective_dpi = style["image_quality"]["dpi"]
        output_suffix = f"_{style_name}"

        project_path = f'projects/{project_id}'
        outputs_dir = Path(project_path) / 'outputs'
        styled_dir = outputs_dir / 'graphiques_300_dpi'
        styled_dir.mkdir(parents=True, exist_ok=True)

        source_file = outputs_dir / file_path
        if not source_file.exists():
            return jsonify({'success': False, 'error': 'Fichier source non trouvé'}), 404

        stem = source_file.stem
        if stem.endswith(output_suffix):
            dest_name = source_file.name
        else:
            dest_name = f"{stem}{output_suffix}{source_file.suffix}"
        dest_file = styled_dir / dest_name

        regenerated = False
        if style_overrides:
            regenerated = _regenerate_figure_with_style(
                project_path, stem, source_file, dest_file, style, style_name
            )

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
        return jsonify({'success': False, 'error': str(e)}), 500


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
        return jsonify({'success': False, 'error': str(e)}), 500


@bp_export.route('/generate_all_high_res/<project_id>', methods=['POST'])
def generate_all_high_res(project_id):
    """Génère tous les graphiques haute résolution à la demande."""
    try:
        from core.high_res_output import generate_high_res_outputs
        from pathlib import Path

        project_path = f'projects/{project_id}'
        results_path = Path(project_path)

        try:
            results = load_results(results_path, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'success': False, 'error': 'Results not found'}), 404

        sim_snapshot = results.get('simulation', {})

        result = generate_high_res_outputs(
            project_id=project_id,
            sim_snapshot=sim_snapshot,
            base_output_dir=f'{project_path}/outputs',
            config_overrides={
                'genererGraphiquesHauteResolution': True,
                'params_used': dict(results.get('params_used') or {}),
            }
        )

        return jsonify({
            'success': True,
            'message': f'{result.get("files_count", 0)} graphiques générés en 300 DPI',
            'files_count': result.get('files_count', 0),
            'output_dir': result.get('output_dir', '')
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def register_export_routes(app):
    """Enregistre le blueprint d'export (compatibilité descendante)."""
    if 'export' not in app.blueprints:
        app.register_blueprint(bp_export)


def _regenerate_figure_with_style(project_path, stem, source_file, dest_file, style, style_name):
    """Régénère une figure matplotlib avec le style appliqué.

    Les séries montrent les éléments les plus défavorables et les seuils sont ceux du
    calcul enregistré (params_used) : aucune valeur par défaut n'est inventée.
    """
    import matplotlib
    matplotlib.use('Agg')

    results_path = Path(project_path)
    results_file = results_path / RESULTS_CORE_FILE
    if not results_file.exists():
        results_file = results_path / 'results.json'
        if not results_file.exists():
            return False

    try:
        results = load_results(results_path, load_export=True)
    except Exception:
        return False

    sim = results.get('simulation', {})
    if not sim:
        return False

    from core.high_res_output import _generate_high_res_curve
    from core.plot_layout import formater_nombre
    from core.series_horaires import (
        selectionner_conduites_defavorables,
        selectionner_noeuds_defavorables,
        seuils_projet,
    )

    seuils = seuils_projet(results.get('params_used') or {})
    time_hours = sim.get('time_hours', [])
    node_pressure_ts = sim.get('node_pressure_ts', {})
    link_velocity_ts = sim.get('link_velocity_ts', {})

    if 'pressure_time_series' in stem and node_pressure_ts:
        selected = selectionner_noeuds_defavorables(node_pressure_ts)
        y_data = [[float(v) for v in node_pressure_ts[n]] for n in selected]
        x_len = max((len(s) for s in y_data), default=len(time_hours))
        x_data = list(time_hours[:x_len]) if time_hours and len(time_hours) >= x_len else list(range(x_len))
        lignes = []
        if seuils.get('pression_min') is not None:
            lignes.append({"value": seuils['pression_min'], "color": "#d62728", "style": "--",
                           "label": f"Seuil minimal ({formater_nombre(seuils['pression_min'])} m)"})
        if seuils.get('pression_max') is not None:
            lignes.append({"value": seuils['pression_max'], "color": "#2ca02c", "style": "--",
                           "label": f"Seuil maximal ({formater_nombre(seuils['pression_max'])} m)"})
        _generate_high_res_curve(
            output_dir=dest_file.parent, filename=dest_file.stem,
            title="Pressions horaires aux jonctions les plus défavorables", x_data=x_data, y_data=y_data,
            labels=selected, x_label="Temps (h)", y_label="Pression (m)",
            horizontal_lines=lignes or None, style=style,
        )
        return True

    elif 'velocity_time_series' in stem and link_velocity_ts:
        selected = selectionner_conduites_defavorables(link_velocity_ts)
        y_data = [[abs(float(v)) for v in link_velocity_ts[l]] for l in selected]
        x_len = max((len(s) for s in y_data), default=len(time_hours))
        x_data = list(time_hours[:x_len]) if time_hours and len(time_hours) >= x_len else list(range(x_len))
        lignes = []
        if seuils.get('vitesse_min') is not None:
            lignes.append({"value": seuils['vitesse_min'], "color": "#d97706", "style": "--",
                           "label": f"Seuil bas ({formater_nombre(seuils['vitesse_min'], 2)} m/s)"})
        if seuils.get('vitesse_max') is not None:
            lignes.append({"value": seuils['vitesse_max'], "color": "#dc2626", "style": "--",
                           "label": f"Seuil haut ({formater_nombre(seuils['vitesse_max'], 2)} m/s)"})
        _generate_high_res_curve(
            output_dir=dest_file.parent, filename=dest_file.stem,
            title="Vitesses horaires dans les conduites les plus défavorables", x_data=x_data, y_data=y_data,
            labels=selected, x_label="Temps (h)", y_label="Vitesse (m/s)",
            horizontal_lines=lignes or None, style=style,
        )
        return True

    elif 'comparatif_pressions' in stem:
        node_ids = sim.get('pressure_node_ids', [])
        pressures = sim.get('pressures', [])
        if node_ids and pressures:
            sorted_p = sorted(zip(node_ids, pressures), key=lambda x: x[1])
            nodes = [n for n, _ in sorted_p[:15]]
            vals = [p for _, p in sorted_p[:15]]
            lignes = []
            if seuils.get('pression_min') is not None:
                lignes.append({"value": seuils['pression_min'], "color": "#d62728", "style": "--",
                               "label": f"Seuil minimal ({formater_nombre(seuils['pression_min'])} m)"})
            if seuils.get('pression_max') is not None:
                lignes.append({"value": seuils['pression_max'], "color": "#2ca02c", "style": "--",
                               "label": f"Seuil maximal ({formater_nombre(seuils['pression_max'])} m)"})
            _generate_high_res_curve(
                output_dir=dest_file.parent, filename=dest_file.stem,
                title="Pressions comparées des jonctions les plus défavorables", x_data=list(range(len(nodes))),
                y_data=[vals], labels=["Pression (m)"],
                x_label="Jonction", y_label="Pression (m)",
                horizontal_lines=lignes or None,
            )
            return True

    elif 'comparatif_vitesses' in stem:
        link_ids = sim.get('velocity_link_ids', [])
        velocities = sim.get('velocities', [])
        if link_ids and velocities:
            sorted_v = sorted(zip(link_ids, velocities), key=lambda x: x[1], reverse=True)
            links = [l for l, _ in sorted_v[:15]]
            vals = [v for _, v in sorted_v[:15]]
            lignes = []
            if seuils.get('vitesse_min') is not None:
                lignes.append({"value": seuils['vitesse_min'], "color": "#d97706", "style": "--",
                               "label": f"Seuil bas ({formater_nombre(seuils['vitesse_min'], 2)} m/s)"})
            if seuils.get('vitesse_max') is not None:
                lignes.append({"value": seuils['vitesse_max'], "color": "#dc2626", "style": "--",
                               "label": f"Seuil haut ({formater_nombre(seuils['vitesse_max'], 2)} m/s)"})
            _generate_high_res_curve(
                output_dir=dest_file.parent, filename=dest_file.stem,
                title="Vitesses comparées des conduites les plus défavorables", x_data=list(range(len(links))),
                y_data=[vals], labels=["Vitesse (m/s)"],
                x_label="Conduite", y_label="Vitesse (m/s)",
                horizontal_lines=lignes or None,
            )
            return True

    elif 'statistiques_pression' in stem:
        node_pressure_stats = sim.get('node_pressure_stats', {})
        if node_pressure_stats:
            stats_x, stats_min, stats_max, stats_avg = [], [], [], []
            for nid, st in sorted(node_pressure_stats.items(), key=lambda item: item[1].get('min', 0))[:15]:
                stats_x.append(nid)
                stats_min.append(st.get('min', 0))
                stats_max.append(st.get('max', 0))
                stats_avg.append(st.get('avg', 0))
            if stats_x:
                lignes = []
                if seuils.get('pression_min') is not None:
                    lignes.append({"value": seuils['pression_min'], "color": "#d62728", "style": "--",
                                   "label": f"Seuil minimal ({formater_nombre(seuils['pression_min'])} m)"})
                if seuils.get('pression_max') is not None:
                    lignes.append({"value": seuils['pression_max'], "color": "#2ca02c", "style": "--",
                                   "label": f"Seuil maximal ({formater_nombre(seuils['pression_max'])} m)"})
                _generate_high_res_curve(
                    output_dir=dest_file.parent, filename=dest_file.stem,
                    title="Statistiques de pression par nœud", x_data=list(range(len(stats_x))),
                    y_data=[stats_avg, stats_min, stats_max],
                    labels=["Moyenne", "Minimale", "Maximale"],
                    x_label="Jonction", y_label="Pression (m)",
                    horizontal_lines=lignes or None,
                )
                return True

    return False

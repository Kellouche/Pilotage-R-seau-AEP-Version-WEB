"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-31
Date de modification : 2026-12-25
Objet : Routes d'export : styles, figures en haute résolution. Les figures sont
        tracées dans un processus à part (core.figures_demande).
"""

import copy
import logging
from pathlib import Path

from flask import Blueprint, jsonify, request

from core.erreurs_publiques import detail_public
from core.figures_demande import DPI_MAX, DPI_MIN, TEXTE_MAX, TEXTE_MIN
from core.galerie_sorties import chemin_sur
from core.processus_epanet import ErreurTache, ProcessusInterrompu, ServeurOccupe, executer
from core.results_manager import RESULTS_CORE_FILE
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

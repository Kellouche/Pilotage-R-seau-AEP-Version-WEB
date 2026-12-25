"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Comparaison de 2 à 4 profils de demande (ADR 0031) et classement du plus défavorable au
        plus favorable. Exécutée dans un processus à part (core/processus_epanet.py) : EPANET ne
        tolère qu'un réseau ouvert par processus.
"""

import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from core.decision_intelligence import indicateurs_scenario
from core.modele_inp import MODELE_CALCUL
from core.results_manager import load_results, write_split_results


def _extract_non_conformity_rates(result_payload):
    result_payload = result_payload or {}
    summary = dict(result_payload.get('summary', {}) or {})
    desktop = dict(result_payload.get('desktop_result', {}) or {})
    kpis = dict(desktop.get('kpis', {}) or {})
    service = dict(kpis.get('service', {}) or {})
    vitesse = dict(kpis.get('vitesse_risque', {}) or {})

    nodes_total = int(summary.get('nodes_total', 0) or 0)
    nodes_non_conform = int(summary.get('nodes_non_conform', 0) or 0)
    pressure_conformity_pct = service.get('pressure_conformity_pct')
    if pressure_conformity_pct is None:
        pressure_non_conformity_pct = (100.0 * nodes_non_conform / max(1, nodes_total)) if nodes_total > 0 else 0.0
    else:
        pressure_non_conformity_pct = max(0.0, 100.0 - float(pressure_conformity_pct or 0.0))

    velocity_non_ok_nodes = int(vitesse.get('velocity_non_ok_nodes_count', summary.get('links_non_conform', 0)) or 0)
    velocity_non_conformity_pct = (100.0 * velocity_non_ok_nodes / max(1, nodes_total)) if nodes_total > 0 else 0.0

    return {
        'nodes_total': nodes_total,
        'pressure_non_conformity_pct': round(float(pressure_non_conformity_pct), 2),
        'velocity_non_conformity_pct': round(float(velocity_non_conformity_pct), 2),
        'velocity_non_ok_nodes': velocity_non_ok_nodes,
    }


def _write_screening_traceability(project_id, project_path, screening_payload):
    reports_dir = Path(project_path) / 'reports' / 'rapports'
    reports_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    txt_path = reports_dir / f'workflow_auto_screening_{ts}.txt'
    json_path = reports_dir / f'workflow_auto_screening_{ts}.json'

    workflow = screening_payload.get('workflow_auto', {}) or {}
    lines = [
        '=== WORKFLOW AUTO - COMPARAISON DE PROFILS DE DEMANDE ===',
        f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Projet: {project_id}",
        '',
        'Classement des profils (du plus defavorable au plus favorable):',
    ]
    noms = workflow.get('noms') or {}
    ranked = list(workflow.get('screening_summary', []) or [])
    ranked.sort(key=lambda x: float(x.get('score', 0) or 0), reverse=True)
    for idx, item in enumerate(ranked, start=1):
        lines.append(
            f"{idx}. {item.get('nom') or item.get('scenario', 'N/A')} | score={item.get('score', 0):.2f} | "
            f"status={item.get('overall_status', 'N/A')} | critical_issues={item.get('critical_issues', 0)} | "
            f"warnings={item.get('warnings', 0)} | nodes_non_conform={item.get('nodes_non_conform', 0)} | "
            f"non_conformite_pression={float(item.get('pressure_non_conformity_pct', 0) or 0):.2f}% | "
            f"non_conformite_vitesse={float(item.get('velocity_non_conformity_pct', 0) or 0):.2f}%"
        )
    lines.append('')
    ex_aequo = list(workflow.get('worst_scenarios_ex_aequo', []) or [])
    if ex_aequo:
        lines.append(f"Profils ex aequo (defavorables): {', '.join(noms.get(c, c) for c in ex_aequo)}")
    pire = workflow.get('worst_scenario', 'N/A')
    lines.append(f'Profil defavorable retenu: {noms.get(pire, pire)}')
    lines.append('Simulation detaillee non lancee automatiquement (confirmation utilisateur requise).')

    txt_path.write_text('\n'.join(lines), encoding='utf-8')
    json_path.write_text(json.dumps(screening_payload, ensure_ascii=False, indent=2), encoding='utf-8')

    return {
        'screening_report_txt': str(txt_path),
        'screening_report_json': str(json_path),
    }


def _codes_precedents(project_path) -> list:
    """Profils de la comparaison enregistrée, que la nouvelle remplace ; seuls des codes sûrs nomment un dossier."""
    try:
        ancienne = json.loads((Path(project_path) / 'outputs' / 'workflow_auto.json').read_text(encoding='utf-8'))
        return [c for c in ancienne.get('screening_scenarios') or [] if isinstance(c, str) and c.isalnum()]
    except (OSError, ValueError, AttributeError):
        return []


def comparer(arguments, sur_progression):
    """Calcule les profils retenus, enregistre leurs résultats et retourne la synthèse du classement."""
    from web_core.web_simulation_pipeline import run_web_simulation, set_progress_callback

    project_id = arguments['project_id']
    project_path = f'projects/{project_id}'
    inp_path = arguments['inp_path']
    base_config = dict(arguments['base_config'])
    simulation_mode = arguments.get('simulation_mode')
    readiness_gate = arguments.get('readiness_gate')
    # Un « scénario » est ici un profil de demande ; son code (NORMAL, P1…) nomme ses fichiers, jamais son nom.
    profils = arguments['profils']
    screening_scenarios = [p['code'] for p in profils]
    noms = {p['code']: p['nom'] for p in profils}
    screening_results = []
    comparaison = {}
    series_p_brutes, series_v_brutes = {}, {}
    pires_p_ids, pires_v_ids = {}, {}

    # Les scénarios ne remplacent ceux de la comparaison précédente qu'une fois tous calculés.
    provisoire = Path(tempfile.mkdtemp(prefix='scenarios_'))
    for debut, profil in enumerate(profils):
        scenario_name, nom = profil['code'], profil['nom']

        def progression_scenario(progress, message, nom=nom, debut=debut):
            part = (debut + max(0, min(100, progress)) / 100) / len(screening_scenarios)
            sur_progression(5 + int(90 * part), f'Profil « {nom} » ({debut + 1}/{len(screening_scenarios)}) · {message}')

        progression_scenario(0, 'Préparation du calcul...')
        set_progress_callback(progression_scenario)

        screening_config = dict(base_config)
        screening_config.update({
            'demande': profil['demande'],
            'max_rounds': int(base_config.get('max_rounds', 10) or 10),  # Utiliser le nombre de tours configuré
            'skip_courbes': False,  # Générer les courbes pour chaque scénario
            'skip_audit_hydraulique': False,  # Faire l'audit complet
            'console_compact': True,
        })

        result = run_web_simulation(
            project_id=project_id,
            inp_path=inp_path,
            scenario=scenario_name,
            config_overrides=screening_config,
        )
        # Conserver chaque scénario pour pouvoir basculer entre eux sur la page résultats.
        dossier_scenario = provisoire / scenario_name
        dossier_scenario.mkdir(parents=True, exist_ok=True)
        for nom_fichier in ('results_core.json', 'results_export.json', MODELE_CALCUL):
            source = Path(project_path) / nom_fichier
            if source.exists():
                shutil.copy2(source, dossier_scenario / nom_fichier)

        summary = (result or {}).get('summary', {}) or {}
        non_conf = _extract_non_conformity_rates(result)

        # Jeu de comparaison compact : min/max par nœud et par conduite, et
        # séries horaires des 5 éléments les plus défavorables du scénario.
        sim = (result or {}).get('simulation', {}) or {}
        stats_p = sim.get('node_pressure_stats', {}) or {}
        stats_v = sim.get('link_velocity_stats', {}) or {}
        serie_p = sim.get('node_pressure_ts', {}) or {}
        serie_v = sim.get('link_velocity_ts', {}) or {}
        pires_p = sorted(stats_p.items(), key=lambda kv: float((kv[1] or {}).get('min', 0) or 0))[:5]
        pires_v = sorted(stats_v.items(), key=lambda kv: float((kv[1] or {}).get('max', 0) or 0), reverse=True)[:5]
        indicateurs = indicateurs_scenario(stats_p, stats_v, screening_config)

        screening_results.append({
            'scenario': scenario_name,
            'nom': nom,
            'overall_status': summary.get('overall_status', 'N/A'),
            'critical_issues': summary.get('critical_issues', 0),
            'warnings': summary.get('warnings', 0),
            'nodes_non_conform': summary.get('nodes_non_conform', 0),
            'nodes_total': non_conf.get('nodes_total', 0),
            'pressure_non_conformity_pct': non_conf.get('pressure_non_conformity_pct', 0.0),
            'velocity_non_conformity_pct': non_conf.get('velocity_non_conformity_pct', 0.0),
            'worst_node': summary.get('worst_node', 'N/A'),
            'worst_pressure': summary.get('worst_pressure', 0),
            'score': indicateurs.get('score', 0.0),
            'indicateurs': indicateurs,
        })

        comparaison[scenario_name] = {
            'facteur_demande': (profil['demande'] or {}).get('multiplicateur', 1.0),
            'pression_stats': {k: {'min': v.get('min'), 'max': v.get('max'), 'mean': v.get('mean')} for k, v in stats_p.items()},
            'vitesse_stats': {k: {'min': v.get('min'), 'max': v.get('max'), 'mean': v.get('mean')} for k, v in stats_v.items()},
            'heures': list(sim.get('time_hours', []) or []),
        }
        series_p_brutes[scenario_name] = serie_p
        series_v_brutes[scenario_name] = serie_v
        pires_p_ids[scenario_name] = [str(k) for k, _ in pires_p]
        pires_v_ids[scenario_name] = [str(k) for k, _ in pires_v]

    # Union des éléments les plus défavorables : chaque scénario garde sa courbe
    # pour chacun, même s'il ne fait pas partie de son propre top 5.
    union_p = sorted({i for ids in pires_p_ids.values() for i in ids})
    union_v = sorted({i for ids in pires_v_ids.values() for i in ids})
    for scenario_name, bloc in comparaison.items():
        bloc['pressions_serie'] = {i: list(series_p_brutes.get(scenario_name, {}).get(i, []) or []) for i in union_p}
        bloc['vitesses_serie'] = {i: list(series_v_brutes.get(scenario_name, {}).get(i, []) or []) for i in union_v}

    if not screening_results:
        raise RuntimeError('Aucun résultat de screening généré.')

    sur_progression(96, 'Classement des scénarios...')
    dossier_scenarios = Path(project_path) / 'outputs' / 'scenarios'
    for code in {*_codes_precedents(project_path), *screening_scenarios}:
        shutil.rmtree(dossier_scenarios / code, ignore_errors=True)
    shutil.copytree(provisoire, dossier_scenarios, dirs_exist_ok=True)

    ranked_summary = sorted(screening_results, key=lambda x: float(x.get('score', 0) or 0), reverse=True)
    top_score = float(ranked_summary[0].get('score', 0) or 0)
    tie_tolerance = 1e-9
    worst_scenarios_ex_aequo = [
        str(item.get('scenario', 'N/A')).upper()
        for item in ranked_summary
        if abs(float(item.get('score', 0) or 0) - top_score) <= tie_tolerance
    ]
    worst_scenario = str(worst_scenarios_ex_aequo[0] if worst_scenarios_ex_aequo else ranked_summary[0].get('scenario', 'NORMAL')).upper()

    worst = ranked_summary[0]
    for item in ranked_summary:
        if str(item.get('scenario', '')).upper() == worst_scenario:
            worst = item
            break

    screening_payload = {
        'project_info': {
            'name': project_id,
            'inp_path': inp_path,
            'mode': 'workflow_auto_screening',
            'timestamp': datetime.now().isoformat(),
        },
        'summary': {
            'overall_status': worst.get('overall_status', 'N/A'),
            'critical_issues': worst.get('critical_issues', 0),
            'warnings': worst.get('warnings', 0),
            'nodes_non_conform': worst.get('nodes_non_conform', 0),
            'nodes_total': worst.get('nodes_total', 0),
            'pressure_non_conformity_pct': worst.get('pressure_non_conformity_pct', 0.0),
            'velocity_non_conformity_pct': worst.get('velocity_non_conformity_pct', 0.0),
            'worst_node': worst.get('worst_node', 'N/A'),
            'worst_pressure': worst.get('worst_pressure', 0),
        },
        'params_used': {
            'seuil': float(base_config.get('seuil', 0) or 0),
            'seuil_max': float(base_config.get('seuil_max', 0) or 0),
            'seuil_vitesse_min': float(base_config.get('seuil_vitesse_min', 0) or 0),
            'seuil_vitesse_max': float(base_config.get('seuil_vitesse_max', 0) or 0),
            'profile': base_config.get('profile', 'MODELE'),
        },
        'workflow_auto': {
            'enabled': True,
            'phase': 'screening_completed',
            'screening_scenarios': screening_scenarios,
            'noms': noms,
            'screening_summary': ranked_summary,
            'worst_scenario': worst_scenario,
            'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
            'is_ex_aequo': len(worst_scenarios_ex_aequo) > 1,
            'requires_confirmation': True,
            'continuation_endpoint': '/run_auto_workflow_continue',
            'detailed_simulation_scenario': None,
            'comparaison': comparaison,
            'scenarios_disponibles': screening_scenarios,
        },
    }

    traces = _write_screening_traceability(project_id, project_path, screening_payload)
    screening_payload['workflow_auto']['traceability'] = traces

    pending_state = {
        'project_id': project_id,
        'inp_path': inp_path,
        'base_config': base_config,
        'profils': profils,
        'worst_scenario': worst_scenario,
        'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
        'screening_summary': ranked_summary,
        'simulation_mode': simulation_mode,
        'readiness_gate': readiness_gate,
        'traceability': traces,
        'created_at': datetime.now().isoformat(),
    }
    with open(f'{project_path}/workflow_auto_pending.json', 'w', encoding='utf-8') as f:
        json.dump(pending_state, f, ensure_ascii=False, indent=2)

    # La page par défaut montre le scénario le plus défavorable en entier (actions,
    # chemins, priorités), avec les métadonnées de la comparaison.
    try:
        resultat_pire = load_results(Path(project_path) / 'outputs' / 'scenarios' / worst_scenario, load_export=False)
    except Exception:
        resultat_pire = dict(screening_payload)
    resultat_pire['workflow_auto'] = screening_payload['workflow_auto']
    if not resultat_pire.get('params_used'):
        resultat_pire['params_used'] = screening_payload['params_used']
    write_split_results(Path(project_path), resultat_pire, write_export=False)
    # Ses séries remplacent celles du dernier scénario simulé.
    export_pire = Path(project_path) / 'outputs' / 'scenarios' / worst_scenario / 'results_export.json'
    if export_pire.exists():
        shutil.copy2(export_pire, Path(project_path) / 'results_export.json')
    # Le modèle de ce scénario aussi : les cartes tracées plus tard en ont besoin.
    modele_pire = Path(project_path) / 'outputs' / 'scenarios' / worst_scenario / MODELE_CALCUL
    if modele_pire.exists():
        shutil.copy2(modele_pire, Path(project_path) / MODELE_CALCUL)
    else:
        (Path(project_path) / MODELE_CALCUL).unlink(missing_ok=True)
    # Métadonnées de comparaison conservées à part : une simulation ultérieure
    # peut réécrire results_core.json sans faire disparaître la comparaison.
    try:
        (Path(project_path) / 'outputs').mkdir(parents=True, exist_ok=True)
        (Path(project_path) / 'outputs' / 'workflow_auto.json').write_text(
            json.dumps(screening_payload['workflow_auto'], ensure_ascii=False, indent=2), encoding='utf-8')
    except OSError:
        pass

    return screening_payload

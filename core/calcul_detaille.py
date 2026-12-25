"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Calcul détaillé du scénario retenu après la comparaison, avec la synthèse des agents, des gains
        et des cartes. Exécuté dans un processus à part (core/processus_epanet.py) : EPANET ne
        tolère qu'un réseau ouvert par processus.
"""

import json
import re
from pathlib import Path

from core.results_manager import write_split_results


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return float(default)


def _to_web_path(raw_path):
    if not raw_path:
        return ''
    text = str(raw_path).strip().replace('\\', '/')
    if text.upper() in {'N/A', 'NONE'}:
        return ''
    if '/projects/' in text:
        idx = text.find('/projects/')
        text = text[idx:]
    if text.startswith('/'):
        return text
    return f"/{text}"


def _web_path_exists(web_path):
    text = str(web_path or '').strip()
    if not text:
        return False
    local = Path(text.lstrip('/'))
    return local.exists()


def _extract_rounds_count(dialogue):
    rounds = set()
    pattern = re.compile(r'(?:round|tour|iteration)\s*[:#\-]?\s*(\d+)', re.IGNORECASE)
    for entry in dialogue:
        if isinstance(entry, dict):
            for key in ('round', 'round_id', 'iteration', 'tour'):
                if key in entry:
                    try:
                        rounds.add(int(entry.get(key)))
                    except Exception:
                        pass
            entry_text = json.dumps(entry, ensure_ascii=False)
        else:
            entry_text = str(entry)
        for match in pattern.finditer(entry_text):
            try:
                rounds.add(int(match.group(1)))
            except Exception:
                pass
    return len(rounds)


def _extract_injected_organs(actions):
    add_markers = ('ajout', 'injection', 'installer', 'creation', 'création', 'renforcement')
    organ_keywords = {
        'vanne': 'Vanne',
        'clapet': 'Clapet',
        'prv': 'PRV',
        'pompe': 'Pompe',
        'regulation': 'Organe de régulation',
        'régulation': 'Organe de régulation',
        'purge': 'Organe de purge',
        'bypass': 'Bypass',
        'by-pass': 'Bypass',
        'diametre': 'Conduite (diamètre)',
        'diamètre': 'Conduite (diamètre)',
        'conduite': 'Conduite',
        'pipe': 'Conduite',
    }
    node_pattern = re.compile(r'\bBD\d+\b', re.IGNORECASE)

    extracted = []
    for action in actions:
        if isinstance(action, dict):
            text = ' | '.join(str(v) for v in action.values() if v is not None)
        else:
            text = str(action)
        text_lower = text.lower()
        if not any(marker in text_lower for marker in add_markers):
            continue

        organ_type = 'Organe hydraulique'
        for keyword, label in organ_keywords.items():
            if keyword in text_lower:
                organ_type = label
                break

        locations = sorted({m.upper() for m in node_pattern.findall(text)})
        location = ', '.join(locations) if locations else 'Localisation non précisée'
        extracted.append({
            'organ_type': organ_type,
            'location': location,
            'action': text.strip(),
        })

    unique = {}
    for item in extracted:
        key = f"{item['organ_type']}|{item['location']}|{item['action']}"
        unique[key] = item
    items = list(unique.values())

    by_type = {}
    for item in items:
        by_type[item['organ_type']] = int(by_type.get(item['organ_type'], 0)) + 1

    return {
        'total_count': len(items),
        'counts_by_type': by_type,
        'items': items,
    }


def _extract_asset_tokens(text):
    pattern = re.compile(r'\b(?:BD\d+|PPBD\d+|wNode_\d+|[A-Za-z]{1,4}\d{2,})\b', re.IGNORECASE)
    return sorted({m.group(0).upper() for m in pattern.finditer(str(text or ''))})


def _extract_priority_bd_nodes(text_items, limit=6):
    pattern = re.compile(r'\bBD\d+\b', re.IGNORECASE)
    scores = {}
    for text in list(text_items or []):
        for token in pattern.findall(str(text or '')):
            node = token.upper()
            scores[node] = int(scores.get(node, 0)) + 1
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [node for node, _ in ranked[:max(1, int(limit))]]


def _build_agent_role_overview(
    pressure_pct_before,
    velocity_pct_before,
    pressure_nodes_non_conform,
    velocity_nodes_non_conform,
    total_nodes,
    pressure_diag_payload,
    energy_diag_payload,
    crossing_rows_payload,
    dialogue_payload,
    technical_actions_payload,
    operations_actions_payload,
    vitesse_kpi,
):
    under_nodes = list((pressure_diag_payload or {}).get('persistent_under_nodes', []) or [])
    top_under_node = str(under_nodes[0][0]) if under_nodes else 'N/A'
    top_under_ratio = 100.0 * _safe_float(under_nodes[0][1], 0.0) if under_nodes else 0.0

    low_velocity_nodes = len(list((energy_diag_payload or {}).get('persistent_low_velocity_nodes', []) or []))
    high_velocity_nodes = int(vitesse_kpi.get('high_velocity_nodes_count', 0) or 0)
    if high_velocity_nodes <= 0:
        high_velocity_nodes = max(0, int(velocity_nodes_non_conform) - int(low_velocity_nodes))

    rows = [row for row in list(crossing_rows_payload or []) if isinstance(row, dict)]
    max_drop = 0.0
    length_for_max_drop_m = None
    anomaly_count = 0
    for row in rows:
        drop = _safe_float(row.get('segment_delta_p', row.get('max_drop', row.get('delta_h_total_m', 0.0))), 0.0)
        length_km = _safe_float(row.get('length_km', 0.0), 0.0)
        if drop > max_drop:
            max_drop = drop
            length_for_max_drop_m = int(round(length_km * 1000.0)) if length_km > 0 else None
        if length_km <= 0.0 and drop > 0.0:
            anomaly_count += 1
            continue
        if length_km > 0.0:
            slope_m_per_km = drop / length_km
            if slope_m_per_km > 120.0:
                anomaly_count += 1

    critical_segments_count = len(rows)
    zone_candidates = _extract_priority_bd_nodes(
        list(dialogue_payload or []) + list(technical_actions_payload or []) + list(operations_actions_payload or []),
        limit=6,
    )

    confidence_score = 100
    # Données manquantes ou valeur à 0 - vérifier si c'est une donnée manquante ou un réseau parfait
    data_missing_penalty = 0
    if pressure_pct_before <= 0.0 and velocity_pct_before <= 0.0:
        # Si les deux sont à 0, soit les données sont manquantes, soit le réseau est parfait
        # On applique une petite pénalité pour données manquantes
        data_missing_penalty = 10
        confidence_score -= data_missing_penalty
    else:
        # Au moins une valeur est présente - appliquer les pénalités normales
        if pressure_pct_before >= 50.0:
            confidence_score -= 35
        elif pressure_pct_before >= 30.0:
            confidence_score -= 20
        elif pressure_pct_before > 0:
            confidence_score -= 5  # Pénalité légère pour petite non-conformité
        if velocity_pct_before >= 80.0:
            confidence_score -= 35
        elif velocity_pct_before >= 50.0:
            confidence_score -= 20
        elif velocity_pct_before > 0:
            confidence_score -= 5  # Pénalité légère pour petite non-conformité
    if anomaly_count > 0:
        confidence_score -= 15
    if critical_segments_count <= 0:
        confidence_score -= 10
    confidence_score = max(0, min(100, confidence_score))

    if confidence_score < 45:
        confidence_level = 'Low'
    elif confidence_score < 70:
        confidence_level = 'Medium'
    else:
        confidence_level = 'High'

    hydraulic_constat = (
        f"{critical_segments_count} segment(s) critique(s), chute max {max_drop:.2f} m"
        + (f" sur {length_for_max_drop_m} m" if length_for_max_drop_m else '')
        + '.'
    )
    if anomaly_count > 0:
        hydraulic_constat += f" {anomaly_count} incohérence(s) potentielle(s) de pente/données détectée(s)."

    return {
        'pressure': {
            'constat': (
                f"{int(pressure_nodes_non_conform)} nœud(s) en non-conformité pression"
                + (f", dont {top_under_node} en dépression ({top_under_ratio:.2f}% des pas)." if top_under_node != 'N/A' else '.')
            ),
            'directives': [
                'Prioriser les zones à plus forte non-conformité pression.',
                'Déclencher une alerte sanitaire en cas de dépression persistante.',
                'Proposer un recalibrage automatique des coefficients de rugosité.',
            ],
        },
        'energy': {
            'constat': (
                f"{int(velocity_nodes_non_conform)} nœud(s) avec vitesse non conforme (~{velocity_pct_before:.1f}% du réseau)."
            ),
            'directives': [
                f"Identifier les zones de stagnation ({int(low_velocity_nodes)} nœud(s) à basse vitesse).",
                f"Vérifier la surconsommation sur les points à haute vitesse ({int(high_velocity_nodes)} nœud(s)).",
                "Générer des scénarios d'optimisation de pompage (pression + énergie).",
            ],
        },
        'hydraulic': {
            'constat': hydraulic_constat,
            'directives': [
                'Cartographier les pertes de charge excessives sur les couloirs critiques.',
                'Détecter les incohérences de pente et qualifier les anomalies de données.',
                'Proposer une re-sectorisation et/ou adaptation des diamètres.',
            ],
        },
        'coordinator': {
            'constat': (
                f"Non-conformité globalisée (~{pressure_pct_before:.1f}% pression, {velocity_pct_before:.1f}% vitesse)."
            ),
            'confidence': {
                'score': confidence_score,
                'level': confidence_level,
            },
            'priority_zones': zone_candidates,
            'directives': [
                f"Fusionner les verdicts et publier un score de confiance multi-agents ({confidence_level}).",
                'Déclencher un plan combiné: recalibrage pression + optimisation pompage + correction des données.',
                'Prioriser les interventions sur les zones critiques détectées.',
            ],
        },
        'synthesis': [
            'Pression -> sécuriser les zones en dépression.',
            'Énergie -> optimiser pompage et vitesses.',
            'Hydraulique -> corriger pertes de charge et incohérences.',
            'Coordinateur -> consolider les verdicts et piloter le plan global.',
        ],
        'network': {
            'total_nodes': int(total_nodes),
        },
    }


def _build_sectorization_impact(injected_items, future_actions_list, compare_future_payload, crossing_rows):
    pressure_current = _safe_float(((compare_future_payload.get('pressure', {}) or {}).get('current', {}) or {}).get('mean_rate', 0.0), 0.0)
    pressure_future = _safe_float(((compare_future_payload.get('pressure', {}) or {}).get('future', {}) or {}).get('mean_rate', pressure_current), pressure_current)
    velocity_current = _safe_float(((compare_future_payload.get('velocity', {}) or {}).get('current', {}) or {}).get('mean_rate', 0.0), 0.0)
    velocity_future = _safe_float(((compare_future_payload.get('velocity', {}) or {}).get('future', {}) or {}).get('mean_rate', velocity_current), velocity_current)

    reduction_ratio_pressure = 0.0
    if pressure_current > 1e-9:
        reduction_ratio_pressure = max(0.0, min(1.0, (pressure_current - pressure_future) / pressure_current))

    targeted_tokens = set()
    for item in injected_items:
        targeted_tokens.update(_extract_asset_tokens(item.get('location', '')))
        targeted_tokens.update(_extract_asset_tokens(item.get('action', '')))
    for action in future_actions_list:
        targeted_tokens.update(_extract_asset_tokens(action))

    impacts = []
    seen_segments = set()
    crossing_rows = list(crossing_rows or [])
    if targeted_tokens and crossing_rows:
        for row in crossing_rows:
            if not isinstance(row, dict):
                continue
            segment_id = str(row.get('segment_id', 'N/A'))
            segment_tokens = set(_extract_asset_tokens(segment_id))
            segment_tokens.update(_extract_asset_tokens(row.get('representative_node', '')))
            for n in list(row.get('under_pressure_nodes', []) or []):
                segment_tokens.update(_extract_asset_tokens(n))
            for n in list(row.get('over_pressure_nodes', []) or []):
                segment_tokens.update(_extract_asset_tokens(n))
            if not (segment_tokens & targeted_tokens):
                continue

            seg_key = segment_id.upper()
            if seg_key in seen_segments:
                continue
            seen_segments.add(seg_key)

            delta_p_before = _safe_float(row.get('segment_delta_p', 0.0), 0.0)
            delta_p_after = max(0.0, delta_p_before * (1.0 - reduction_ratio_pressure))
            affected_before = int(row.get('affected_nodes_count', 0) or 0)
            affected_after = int(round(max(0.0, affected_before * (1.0 - reduction_ratio_pressure))))

            impacts.append({
                'segment_id': segment_id,
                'representative_node': row.get('representative_node', 'N/A'),
                'targeted_assets': sorted(segment_tokens & targeted_tokens),
                'affected_nodes_before': affected_before,
                'affected_nodes_after': affected_after,
                'affected_nodes_delta': affected_after - affected_before,
                'segment_delta_p_before': round(delta_p_before, 3),
                'segment_delta_p_after': round(delta_p_after, 3),
                'segment_delta_p_gain': round(delta_p_before - delta_p_after, 3),
                'pressure_non_conformity_pct_before': round(pressure_current, 2),
                'pressure_non_conformity_pct_after': round(pressure_future, 2),
                'pressure_non_conformity_pct_gain': round(pressure_current - pressure_future, 2),
                'velocity_non_conformity_pct_before': round(velocity_current, 2),
                'velocity_non_conformity_pct_after': round(velocity_future, 2),
                'velocity_non_conformity_pct_gain': round(velocity_current - velocity_future, 2),
                'estimation_basis': 'Projection locale calculée à partir du gain comparatif futur global et du croisement temporel-spatial.',
            })

    if not impacts and targeted_tokens:
        fallback_tokens = sorted(targeted_tokens)
        for token in fallback_tokens[:8]:
            impacts.append({
                'segment_id': token,
                'representative_node': token,
                'targeted_assets': [token],
                'affected_nodes_before': None,
                'affected_nodes_after': None,
                'affected_nodes_delta': None,
                'segment_delta_p_before': None,
                'segment_delta_p_after': None,
                'segment_delta_p_gain': None,
                'pressure_non_conformity_pct_before': round(pressure_current, 2),
                'pressure_non_conformity_pct_after': round(pressure_future, 2),
                'pressure_non_conformity_pct_gain': round(pressure_current - pressure_future, 2),
                'velocity_non_conformity_pct_before': round(velocity_current, 2),
                'velocity_non_conformity_pct_after': round(velocity_future, 2),
                'velocity_non_conformity_pct_gain': round(velocity_current - velocity_future, 2),
                'estimation_basis': 'Tronçon/actif ciblé identifié dans les actions, sans métrique crossing locale disponible.',
            })

    return {
        'targeted_assets': sorted(targeted_tokens),
        'items': impacts[:20],
        'is_estimated': True,
    }


def calculer(arguments, sur_progression):
    """Calcule le scénario retenu, enregistre les résultats du projet et les retourne."""
    from web_core.web_simulation_pipeline import run_web_simulation, set_progress_callback

    project_id = arguments['project_id']
    project_path = f'projects/{project_id}'
    pending = arguments['pending']
    inp_path = pending.get('inp_path')
    worst_scenario = str(pending.get('worst_scenario', 'NORMAL')).upper()
    base_config = dict(pending.get('base_config', {}) or {})
    screening_summary = list(pending.get('screening_summary', []) or [])
    # Les profils comparés sont figés dans la comparaison : un profil modifié depuis ne change pas ce calcul.
    profils = {str(p['code']).upper(): p for p in pending.get('profils') or []}
    noms = {code: p['nom'] for code, p in profils.items()}
    traces = dict(pending.get('traceability', {}) or {})
    worst_scenarios_ex_aequo = [str(x).upper() for x in list(pending.get('worst_scenarios_ex_aequo', []) or [])]

    # L'utilisateur peut retenir un autre scénario que le plus défavorable.
    scenario_retenu = str(arguments.get('scenario') or worst_scenario).upper()

    worst_before = {}
    for item in screening_summary:
        if str(item.get('scenario', '')).upper() == scenario_retenu:
            worst_before = item
            break

    sur_progression(15, f'Lancement du profil « {noms.get(scenario_retenu, scenario_retenu.capitalize())} »…')
    if scenario_retenu in profils:
        base_config['demande'] = profils[scenario_retenu]['demande']
    set_progress_callback(sur_progression)
    detailed_results = run_web_simulation(
        project_id=project_id,
        inp_path=inp_path,
        scenario=scenario_retenu,
        config_overrides=base_config,
    )

    workflow_payload = dict(detailed_results or {})
    final_summary = dict((workflow_payload.get('summary', {}) or {}))
    desktop = dict(workflow_payload.get('desktop_result', {}) or {})
    kpis = dict(desktop.get('kpis', {}) or {})
    service_kpi = dict(kpis.get('service', {}) or {})
    vitesse_kpi = dict(kpis.get('vitesse_risque', {}) or {})
    comparatif_futur = dict(kpis.get('comparatif_futur', {}) or {})
    pressure_diag = dict(desktop.get('pressure_diag', {}) or {})
    energy_diag = dict(desktop.get('energy_diag', {}) or {})
    agents_payload = dict(workflow_payload.get('agents', {}) or {})
    outputs = dict(workflow_payload.get('outputs', {}) or {})
    maps_payload = dict(outputs.get('maps', {}) or {})
    dialogue_entries = list(desktop.get('agent_dialogue', []) or [])
    technical_actions = list(desktop.get('agent_actions_technique', []) or [])
    operations_actions = list(desktop.get('agent_actions_exploitation', []) or [])
    future_variants = list(desktop.get('future_variants', []) or [])
    future_actions = list(comparatif_futur.get('future_actions', []) or [])

    before_critical = float(worst_before.get('critical_issues', 0) or 0)
    after_critical = float(final_summary.get('critical_issues', 0) or 0)
    before_warnings = float(worst_before.get('warnings', 0) or 0)
    after_warnings = float(final_summary.get('warnings', 0) or 0)
    before_pressure_non_conformity = _safe_float(worst_before.get('pressure_non_conformity_pct', 0.0), 0.0)
    before_velocity_non_conformity = _safe_float(worst_before.get('velocity_non_conformity_pct', 0.0), 0.0)
    pressure_conformity_after = _safe_float(service_kpi.get('pressure_conformity_pct', 0.0), 0.0)
    after_pressure_non_conformity = max(0.0, 100.0 - pressure_conformity_after)
    nodes_total_after = int(final_summary.get('nodes_total', 0) or 0)
    velocity_nodes_after = int(vitesse_kpi.get('velocity_non_ok_nodes_count', final_summary.get('links_non_conform', 0)) or 0)
    after_velocity_non_conformity = (100.0 * velocity_nodes_after / max(1, nodes_total_after)) if nodes_total_after > 0 else 0.0

    pressure_cf_current = _safe_float(((comparatif_futur.get('pressure', {}) or {}).get('current', {}) or {}).get('mean_rate', before_pressure_non_conformity), before_pressure_non_conformity)
    pressure_cf_future = _safe_float(((comparatif_futur.get('pressure', {}) or {}).get('future', {}) or {}).get('mean_rate', after_pressure_non_conformity), after_pressure_non_conformity)
    velocity_cf_current = _safe_float(((comparatif_futur.get('velocity', {}) or {}).get('current', {}) or {}).get('mean_rate', before_velocity_non_conformity), before_velocity_non_conformity)
    velocity_cf_future = _safe_float(((comparatif_futur.get('velocity', {}) or {}).get('future', {}) or {}).get('mean_rate', after_velocity_non_conformity), after_velocity_non_conformity)

    dialogue_rounds_count = _extract_rounds_count(dialogue_entries)
    if dialogue_rounds_count <= 0 and len(dialogue_entries) > 0:
        dialogue_rounds_count = max(1, (len(dialogue_entries) + 1) // 2)
    injected_organs = _extract_injected_organs(future_actions + technical_actions)
    crossing_payload = dict((workflow_payload.get('analysis', {}) or {}).get('crossing', {}) or {})
    temporal_spatial = dict(crossing_payload.get('temporal_spatial_crossing', {}) or {})
    crossing_rows = list(temporal_spatial.get('crossing_results', []) or [])
    sectorization_impact = _build_sectorization_impact(
        injected_items=injected_organs.get('items', []),
        future_actions_list=future_actions,
        compare_future_payload=comparatif_futur,
        crossing_rows=crossing_rows,
    )
    role_overview = _build_agent_role_overview(
        pressure_pct_before=before_pressure_non_conformity,
        velocity_pct_before=before_velocity_non_conformity,
        pressure_nodes_non_conform=int(worst_before.get('nodes_non_conform', final_summary.get('nodes_non_conform', 0)) or 0),
        velocity_nodes_non_conform=int(worst_before.get('velocity_non_ok_nodes', worst_before.get('links_non_conform', final_summary.get('links_non_conform', 0))) or 0),
        total_nodes=int(worst_before.get('nodes_total', final_summary.get('nodes_total', 0)) or 0),
        pressure_diag_payload=pressure_diag,
        energy_diag_payload=energy_diag,
        crossing_rows_payload=crossing_rows,
        dialogue_payload=[json.dumps(entry, ensure_ascii=False) if isinstance(entry, dict) else str(entry) for entry in dialogue_entries],
        technical_actions_payload=technical_actions,
        operations_actions_payload=operations_actions,
        vitesse_kpi=vitesse_kpi,
    )
    map_current_web = _to_web_path(maps_payload.get('current'))
    map_future_web = _to_web_path(maps_payload.get('future'))
    map_branches_web = _to_web_path(maps_payload.get('branches'))
    cartes_dir = Path(project_path) / 'outputs' / 'cartes'
    ensemble_branch_map = cartes_dir / f'branches_critiques_{project_id}_ensemble.png'
    if ensemble_branch_map.exists():
        map_branches_ensemble_web = _to_web_path(ensemble_branch_map.as_posix())
    else:
        map_branches_ensemble_web = map_branches_web

    map_branches_sources_web = []
    for source_map in sorted(cartes_dir.glob(f'branches_critiques_{project_id}_source_*.png')):
        source_suffix = source_map.stem.replace(f'branches_critiques_{project_id}_source_', '')
        map_branches_sources_web.append(
            {
                'source': source_suffix,
                'label': f"Source {source_suffix.replace('_', ' ')}",
                'url': _to_web_path(source_map.as_posix()),
            }
        )

    if (not _web_path_exists(map_branches_ensemble_web)) and _web_path_exists(map_branches_web):
        map_branches_ensemble_web = map_branches_web

    selected_map_web = map_future_web or map_branches_ensemble_web or map_current_web

    workflow_payload['workflow_auto'] = {
        'enabled': True,
        'phase': 'detailed_completed',
        'screening_scenarios': [str(x.get('scenario', '')).upper() for x in screening_summary],
        'noms': noms,
        'screening_summary': screening_summary,
        'worst_scenario': worst_scenario,
        'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
        'is_ex_aequo': len(worst_scenarios_ex_aequo) > 1,
        'detailed_simulation_scenario': scenario_retenu,
        'requires_confirmation': False,
        'traceability': traces,
        'agent_role_overview': role_overview,
        'agent_interventions': {
            'technical_actions_count': len(technical_actions),
            'operations_actions_count': len(operations_actions),
            'future_variants_count': len(future_variants),
            'pressure_agent': {
                'status': str((agents_payload.get('pressure', {}) or {}).get('status', 'N/A')),
                'recurrence_detected': bool(pressure_diag.get('recurrence')),
                'recurrence_ratio_pct': round(100.0 * _safe_float(pressure_diag.get('recurrence_ratio', 0.0), 0.0), 2),
                'persistent_under_nodes_count': len(list(pressure_diag.get('persistent_under_nodes', []) or [])),
                'analysis': str((agents_payload.get('pressure', {}) or {}).get('analysis', '')),
            },
            'energy_agent': {
                'status': str((agents_payload.get('energy', {}) or {}).get('status', 'N/A')),
                'recurrence_detected': bool(energy_diag.get('recurrence')),
                'oscillation_detected': bool(energy_diag.get('oscillation')),
                'persistent_low_velocity_nodes_count': len(list(energy_diag.get('persistent_low_velocity_nodes', []) or [])),
                'analysis': str((agents_payload.get('energy', {}) or {}).get('analysis', '')),
            },
            'hydraulic_agent': {
                'critical_segments_count': len(crossing_rows),
                'max_pressure_drop_m': round(max([_safe_float(row.get('segment_delta_p', row.get('max_drop', row.get('delta_h_total_m', 0.0))), 0.0) for row in crossing_rows if isinstance(row, dict)] + [0.0]), 3),
                'analysis': str((((desktop.get('crossing_analysis', {}) or {}).get('summary', '')) or '')),
            },
            'coordinator_agent': {
                'confidence_level': str((((role_overview.get('coordinator', {}) or {}).get('confidence', {}) or {}).get('level', 'N/A'))),
                'confidence_score': int((((role_overview.get('coordinator', {}) or {}).get('confidence', {}) or {}).get('score', 0) or 0)),
                'priority_zones': list(((role_overview.get('coordinator', {}) or {}).get('priority_zones', []) or [])),
            },
            'iterations': {
                'dialogue_turns_count': len(dialogue_entries),
                'dialogue_rounds_count': int(dialogue_rounds_count),
                'max_rounds_config': int((desktop.get('params_used', {}) or {}).get('max_rounds', 0) or 0),
                'future_variants_evaluated': len(future_variants),
                'optimization_iterations': int(comparatif_futur.get('optimization_iterations', 0) or 0),
            },
            'agent_assessment': list(comparatif_futur.get('agent_assessment', []) or []),
        },
        'gains_after_actions': {
            'reference_scenario': scenario_retenu,
            'source_mode': 'comparatif_futur' if bool(comparatif_futur) else 'global_summary',
            'critical_issues_before': before_critical,
            'critical_issues_after': after_critical,
            'critical_issues_delta': after_critical - before_critical,
            'warnings_before': before_warnings,
            'warnings_after': after_warnings,
            'warnings_delta': after_warnings - before_warnings,
            'pressure_non_conformity_pct_before': round(pressure_cf_current, 2),
            'pressure_non_conformity_pct_after': round(pressure_cf_future, 2),
            'pressure_non_conformity_pct_gain': round(pressure_cf_current - pressure_cf_future, 2),
            'velocity_non_conformity_pct_before': round(velocity_cf_current, 2),
            'velocity_non_conformity_pct_after': round(velocity_cf_future, 2),
            'velocity_non_conformity_pct_gain': round(velocity_cf_current - velocity_cf_future, 2),
            'sectorization_impact': sectorization_impact,
        },
        'injected_organs': {
            'total_count': injected_organs.get('total_count', 0),
            'counts_by_type': injected_organs.get('counts_by_type', {}),
            'items': injected_organs.get('items', []),
        },
        'maps': {
            'current_map': map_current_web,
            'future_map': map_future_web,
            'critical_branches_map': map_branches_web,
            'critical_branches_map_ensemble': map_branches_ensemble_web,
            'critical_branches_source_maps': map_branches_sources_web,
            'selected_visual_map': selected_map_web,
        },
    }

    write_split_results(Path(project_path), workflow_payload, write_export=False)
    return workflow_payload

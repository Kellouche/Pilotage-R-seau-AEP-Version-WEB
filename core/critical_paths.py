#!/usr/bin/env python3
"""
Module d'analyse des chemins critiques pour les réseaux AEP.
Extrait de app.py pour la fragmentation du module.

Fournit :
- find_critical_paths() : calcule les chemins critiques depuis les réservoirs
- build_critical_paths_geo() : construit les données géographiques des chemins
"""

import json
import os
from collections import defaultdict, deque

from core.inp_parser import load_network
from core.results_manager import load_results, ResultsNotFoundError


def find_critical_paths(project_id):
    """Calcule les chemins critiques depuis les réservoirs vers les nœuds feuilles.

    Utilise l'analyse decision_intelligence du results.json si disponible,
    puis reconstruit les chemins via BFS sur la liste d'adjacence.

    Args:
        project_id: Identifiant du projet.

    Returns:
        list: Liste de dicts chemin critique (max 5), triés par score décroissant.
    """
    project_path = f'projects/{project_id}'
    try:
        from pathlib import Path
        results = load_results(Path(project_path), load_export=False)
    except ResultsNotFoundError:
        return []

    decision_intel = results.get('decision_intelligence', {})
    critical_analysis = decision_intel.get('critical_paths_analysis', {})

    if not critical_analysis:
        return []

    nodes, links, adj = load_network(project_id)
    if not nodes:
        return []

    # Grouper par conduite goulot (pipe_id)
    bottlenecks = {}
    for leaf, data in critical_analysis.items():
        source = data.get('source', 'Unknown')
        total_head_loss = data.get('total_head_loss_m', 0)
        segments = data.get('segments', [])

        worst_seg = None
        max_score = 0
        for seg in segments:
            score = seg.get('bottleneck_score', 0)
            if score > max_score:
                max_score = score
                worst_seg = seg

        if not worst_seg or max_score <= 0:
            continue

        pipe_id = worst_seg.get('pipe_id', 'Unknown')

        # Garder seulement le pire chemin par conduite goulot
        if pipe_id not in bottlenecks or total_head_loss > bottlenecks[pipe_id]['total_head_loss']:
            node_path = []
            link_path = []
            if source in adj and leaf in adj:
                visited = {source: None}
                queue = deque([source])
                found = False
                while queue:
                    cur = queue.popleft()
                    if cur == leaf:
                        found = True
                        break
                    for neigh, link_id in adj[cur]:
                        if neigh not in visited:
                            visited[neigh] = (cur, link_id)
                            queue.append(neigh)
                if found:
                    node_path = []
                    link_path = []
                    cur = leaf
                    while cur is not None:
                        node_path.append(cur)
                        prev = visited[cur]
                        if prev is None:
                            break
                        prev_node, link_id = prev
                        link_path.append(link_id)
                        cur = prev_node
                    node_path.reverse()
                    link_path.reverse()

            bottlenecks[pipe_id] = {
                'source': source,
                'leaf': leaf,
                'nodes': node_path,
                'links': link_path,
                'source_count': 1,
                'bottleneck_score': max_score,
                'bottleneck_pipe': pipe_id,
                'total_head_loss': total_head_loss
            }

    # Convertir en liste et trier par score décroissant
    paths = list(bottlenecks.values())
    paths.sort(key=lambda p: p.get('bottleneck_score', 0), reverse=True)

    # Grouper par source et garder max 5 par source (déjà triés par score)
    paths_by_source = defaultdict(list)
    for p in paths:
        src = p.get('source', 'Unknown')
        if len(paths_by_source[src]) < 5:
            paths_by_source[src].append(p)
    
    # Conserver le tri global par score décroissant
    final_paths = []
    for p in paths:
        src = p.get('source', 'Unknown')
        if p in paths_by_source[src]:
            final_paths.append(p)
    
    paths = final_paths

    # Déterminer le nombre de sources pour chaque chemin
    if paths:
        reservoirs = [n['id'] for n in nodes if n['type'] == 'reservoir']
        leaf_to_sources = defaultdict(set)

        for src in reservoirs:
            visited = {src}
            queue = deque([src])
            while queue:
                cur = queue.popleft()
                for neigh, _ in adj[cur]:
                    if neigh not in visited:
                        visited.add(neigh)
                        queue.append(neigh)

            for p in paths:
                if p['leaf'] in visited:
                    leaf_to_sources[p['leaf']].add(src)

        for p in paths:
            p['source_count'] = len(leaf_to_sources.get(p['leaf'], {p['source']}))

    return paths


def get_path_color(source_count):
    """Retourne la couleur associée au nombre de sources d'un chemin critique.

    Args:
        source_count: Nombre de sources alimentant le nœud feuille.

    Returns:
        str: Code couleur hexadécimal.
    """
    if source_count == 1:
        return '#ff0000'  # rouge - critique
    elif source_count == 2:
        return '#ffa500'  # orange - modéré
    else:
        return '#008000'  # vert - résilient


def build_critical_paths_geo(project_id):
    """Construit les données géographiques des chemins critiques pour la carte.

    Args:
        project_id: Identifiant du projet.

    Returns:
        list: Liste de dicts avec id, source_count, color, nodes, links.
    """
    paths = find_critical_paths(project_id)
    nodes, _, _ = load_network(project_id)
    node_coords = {n['id']: {'x': n['x'], 'y': n['y']} for n in nodes} if nodes else {}

    data = []
    for idx, p in enumerate(paths):
        color = get_path_color(p['source_count'])
        path_nodes = [
            {'id': nid, 'x': node_coords.get(nid, {}).get('x', 0), 'y': node_coords.get(nid, {}).get('y', 0)}
            for nid in p['nodes']
        ]
        data.append({
            'id': idx,
            'source_count': p['source_count'],
            'color': color,
            'nodes': path_nodes,
            'links': p['links']
        })
    return data


def build_critical_paths_list(project_id):
    """Construit la liste de sélection des chemins critiques pour dropdown.

    Args:
        project_id: Identifiant du projet.

    Returns:
        list: Liste de dicts avec id, source, leaf, label, path.
    """
    paths = find_critical_paths(project_id)
    items = []
    for p in paths:
        desc = f"Chemin de {p['source']} vers {p['leaf']} (sources: {p['source_count']}, longueur: {len(p['nodes'])} noeuds)"
        items.append({
            'id': p['leaf'],
            'source': p['source'],
            'leaf': p['leaf'],
            'label': desc,
            'path': p
        })
    return items

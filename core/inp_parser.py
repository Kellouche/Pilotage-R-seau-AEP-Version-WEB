#!/usr/bin/env python3
"""
Module de parsing des fichiers INP EPANET.
Extrait de app.py pour la fragmentation du module.

Fournit :
- parse_inp_file() : parse un fichier INP et retourne nodes, links, coordinates
- normalize_coordinates() : normalise les coordonnées pour l'affichage canvas
- find_inp_file() : trouve le fichier INP principal dans un projet
"""

import os
import re
from collections import defaultdict


def find_inp_file(project_id):
    """Trouve le fichier INP principal d'un projet.

    Returns:
        str or None: Chemin vers le fichier INP, ou None si non trouvé.
    """
    data_dir = f'projects/{project_id}/data'
    if not os.path.exists(data_dir):
        return None
    tous = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
    inp_files = [f for f in tous if 'temp' not in f and 'future' not in f]
    if not inp_files:
        # Le nom du modèle contient lui-même « future » ou « temp » (projet créé à partir d'une variante) : seuls les
        # fichiers que le calcul en a tirés sont écartés, « <modèle>_temp.inp » et « <modèle>_future_<variante>.inp ».
        noms = [f[:-4] for f in tous]
        inp_files = sorted((f'{x}.inp' for x in noms if not x.endswith('_temp')
                            and not any(x.startswith(f'{autre}_future_') for autre in noms if autre != x)), key=len)
    if not inp_files:
        return None
    return f'{data_dir}/{inp_files[0]}'


def noeuds_sans_abonne(inp_path) -> list:
    """Jonctions sans demande dans le modèle ; vide si aucune n'en a (toutes sont alors jugées, comme par les agents)."""
    jonctions = [n for n in parse_inp_file(str(inp_path))[0] if n['type'] == 'junction']
    return [n['id'] for n in jonctions if not n['desservi']] if any(n['desservi'] for n in jonctions) else []


def completer_roles(sim: dict, inp_path) -> dict:
    """Instantané avec ses sources (réservoirs, bâches) et ses points sans abonné.

    Un calcul enregistré avant l'ajout de ces listes ne les contient pas : elles sont lues dans son modèle.
    """
    complet = dict(sim or {})
    lisible = bool(inp_path) and os.path.exists(str(inp_path))
    if complet.get('source_node_ids') is None:
        noeuds = parse_inp_file(str(inp_path))[0] if lisible else []
        complet['source_node_ids'] = [n['id'] for n in noeuds if n['type'] != 'junction']
    if complet.get('sans_abonne_ids') is None:
        complet['sans_abonne_ids'] = noeuds_sans_abonne(inp_path) if lisible else []
    return complet


def _non_nul(mot) -> bool:
    """Vrai pour une demande lue non nulle ; faux pour un mot absent ou un commentaire."""
    try:
        return float(mot) != 0
    except ValueError:
        return False


# Matériaux reconnus dans la description d'une conduite (texte après « ; ») ; aucun autre indice n'est interprété.
MATERIAUX = tuple((re.compile(motif, re.IGNORECASE), nom) for motif, nom in (
    (r"\b(pehd|hdpe|poly[ée]thyl[èe]ne|pe ?(80|100))\b", "PEHD"), (r"\b(u?pvc|pvc-?[uo])\b", "PVC"),
    (r"fonte ductile|ductile iron", "Fonte ductile"), (r"fonte|cast iron", "Fonte"), (r"\b(acier|steel)\b", "Acier"),
    (r"amiante|asbestos", "Amiante-ciment"), (r"\b(b[ée]ton|concrete)\b", "Béton"), (r"plasti(que|c)\b", "Plastique"),
))


def _materiau(description):
    """Matériau nommé dans la description d'une conduite ; chaîne vide s'il n'y est pas."""
    return next((nom for motif, nom in MATERIAUX if motif.search(description)), "")


def parse_inp_file(inp_path):
    """Parse un fichier INP EPANET et retourne les éléments du réseau, en unités métriques (m, mm).

    Args:
        inp_path: Chemin vers le fichier INP.

    Returns:
        tuple: (nodes, links, coordinates)
            - nodes: liste de dicts {id, type, x, y, ...} ; `desservi` pour une jonction qui a une demande
            - links: liste de dicts {id, from, to, type} ; `ferme` pour une conduite fermée dans le modèle ;
              `rugosite` (coefficient, ou mm pour Darcy-Weisbach) et `materiau` si la description de la conduite le nomme
            - coordinates: dict {node_id: {x, y}}
    """
    nodes = []
    links = []
    coordinates = {}
    longueur, diametre = (0.3048, 25.4) if unites_modele(inp_path)[1] else (1.0, 1.0)   # pieds, pouces
    rugosite = 0.3048 if longueur != 1.0 and formule_perte(inp_path) == 'D-W' else 1.0   # millièmes de pied vers mm
    demandes, fermes = {}, set()   # [DEMANDS] remplace la demande de [JUNCTIONS] ; [STATUS] peut fermer une conduite

    with open(inp_path, 'r', encoding='utf-8') as f:
        section = None
        for line in f:
            line = line.strip()
            if not line or line.startswith(';'):
                continue

            if line.startswith('[') and line.endswith(']'):
                section = line[1:-1]
                continue

            if section == 'JUNCTIONS':
                parts = line.split()
                if len(parts) >= 2:
                    node_id = parts[0]
                    elevation = float(parts[1]) * longueur
                    nodes.append({
                        'id': node_id,
                        'elevation': elevation,
                        'x': 0,
                        'y': 0,
                        'type': 'junction',
                        'desservi': len(parts) > 2 and _non_nul(parts[2])
                    })

            elif section == 'RESERVOIRS':
                parts = line.split()
                if len(parts) >= 2:
                    node_id = parts[0]
                    head = float(parts[1]) * longueur
                    nodes.append({
                        'id': node_id,
                        'head': head,
                        'x': 0,
                        'y': 0,
                        'type': 'reservoir'
                    })

            elif section == 'TANKS':
                parts = line.split()
                if len(parts) >= 2:
                    nodes.append({
                        'id': parts[0],
                        'elevation': float(parts[1]) * longueur,
                        'x': 0,
                        'y': 0,
                        'type': 'tank'
                    })

            elif section == 'PIPES':
                parts = line.split()
                if len(parts) >= 3:
                    link_id = parts[0]
                    from_node = parts[1]
                    to_node = parts[2]
                    lien = {
                        'id': link_id,
                        'from': from_node,
                        'to': to_node,
                        'type': 'pipe'
                    }
                    try:
                        lien['length'] = float(parts[3]) * longueur
                        lien['diameter'] = float(parts[4]) * diametre
                        lien['rugosite'] = round(float(parts[5]) * rugosite, 6)
                    except (IndexError, ValueError):
                        pass
                    materiau = _materiau(line.partition(';')[2])
                    if materiau:
                        lien['materiau'] = materiau
                    if 'CLOSED' in (mot.upper() for mot in line.split(';', 1)[0].split()[6:]):
                        fermes.add(link_id)
                    links.append(lien)

            elif section == 'PUMPS':
                parts = line.split()
                if len(parts) >= 3:
                    link_id = parts[0]
                    from_node = parts[1]
                    to_node = parts[2]
                    links.append({
                        'id': link_id,
                        'from': from_node,
                        'to': to_node,
                        'type': 'pump'
                    })

            elif section == 'VALVES':
                parts = line.split()
                if len(parts) >= 3:
                    links.append({
                        'id': parts[0],
                        'from': parts[1],
                        'to': parts[2],
                        'type': 'valve'
                    })

            elif section == 'DEMANDS':
                parts = line.split()
                if len(parts) >= 2:
                    demandes[parts[0]] = demandes.get(parts[0], False) or _non_nul(parts[1])

            elif section == 'STATUS':
                parts = line.split()
                if len(parts) >= 2:
                    (fermes.add if parts[1].upper() == 'CLOSED' else fermes.discard)(parts[0])

            elif section == 'COORDINATES':
                parts = line.split()
                if len(parts) >= 3:
                    node_id = parts[0]
                    x = float(parts[1])
                    y = float(parts[2])
                    coordinates[node_id] = {'x': x, 'y': y}

    # Après lecture complète : [COORDINATES] peut précéder les sections de nœuds.
    for node in nodes:
        point = coordinates.get(node['id'])
        if point:
            node['x'], node['y'] = point['x'], point['y']
        if node['type'] == 'junction' and node['id'] in demandes:
            node['desservi'] = demandes[node['id']]
    for lien in links:
        if lien['type'] == 'pipe' and lien['id'] in fermes:
            lien['ferme'] = True

    return nodes, links, coordinates


def normalize_coordinates(nodes, coordinates, canvas_width=1200, canvas_height=500, padding=50):
    """Normalise les coordonnées des nœuds pour l'affichage canvas.

    Si des coordonnées existent, les normalise dans les bornes du canvas.
    Sinon, génère un layout automatique.

    Args:
        nodes: Liste de dicts nœuds (modifiée en place).
        coordinates: Dict des coordonnées brutes (peut être vide).
        canvas_width: Largeur du canvas cible.
        canvas_height: Hauteur du canvas cible.
        padding: Marge autour du réseau.

    Returns:
        None (modifie nodes en place).
    """
    if not coordinates:
        # Auto layout
        reservoirs = [n for n in nodes if n['type'] in ('reservoir', 'tank')]
        junctions = [n for n in nodes if n['type'] == 'junction']
        for index, node in enumerate(reservoirs):
            node['x'] = 50
            node['y'] = 100 + index * 200
        for index, node in enumerate(junctions):
            row = index // 15
            col = index % 15
            node['x'] = 200 + col * 40
            node['y'] = 50 + row * 40
    else:
        # Normaliser les coordonnées existantes
        all_x = [n['x'] for n in nodes if n['x'] > 0]
        all_y = [n['y'] for n in nodes if n['y'] > 0]
        if all_x and all_y:
            min_x, max_x = min(all_x), max(all_x)
            min_y, max_y = min(all_y), max(all_y)
            range_x = max_x - min_x if max_x != min_x else 1
            range_y = max_y - min_y if max_y != min_y else 1
            scale_x = (canvas_width - 2 * padding) / range_x
            scale_y = (canvas_height - 2 * padding) / range_y
            scale = min(scale_x, scale_y)
            for node in nodes:
                if node['x'] > 0 and node['y'] > 0:
                    node['x'] = padding + (node['x'] - min_x) * scale
                    node['y'] = padding + (node['y'] - min_y) * scale


def build_adjacency(links):
    """Construit la liste d'adjacence non-directionnelle à partir des liens.

    Args:
        links: Liste de dicts liens avec clés 'from', 'to', 'id'.

    Returns:
        defaultdict(list): Adjacency {node_id: [(neighbor_id, link_id), ...]}
    """
    adj = defaultdict(list)
    for link in links:
        adj[link['from']].append((link['to'], link['id']))
        adj[link['to']].append((link['from'], link['id']))
    return adj


def load_network(project_id):
    """Charge un réseau depuis le fichier INP d'un projet.

    Fonction de compatibilité conservée depuis app.py.
    Retourne nodes, links et liste d'adjacence avec coordonnées normalisées.

    Args:
        project_id: Identifiant du projet.

    Returns:
        tuple: (nodes, links, adj)
    """
    inp_path = find_inp_file(project_id)
    if not inp_path:
        return [], [], defaultdict(list)

    nodes, links, coordinates = parse_inp_file(inp_path)
    normalize_coordinates(nodes, coordinates)
    adj = build_adjacency(links)
    return nodes, links, adj


def get_network_stats(nodes, links):
    """Calcule les statistiques du réseau.

    Args:
        nodes: Liste de nœuds.
        links: Liste de liens.

    Returns:
        dict: Statistiques {total_nodes, junctions, reservoirs, tanks, pipes, pumps, valves}
    """
    return {
        'total_nodes': len(nodes),
        'junctions': len([n for n in nodes if n['type'] == 'junction']),
        'reservoirs': len([n for n in nodes if n['type'] == 'reservoir']),
        'tanks': len([n for n in nodes if n['type'] == 'tank']),
        'pipes': len([lien for lien in links if lien['type'] == 'pipe']),
        'pumps': len([lien for lien in links if lien['type'] == 'pump']),
        'valves': len([lien for lien in links if lien['type'] == 'valve'])
    }

# Écrit par HydroPilot dans une copie de modèle calculée avec un pas affiné (ADR 0013) : EPANET calcule
# tous les pas, seuls les instants espacés de cette durée (en secondes) sont gardés.
MARQUE_RESTITUTION = ';HP_RESTITUTION_S'

UNITES_US = {"CFS", "GPM", "MGD", "IMGD", "AFD"}


def formule_perte(inp_path):
    """Formule de perte de charge du modèle : « H-W » (défaut d'EPANET), « D-W » ou « C-M »."""
    try:
        with open(inp_path, 'r', encoding='utf-8', errors='ignore') as f:
            trouve = re.search(r"^\s*headloss\s+([hdc]-[wm])", f.read(), re.IGNORECASE | re.MULTILINE)
    except OSError:
        return ""
    return trouve.group(1).upper() if trouve else "H-W"


def unites_modele(inp_path):
    """Unité de débit lue dans [OPTIONS] et indicateur d'unités américaines (pieds, psi).

    Renvoie (unité telle qu'écrite, est_us). Sans unité écrite, EPANET prend le GPM.
    """
    unite = ""
    try:
        with open(inp_path, 'r', encoding='utf-8', errors='ignore') as f:
            section = None
            for line in f:
                ligne = line.strip()
                if not ligne or ligne.startswith(';'):
                    continue
                if ligne.startswith('[') and ligne.endswith(']'):
                    section = ligne[1:-1].upper()
                    continue
                if section == 'OPTIONS':
                    mots = ligne.split()
                    if len(mots) >= 2 and mots[0].upper() == 'UNITS':
                        unite = mots[1].upper()
                        break
    except OSError:
        return "", False
    unite = unite or 'GPM'
    return unite, unite in UNITES_US

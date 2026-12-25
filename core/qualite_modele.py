"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Qualité du modèle .inp, outil descriptif : diamètres, longueurs, rugosités et matériaux des conduites
        répartis par classe (nombre, part, linéaire), et contrôles de cohérence des unités ([OPTIONS] contre
        valeurs saisies et longueurs sur le plan). Aucun seuil de diamètre n'est imposé et rien n'est corrigé :
        les constats donnent les faits, l'utilisateur juge. Lecture seule, aucun calcul hydraulique ici.
"""

import math
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from core.donnees_terrain import nombre
from core.inp_parser import unites_modele

PIED_M, POUCE_MM = 0.3048, 25.4
CLASSES_MAX = 7            # au-delà, les couleurs de la carte ne se distinguent plus
VALEURS_REGROUPEES = 40    # jusque-là (diamètres d'un catalogue), les valeurs voisines sont regroupées telles quelles
PART_CONSTAT = 0.8         # part du réseau qui doit partager l'anomalie pour qu'elle soit signalée
MESURES_PLAN_MIN = 5       # conduites droites comparables au plan, en dessous rien n'est conclu

# Diamètres nominaux en pouces qui n'existent pas en DN métrique (20 et 32, communs aux deux, sont exclus).
POUCES_SEULS = {3, 4, 6, 8, 10, 12, 14, 16, 18, 24, 30, 36, 42, 48}
# Diamètres nominaux métriques, trop grands ou inusités en pouces (un tunnel de 204 pouces existe, un tuyau de 110 non).
DN_SEULS = {50, 63, 75, 80, 90, 100, 110, 125, 140, 150, 160, 200, 225, 250, 280, 300, 315, 350, 400, 450, 500, 600}

# Les coefficients de chaque formule n'ont pas le même ordre de grandeur (manuel d'EPANET, tableau des rugosités) :
# Hazen-Williams, un nombre voisin de 100 ; Darcy-Weisbach, une hauteur en mm ou en millièmes de pied ; Manning, ~0,01.
FORMULES = {
    'H-W': {'nom': 'Hazen-Williams', 'grandeur': 'coefficient C', 'bas': 20, 'haut': 200},
    'D-W': {'nom': 'Darcy-Weisbach', 'grandeur': 'rugosité absolue', 'bas': 0, 'haut': 20},
    'C-M': {'nom': 'Chezy-Manning', 'grandeur': 'coefficient n', 'bas': 0.005, 'haut': 0.1},
}

# EPANET n'a pas de champ « matériau » : il n'est lu que s'il est écrit en étiquette [TAGS] ou en description.
MATERIAUX = (
    ('PEHD', r'PEHD|HDPE|PE ?80|PE ?100|POLYETHYLENE'),
    ('PVC', r'PVC|U ?PVC|PVC ?[UO]'),
    ('PRV', r'PRV|GRP'),
    ('Fonte', r'FONTE|FD|FG|DUCTILE( IRON)?|CAST IRON|DI|CI'),
    ('Acier', r'ACIER|STEEL|GALVA(NISE)?'),
    ('Amiante-ciment', r'AMIANTE([ -]CIMENT)?|ASBESTOS([ -]CEMENT)?|AC'),
    ('Béton', r'BETON|CONCRETE|BPA'),
    ('Cuivre', r'CUIVRE|COPPER'),
    ('Plomb', r'PLOMB|LEAD'),
)
_MOTIFS = [(nom, re.compile(rf'(?<![A-Z0-9])(?:{motif})(?![A-Z])')) for nom, motif in MATERIAUX]


def materiau(texte: str) -> Optional[str]:
    """Matériau reconnu dans une étiquette ou une description ; None si rien n'est écrit clairement."""
    brut = unicodedata.normalize('NFD', texte or '').encode('ascii', 'ignore').decode().upper().replace('_', ' ')
    trouves = {nom for nom, motif in _MOTIFS if motif.search(brut)}
    return trouves.pop() if len(trouves) == 1 else None


def fr(valeur: float, decimales: int = 3) -> str:
    """Nombre à la française, sans zéro inutile."""
    texte = f'{valeur:,.{decimales}f}'
    if '.' in texte:
        texte = texte.rstrip('0').rstrip('.')
    return texte.replace(',', '\u202f').replace('.', ',')


def lire_modele(inp_path) -> dict[str, Any]:
    """Conduites telles qu'écrites dans le fichier, coordonnées, sommets, formule de perte de charge."""
    sections, courante, conduites, etiquettes = {}, None, [], {}
    for ligne in Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines():
        texte, _, commentaire = ligne.partition(';')
        mots = texte.split()
        if not mots:
            continue
        if mots[0].startswith('['):
            courante = mots[0].strip('[]').upper()
            continue
        if courante == 'PIPES' and len(mots) >= 6:
            conduites.append({
                'id': mots[0], 'de': mots[1], 'a': mots[2], 'longueur': nombre(mots[3]), 'diametre': nombre(mots[4]),
                'rugosite': nombre(mots[5]), 'description': commentaire.strip(),
            })
        elif courante == 'TAGS' and len(mots) >= 3 and mots[0].upper() == 'LINK':
            etiquettes[mots[1]] = ' '.join(mots[2:])
        elif courante in ('COORDINATES', 'VERTICES') and len(mots) >= 3:
            x, y = nombre(mots[1]), nombre(mots[2])
            if x is not None and y is not None:
                sections.setdefault(courante, {}).setdefault(mots[0], []).append((x, y))
        elif courante == 'OPTIONS' and len(mots) >= 2 and mots[0].upper() == 'HEADLOSS':
            sections['HEADLOSS'] = mots[1].upper()
    for c in conduites:
        c['materiau'] = materiau(etiquettes.get(c['id'], '')) or materiau(c['description'])
    return {
        'conduites': conduites,
        'points': {cle: v[-1] for cle, v in sections.get('COORDINATES', {}).items()},
        'sommets': sections.get('VERTICES', {}),
        'formule': sections.get('HEADLOSS', 'H-W'),   # Hazen-Williams par défaut, comme EPANET
    }


def _arrondi(valeur: float) -> float:
    """Borne ronde la plus proche : 1 ; 1,5 ; 2 ; 3 ; 4 ; 5 ; 6 ; 8 ou 10 fois une puissance de dix."""
    if valeur <= 0:
        return 0.0
    p = 10 ** math.floor(math.log10(valeur))
    return min((k * p for k in (1, 1.5, 2, 3, 4, 5, 6, 8, 10)), key=lambda b: abs(b - valeur))


def _regrouper(connues: list[float], distinctes: list[float]) -> list[list[float]]:
    """Réunit les valeurs voisines les moins fréquentes jusqu'à CLASSES_MAX groupes."""
    effectifs = Counter(round(v, 6) for v in connues)
    groupes = [[v] for v in distinctes]
    poids = [effectifs[v] for v in distinctes]
    while len(groupes) > CLASSES_MAX:
        i = min(range(len(groupes) - 1), key=lambda k: poids[k] + poids[k + 1])
        groupes[i:i + 2] = [groupes[i] + groupes[i + 1]]
        poids[i:i + 2] = [poids[i] + poids[i + 1]]
    return groupes


def classer(valeurs: list[Optional[float]], unite: str = '') -> tuple[list[dict[str, Any]], list[Optional[int]]]:
    """Classes tirées des valeurs du modèle, sans jugement : une par valeur s'il y en a peu, des groupes de
    valeurs voisines pour un catalogue, sinon des bornes rondes.

    Renvoie (classes, rang de la classe de chaque valeur) ; None pour une valeur illisible.
    """
    connues = sorted(v for v in valeurs if v is not None)
    if not connues:
        return [], [None] * len(valeurs)
    suffixe = f' {unite}' if unite else ''
    distinctes = sorted({round(v, 6) for v in connues})
    if len(distinctes) <= CLASSES_MAX:
        rangs = {v: i for i, v in enumerate(distinctes)}
        return ([{'libelle': fr(v) + suffixe} for v in distinctes],
                [None if v is None else rangs[round(v, 6)] for v in valeurs])
    if len(distinctes) <= VALEURS_REGROUPEES:
        groupes = _regrouper(connues, distinctes)
        rangs = {v: i for i, g in enumerate(groupes) for v in g}
        return ([{'libelle': fr(g[0]) + (f' à {fr(g[-1])}' if len(g) > 1 else '') + suffixe} for g in groupes],
                [None if v is None else rangs[round(v, 6)] for v in valeurs])
    quantiles = [connues[int(len(connues) * i / CLASSES_MAX)] for i in range(1, CLASSES_MAX)]
    bornes = sorted({b for b in map(_arrondi, quantiles) if connues[0] < b <= connues[-1]})
    # Borne basse comprise, borne haute exclue.
    rangs = [None if v is None else sum(v >= b for b in bornes) for v in valeurs]
    limites = [None, *bornes, None]
    classes, conserves = [], {}
    for i in range(len(bornes) + 1):
        if i not in rangs:
            continue
        bas, haut = limites[i], limites[i + 1]
        if bas is None and haut is None:
            libelle = f'{fr(connues[0])} à {fr(connues[-1])}{suffixe}'
        elif bas is None:
            libelle = f'moins de {fr(haut)}{suffixe}'
        elif haut is None:
            libelle = f'{fr(bas)}{suffixe} et plus'
        else:
            libelle = f'{fr(bas)} à moins de {fr(haut)}{suffixe}'
        conserves[i] = len(classes)
        classes.append({'libelle': libelle})
    return classes, [None if r is None else conserves[r] for r in rangs]


def _theme(cle: str, titre: str, conduites: list[dict], valeurs: list, unite: str, absent: str) -> dict[str, Any]:
    """Un thème de la page : ses classes (nombre, part, linéaire) et la classe de chaque conduite."""
    if cle == 'materiau':
        noms = sorted({v for v in valeurs if v})
        classes, rangs = [{'libelle': n} for n in noms], [noms.index(v) if v else None for v in valeurs]
        etendue = None
    else:
        classes, rangs = classer(valeurs, unite)
        connues = [v for v in valeurs if v is not None]
        etendue = {'min': min(connues), 'mediane': statistics.median(connues), 'max': max(connues),
                   'distinctes': len({round(v, 6) for v in connues})} if connues else None
    if None in rangs:
        classes.append({'libelle': absent, 'absent': True})
        rangs = [len(classes) - 1 if r is None else r for r in rangs]
    total = sum(c['longueur_m'] or 0 for c in conduites)
    for i, classe in enumerate(classes):
        membres = [c for c, r in zip(conduites, rangs) if r == i]
        lineaire = sum(c['longueur_m'] or 0 for c in membres)
        classe.update(nombre=len(membres), part=len(membres) / len(conduites), lineaire_m=lineaire,
                      part_lineaire=lineaire / total if total else None)
    return {'cle': cle, 'titre': titre, 'unite': unite, 'etendue': etendue, 'classes': classes, 'rangs': rangs}


def rapport_plan(modele: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Médiane du rapport longueur écrite / longueur tracée sur le plan (sommets compris), dans les unités du fichier."""
    rapports = []
    for c in modele['conduites']:
        a, b = modele['points'].get(c['de']), modele['points'].get(c['a'])
        if not a or not b or not c['longueur'] or c['longueur'] <= 0:
            continue
        trace = [a, *modele['sommets'].get(c['id'], []), b]
        distance = sum(math.dist(p, q) for p, q in zip(trace, trace[1:]))
        if distance > 0:
            rapports.append(c['longueur'] / distance)
    if len(rapports) < MESURES_PLAN_MIN:
        return None
    mediane = statistics.median(rapports)
    proches = sum(0.9 * mediane <= r <= 1.1 * mediane for r in rapports)
    return {'mediane': mediane, 'mesures': len(rapports), 'part_proche': proches / len(rapports)}


def _constat(code: str, niveau: str, titre: str, texte: str) -> dict[str, str]:
    return {'code': code, 'niveau': niveau, 'titre': titre, 'texte': texte}


def constats(modele: dict[str, Any], unite: str, us: bool, plan: Optional[dict[str, Any]]) -> list[dict[str, str]]:
    """Faits relevés dans le fichier : « verifier » quand deux informations se contredisent, « info » sinon."""
    conduites, liste = modele['conduites'], []
    n = len(conduites)
    nom_longueur, nom_diametre = ('pieds', 'pouces') if us else ('mètres', 'millimètres')

    for cle, nom in (('longueur', 'longueur'), ('diametre', 'diamètre'), ('rugosite', 'rugosité')):
        fautives = [c['id'] for c in conduites if c[cle] is None or c[cle] <= 0]
        if fautives:
            exemples = ', '.join(fautives[:5]) + ('…' if len(fautives) > 5 else '')
            liste.append(_constat(f'{cle}_nulle', 'verifier', f'{nom.capitalize()} {"nul" if cle == "diametre" else "nulle"} ou illisible',
                                  f'{fr(len(fautives))} conduite{"s" if len(fautives) > 1 else ""} sur {fr(n)} : {exemples}.'))

    # Longueurs contre plan : un facteur 3,28 trahit des pieds et des mètres mêlés.
    if plan and plan['part_proche'] >= PART_CONSTAT:
        m = plan['mediane']
        fait = (f'Les longueurs écrites valent {fr(m, 2)} fois les longueurs tracées sur le plan '
                f'(médiane de {fr(plan["mesures"])} conduites). ')
        if not us and abs(m * PIED_M - 1) < 0.1:
            liste.append(_constat('longueurs_pieds', 'verifier', 'Longueurs peut-être en pieds',
                                  fait + f'Avec l\'unité {unite}, EPANET les lit en mètres, alors que ce rapport est celui de pieds '
                                         'sur un plan en mètres.'))
        elif us and abs(m / PIED_M - 1) < 0.1:
            liste.append(_constat('longueurs_metres', 'verifier', 'Longueurs peut-être en mètres',
                                  fait + f'Avec l\'unité {unite}, EPANET les lit en pieds, alors que ce rapport est celui de mètres '
                                         'sur un plan en pieds.'))

    diametres = [c['diametre'] for c in conduites if c['diametre'] and c['diametre'] > 0]
    if diametres:
        etendue = f'de {fr(min(diametres))} à {fr(max(diametres))}'
        if not us and max(diametres) <= 5:
            liste.append(_constat('diametres_metres', 'verifier', 'Diamètres peut-être en mètres',
                                  f'Les diamètres vont {etendue} ; avec l\'unité {unite}, EPANET les lit en millimètres.'))
        elif not us and sum(d in POUCES_SEULS for d in diametres) >= PART_CONSTAT * len(diametres):
            liste.append(_constat('diametres_pouces', 'verifier', 'Diamètres peut-être en pouces',
                                  f'Les diamètres vont {etendue} et correspondent à des tailles courantes en pouces ; '
                                  f'avec l\'unité {unite}, EPANET les lit en millimètres.'))
        elif us and sum(d in DN_SEULS for d in diametres) >= PART_CONSTAT * len(diametres):
            mediane = statistics.median(diametres)
            liste.append(_constat('diametres_millimetres', 'verifier', 'Diamètres peut-être en millimètres',
                                  f'Le diamètre médian est {fr(mediane)} ; avec l\'unité {unite}, EPANET le lit en pouces, '
                                  f'soit {fr(mediane * POUCE_MM / 1000, 2)} m.'))

    rugosites = [c['rugosite'] for c in conduites if c['rugosite'] and c['rugosite'] > 0]
    formule = FORMULES.get(modele['formule'])
    if rugosites and formule:
        mediane = statistics.median(rugosites)
        if not formule['bas'] <= mediane <= formule['haut']:
            liste.append(_constat('rugosite_formule', 'verifier', 'Rugosité peu compatible avec la formule choisie',
                                  f'La formule est {formule["nom"]}, qui attend un ordre de grandeur différent ({formule["grandeur"]}) ; '
                                  f'la valeur médiane écrite est {fr(mediane, 4)}.'))
        if n > 1 and len(rugosites) == n and len({round(r, 6) for r in rugosites}) == 1:
            liste.append(_constat('rugosite_unique', 'info', 'Une seule rugosité pour tout le réseau',
                                  f'Les {fr(n)} conduites ont la même valeur, {fr(rugosites[0], 4)} : '
                                  'elle ne distingue ni le matériau ni l\'âge des conduites.'))

    sans_materiau = sum(c['materiau'] is None for c in conduites)
    if sans_materiau:
        portee = 'aucune conduite' if sans_materiau == n else f'{fr(n - sans_materiau)} conduites sur {fr(n)}'
        verbe = "n'est renseigné pour" if sans_materiau == n else "n'est renseigné que pour"
        liste.append(_constat('materiau_absent', 'info', 'Matériau non renseigné dans le modèle',
                              f'Le matériau {verbe} {portee}. EPANET n\'a pas de champ pour le matériau : il est lu dans '
                              'l\'étiquette ou la description de la conduite.'))

    if not any(c['niveau'] == 'verifier' for c in liste):
        fait = (f'Avec l\'unité {unite}, EPANET lit les longueurs en {nom_longueur} et les diamètres en {nom_diametre}. '
                'Les valeurs écrites ne contredisent pas ces unités')
        a_l_echelle = plan and plan['part_proche'] >= PART_CONSTAT and abs(plan['mediane'] - 1) < 0.1
        reste = (', et les longueurs correspondent à celles du plan.' if a_l_echelle else
                 '. Le plan n\'est pas à l\'échelle des longueurs : il ne permet pas de les contrôler.')
        liste.insert(0, _constat('unites_coherentes', 'ok', 'Aucune contradiction d\'unités relevée', fait + reste))
    return liste


def analyser(inp_path) -> dict[str, Any]:
    """Description complète du modèle pour la page « Qualité du modèle », en mètres et millimètres."""
    modele = lire_modele(inp_path)
    unite, us = unites_modele(inp_path)
    longueur, diametre = (PIED_M, POUCE_MM) if us else (1.0, 1.0)
    conduites = modele['conduites']
    for c in conduites:
        c['longueur_m'] = None if c['longueur'] is None else c['longueur'] * longueur
        c['diametre_mm'] = None if c['diametre'] is None else c['diametre'] * diametre
    plan = rapport_plan(modele)
    # Darcy-Weisbach : mm, ou millièmes de pied dans un modèle américain ; sans unité pour les deux autres formules.
    unite_rugosite = ('10⁻³ pi' if us else 'mm') if modele['formule'] == 'D-W' else ''
    themes = []
    if conduites:
        illisible = 'Valeur illisible'
        themes = [
            _theme('diametre', 'Diamètres', conduites, [c['diametre_mm'] for c in conduites], 'mm', illisible),
            _theme('longueur', 'Longueurs', conduites, [c['longueur_m'] for c in conduites], 'm', illisible),
            _theme('rugosite', 'Rugosités', conduites, [c['rugosite'] for c in conduites], unite_rugosite, illisible),
            _theme('materiau', 'Matériaux', conduites, [c['materiau'] for c in conduites], '',
                   'Non renseigné dans le modèle'),
        ]
    return {
        'unite_debit': unite, 'unites_us': us,
        'formule': (FORMULES.get(modele['formule']) or {}).get('nom', modele['formule']),
        'nombre': len(conduites), 'lineaire_m': sum(c['longueur_m'] or 0 for c in conduites),
        'plan': plan, 'themes': themes,
        'conduites': [{'id': c['id'], 'longueur_m': c['longueur_m'], 'diametre_mm': c['diametre_mm'],
                       'rugosite': c['rugosite'], 'materiau': c['materiau']} for c in conduites],
        'constats': constats(modele, unite, us, plan) if conduites else [],
    }

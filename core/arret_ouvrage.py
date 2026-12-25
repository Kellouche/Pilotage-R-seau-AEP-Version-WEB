"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Arrêt d'ouvrages : ce qui peut être arrêté dans un réseau, puis comparaison sans et avec l'arrêt
        (ADR 0028). Le modèle est celui de la simulation normale (données terrain et profil compris) et n'est
        jamais modifié. Un « point » est une jonction qui a une demande ; il est « sans eau » quand il reçoit au
        plus 1 % de sa demande pendant une heure.
"""

import base64
import time

import numpy as np

from core.arret_epanet import ArretImpossible, ReseauArretable
from core.calage_terrain import ModeleTerrain
from core.donnees_terrain import sections_inp
from core.inp_parser import parse_inp_file, unites_modele
from core.limites_pression import parametres_pda
from core.modele_inp import pas_du_modele
from core.qualite_modele import PIED_M, lire_modele, rapport_plan

TYPES = ('travaux', 'entretien', 'panne', 'source', 'etude')
GENRES = {'pipe': 'conduite', 'pump': 'pompe', 'valve': 'vanne', 'reservoir': 'source', 'tank': 'reservoir'}
OUVRAGES_MAX = 50
DUREE_MAX_H = 24
SUITES_H = 24                 # heures observées après la remise en service quand le réseau a des réservoirs
PART_SANS_EAU = 0.01
BAISSE_SENSIBLE_M = 0.1
DEBIT_NUL_M3H = 0.05
DUREES_PANNE_H = (1, 2, 3, 4, 6, 8, 12, 16, 20, 24)
PART_PLAN_A_L_ECHELLE = 0.8   # part des conduites dont la longueur suit le plan : en dessous, aucune échelle affichée
BUDGET_S = 70                 # temps de calcul admis pour une demande
CRENEAUX_AUTO_S = 10          # au-delà, le meilleur créneau n'est cherché que sur demande
CRENEAUX_LOT_S = 40           # une recherche demandée avance par lots de cette durée : aucune requête ne reste sans réponse


def cle(genre, identifiant) -> str:
    """Un nœud et une conduite peuvent porter le même nom dans EPANET : le genre les distingue."""
    return f'{genre}:{identifiant}'


def _pilotes(inp_path) -> set:
    """Liens dont une commande, une règle ou une courbe de marche du modèle change l'état."""
    sections = sections_inp(inp_path)
    pilotes = {m[1] for m in sections.get('CONTROLS', []) if len(m) > 1}
    pilotes |= {m[2] for m in sections.get('RULES', []) if len(m) > 2 and m[0].upper() in ('THEN', 'ELSE', 'AND')}
    return pilotes | {m[0] for m in sections.get('PUMPS', []) if any(x.upper() == 'PATTERN' for x in m[3:])}


def _fermes(inp_path, liens) -> set:
    """Liens fermés dans le modèle et que rien n'ouvre pendant le calcul."""
    fermes = {li['id'] for li in liens if li.get('ferme')}
    autres = {li['id'] for li in liens if li['type'] != 'pipe'}
    for mots in sections_inp(inp_path).get('STATUS', []):
        if len(mots) > 1 and mots[0] in autres:
            (fermes.add if mots[1].upper() == 'CLOSED' else fermes.discard)(mots[0])
    return fermes - _pilotes(inp_path)


def _plan(inp_path) -> tuple[dict, float | None]:
    """(sommets des conduites, mètres par unité du plan) ; None si le plan n'est pas à l'échelle."""
    modele = lire_modele(inp_path)
    rapport = rapport_plan(modele)
    if not rapport or rapport['part_proche'] < PART_PLAN_A_L_ECHELLE:
        return modele['sommets'], None
    return modele['sommets'], rapport['mediane'] * (PIED_M if unites_modele(inp_path)[1] else 1)


def inventaire(inp_path) -> dict:
    """Plan du réseau et ouvrages qui peuvent être arrêtés, avec les conduites que ferme chaque arrêt."""
    noeuds, liens, coordonnees = parse_inp_file(inp_path)
    fermes = _fermes(inp_path, liens)
    sommets, metres = _plan(inp_path)
    voisins = {}
    for li in liens:
        for bout in {li['from'], li['to']}:
            voisins.setdefault(bout, []).append(li['id'])
    ouvrages = []
    for n in noeuds:
        if n['type'] in GENRES and voisins.get(n['id']):
            siens = voisins[n['id']]
            ouvrages.append({'cle': cle(GENRES[n['type']], n['id']), 'genre': GENRES[n['type']], 'id': n['id'], 'liens': siens,
                             'arrete': all(li in fermes for li in siens)})
    for li in liens:
        genre = GENRES[li['type']]
        ouvrages.append({'cle': cle(genre, li['id']), 'genre': genre, 'id': li['id'], 'liens': [li['id']], 'arrete': li['id'] in fermes,
                         'de': li['from'], 'a': li['to'],
                         **{c: round(li[lu], 1) for c, lu in (('diametre', 'diameter'), ('longueur', 'length')) if lu in li}})
    return {
        'ouvrages': ouvrages,
        'noeuds': {n: [p['x'], p['y']] for n, p in coordonnees.items()},
        'liens': [[li['id'], li['from'], li['to'], int(li['id'] in fermes), sommets.get(li['id'], [])] for li in liens],
        'metres_par_unite': metres,
        'reserves': sum(n['type'] == 'tank' for n in noeuds),
        'vannes': sum(li['type'] == 'valve' for li in liens),
    }


def choisir(inp_path, type_arret, cles) -> list:
    """Ouvrages demandés, contrôlés ; ArretImpossible avec un message clair si l'un d'eux ne convient pas."""
    if type_arret not in TYPES:
        raise ArretImpossible('Choisissez un type d\'arrêt.')
    cles = list(dict.fromkeys(str(c) for c in cles))
    if not cles:
        raise ArretImpossible('Choisissez au moins un ouvrage.')
    if len(cles) > OUVRAGES_MAX:
        raise ArretImpossible(f'Choisissez au plus {OUVRAGES_MAX} ouvrages à la fois.')
    connus = {o['cle']: o for o in inventaire(inp_path)['ouvrages']}
    for c in cles:
        if c not in connus:
            raise ArretImpossible(f'{c.split(":", 1)[-1]} n\'existe pas dans ce réseau.')
        if connus[c]['arrete']:
            raise ArretImpossible(f'{connus[c]["id"]} est déjà à l\'arrêt dans le modèle.')
        if type_arret == 'source' and connus[c]['genre'] not in ('source', 'reservoir'):
            raise ArretImpossible('« Source indisponible » ne concerne que les sources et les réservoirs.')
    return [connus[c] for c in cles]


def _au_centimetre(pression):
    """Arrondi vers le bas : une pression affichée au seuil ne passe jamais pour conforme si elle est dessous."""
    return np.floor((pression + 1e-5) * 100) / 100


def analyser(sans, avec, a, f, seuil) -> dict:
    """Effet de l'arrêt sur les heures de calcul [a, f[ : totaux, effet sur chaque point et heures touchées."""
    # Sous 0 m, le point ne reçoit plus d'eau : une pression négative d'EPANET n'est plus qu'un artifice de calcul.
    p0, p1 = (np.maximum(_au_centimetre(x.pression[a:f]), 0) for x in (sans, avec))
    d, f0, f1 = sans.demande[a:f], sans.fourni[a:f], avec.fourni[a:f]
    sec0, sec1 = (d > 0) & (f0 <= PART_SANS_EAU * d), (d > 0) & (f1 <= PART_SANS_EAU * d)
    bas0, bas1 = sec0 | (p0 < seuil), sec1 | (p1 < seuil)
    prive, passe = sec1 & ~sec0, bas1 & ~bas0 & ~sec1
    baisse = bas1 & bas0 & ~sec1 & (p0 - p1 > BAISSE_SENSIBLE_M)
    # Un point déjà bas ou sans eau à une heure de la période est mal desservi dans le cas normal : l'arrêt ne peut que l'aggraver.
    par_heure, deja = np.select([prive, passe, baisse], [1, 2, 3], 0), bas0.any(0)
    effet = np.select([prive.any(0), par_heure.any(0) & ~deja, par_heure.any(0)], [1, 2, 3], 0)
    perdu = (f0 - f1).sum(0)

    def plus_basse(p, exclus):
        libres = np.flatnonzero(~exclus)
        if not len(libres):
            return None
        h, i = np.unravel_index(np.argmin(p[:, libres]), (len(p), len(libres)))
        return {'pression': float(p[h, libres[i]]), 'point': int(libres[i]), 'heure': int(h)}

    manque = (f0 - f1).sum(1)
    return {
        'effet': effet, 'perdu_par_point': perdu, 'heures': (par_heure > 0).sum(0), 'par_heure': par_heure,
        'p0': p0, 'p1': p1, 'sec0': sec0, 'sec1': sec1, 'bas0': bas0, 'bas1': bas1, 'pire_heure': int(np.argmax(manque)),
        'totaux': {
            'demande': float(d.sum()), 'sans': float(f0.sum()), 'avec': float(f1.sum()), 'perdu': float(perdu.sum()),
            'sec': int((effet == 1).sum()), 'passe': int((effet == 2).sum()), 'aggrave': int((effet == 3).sum()),
            'sec_sans': int(sec0.any(0).sum()), 'sec_avec': int(sec1.any(0).sum()),
            'bas_sans': int(bas0.any(0).sum()), 'bas_avec': int(bas1.any(0).sum()),
            'remonte': int((bas0.any(0) & ~bas1.any(0)).sum()),
            'encore': int(prive[-1].sum()),   # points encore privés d'eau à la dernière heure observée
            'min_sans': plus_basse(p0, sec0.any(0)), 'min_avec': plus_basse(p1, sec1.any(0)),
        },
    }


def _heures(heures, a, f, depart) -> list:
    return sorted({(h + depart) % 24 for h in heures if a <= h < f})


def _resume(bilan) -> dict:
    return {c: bilan['totaux'][c] for c in ('sec', 'passe', 'perdu')}


def _grille(valeurs, genre) -> str:
    """Une ligne par heure, une colonne par point, en petits entiers : dix fois plus court que du texte."""
    return base64.b64encode(np.ascontiguousarray(valeurs).astype(genre).tobytes()).decode('ascii')


def _details(reseau, bilan, sans, avec, a, f, vue) -> dict:
    """Ce que montrent les cartes, le tableau des points et les courbes horaires."""
    t, points = bilan['totaux'], reseau.points
    for c in ('min_sans', 'min_avec'):
        if t[c]:
            t[c]['point'] = points[t[c]['point']]
    touches = np.flatnonzero(bilan['effet'])
    ordre = sorted(touches, key=lambda i: (bilan['effet'][i], -bilan['perdu_par_point'][i], points[i]))
    limite = lambda p: np.clip(np.floor(p * 10 + 1e-6), -32000, 32000)   # noqa: E731
    d = sans.demande[a:f]
    part = lambda fourni: np.where(d > 0, fourni / np.where(d > 0, d, 1), 0) * 10000   # noqa: E731
    return {
        'points': points, 'pire_heure': bilan['pire_heure'],
        'touches': [{'point': int(i), 'effet': int(bilan['effet'][i]), 'heures': int(bilan['heures'][i]),
                     'min_sans': float(bilan['p0'][:, i].min()), 'min_avec': float(bilan['p1'][:, i].min()),
                     'sec': bool(bilan['sec1'][:, i].any()), 'perdu': round(float(bilan['perdu_par_point'][i]), 3)} for i in ordre],
        'grilles': {
            'pression_sans': _grille(limite(bilan['p0']), '<i2'), 'pression_avec': _grille(limite(bilan['p1']), '<i2'),
            'etat_sans': _grille(np.where(bilan['sec0'], 2, bilan['bas0']), 'u1'),
            'etat_avec': _grille(np.where(bilan['sec1'], 2, bilan['bas1']), 'u1'),
            'effet': _grille(bilan['par_heure'], 'u1'),
            'demande': _grille(d, '<f4'), 'part_sans': _grille(np.clip(part(sans.fourni[a:f]), 0, 65535), '<u2'),
            'part_avec': _grille(np.clip(part(avec.fourni[a:f]), 0, 65535), '<u2'),
        },
        'par_heure': [{'sans': round(float(s), 3), 'avec': round(float(v), 3)}
                      for s, v in zip(sans.fourni[:vue].sum(1), avec.fourni.sum(1), strict=True)],
    }


def _periode(debut, duree, depart, reserves) -> tuple[int, int, int]:
    """(début, remise en service, fin observée) en heures de calcul. « debut » est une heure d'horloge."""
    a = (debut - depart) % 24
    return a, a + duree, a + duree + (SUITES_H if reserves else 0)


class Comparaison:
    """Un calcul sans arrêt, puis autant d'arrêts que nécessaire sur le même réseau ouvert."""

    def __init__(self, reseau, seuil, depart, duree):
        self.r, self.seuil, self.depart, self.duree = reseau, seuil, depart, duree
        self.normal = None

    def preparer(self, heures):
        """Simulation normale (mode du modèle), puis calcul sans arrêt en demande dépendante de la pression."""
        debut = time.perf_counter()
        self.normal = self.r.calculer(24)
        desservis = self.normal.demande.max(0) > 1e-6
        if not desservis.any():
            raise ArretImpossible('Aucune jonction de ce modèle n\'a de demande : il n\'y a rien à comparer.')
        bas_normal = (_au_centimetre(self.normal.pression[:, desservis]) < self.seuil).sum(1)
        self.temps_heure = (time.perf_counter() - debut) / 24
        self.r.demande_selon_pression()
        self.r.garder(desservis)
        self.sans = self.r.calculer(heures)
        h = int(np.argmax(bas_normal))
        ici = int((_au_centimetre(self.sans.pression[h]) < self.seuil).sum())
        self.methode = {'heure': (h + self.depart) % 24, 'normale': int(bas_normal[h]), 'ici': ici}

    def horizon(self, debuts) -> int:
        """Dernière heure à calculer pour des arrêts commencés à ces heures d'horloge."""
        return max(_periode(h, self.duree, self.depart, self.r.a_reserve)[2] for h in debuts)

    def arreter(self, liens, debut, jusqu_a=None):
        a, b, f = _periode(debut, self.duree, self.depart, self.r.a_reserve)
        avec = self.r.calculer(max(f, jusqu_a or 0), liens, a, b)
        return a, b, f, avec, analyser(self.sans, avec, a, f, self.seuil)


def comparer(arguments) -> dict:
    """Tâche isolée (core.processus_epanet) : comparaison sans et avec l'arrêt, ou classement pour une étude."""
    seuil, debut, duree = float(arguments['seuil']), int(arguments['debut']), int(arguments['duree'])
    ouvrages = choisir(arguments['inp'], arguments['type'], arguments['ouvrages'])
    liens = list(dict.fromkeys(li for o in ouvrages for li in o['liens']))
    effectif = ModeleTerrain(arguments['inp'], arguments['donnees'])
    if arguments.get('pas_s'):   # pas déjà étudié et retenu par la simulation normale (ADR 0013)
        effectif.pas = {'modele_s': pas_du_modele(arguments['inp'])[0], 'pas_s': int(arguments['pas_s'])}
    with effectif as modele, ReseauArretable(modele.chemin, parametres_pda(modele.chemin, seuil), liens) as reseau:
        depart = int(round(float(reseau.wn.getTimeStartTime() or 0) / 3600)) % 24
        c = Comparaison(reseau, seuil, depart, duree)
        if arguments.get('heures'):
            c.preparer(c.horizon(arguments['heures']))
            return {'creneaux': _creneaux(c, liens, arguments['heures'], CRENEAUX_LOT_S)}
        a, b, f = _periode(debut, duree, depart, reseau.a_reserve)
        suites = f - b
        vue = max(24, f if suites else f + 3)   # la courbe montre aussi le retour au fonctionnement normal
        c.preparer(vue)
        commun = {'depart': depart, 'debut_calcul': a, 'debut': debut, 'duree': duree, 'suites': suites, 'seuil': seuil,
                  'nombre_points': len(reseau.points), 'methode': c.methode, 'coefficient': modele.coefficient,
                  'pda': parametres_pda(modele.chemin, seuil)}
        if arguments['type'] == 'etude':
            return {**commun, 'etude': _etude(c, ouvrages, debut)}
        chrono = time.perf_counter()
        a, b, f, avec, bilan = c.arreter(liens, debut, vue)
        s_par_heure = (time.perf_counter() - chrono) / max(f, vue)
        resultat = {
            **commun, 'totaux': bilan['totaux'], **_details(reseau, bilan, c.sans, avec, a, f, vue),
            'debit_des_ouvrages': {o['cle']: float(sum(c.sans.debit[li][a:b].sum() for li in o['liens']) / duree) for o in ouvrages},
            'desequilibre': _heures(c.sans.douteuses | avec.douteuses, a, f, depart),
            'manque_sans': _manque_par_jour(c.sans, f),
            'ecartees': _heures((c.sans.ecartees | avec.ecartees) - c.sans.douteuses - avec.douteuses, a, f, depart),
        }
        if arguments['type'] in ('panne', 'source'):
            resultat['durees'] = [{'duree': d, **_resume(analyser(c.sans, avec, a, a + d, seuil))}
                                  for d in sorted({x for x in DUREES_PANNE_H if x < duree} | {duree})]
        if arguments.get('creneaux'):
            resultat['creneaux'] = _creneaux_auto(c, liens, s_par_heure)
        return resultat


def _manque_par_jour(sans, f) -> dict | None:
    """Part de la demande non fournie sans aucun arrêt, le premier jour calculé puis le lendemain. Quand le lendemain est bien
    plus mauvais, le modèle se vide de lui-même : les effets comptés après la remise en service en dépendent."""
    if f <= 24:
        return None
    return {jour: max(0.0, 1 - float(sans.fourni[x].sum() / max(sans.demande[x].sum(), 1e-9)))
            for jour, x in (('premier', slice(0, 24)), ('lendemain', slice(24, f)))}


def _etude(c, ouvrages, debut) -> list:
    """Chaque ouvrage arrêté seul, du plus gênant au moins gênant."""
    lignes, depart = [], time.perf_counter()
    for n, o in enumerate(ouvrages):
        a, b, f, _, bilan = c.arreter(o['liens'], debut)
        t = bilan['totaux']
        lignes.append({'cle': o['cle'], **_resume(bilan), 'aggrave': t['aggrave'],
                       'debit': float(sum(c.sans.debit[li][a:b].sum() for li in o['liens']) / c.duree)})
        ecoule = time.perf_counter() - depart
        if n == 0 and ecoule * len(ouvrages) > BUDGET_S:
            possible = max(1, int(BUDGET_S / ecoule))
            raise ArretImpossible(f'Sur ce réseau, choisissez au plus {possible} ouvrage{"s" if possible > 1 else ""} par étude : '
                                  f'chaque arrêt demande environ {ecoule:.0f} s de calcul.')
    return sorted(lignes, key=lambda x: (-x['sec'], -round(x['perdu'], 3), -x['passe'], x['cle']))


def _creneaux(c, liens, heures, limite_s) -> list:
    """Le même arrêt commencé à chacune de ces heures d'horloge ; au moins une, puis autant que « limite_s » le permet."""
    depart, lignes = time.perf_counter(), []
    for h in heures:
        lignes.append({'debut': h, **_resume(c.arreter(liens, h)[4])})
        if time.perf_counter() - depart > limite_s:
            break
    return lignes


def _creneaux_auto(c, liens, s_par_heure) -> dict:
    """Les 24 heures de début si c'est rapide ; sinon la durée estimée, et l'utilisateur décide. L'estimation part du temps
    mesuré sur l'arrêt demandé et des heures à simuler : un arrêt tardif oblige à calculer toute la journée qui précède."""
    a_simuler = c.horizon(range(24)) + sum(c.horizon([h]) for h in range(24))
    duree = s_par_heure * a_simuler
    lots = int(np.ceil(duree / CRENEAUX_LOT_S))   # chacun refait le calcul sans arrêt
    estime = {'estime_s': round(duree + lots * s_par_heure * (24 + c.horizon(range(24))))}
    if duree > CRENEAUX_AUTO_S:
        return estime
    c.sans = c.r.calculer(c.horizon(range(24)))
    lignes = _creneaux(c, liens, range(24), 2 * CRENEAUX_AUTO_S)
    return {'tous': lignes} if len(lignes) == 24 else estime

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-25
Objet : Calage sur les données terrain (ADR 0010). Prépare l'unique modèle .inp du calcul (profil
        horaire, gros consommateurs, coefficient de calage, facteur de scénario) et compare les
        relevés au calcul EPANET avec les statistiques du rapport de calage d'EPANET. Par défaut,
        un relevé ne modifie jamais le calcul : le calage de la demande est un choix explicite.
        L'aperçu s'exécute dans un processus à part : la bibliothèque EPANET n'ouvre qu'un réseau par
        processus et se mélangerait avec une simulation en cours.
        Tolérances : guide CWMAG 2020, sections 5.2 (débits) et 5.4 (pressions).
"""

import hashlib
import json
import math
from pathlib import Path

from core.donnees_terrain import (
    DEBIT_CONDUITE,
    DEBIT_ENTRANT,
    PRESSION,
    dossier_terrain,
    inp_du_projet,
    lire,
    sections_inp,
    types_elements,
)
from core.modele_inp import (
    UNITES_PAR_LS,
    duree_du_modele,
    inp_avec_consommateurs,
    inp_avec_duree,
    inp_avec_facteur_demande,
    inp_avec_pas,
    inp_avec_pattern_horaire,
    options_inp,
)
from core.modification_debit import inp_avec_modification
from core.pas_de_calcul import RESTITUTION_S, etudier_pas

COEFFICIENT_MIN, COEFFICIENT_MAX = 0.1, 3.0
DELAI_APERCU_S = 90
# (écart maximal, part minimale des relevés) : m pour une pression, fraction pour un débit.
TOLERANCES = {PRESSION: ((1.0, 0.85), (2.0, 1.0)), 'debit': ((0.05, 0.85), (0.10, 0.95))}


class CalageImpossible(ValueError):
    """Le calage demandé n'a pas de sens physique ou manque de relevés."""


def simuler(inp_path) -> dict:
    """Un calcul EPANET : pressions (m), débits (l/s) et débit fourni par chaque source (l/s)."""
    from core.epanet_interface import calculer_series, charger_reseau
    from core.inp_parser import parse_inp_file
    modele = options_inp(sections_inp(inp_path))[3]
    wn = charger_reseau(str(inp_path))   # toujours en unités métriques
    try:
        par_ls = UNITES_PAR_LS[wn.getFlowUnits()]
        r, _ = calculer_series(wn, ['Pressure', 'Flow', 'Demand', 'Head', 'Velocity'])
        noeuds, liens = list(wn.getNodeNameID()), list(wn.getLinkNameID())
        reservoirs, cuves = list(wn.getNodeReservoirNameID() or []), list(wn.getNodeTankNameID() or [])
        cotes = [float(v) for v in wn.getNodeElevations()]
        depart = float(wn.getTimeStartTime() or 0) / 3600.0
        a_pompes = int(wn.getLinkPumpCount() or 0) > 0
        conduites = set(wn.getLinkPipeNameID() or [])
    finally:
        wn.unload()
    rang = {n: i for i, n in enumerate(noeuds)}
    sources = reservoirs + cuves
    return {
        'heures': [float(t) / 3600.0 for t in r.Time],
        'depart': depart,
        'pression': {n: [float(v) for v in r.Pressure[:, i]] for i, n in enumerate(noeuds)},
        'debit': {n: [float(v) / par_ls for v in r.Flow[:, i]] for i, n in enumerate(liens)},
        'vitesse': {n: [float(v) for v in r.Velocity[:, i]] for i, n in enumerate(liens) if n in conduites},
        'fermees': [x['id'] for x in parse_inp_file(str(inp_path))[1] if x.get('ferme')],
        'demande': {n: [float(v) / par_ls for v in r.Demand[:, i]] for i, n in enumerate(noeuds) if n not in sources},
        'fourni': {n: [-float(v) / par_ls for v in r.Demand[:, rang[n]]] for n in sources},
        'charge_max': None if a_pompes or not sources else max(
            float(v) for n in sources for v in r.Head[:, rang[n]]),
        'cotes': dict(zip(noeuds, cotes, strict=True)),
        'sources': sources,
        'modele_demande': modele,
    }


def valeur_a(serie, heures, h):
    """Valeur calculée à l'heure h, interpolée linéairement comme dans EPANET ; None hors calcul."""
    if not serie or h < heures[0] or h > heures[-1]:
        return None
    for i in range(1, len(heures)):
        if h <= heures[i]:
            ecart = heures[i] - heures[i - 1]
            part = (h - heures[i - 1]) / ecart if ecart else 0.0
            return serie[i - 1] + part * (serie[i] - serie[i - 1])
    return serie[-1]


def _heure(date_heure, depart) -> float:
    return (int(date_heure[11:13]) + int(date_heure[14:16]) / 60 + int(date_heure[17:19]) / 3600 - depart) % 24


def _ls(valeur) -> str:
    return f'{valeur:.1f}'.replace('.', ',')


def coefficient_calage(mesures, consommateurs, sim) -> float:
    """Coefficient appliqué à la demande hors gros consommateurs (bilan des débits, CWMAG 5.2)."""
    if sim['modele_demande'] not in ('DDA', ''):
        raise CalageImpossible('Le modèle utilise une demande dépendante de la pression : le calage par coefficient ne s\'applique pas.')
    par_source = {}
    for m in mesures:
        if m['grandeur'] == DEBIT_ENTRANT:
            par_source.setdefault(m['element'], {})[m['date_heure']] = m['valeur']
    manquantes = [s for s in sim['sources'] if s not in par_source]
    if manquantes:
        raise CalageImpossible('Débit entrant à relever à toutes les sources. Il manque : ' + ', '.join(manquantes) + '.')
    communes = sorted(set.intersection(*(set(v) for v in par_source.values()))) if par_source else []
    if not communes:
        heures = ' ; '.join(f"{s} à {', '.join(sorted({q[11:16] for q in par_source[s]})[:3])}" for s in sim['sources'])
        raise CalageImpossible(f'Les débits entrants doivent être relevés à la même date et à la même heure à toutes les sources. Heures saisies : {heures}.')
    mesure = calcul = impose = 0.0
    n = 0
    for quand in communes:
        h = _heure(quand, sim['depart'])
        if valeur_a(sim['heures'], sim['heures'], h) is None:
            continue
        gros = sum(valeur_a(sim['demande'][c['noeud']], sim['heures'], h) for c in consommateurs if c['noeud'] in sim['demande'])
        n, impose = n + 1, impose + gros
        mesure += sum(par_source[s][quand] for s in sim['sources']) - gros
        calcul += sum(valeur_a(v, sim['heures'], h) for v in sim['demande'].values()) - gros
    if calcul <= 0:
        raise CalageImpossible('Le modèle ne contient aucune demande à caler à ces heures.')
    if mesure <= 0:
        raise CalageImpossible('Le débit entrant relevé ne couvre pas les gros consommateurs.')
    coefficient = mesure / calcul
    if not COEFFICIENT_MIN <= coefficient <= COEFFICIENT_MAX:
        texte = f'{coefficient:.2f}'.replace('.', ',')
        bas, haut = ((impose + c * calcul) / n for c in (COEFFICIENT_MIN, COEFFICIENT_MAX))
        raise CalageImpossible(
            f'Débit relevé, toutes sources réunies : {_ls((mesure + impose) / n)} l/s ; demande du modèle aux mêmes heures : '
            f'{_ls((calcul + impose) / n)} l/s. Coefficient de {texte} : écart trop grand pour un calage, possible entre '
            f'{_ls(bas)} et {_ls(haut)} l/s. Vérifiez l\'unité (1 l/s = 3,6 m³/h) et les relevés.')
    return coefficient


def _statistiques(couples) -> dict:
    n = len(couples)
    moyenne_m, moyenne_c = sum(m for m, _ in couples) / n, sum(c for _, c in couples) / n
    return {'n': n, 'moyenne_mesuree': moyenne_m, 'moyenne_calculee': moyenne_c,
            'erreur_absolue': sum(abs(m - c) for m, c in couples) / n,
            'erreur_quadratique': math.sqrt(sum((m - c) ** 2 for m, c in couples) / n)}


def _verdict(couples, tolerances, relatif) -> dict:
    ecarts = [abs(m - c) / abs(m) if relatif and m else (abs(m - c) if not relatif else (0.0 if c == m else math.inf))
              for m, c in couples]
    paliers = [{'tolerance': t, 'part_requise': p, 'part': sum(e <= t + 1e-9 for e in ecarts) / len(ecarts)}
               for t, p in tolerances]
    return {'paliers': paliers, 'conforme': all(p['part'] + 1e-9 >= p['part_requise'] for p in paliers)}


def comparer(mesures, sim) -> dict:
    """Relevés face au calcul : écarts, statistiques par élément et verdict par grandeur."""
    lignes, par_element, groupes, alertes, series = [], {}, {PRESSION: [], 'debit': []}, [], {}
    for m in mesures:
        serie = {PRESSION: sim['pression'], DEBIT_CONDUITE: sim['debit'], DEBIT_ENTRANT: sim['fourni']}[m['grandeur']].get(m['element'])
        calcule = valeur_a(serie, sim['heures'], _heure(m['date_heure'], sim['depart']))
        if calcule is not None and m['grandeur'] == DEBIT_CONDUITE and m['valeur'] >= 0:
            calcule = abs(calcule)   # sens inconnu sur le terrain : comparer les débits, pas l'orientation du modèle
        lignes.append({**m, 'calcule': calcule, 'ecart': None if calcule is None else m['valeur'] - calcule})
        if serie:
            series[f"{m['grandeur']}:{m['element']}"] = serie
        if calcule is not None:
            par_element.setdefault(f"{m['grandeur']}:{m['element']}", []).append((m['valeur'], calcule))
            groupes[PRESSION if m['grandeur'] == PRESSION else 'debit'].append((m['valeur'], calcule))
        if m['grandeur'] == PRESSION and sim['charge_max'] is not None:
            maximum = sim['charge_max'] - sim['cotes'][m['element']]
            if m['valeur'] > maximum + TOLERANCES[PRESSION][0][0]:
                alertes.append({'element': m['element'], 'date_heure': m['date_heure'], 'maximum': maximum})
    return {
        'lignes': lignes,
        'elements': {e: _statistiques(c) for e, c in par_element.items()},
        'groupes': {g: {**_statistiques(c), **_verdict(c, TOLERANCES[g], g != PRESSION)} for g, c in groupes.items() if c},
        'alertes': alertes,
        'heures': [h + sim['depart'] for h in sim['heures']],
        'series': series,
    }


class ModeleTerrain:
    """Modèle .inp effectif du calcul ; à utiliser avec « with » (fichiers temporaires supprimés)."""

    def __init__(self, inp_path, donnees, facteur_scenario=1.0, duree_h=None, modification=None, pas_s=0, courbe=None):
        self.duree_h, self.modification = duree_h, modification
        self.courbe = courbe   # profil choisi pour ce calcul (ADR 0031) : il remplace celui du modèle ou des relevés
        self.pas_impose_s, self.pas = pas_s, None   # pas de calcul étudié et retenu (ADR 0013)
        self.avant = self.apres = None   # calculs EPANET sans et avec la modification de débit (ADR 0011)
        self.source, self.donnees, self.facteur = str(inp_path), donnees, float(facteur_scenario)
        self.chemin, self.coefficient, self.reference, self._temporaires = self.source, 1.0, None, []

    def _etape(self, fonction, *args):
        self.chemin = fonction(self.chemin, *args)
        self._temporaires.append(self.chemin)

    def _appliquer(self, facteur, profil):
        """Profil, facteur de demande, gros consommateurs (mesurés : jamais multipliés), durée, pas de calcul."""
        self.chemin = self.source
        if profil:
            self._etape(inp_avec_pattern_horaire, profil)
        if facteur != 1.0:
            self._etape(inp_avec_facteur_demande, facteur)
        if self.donnees.get('consommateurs'):
            self._etape(inp_avec_consommateurs, self.donnees['consommateurs'])
        if self.duree_h and abs(self.duree_h - duree_du_modele(self.source)) > 1e-9:
            self._etape(inp_avec_duree, self.duree_h)
        if self.pas is None:
            self.pas = etudier_pas(self.chemin, self.pas_impose_s)
        # Pas fin, choisi par nous, par l'utilisateur ou par l'auteur du modèle : un instant gardé par quart d'heure (ADR 0025).
        espace = RESTITUTION_S if self.pas['pas_s'] < RESTITUTION_S else 0
        if espace or self.pas['pas_s'] != self.pas['modele_s']:
            self._etape(inp_avec_pas, self.pas['pas_s'], espace)

    def __enter__(self):
        profil = self.donnees.get('profil')
        try:
            if self.donnees.get('caler'):   # les relevés se comparent à la demande ordinaire, jamais à un profil d'essai
                self._appliquer(1.0, profil)
                self.reference = simuler(self.chemin)
                self.coefficient = coefficient_calage(self.donnees['mesures'], self.donnees['consommateurs'], self.reference)
            self._appliquer(self.coefficient * self.facteur, self.courbe or profil)
            if self.modification:
                self.avant = simuler(self.chemin)
                fixes = {c['noeud'] for c in self.donnees['consommateurs']}
                self._etape(inp_avec_modification, self.modification, self.avant, fixes)
                self.apres = simuler(self.chemin)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        for chemin in self._temporaires:
            Path(chemin).unlink(missing_ok=True)
        self._temporaires = []


def apercu(inp_path, donnees) -> dict:
    """Comparaison au scénario normal, avec ou sans calage, et coefficient qui serait appliqué."""
    with ModeleTerrain(inp_path, {**donnees, 'caler': False}) as m:
        base = simuler(m.chemin)
    calage = {'possible': False, 'coefficient': None, 'raison': ''}
    try:
        calage.update(possible=True, coefficient=coefficient_calage(donnees['mesures'], donnees['consommateurs'], base))
    except CalageImpossible as exc:
        calage.update(possible=False, raison=str(exc))
    sim, applique = base, False
    if donnees['caler'] and calage['possible']:
        with ModeleTerrain(inp_path, donnees) as m:
            sim, applique = simuler(m.chemin), True
    comparaison = comparer(donnees['mesures'], sim)
    repere = donnees.get('repere') or {}
    serie = {PRESSION: sim['pression'], DEBIT_CONDUITE: sim['debit'], DEBIT_ENTRANT: sim['fourni']}.get(
        repere.get('grandeur'), {}).get(repere.get('element'))
    if serie:   # élément ouvert à l'écran : ordre de grandeur affiché avant toute saisie
        comparaison['series'][f"{repere['grandeur']}:{repere['element']}"] = serie
    fourni = [sum(v[i] for v in sim['fourni'].values()) for i in range(len(sim['heures']))]
    return {**comparaison, 'calage': {**calage, 'applique': applique},
            'debit_entrant_calcule': sum(fourni) / len(fourni) if fourni else None, 'sources': sim['sources']}


def bilan_releves(inp_path, donnees, maximum=6) -> dict | None:
    """Ce que les relevés enregistrés ont changé dans un calcul, à garder avec ses résultats.

    None sans relevé. « lignes » : les plus grands écarts relatifs, comparés au scénario normal.
    """
    if not donnees['mesures']:
        return None
    a = apercu(inp_path, donnees)
    lignes = [li for li in a['lignes'] if li['calcule'] is not None]
    lignes.sort(key=lambda li: -abs(li['ecart']) / max(abs(li['calcule']), 0.01))
    return {
        'nombre': len(a['lignes']),
        'calage': a['calage'],
        'groupes': a['groupes'],
        'lignes': [{c: li[c] for c in ('element', 'grandeur', 'date_heure', 'valeur', 'calcule')} for li in lignes[:maximum]],
    }


def apercu_isole(inp_path, donnees) -> dict:
    """apercu() dans un processus à part, sans effet sur les calculs en cours."""
    from core.processus_epanet import executer
    return executer(
        'apercu_terrain',
        {'inp': str(Path(inp_path).resolve()), 'donnees': donnees},
        delai_s=DELAI_APERCU_S,
    )



def concordance(projet) -> dict:
    """{ok, detail} : relevés enregistrés dans les tolérances, pressions et débits. Condition du mode
    décisionnel. Résultat gardé tant que ni le modèle ni les données terrain ne changent."""
    inp, dossier = inp_du_projet(projet), dossier_terrain(projet)
    if inp is None:
        return {'ok': False, 'detail': 'modèle absent'}
    empreinte = hashlib.sha256(json.dumps(TOLERANCES).encode() + inp.read_bytes())
    for fichier in sorted(dossier.glob('*.csv')) + [dossier / 'reglages_terrain.json']:
        if fichier.exists():
            empreinte.update(fichier.name.encode() + fichier.read_bytes())
    cle, garde = empreinte.hexdigest(), dossier / 'concordance.json'
    try:
        connu = json.loads(garde.read_text(encoding='utf-8'))
        if connu.get('cle') == cle:
            return {'ok': connu['ok'] is True, 'detail': connu['detail']}
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    donnees = lire(projet, types_elements(inp))
    presentes = {PRESSION if m['grandeur'] == PRESSION else 'debit' for m in donnees['mesures']}
    from core.processus_epanet import ServeurOccupe
    try:
        groupes = apercu_isole(inp, donnees)['groupes'] if len(presentes) == 2 else {}
    except ServeurOccupe:
        return {'ok': False, 'detail': 'comparaison avec EPANET différée : serveur occupé'}
    except Exception:
        return {'ok': False, 'detail': 'comparaison avec EPANET impossible'}
    textes = []
    for groupe, nom in ((PRESSION, 'pressions'), ('debit', 'débits')):
        if groupe not in presentes:
            textes.append(f'{nom} : aucun relevé comparable')
        elif groupe in groupes:
            textes.append(f"{nom} {'dans les' if groupes[groupe]['conforme'] else 'hors'} tolérances")
    resultat = {'ok': len(groupes) == 2 and all(g['conforme'] for g in groupes.values()), 'detail': ', '.join(textes)}
    if dossier.is_dir():
        garde.write_text(json.dumps({'cle': cle, **resultat}, ensure_ascii=False), encoding='utf-8')
    return resultat

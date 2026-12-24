"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Fonctionnement des pompes et des réservoirs pendant le calcul (thème « Pompes et réservoirs »).
        Débits, hauteurs, énergie et niveaux sont lus dans EPANET à tous les pas de calcul ; les durées
        sont pondérées par la longueur réelle de chaque pas. Aucune valeur n'est supposée.
"""

import numpy as np

from core.donnees_terrain import nombre, sections_inp
from core.epanet_interface import calculer_series, charger_reseau
from core.inp_parser import unites_modele
from core.modele_inp import UNITES_PAR_LS
from core.pression_vapeur import seuil_du_modele

DEBIT_NUL_LS = 0.003          # débit en dessous duquel une pompe est considérée à l'arrêt
TOLERANCE_NIVEAU_M = 0.02
ASPIRATION_NEGATIVE_M = -0.05  # au-dessus, la page afficherait « 0,0 m » : pas de quoi alerter
INSTANTS_MAX = 200            # au-delà, les courbes gardent les quarts d'heure et les changements d'état


def _rangs(indices) -> list:
    """Rangs à partir de 0 ; EPyT rend une liste, un tableau, ou rien."""
    return [] if indices is None else [int(i) - 1 for i in np.atleast_1d(indices)]


def _commandes(sections, metres) -> dict:
    """{pompe: {type, reservoir, demarre, arrete}} ; type : niveau, horaire, regle ou profil."""
    cuves = {m[0] for m in sections.get('TANKS', [])}
    commandes = {}
    for mots in sections.get('PUMPS', []):
        if any(m.upper() == 'PATTERN' for m in mots[3:]):
            commandes[mots[0]] = {'type': 'profil'}
    for mots in sections.get('CONTROLS', []):
        hauts = [m.upper() for m in mots]
        if len(mots) < 6:
            continue
        niveau = hauts[3] == 'IF' and len(mots) >= 8 and mots[5] in cuves and nombre(mots[7]) is not None
        if not niveau:
            commandes.setdefault(mots[1], {'type': 'horaire' if hauts[3] == 'AT' else 'regle'})
            continue
        commande = commandes.get(mots[1])
        if not commande or commande['type'] != 'niveau':
            commande = commandes[mots[1]] = {'type': 'niveau', 'reservoir': mots[5]}
        if commande['reservoir'] == mots[5]:
            arret = hauts[2] == 'CLOSED' or nombre(mots[2]) == 0
            commande['arrete' if arret else 'demarre'] = round(nombre(mots[7]) * metres, 3)
    for mots in sections.get('RULES', []):
        if len(mots) >= 3 and mots[0].upper() in ('THEN', 'ELSE', 'AND') and mots[1].upper() in ('PUMP', 'LINK'):
            commandes.setdefault(mots[2], {'type': 'regle'})
    return commandes


def _bache_au_bout(noeud, lien, voisins, baches):
    """Bâche atteinte en suivant la conduite sans dérivation à partir d'une pompe, sinon None."""
    vus = set()
    while noeud not in baches:
        suite = [(j, v) for j, v in voisins[noeud] if j != lien]
        if len(suite) != 1 or noeud in vus:
            return None
        vus.add(noeud)
        lien, noeud = suite[0]
    return baches[noeud]


def _plages(heures, etats) -> list:
    """[[début, fin, état], …] des pas successifs de même état ; les pas sans état (None) sont omis."""
    plages = []
    for debut, fin, etat in zip(heures[:-1], heures[1:], etats[:-1], strict=True):
        if etat is None:
            continue
        if plages and plages[-1][2] == etat and plages[-1][1] == round(debut, 4):
            plages[-1][1] = round(fin, 4)
        else:
            plages.append([round(debut, 4), round(fin, 4), etat])
    return plages


def _liste(serie, chiffres=2) -> list:
    return [round(float(v), chiffres) for v in serie]


def calculer_ouvrages(inp_path) -> dict | None:
    """Fonctionnement des pompes et des réservoirs sur la durée simulée ; None si le modèle n'en a pas."""
    sections = sections_inp(inp_path)
    commandes = _commandes(sections, 0.3048 if unites_modele(inp_path)[1] else 1.0)
    wn = charger_reseau(str(inp_path))
    try:
        noeuds, liens = [str(n) for n in wn.getNodeNameID()], [str(x) for x in wn.getLinkNameID()]
        pompes = _rangs(wn.getLinkPumpIndex())
        cuves = _rangs(wn.getNodeTankIndex())
        if not pompes and not cuves:
            return None
        par_ls = UNITES_PAR_LS[wn.getFlowUnits()]
        bouts = [(int(a) - 1, int(b) - 1) for a, b in wn.getLinkNodesIndex()]
        baches = {i: noeuds[i] for i in _rangs(wn.getNodeReservoirIndex())}
        jonctions = _rangs(wn.getNodeJunctionIndex())
        cotes = wn.getNodeElevations()
        limites = {i: tuple(float(lire(i + 1)) for lire in (wn.getNodeTankMinimumWaterLevel, wn.getNodeTankMaximumWaterLevel)) for i in cuves}
        rendement = float(wn.api.ENgetoption(wn.ToolkitConstants.EN_GLOBALEFFIC))
        utiles = sorted({n for k in pompes for n in bouts[k]} | set(cuves) | set(jonctions))
        colonne = {n: c for c, n in enumerate(utiles)}
        series, _ = calculer_series(wn, ['Pressure', 'Head', 'Demand', 'Flow', 'Energy'], {'noeud': utiles, 'lien': pompes})
    finally:
        wn.unload()

    vapeur = seuil_du_modele(inp_path)
    heures = [float(t) / 3600 for t in series.Time]
    pas = np.diff(heures)

    def cumul(serie):
        """Valeur tenue jusqu'à l'instant suivant, comme dans EPANET."""
        return float((np.asarray(serie, float)[:-1] * pas).sum())

    voisins = {}
    for j, (a, b) in enumerate(bouts):
        voisins.setdefault(a, []).append((j, b))
        voisins.setdefault(b, []).append((j, a))
    marches = series.Flow / par_ls > DEBIT_NUL_LS

    gardes = np.ones(len(heures), bool)
    if len(heures) > INSTANTS_MAX:
        change = np.zeros(len(heures), bool)
        if pompes:
            change[1:] = (marches[1:] != marches[:-1]).any(axis=1)
        gardes = (np.asarray(series.Time) % 900 == 0) | change
        gardes[-1] = True

    liste_pompes = []
    for c, k in enumerate(pompes):
        amont, aval = bouts[k]
        marche = marches[:, c]
        debit = np.where(marche, series.Flow[:, c] / par_ls, 0.0)
        hauteur = np.where(marche, series.Head[:, colonne[aval]] - series.Head[:, colonne[amont]], 0.0)
        aspiration = series.Pressure[:, colonne[amont]]
        duree = cumul(marche)
        energie = cumul(np.where(marche, series.Energy[:, c], 0.0))
        minimum = float(aspiration[marche].min()) if marche.any() else None
        etats = [None if not m else 'crit' if p < vapeur else 'warn' if p < ASPIRATION_NEGATIVE_M else 'ok'
                 for m, p in zip(marche, aspiration, strict=True)]
        liste_pompes.append({
            'id': liens[k], 'amont': noeuds[amont], 'aval': noeuds[aval],
            'etat': 'crit' if 'crit' in etats else 'warn' if 'warn' in etats else 'ok',
            'marche_h': round(duree, 3), 'continue': bool(marche.all()),
            'demarrages': int((np.diff(marche.astype(int)) == 1).sum()),
            'debit_moyen_ls': round(cumul(debit) / duree, 3) if duree else None,
            'hauteur_moyenne_m': round(cumul(hauteur) / duree, 2) if duree else None,
            'volume_m3': round(cumul(debit) * 3.6, 1), 'energie_kwh': round(energie, 2),
            'puissance_kw': round(energie / duree, 2) if duree else None,
            'aspiration_min_m': None if minimum is None else round(minimum, 2),
            'commande': commandes.get(liens[k]),
            'de_bache': _bache_au_bout(amont, k, voisins, baches), 'vers_bache': _bache_au_bout(aval, k, voisins, baches),
            'plages': _plages(heures, etats),
            'debit_ls': _liste(debit[gardes]),
            'aspiration_m': [round(float(p), 2) if m else None for p, m in zip(aspiration[gardes], marche[gardes], strict=True)],
        })

    liste_cuves = []
    for n in cuves:
        minimum, maximum = limites[n]
        niveau = series.Head[:, colonne[n]] - float(cotes[n])
        echange = series.Demand[:, colonne[n]] / par_ls
        vide, plein = niveau <= minimum + TOLERANCE_NIVEAU_M, niveau >= maximum - TOLERANCE_NIVEAU_M
        liste_cuves.append({
            'id': noeuds[n], 'etat': 'crit' if vide.any() else 'ok',
            'niveau_min_m': round(minimum, 3), 'niveau_max_m': round(maximum, 3),
            'au_minimum_h': round(cumul(vide), 3), 'plein_h': round(cumul(plein), 3),
            'debut_m': round(float(niveau[0]), 2), 'fin_m': round(float(niveau[-1]), 2),
            'bas_m': round(float(niveau.min()), 2), 'haut_m': round(float(niveau.max()), 2),
            'bilan_m3': round(cumul(echange) * 3.6, 1),
            'plages': _plages(heures, ['crit' if v else None for v in vide]),
            'niveau_m': _liste(niveau[gardes]), 'debit_ls': _liste(echange[gardes]),
        })

    demande = series.Demand[:, [colonne[j] for j in jonctions]].sum(axis=1) / par_ls if jonctions else np.zeros(len(heures))
    return {
        'heures': [round(h, 4) for h, g in zip(heures, gardes, strict=True) if g],
        'duree_h': round(heures[-1], 4), 'demande_ls': _liste(demande[gardes]), 'demande_m3': round(cumul(demande) * 3.6, 1),
        'pression_vapeur_m': vapeur,
        'rendement_pct': round(rendement, 1),
        'rendement_defaut': not any(m[0].upper() in ('GLOBAL', 'PUMP') and len(m) > 2 and 'EFFIC' in ' '.join(m).upper()
                                    for m in sections.get('ENERGY', [])),
        'pompes': liste_pompes, 'reservoirs': liste_cuves,
    }

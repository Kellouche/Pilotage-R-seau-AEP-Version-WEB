"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-26
Objet : Modifications d'un réseau ouvert pour fabriquer une variante. Chaque valeur écrite est relue dans
        EPANET : une modification refusée ou sans effet n'est jamais annoncée. EPyT attend le numéro de
        l'élément puis la valeur ; l'ordre inverse modifie sans erreur un autre élément.
"""

import numpy as np

from core.epanet_interface import calculer_series

FIN_DE_POINTE = "23:00"      # début du réglage de nuit des régulateurs
_DEBIT_NUL_M3H = 0.01


def ecrire(lire, modifier, indice, valeur) -> bool:
    """Écrit la valeur d'un élément puis la relit ; vrai si elle a changé et qu'EPANET l'a gardée."""
    avant = float(np.ravel(lire(indice))[0])
    if abs(float(valeur) - avant) <= 1e-6 * max(1.0, abs(avant)):
        return False
    modifier(indice, float(valeur))
    return abs(float(np.ravel(lire(indice))[0]) - float(valeur)) <= 1e-3 * max(1.0, abs(float(valeur)))


def agrandir(wn, conduite, facteur):
    """(diamètre avant, diamètre après) en mm, ou None si la conduite n'a pas changé."""
    indice = wn.getLinkIndex(conduite)
    avant = float(wn.getLinkDiameter(indice))
    if avant <= 0 or not ecrire(wn.getLinkDiameter, wn.setLinkDiameter, indice, avant * facteur):
        return None
    return avant, float(wn.getLinkDiameter(indice))


def rehabiliter(wn, conduite, facteur) -> bool:
    """Conduite plus lisse : le coefficient de Hazen-Williams augmente, les autres rugosités diminuent."""
    indice = wn.getLinkIndex(conduite)
    avant = float(wn.getLinkRoughnessCoeff(indice))
    if avant <= 0:
        return False
    apres = avant * facteur if hazen_williams(wn) else avant / facteur
    return ecrire(wn.getLinkRoughnessCoeff, wn.setLinkRoughnessCoeff, indice, apres)


def hazen_williams(wn) -> bool:
    return str(wn.getOptionsHeadLossFormula()).upper() == 'HW'


def index_des_liens(wn):
    node_ids = [str(x) for x in wn.getNodeNameID()]
    node_types = [str(x).upper() for x in wn.getNodeType()]
    link_ids = [str(x) for x in wn.getLinkNameID()]
    link_types = [str(x).upper() for x in wn.getLinkType()]
    link_nodes = wn.getLinkNodesIndex()

    idx_to_node = {i + 1: node_ids[i] for i in range(len(node_ids))}
    idx_to_node_type = {i + 1: node_types[i] for i in range(len(node_types))}
    by_node = {}
    edges = {}
    for i, lid in enumerate(link_ids):
        n1i = int(link_nodes[i][0])
        n2i = int(link_nodes[i][1])
        n1 = idx_to_node.get(n1i)
        n2 = idx_to_node.get(n2i)
        t1 = idx_to_node_type.get(n1i, "")
        t2 = idx_to_node_type.get(n2i, "")
        edges[lid] = {
            "type": link_types[i],
            "from": n1,
            "to": n2,
            "from_type": t1,
            "to_type": t2,
        }
        if n1:
            by_node.setdefault(n1, []).append(lid)
        if n2:
            by_node.setdefault(n2, []).append(lid)
    return edges, by_node


def conduites_alimentant(wn, noeuds, liens, par_noeud) -> list:
    """[(conduite, amont, aval)] : pour chaque nœud, la conduite qui lui apporte le plus d'eau.

    Seules comptent les conduites entre deux jonctions dont l'écoulement ne s'inverse jamais : un régulateur
    de pression se ferme quand l'eau remonte, et EPANET le refuse contre un réservoir.
    """
    debits = np.asarray(calculer_series(wn, ['Flow'])[0].Flow, dtype=float)
    rang = {str(x): i for i, x in enumerate(wn.getLinkNameID())}
    choix, vus = [], set()
    for noeud in map(str, noeuds):
        meilleure = None
        for lien in par_noeud.get(noeud, []):
            bouts = liens[lien]
            if bouts['type'] != 'PIPE' or not bouts['from_type'] == bouts['to_type'] == 'JUNCTION':
                continue
            entrant = debits[:, rang[lien]] * (1 if bouts['to'] == noeud else -1)
            if entrant.min() < -_DEBIT_NUL_M3H or entrant.mean() <= _DEBIT_NUL_M3H:
                continue
            if meilleure is None or entrant.mean() > meilleure[0]:
                meilleure = (entrant.mean(), lien, bouts['from'] if bouts['to'] == noeud else bouts['to'])
        if meilleure and meilleure[1] not in vus:
            vus.add(meilleure[1])
            choix.append((meilleure[1], meilleure[2], noeud))
    return choix


def conduites_limitantes(wn, noeuds, liens, par_noeud, nombre) -> list:
    """Conduites à renforcer d'abord : celles où se perd le plus de pression en amont des nœuds en déficit.

    À l'instant où ces nœuds manquent le plus de pression, on remonte de chacun vers sa source par le lien qui
    lui apporte le plus d'eau. Une conduite compte pour sa perte de charge, autant de fois qu'elle dessert de
    nœuds en déficit.
    """
    noeuds = [n for n in map(str, noeuds) if n in par_noeud]
    if int(nombre) <= 0 or not noeuds:
        return []
    serie = calculer_series(wn, ['Pressure', 'Head', 'Flow'])[0]
    rang_noeud = {str(x): i for i, x in enumerate(wn.getNodeNameID())}
    rang_lien = {str(x): i for i, x in enumerate(wn.getLinkNameID())}
    instant = int(np.asarray(serie.Pressure)[:, [rang_noeud[n] for n in noeuds]].mean(axis=1).argmin())
    charge, debit = np.asarray(serie.Head)[instant], np.asarray(serie.Flow)[instant]
    pertes = {}
    for noeud in noeuds:
        vus = set()
        while noeud and noeud not in vus:
            vus.add(noeud)
            entrants = [(debit[rang_lien[x]] * (1 if liens[x]['to'] == noeud else -1), x) for x in par_noeud.get(noeud, [])]
            apport, lien = max(entrants, default=(0.0, None))
            if apport <= _DEBIT_NUL_M3H:
                break
            bouts = liens[lien]
            amont = bouts['from'] if bouts['to'] == noeud else bouts['to']
            if bouts['type'] == 'PIPE':
                pertes[lien] = pertes.get(lien, 0.0) + max(0.0, float(charge[rang_noeud[amont]] - charge[rang_noeud[noeud]]))
            if 'JUNCTION' != bouts['from_type' if bouts['to'] == noeud else 'to_type']:
                break
            noeud = amont
    return [x for x, perte in sorted(pertes.items(), key=lambda p: -p[1]) if perte > 0][:int(nombre)]


def poser_regulateur(wn, conduite, amont, aval, pression) -> bool:
    """Remplace une conduite par un régulateur de pression (PRV) de même diamètre, dans le sens de l'eau."""
    indice = wn.getLinkIndex(conduite)
    diametre = float(wn.getLinkDiameter(indice))
    wn.setLinkNodesIndex(indice, wn.getNodeIndex(amont), wn.getNodeIndex(aval))
    wn.setLinkTypeValvePRV(conduite)
    indice = wn.getLinkIndex(conduite)     # EPANET recrée l'élément : nouveau numéro, diamètre de 10 mm
    if str(wn.getLinkType(indice)).upper() != 'PRV':
        return False
    ecrire(wn.getLinkDiameter, wn.setLinkDiameter, indice, diametre)
    wn.setLinkInitialSetting(indice, float(pression))
    return abs(float(wn.getLinkInitialSetting(indice)) - float(pression)) < 0.01


def programmer_regulateur(wn, regulateur, debut, jour, nuit) -> bool:
    """Réglage de jour à partir de l'heure de pointe, réglage de nuit dès 23 h ; vrai si EPANET a pris la règle."""
    lien = 'AND' if debut < FIN_DE_POINTE else 'OR'
    avant = int(wn.getRuleCount())
    wn.addRules(
        f"RULE HP_{avant + 1}\nIF SYSTEM CLOCKTIME >= {debut}\n{lien} SYSTEM CLOCKTIME < {FIN_DE_POINTE}\n"
        f"THEN VALVE {regulateur} SETTING IS {jour:.2f}\nELSE VALVE {regulateur} SETTING IS {nuit:.2f}\nPRIORITY 5"
    )
    return int(wn.getRuleCount()) == avant + 1

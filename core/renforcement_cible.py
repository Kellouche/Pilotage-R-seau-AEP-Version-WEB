"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Conduites limitantes à agrandir, dans l'ordre, chacune choisie parce qu'EPANET a calculé son effet (ADR 0036).
        Le modèle du projet n'est jamais modifié : les essais se font sur le modèle ouvert en mémoire.
"""

import os
import tempfile

import numpy as np

from core.epanet_interface import ErreurCalculEpanet, calculer_series, charger_reseau
from core.memoire_calculs import sans_memoire
from core.network_inventory import as_list, demand_junction_ids
from core.organes_variante import conduites_limitantes, ecrire, index_des_liens

# Diamètres nominaux d'ISO 6708, en mm. Le modèle porte des diamètres intérieurs : le DN en est la valeur usuelle.
DN_ISO = (40, 50, 60, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 450, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1400,
          1500, 1600, 1800, 2000)
TRAVAUX_MAX = 8            # conduites agrandies au plus
CANDIDATES = 6             # conduites essayées à chaque étape
DIAMETRES = 3              # diamètres essayés pour chacune
PART_DU_MEILLEUR = 0.90    # le plus petit diamètre qui donne cette part du meilleur gain est retenu
GAIN_MIN = 0.02            # sous 2 % du manque de pression de départ, et sans point de moins en déficit, la recherche s'arrête
VALEURS_MAX = 5_000_000    # points × instants × calculs : au-delà, la recherche s'arrête avec ce qui est trouvé


def _diametres(actuel) -> list:
    """Les premiers diamètres du commerce nettement plus grands que l'actuel."""
    return [d for d in DN_ISO if d >= 1.05 * actuel][:DIAMETRES]


def _etat(wn, rangs, points, seuil_min, seuil_max) -> dict:
    """Points sous seuil_min au moins une fois et manque moyen de pression, en m. Sous 0 m il n'y a plus d'eau : une
    pression négative, même énorme (point isolé), ne compte pas davantage."""
    p = np.asarray(calculer_series(wn, ['Pressure'])[0].Pressure, dtype=float)[:, rangs]
    bas = (p < seuil_min).any(axis=0)
    return {'sous': [points[i] for i in np.flatnonzero(bas)], 'manque': float((seuil_min - np.clip(p, 0.0, seuil_min)).mean()),
            'sur': int((p > seuil_max).any(axis=0).sum()), 'min': float(p.min()), 'instants': len(p)}


def _essais(wn, etat, surpressions, liens, par_noeud, mesurer) -> list:
    """[(gain, longueur × DN, conduite, longueur, DN avant, DN après, état)] des agrandissements utiles à cette étape."""
    utiles = []
    for conduite in conduites_limitantes(wn, etat['sous'], liens, par_noeud, CANDIDATES):
        i = wn.getLinkIndex(conduite)
        avant, longueur = float(wn.getLinkDiameter(i)), float(wn.getLinkLength(i))
        for dn in _diametres(avant):
            if not ecrire(wn.getLinkDiameter, wn.setLinkDiameter, i, dn):
                continue
            try:
                apres = mesurer()
            except ErreurCalculEpanet:
                apres = None        # EPANET ne sait pas calculer ce diamètre : il n'est pas proposé
            finally:
                wn.setLinkDiameter(i, avant)
            if apres and apres['manque'] < etat['manque'] and apres['sur'] <= surpressions:
                utiles.append((etat['manque'] - apres['manque'], longueur * dn, conduite, longueur, avant, dn, apres))
    return utiles


def _reperes(wn, time_step_s):
    """(points desservis, leurs rangs) d'un modèle ouvert, au pas de temps de la simulation."""
    if float(time_step_s or 0) > 0:
        wn.setTimeHydraulicStep(int(float(time_step_s)))
    points = [str(x) for x in demand_junction_ids(wn)] or [str(x) for x in as_list(wn.getNodeJunctionNameID())]
    rang = {str(x): i for i, x in enumerate(wn.getNodeNameID())}
    return points, [rang[p] for p in points]


def _verifier(inp_path, travaux, seuils, time_step_s) -> list:
    """État du réseau après chaque travail, dans l'ordre : modèle enregistré, relu puis calculé, comme il sera livré.

    Un réseau dont les pompes ou les clapets hésitent entre deux états peut répondre autrement aux essais en mémoire.
    """
    descripteur, chemin = tempfile.mkstemp(suffix='.inp', prefix='hp_travaux_')
    os.close(descripteur)
    etats = []
    try:
        for fin in range(1, len(travaux) + 1):
            wn = charger_reseau(str(inp_path))
            try:
                for t in travaux[:fin]:
                    ecrire(wn.getLinkDiameter, wn.setLinkDiameter, wn.getLinkIndex(t['conduite']), t['dn'])
                wn.saveInputFile(chemin)
            finally:
                wn.unload()
            wn = charger_reseau(chemin)
            try:
                points, rangs = _reperes(wn, time_step_s)
                etats.append(_etat(wn, rangs, points, *seuils))
            finally:
                wn.unload()
    finally:
        os.remove(chemin)
    return etats


def _chercher(inp_path, seuils, time_step_s):
    """(état de départ, travaux dans l'ordre, recherche complète) à partir d'essais en mémoire."""
    wn = charger_reseau(str(inp_path))
    try:
        points, rangs = _reperes(wn, time_step_s)

        def mesurer():
            return _etat(wn, rangs, points, *seuils)

        depart = etat = mesurer()
        travaux, complet = {}, True
        if not depart['sous']:
            return depart, [], True
        liens, par_noeud = index_des_liens(wn)
        etapes_possibles = VALEURS_MAX // max(1, wn.getNodeCount() * depart['instants'] * CANDIDATES * DIAMETRES)
        for etape in range(TRAVAUX_MAX):
            if not etat['sous']:
                break
            if etape >= etapes_possibles:
                complet = False
                break
            utiles = _essais(wn, etat, depart['sur'], liens, par_noeud, mesurer)
            meilleur = max((u[0] for u in utiles), default=0.0)
            suffisants = [u for u in utiles if not u[6]['sous']]     # plus aucun point en déficit : le moins cher suffit
            moins_de_points = any(len(u[6]['sous']) < len(etat['sous']) for u in utiles)
            if not utiles or (meilleur < GAIN_MIN * depart['manque'] and not moins_de_points):
                break
            _, _, conduite, longueur, avant, dn, etat = min(
                suffisants or [u for u in utiles if u[0] >= PART_DU_MEILLEUR * meilleur], key=lambda u: (u[1], u[2]))
            wn.setLinkDiameter(wn.getLinkIndex(conduite), dn)
            deja = travaux.pop(conduite, None)      # agrandie deux fois : un seul chantier, à son diamètre final
            travaux[conduite] = {'conduite': conduite, 'longueur': longueur, 'avant': deja['avant'] if deja else avant, 'dn': dn}
        return depart, list(travaux.values()), complet
    finally:
        wn.unload()


def chercher_agrandissements(inp_path, seuil_min, seuil_max, time_step_s=0) -> dict:
    """Conduites à agrandir, dans l'ordre des travaux, avec l'état du réseau calculé après chacune.

    {'avant', 'pression_min', 'travaux': [{'conduite', 'longueur', 'avant', 'dn', 'reste', 'pression_min'}], 'complet'}.
    « reste » est le nombre de points passant au moins une fois sous seuil_min. Aucun travail ne crée de point au-delà
    de seuil_max. « complet » est faux quand la taille du modèle a arrêté la recherche.
    """
    seuils = (seuil_min, seuil_max)
    with sans_memoire():
        depart, travaux, complet = _chercher(inp_path, seuils, time_step_s)
        etats = _verifier(inp_path, travaux, seuils, time_step_s)
    if etats and (etats[-1]['manque'] >= depart['manque'] or etats[-1]['sur'] > depart['sur']):
        travaux, etats = [], []         # l'effet des essais ne se retrouve pas dans le modèle livré
    for t, etat in zip(travaux, etats):
        t['reste'], t['pression_min'] = len(etat['sous']), etat['min']
    return {'avant': len(depart['sous']), 'pression_min': depart['min'], 'travaux': travaux, 'complet': complet}


def _pression(valeur) -> str:
    return 'négative' if valeur < 0 else f'{valeur:.1f} m'


def libelles_travaux(recherche, seuil_min) -> list:
    """Une ligne par conduite, dans l'ordre des travaux, avec l'effet calculé une fois les précédents faits."""
    avant, basse, lignes = recherche['avant'], recherche['pression_min'], []
    for t in recherche['travaux']:
        lignes.append(f"{t['conduite']}: diamètre augmenté de {t['avant']:.0f} à {t['dn']} mm sur {t['longueur']:.0f} m ; "
                      f"points passant sous {seuil_min:g} m : {avant} → {t['reste']}"
                      + ("" if basse < 0 and t['pression_min'] < 0 else
                         f", pression la plus basse : {_pression(basse)} → {_pression(t['pression_min'])}") + " (calcul EPANET).")
        avant, basse = t['reste'], t['pression_min']
    return lignes


def variante_conduites_limitantes(recherche, numero, seuil_min):
    """Variante simulable faite de ces seuls travaux, à demande et réglages inchangés ; None s'il n'y en a pas."""
    if not recherche['travaux']:
        return None
    return {
        'key': 'conduites_limitantes', 'label': f"Variante {numero} - Agrandissement des conduites limitantes",
        'design': {'demand_multiplier': 1.0, 'targeted_pipe_count': 0, 'targeted_pipe_upsize_factor': 1.0, 'global_upsize_factor': 1.0,
                   'global_roughness_factor': 1.0, 'tank_diameter_factor': 1.0, 'tank_level_delta_m': 0.0, 'pump_speed_delta': 0.0,
                   'prv_count': 0, 'schedule_rules': False, 'reglages_inchanges': True,
                   'agrandissements': [(t['conduite'], t['dn'], ligne)
                                       for t, ligne in zip(recherche['travaux'], libelles_travaux(recherche, seuil_min))]},
    }


def avis(recherche, seuil_min) -> str:
    """Ce que l'agent hydraulicien conclut de la recherche, quelle que soit la variante retenue ; vide si rien ne manque."""
    if not recherche['avant']:
        return ''
    limite = "" if recherche['complet'] else " La taille du modèle a limité la recherche."
    if not recherche['travaux']:
        if not recherche['complet']:
            return "Agent Hydraulicien: conduites limitantes non recherchées, le modèle est trop grand pour des essais successifs."
        return (f"Agent Hydraulicien: aucun des agrandissements de conduite essayés ne réduit nettement le manque de pression "
                f"sans créer de surpression "
                f"({recherche['avant']} point{'s passent' if recherche['avant'] > 1 else ' passe'} sous {seuil_min:g} m).")
    n, longueur, reste = len(recherche['travaux']), sum(t['longueur'] for t in recherche['travaux']), recherche['travaux'][-1]['reste']
    return (f"Agent Hydraulicien: agrandir {n} conduite{'s' if n > 1 else ''} limitante{'s' if n > 1 else ''} ({longueur:.0f} m) fait passer "
            f"de {recherche['avant']} à {reste} le nombre de points sous {seuil_min:g} m, à demande inchangée (calcul EPANET).{limite}")

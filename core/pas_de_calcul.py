"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Choix du pas de calcul hydraulique (ADR 0013). Deux réservoirs proches, calculés avec un pas trop
        grand, se vident l'un dans l'autre à chaque pas : le niveau oscille sans raison physique et fausse
        les pressions. EPANET est relancé avec des pas plus fins et le plus grand pas dont les niveaux
        restent vrais est retenu. Le fichier d'origine n'est jamais modifié.
"""

from core.donnees_terrain import sections_inp
from core.epanet_interface import calculer_series, charger_reseau
from core.modele_inp import duree_du_modele, pas_du_modele

PAS_FINS_S = (900, 300, 60)   # le dernier sert de référence
RESTITUTION_S = 900           # écart entre deux instants gardés après affinage
AMPLITUDE_M = 0.10            # variation, en un pas, en dessous de laquelle le niveau est jugé stable
ALTERNANCES = 4               # montées et descentes successives, à chaque pas, qui rendent un réservoir suspect
EXCES = 1.2                   # parcours du niveau admis, rapporté à celui de la référence


def _niveaux(wn, pas_s) -> dict:
    """Niveau de chaque réservoir à tous les pas de calcul."""
    wn.setTimeReportingStep(int(pas_s))
    wn.setTimeHydraulicStep(int(pas_s))
    wn.hp_restitution_s = 1   # tous les instants
    charges = calculer_series(wn, ['Head'])[0].Head
    return {str(nom): charges[:, int(i) - 1].copy() for nom, i in zip(wn.getNodeTankNameID(), wn.getNodeTankIndex(), strict=True)}


def _alternances(niveau) -> int:
    """Plus longue suite de montées et de descentes qui se succèdent à chaque pas."""
    record = suite = 0
    precedent = 0.0
    for avant, apres in zip(niveau[:-1], niveau[1:], strict=True):
        ecart = float(apres - avant)
        if abs(ecart) < AMPLITUDE_M:
            suite, precedent = 0, 0.0
            continue
        suite = suite + 1 if ecart * precedent < 0 else 0
        precedent = ecart
        record = max(record, suite)
    return record


def _parcours(niveau) -> float:
    return float(abs(niveau[1:] - niveau[:-1]).sum())


def etudier_pas(inp_path, pas_impose_s=0) -> dict:
    """{modele_s, pas_s, impose, reservoirs, stable} pour ce modèle.

    « pas_s » : pas à utiliser ; « reservoirs » : ceux dont le niveau oscille artificiellement au pas de
    départ ; « stable » : faux si le pas retenu laisse des oscillations (pas imposé trop grand).
    Un réservoir qui se remplit et se vide réellement (pompe commandée par son niveau) garde le même
    parcours quand le pas diminue : il n'est pas concerné.
    """
    modele_s, profils_s = pas_du_modele(inp_path)
    depart = min(int(pas_impose_s), profils_s) if pas_impose_s else modele_s
    resultat = {'modele_s': modele_s, 'pas_s': depart, 'impose': bool(pas_impose_s), 'reservoirs': [], 'stable': True}
    reference_s = PAS_FINS_S[-1]
    if (depart <= reference_s or not sections_inp(inp_path).get('TANKS')
            or duree_du_modele(inp_path) * 3600 < ALTERNANCES * depart):
        return resultat
    wn = charger_reseau(str(inp_path))
    try:
        niveaux = _niveaux(wn, depart)
        suspects = [n for n, v in niveaux.items() if _alternances(v) >= ALTERNANCES]
        if not suspects:
            return resultat
        reference = _niveaux(wn, reference_s)

        def artificiels(calcules):
            return sorted(n for n in suspects if _parcours(calcules[n]) > EXCES * _parcours(reference[n]) + AMPLITUDE_M)

        resultat['reservoirs'] = artificiels(niveaux)
        if not resultat['reservoirs']:
            return resultat
        if pas_impose_s:
            resultat['stable'] = False
            return resultat
        resultat['pas_s'] = next((p for p in PAS_FINS_S[:-1] if p < depart and not artificiels(_niveaux(wn, p))), reference_s)
        return resultat
    finally:
        wn.unload()

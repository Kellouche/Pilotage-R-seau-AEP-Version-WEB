"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Incendie (ADR 0035) : débit que le réseau peut donner à des poteaux choisis en gardant une pression, puis
        effet sur les autres points d'un incendie à chaque poteau, un seul à la fois. Le modèle est celui de la
        simulation normale et n'est jamais modifié ; toutes les valeurs viennent d'EPANET.
"""

import time

import numpy as np

from core.arret_epanet import HEURE_S, ArretImpossible, ReseauArretable
from core.arret_ouvrage import PART_SANS_EAU, Comparaison, _au_centimetre, _grille, _heures, analyser, inventaire
from core.calage_terrain import ModeleTerrain
from core.limites_pression import parametres_pda
from core.modele_inp import pas_du_modele

POTEAUX_MAX = 30
DEBIT_M3H, DUREE_H, PRESSION_M = 60, 2, 10          # valeurs de départ, choisies par le propriétaire
DEBITS_M3H, DUREES_H, PRESSIONS_M = (5, 500), (1, 6), (0, 50)   # bornes admises
TOLERANCE_M3H = 0.05
BUDGET_S = 100                # temps de calcul admis pour tous les poteaux
BUDGET_CARTE_S = 30           # au-delà, la carte des débits disponibles n'est pas calculée
POINTS_CARTE_MAX = 3000
JOUR_H = 24
LARGE_MM = 2000.0
_NOEUD, _BACHE, _VANNE, _CLAPET, _ESSAI = 'HP_FEU_N', 'HP_FEU_B', 'HP_FEU_V', 'HP_FEU_C', 'HP_ESSAI_'
# Codes du toolkit EPANET 2.3
_COTE, _PRESSION, _DEBIT, _ETAT, _REGLAGE = 0, 11, 8, 11, 12
_DIAMETRE, _LONGUEUR, _RUGOSITE, _PERTE, _ETAT_INITIAL = 0, 1, 2, 3, 4
_DUREE, _PERTE_DE_CHARGE = 0, 7
_JONCTION, _RESERVE = 0, 1
_TYPE_CLAPET, _TYPE_CONDUITE, _TYPE_LIMITEUR = 0, 1, 6
_REINITIALISER_DEBITS = 10
_RUGOSITE_LISSE = {0: 150.0, 1: 0.01, 2: 0.009}   # Hazen-Williams, Darcy-Weisbach (mm), Chézy-Manning


class ReseauIncendie(ReseauArretable):
    """Réseau auquel s'ajoute un poteau d'incendie, déplacé d'un point à l'autre.

    Le poteau est un limiteur de débit suivi d'un clapet vers un niveau fixe, « altitude + pression à garder » : le point
    donne le débit demandé si sa pression reste au-dessus, sinon ce qu'il peut donner à cette pression.
    """

    def _branche(self, identifiant, genre, de, vers):
        """Conduite d'un mètre, très large : sa perte de charge est négligeable, seul le réseau limite le débit."""
        api = self.wn.api
        lien = int(api.ENaddlink(identifiant, genre, de, vers) or api.ENgetlinkindex(identifiant))
        for propriete, valeur in ((_DIAMETRE, LARGE_MM), (_LONGUEUR, 1.0), (_RUGOSITE, _RUGOSITE_LISSE[int(api.ENgetoption(_PERTE_DE_CHARGE))]), (_PERTE, 0.0)):
            api.ENsetlinkvalue(lien, propriete, valeur)
        return lien

    def poser_poteau(self):
        """À appeler avant toute lecture des autres points par leur rang : les jonctions gardent le leur."""
        api = self.wn.api
        api.ENaddnode(_NOEUD, _JONCTION)
        api.ENaddnode(_BACHE, _RESERVE)
        self.noeud, self.bache = int(api.ENgetnodeindex(_NOEUD)), int(api.ENgetnodeindex(_BACHE))
        api.ENaddlink(_VANNE, _TYPE_LIMITEUR, api.ENgetnodeid(int(self.rangs[0]) + 1), _NOEUD)
        self.vanne = int(api.ENgetlinkindex(_VANNE))
        api.ENsetlinkvalue(self.vanne, _DIAMETRE, LARGE_MM)
        api.ENsetlinkvalue(self.vanne, _PERTE, 0.0)
        api.ENsetlinkvalue(self.vanne, _ETAT_INITIAL, 0)
        self._branche(_CLAPET, _TYPE_CLAPET, _NOEUD, _BACHE)
        self.vises, self.liens = [*self.vises, _VANNE], {**self.liens, _VANNE: self.vanne}

    def bruler(self, point, debit, pression, heures, a, b):
        """Incendie en un point entre les heures de calcul a et b : (résultats du réseau, mesures au poteau)."""
        api = self.wn.api
        n = int(api.ENgetnodeindex(point))
        cote = api.ENgetnodevalue(n, _COTE)
        api.ENsetlinknodes(self.vanne, n, self.noeud)
        api.ENsetnodevalue(self.noeud, _COTE, cote)
        api.ENsetnodevalue(self.bache, _COTE, cote + pression)
        feu = _Feu(self, n, debit)
        return self.calculer(heures, debut_h=a, fin_h=b, evenement=feu), feu

    def disponibles(self, points, tous, heures_tous, pression):
        """À chaque heure du jour, réservoirs à leur niveau normal : débit disponible et pression sans incendie de chaque point.
        Les points de « tous » ne sont mesurés qu'aux heures « heures_tous », et seulement si le temps mesuré sur les poteaux le
        permet : sinon le troisième résultat est faux. NaN : EPANET n'a pas trouvé d'équilibre."""
        api = self.wn.api
        noms = list(dict.fromkeys([*points, *tous]))
        essais = {}
        for k, nom in enumerate(noms):
            bache = f'{_ESSAI}B{k}'
            api.ENaddnode(bache, _RESERVE)
            api.ENsetnodevalue(int(api.ENgetnodeindex(bache)), _COTE, api.ENgetnodevalue(int(api.ENgetnodeindex(nom)), _COTE) + pression)
            essais[nom] = self._branche(f'{_ESSAI}C{k}', _TYPE_CONDUITE, nom, bache)
            api.ENsetlinkvalue(essais[nom], _ETAT_INITIAL, 0)
        rangs = {nom: int(api.ENgetnodeindex(nom)) for nom in noms}
        debit, repos = {n: np.full(JOUR_H, np.nan) for n in noms}, {n: np.full(JOUR_H, np.nan) for n in noms}
        faits, passe, complet = 0, 0.0, bool(tous)
        api.ENsettimeparam(_DUREE, JOUR_H * HEURE_S)
        api.ENopenH()
        try:
            api.ENinitH(_REINITIALISER_DEBITS)
            while True:
                instant, equilibre = self._equilibrer()
                h, reste = divmod(instant, HEURE_S)
                if h >= JOUR_H:
                    break
                if reste == 0:
                    for nom in noms:
                        repos[nom][h] = api.ENgetnodevalue(rangs[nom], _PRESSION) if equilibre else np.nan
                    chrono = time.perf_counter()
                    for nom in noms if complet and h in heures_tous else points:
                        if faits >= len(points) and passe / faits * len(noms) * len(heures_tous) > BUDGET_CARTE_S:
                            complet = False
                        if not complet and nom not in points:
                            break
                        api.ENsetlinkvalue(essais[nom], _ETAT, 1)
                        if self._equilibrer()[1]:
                            debit[nom][h] = max(0.0, api.ENgetlinkvalue(essais[nom], _DEBIT) * self.m3h)
                        api.ENsetlinkvalue(essais[nom], _ETAT, 0)
                        faits, passe, chrono = faits + 1, passe + time.perf_counter() - chrono, time.perf_counter()
                    self._relancer_pompes(instant)
                    self._equilibrer()
                if api.ENnextH() <= 0:
                    break
        finally:
            api.ENcloseH()
        return debit, repos, complet


class _Feu:
    """Ouvre le poteau pendant l'incendie et lit ce qu'il donne à chaque pas d'EPANET."""

    def __init__(self, reseau, noeud, debit):
        self.r, self.noeud, self.debit = reseau, noeud, debit
        self.mini, self.pression = np.inf, np.inf

    def avant(self, en_cours):
        api = self.r.wn.api
        if en_cours:   # le réglage remet le limiteur en service
            api.ENsetlinkvalue(self.r.vanne, _REGLAGE, self.debit / self.r.m3h)
        else:
            api.ENsetlinkvalue(self.r.vanne, _ETAT, 0)

    def apres(self, en_cours, equilibre):
        if en_cours and equilibre:
            api = self.r.wn.api
            self.mini = min(self.mini, max(0.0, api.ENgetlinkvalue(self.r.vanne, _DEBIT) * self.r.m3h))
            self.pression = min(self.pression, api.ENgetnodevalue(self.noeud, _PRESSION))


def jonctions(inp_path) -> dict:
    """Plan du réseau et points où un poteau peut être placé."""
    from core.inp_parser import parse_inp_file
    contenu = inventaire(inp_path)
    contenu['jonctions'] = [n['id'] for n in parse_inp_file(inp_path)[0] if n['type'] == 'junction']
    contenu['ouvrages'] = [{c: o[c] for c in ('cle', 'genre', 'id', 'liens', 'arrete')} for o in contenu['ouvrages'] if o['genre'] in ('source', 'reservoir')]
    return contenu


def _nombre(x, decimales=2):
    return None if x is None or not np.isfinite(x) else round(float(x), decimales)


def _effet(bilan, soi) -> tuple[np.ndarray, dict]:
    """Effet sur les autres points. Le total avec l'incendie comprend le cas normal (ADR 0028, point 20)."""
    effet, bas, sec = bilan['effet'].copy(), bilan['bas0'].any(0), bilan['sec0'].any(0)
    autres = np.ones(len(effet), dtype=bool)
    if soi is not None:
        effet[soi], autres[soi] = 0, False
    compte = lambda masque: int((masque & autres).sum())   # noqa: E731
    n = {'avant': compte(bas), 'sec_avant': compte(sec), 'nouveaux_sec': compte((effet == 1) & ~bas), 'nouveaux_bas': compte(effet == 2),
         'deja_sec': compte((effet == 1) & bas), 'deja_bas': compte(effet == 3)}
    n['total'] = n['avant'] + n['nouveaux_sec'] + n['nouveaux_bas']
    return effet, {**n, 'autres': int(autres.sum()), 'sans': round(bilan['totaux']['sans'], 2), 'avec': round(bilan['totaux']['avec'], 2)}


def _un_poteau(c, poteau, demande, a, b) -> dict:
    """Effet compté pendant l'incendie seulement : ensuite, un modèle qui se vide de lui-même fausserait le décompte."""
    avec, feu = c.r.bruler(poteau, demande['debit'], demande['pression'], b, a, b)
    bilan = analyser(c.sans, avec, a, b, c.seuil)
    effet, compte = _effet(bilan, c.r.points.index(poteau) if poteau in c.r.points else None)
    if not np.isfinite(feu.mini):
        raise ArretImpossible(f'EPANET ne trouve pas d\'équilibre pour un incendie au point {poteau}.')
    return {
        'id': poteau, 'tenu': bool(feu.mini >= demande['debit'] - TOLERANCE_M3H), 'debit_mini': _nombre(feu.mini),
        'volume': _nombre(avec.debit[_VANNE][a:b].sum()), 'pression_mini': _nombre(feu.pression), 'effets': compte,
        'effet': _grille(effet, 'u1'), 'pression': _grille(np.clip(np.floor(bilan['p1'].min(0) * 10 + 1e-6), 0, 32000), '<i2'),
        'desequilibre': _heures(c.sans.douteuses | avec.douteuses, a, b, c.depart),
    }


def verifier(arguments) -> dict:
    """Tâche isolée (core.processus_epanet) : débit disponible à chaque poteau et effet d'un incendie à chacun."""
    seuil, duree, debut = float(arguments['seuil']), int(arguments['duree']), arguments.get('debut')
    demande = {'debit': float(arguments['debit']), 'pression': float(arguments['pression'])}
    poteaux = list(dict.fromkeys(str(p) for p in arguments['poteaux']))
    connus = set(jonctions(arguments['inp'])['jonctions'])
    for p in poteaux:
        if p not in connus:
            raise ArretImpossible(f'{p} n\'est pas un point de ce réseau.')
    if len(poteaux) > POTEAUX_MAX:
        raise ArretImpossible(f'Choisissez au plus {POTEAUX_MAX} poteaux à la fois.')
    effectif = ModeleTerrain(arguments['inp'], arguments['donnees'])
    if arguments.get('pas_s'):   # pas déjà étudié et retenu par la simulation normale (ADR 0013)
        effectif.pas = {'modele_s': pas_du_modele(arguments['inp'])[0], 'pas_s': int(arguments['pas_s'])}
    with effectif as modele:
        pda = parametres_pda(modele.chemin, seuil)
        with ReseauIncendie(modele.chemin, pda, []) as r:
            depart = int(round(float(r.wn.getTimeStartTime() or 0) / 3600)) % 24
            c = Comparaison(r, seuil, depart, duree)
            c.preparer(JOUR_H)
            demande_h = c.sans.demande.sum(1)
            pointe = (int(np.argmax(np.round(demande_h, 6))) + depart) % 24
            debut = pointe if debut is None else int(debut)   # une autre heure ne sert qu'aux contrôles
            a = (debut - depart) % JOUR_H
            b = a + duree
            r.poser_poteau()
            if b > JOUR_H:
                c.sans = r.calculer(b)
            chrono, lignes = time.perf_counter(), []
            for k, p in enumerate(poteaux):
                lignes.append(_un_poteau(c, p, demande, a, b))
                ecoule = time.perf_counter() - chrono
                if k == 0 and ecoule * len(poteaux) > BUDGET_S:
                    possible = max(1, int(BUDGET_S / ecoule))
                    raise ArretImpossible(f'Sur ce réseau, choisissez au plus {possible} poteau{"x" if possible > 1 else ""} à la fois : '
                                          f'chaque poteau demande environ {ecoule:.0f} s de calcul.')
            du_jour = {h % JOUR_H for h in range(a, b)}
            debits, repos, complet = r.disponibles(poteaux, r.points if len(r.points) <= POINTS_CARTE_MAX else [], du_jour, demande['pression'])
            horloge = [(h - depart) % JOUR_H for h in range(JOUR_H)]
            fenetre = sorted(du_jour)
            for ligne in lignes:
                p = ligne['id']
                ligne['disponible'] = [_nombre(debits[p][h]) for h in horloge]
                ligne['pression_sans'] = [_nombre(repos[p][h]) for h in horloge]
            p0 = np.maximum(_au_centimetre(c.sans.pression[a:b]), 0)
            sec = (c.sans.demande[a:b] > 0) & (c.sans.fourni[a:b] <= PART_SANS_EAU * c.sans.demande[a:b])
            return {
                'debut': debut, 'pointe': pointe, 'duree': duree, 'seuil': seuil, **{f'{k}_demande': v for k, v in demande.items()},
                'points': r.points, 'pda': pda, 'coefficient': modele.coefficient, 'poteaux': lignes,
                'etat_sans': _grille(np.where(sec.any(0), 2, (p0 < seuil).any(0)), 'u1'),
                'pression_sans': _grille(np.clip(np.floor(p0.min(0) * 10 + 1e-6), 0, 32000), '<i2'),
                'carte': [_nombre(debits[p][fenetre].min(), 1) for p in r.points] if complet else None,
            }

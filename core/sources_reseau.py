"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Ce qu'un modèle dit de ses ressources (ADR 0037) : sources qui servent les abonnés, sources qui n'en remplissent
        qu'une autre, sources fermées, pompes qui puisent directement dans une source, secteurs alimentés par une seule
        conduite. Le sens de l'eau vient d'un calcul EPANET du jour normal ; rien n'est supposé d'un réseau particulier.
"""

import numpy as np

from core.arret_epanet import HEURE_S, ReseauArretable
from core.arret_ouvrage import inventaire

NEGLIGEABLE_M3H = 0.01
PART_ISOLEE = 0.01             # une source qui atteint moins de points que cette part est isolée par un ouvrage fermé
SECTEUR_MIN, SECTEUR_MAX = 0.1, 0.8
_DEBIT, _CLAPET = 8, 0


class ReseauSigne(ReseauArretable):
    """Réseau qui garde le volume signé des liens « suivis », heure par heure : positif dans le sens où le modèle les écrit (m³)."""

    suivis = ()

    def calculer(self, heures, *arguments, **options):
        self.volumes, self._debits, self._instant = {n: np.zeros(heures) for n in self.suivis}, {}, 0
        r = super().calculer(heures, *arguments, **options)
        self._cumuler(heures * HEURE_S)
        return r

    def _cumuler(self, instant):
        for n, q in self._debits.items():
            if instant > self._instant:
                self.volumes[n][self._instant // HEURE_S] += q * (instant - self._instant) / HEURE_S
        self._instant = instant

    def _equilibrer(self):
        instant, equilibre = super()._equilibrer()
        self._cumuler(instant)
        self._debits = {n: self.wn.api.ENgetlinkvalue(self.liens[n], _DEBIT) * self.m3h for n in self.suivis}
        return instant, equilibre


def _parcourir(voisins, depart) -> set:
    vus, pile = set(depart), list(depart)
    while pile:
        for autre, _ in voisins.get(pile.pop(), ()):
            if autre not in vus:
                vus.add(autre)
                pile.append(autre)
    return vus


def _voisins(liens) -> dict:
    v = {}
    for li in liens:
        v.setdefault(li[1], []).append((li[2], li[0]))
        v.setdefault(li[2], []).append((li[1], li[0]))
    return v


class Ressources:
    """departs : {source: liaisons par où elle sert le réseau} ; remplit : {source: sources qu'elle ne fait que remplir} ;
    fermees : {source: liens à ouvrir pour s'en servir} ; pompes : {source: pompes qui y puisent sans réservoir entre les deux} ;
    relais : {source: pompes plus loin sur le même trajet, avant tout réservoir} ; arrivees : {point: eau (m³) que le modèle y
    fait entrer à chaque heure par une demande négative}."""

    def __init__(self, inp_path, pda):
        contenu = inventaire(inp_path)
        self.liens = contenu['liens']
        genre = {o['id']: o['genre'] for o in contenu['ouvrages'] if o['genre'] in ('source', 'reservoir')}
        toutes = [n for n, g in genre.items() if g == 'source']
        self.reservoirs = [n for n, g in genre.items() if g == 'reservoir']
        self.ouverts = [li for li in self.liens if not li[3]]
        self.demandeurs, self.arrivees, self.clapets, sens = self._jour_normal(inp_path, pda, toutes)
        voisins, sources = _voisins(self.ouverts), set(toutes)
        self.fermees = {}
        for s in toutes:
            zone = _parcourir(voisins, [s])
            if len(zone & self.demandeurs) < PART_ISOLEE * len(self.demandeurs):
                a_ouvrir = [li[0] for li in self.liens if li[3] and (li[1] in zone) != (li[2] in zone)]
                if a_ouvrir:
                    self.fermees[s] = a_ouvrir
        self._classer(toutes, sources, sens)
        id_pompes = {o['id'] for o in contenu['ouvrages'] if o['genre'] == 'pompe'}
        self.pompes, self.relais = self._pompes_des_sources(id_pompes, sources)

    def _jour_normal(self, inp_path, pda, sources):
        connues = set(sources)
        with ReseauSigne(inp_path, pda, [li[0] for li in self.liens if (li[1] in connues) != (li[2] in connues)]) as r:
            r.suivis = r.vises
            x = r.calculer(24)
            demandeurs = {n for n, d in zip(r.points, x.demande.max(0), strict=True) if d > 1e-6}
            entrees = {n: np.maximum(-d, 0) for n, d in zip(r.points, x.demande.T, strict=True) if d.sum() < -NEGLIGEABLE_M3H}
            noms = [str(n) for n in r.wn.getLinkNameID()]
            clapets = {n for i, n in enumerate(noms, start=1) if int(r.wn.api.ENgetlinktype(i)) == _CLAPET}
            return demandeurs, entrees, clapets, {n: float(v.sum()) for n, v in r.volumes.items()}

    def _classer(self, toutes, sources, sens):
        """Une liaison compte si elle mène à des abonnés ou à des réservoirs sans passer par une autre source, même si l'eau y entre un
        jour normal : quand les autres sources faiblissent, le sens peut changer."""
        libre = _voisins([li for li in self.ouverts if li[1] not in sources and li[2] not in sources])
        utiles = self.demandeurs | set(self.reservoirs)
        self.departs, self.remplit = {}, {}
        for s in toutes:
            siennes, vers = [], set()
            for li in self.liens:
                if (li[1] == s) == (li[2] == s):
                    continue
                autre = li[2] if li[1] == s else li[1]
                if autre in sources:
                    vers.add(autre)
                    continue
                zone = _parcourir(libre, [autre])
                if s in self.fermees or zone & utiles:
                    siennes.append(li[0])
                elif sens.get(li[0], 0.0) * (1 if li[1] == s else -1) > NEGLIGEABLE_M3H:
                    vers |= {bout for m in self.ouverts for bout, dedans in ((m[1], m[2]), (m[2], m[1])) if dedans in zone and bout in sources and bout != s}
            if siennes:
                self.departs[s] = siennes
            elif vers:
                self.remplit[s] = sorted(vers)
        self.sources = [s for s in toutes if s in self.departs]

    def _pompes_des_sources(self, id_pompes, sources) -> tuple[dict, dict]:
        hors = sources | set(self.reservoirs)
        tous = _voisins([li for li in self.ouverts if not {li[1], li[2]} & hors])
        passants = _voisins([li for li in self.ouverts if li[0] not in id_pompes and not {li[1], li[2]} & hors])
        r, relais = {}, {}
        for s in self.sources:
            siennes = set(self.departs[s])
            bouts = {bout for li in self.ouverts if li[0] in siennes - id_pompes for bout in li[1:3] if bout not in sources}
            zone = _parcourir(passants, bouts) | {s}
            r[s] = [li[0] for li in self.liens if li[0] in id_pompes and li[1] in zone and (li[1] != s or li[0] in siennes)]
            loin = _parcourir(tous, {bout for li in self.ouverts if li[0] in siennes | set(r[s]) for bout in li[1:3] if bout not in hors})
            relais[s] = [li[0] for li in self.liens if li[0] in id_pompes and li[1] in loin and li[0] not in r[s]]
        return r, relais

    def secteurs(self) -> list:
        """[(conduite, points)] : zones qui n'ont qu'une entrée, de 10 à 80 % des points, sans recouvrement, les plus grandes d'abord.

        Une conduite est la seule entrée d'une zone quand aucune boucle ne la contourne : un seul parcours du réseau suffit à les
        trouver toutes (algorithme des ponts de Tarjan), les sources et les réservoirs étant réunis en un même départ.
        """
        racine, voisins = '', {}
        fixes = {*self.sources, *self.reservoirs, *self.arrivees}
        for li in self.ouverts:
            a, b = (racine if n in fixes else n for n in li[1:3])
            if a != b:
                voisins.setdefault(a, []).append((b, li[0]))
                voisins.setdefault(b, []).append((a, li[0]))
        rang, bas, ordre, fin = {racine: 0}, {racine: 0}, [racine], {}
        ponts, pile = [], [(racine, None, iter(voisins.get(racine, ())))]
        while pile:
            n, venu, suite = pile[-1]
            for autre, lien in suite:
                if lien == venu:
                    continue
                if autre in rang:
                    bas[n] = min(bas[n], rang[autre])
                    continue
                rang[autre] = bas[autre] = len(ordre)
                ordre.append(autre)
                pile.append((autre, lien, iter(voisins.get(autre, ()))))
                break
            else:
                pile.pop()
                fin[n] = len(ordre)
                if pile:
                    parent = pile[-1][0]
                    bas[parent] = min(bas[parent], bas[n])
                    if bas[n] > rang[parent]:
                        ponts.append((venu, rang[n], fin[n]))
        cumul = np.concatenate([[0], np.cumsum([n in self.demandeurs for n in ordre])])
        total, choix = cumul[-1], []
        self.desservis = int(total)
        tailles = [(int(cumul[f] - cumul[d]), lien, d, f) for lien, d, f in ponts if lien not in self.clapets]
        for n, lien, d, f in sorted((x for x in tailles if SECTEUR_MIN * total <= x[0] <= SECTEUR_MAX * total), key=lambda x: (-x[0], x[1])):
            if all(f <= d2 or d >= f2 for _, d2, f2 in choix):
                choix.append((lien, d, f))
        return [(lien, [n for n in ordre[d:f] if n in self.demandeurs]) for lien, d, f in choix]

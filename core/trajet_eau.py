"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Trajet de l'eau jusqu'à l'abonné le plus défavorable, pour la figure de publication de la ligne piézométrique.
        Charges, vitesses et marche des pompes sont celles qu'EPANET a calculées : aucune grandeur hydraulique n'est
        recalculée. Même règle que static/js/hp-trajet.js (pages de résultats et galerie) ; décision : ADR 0018.
"""

from __future__ import annotations

import heapq
import math
from typing import Any

EGAL_M = 0.01     # en dessous, deux charges sont tenues pour égales : eau presque immobile
LENTE = 1e-4      # m/s : vitesse plancher, pour ne passer par une eau immobile qu'en dernier recours


class Trajets:
    """Réseau et séries d'un calcul ; `pompes` : {identifiant: [[début, fin, …], …]} relevé par core/ouvrages.py."""

    def __init__(self, noeuds: list[dict], liens: list[dict], sim: dict[str, Any], pompes: dict[str, list] | None = None):
        self.noeuds = {n['id']: n for n in noeuds}
        self.liens = {lien['id']: lien for lien in liens if lien['from'] in self.noeuds and lien['to'] in self.noeuds}
        self.heures = [float(h) for h in sim.get('time_hours') or []]
        self.pressions = sim.get('node_pressure_ts') or {}
        self.vitesses = sim.get('link_velocity_ts') or {}
        self.pompes = pompes or {}
        self.voisins: dict[str, list] = {n: [] for n in self.noeuds}
        for lien in self.liens.values():
            self.voisins[lien['from']].append((lien['id'], lien['to']))
            self.voisins[lien['to']].append((lien['id'], lien['from']))

    def cote(self, noeud: str) -> float:
        n = self.noeuds[noeud]
        return float(n['head'] if n['type'] == 'reservoir' else n['elevation'])

    def charge(self, noeud: str, i: int) -> float:
        serie = self.pressions.get(noeud) or []
        return self.cote(noeud) + float(serie[i]) if i < len(serie) else math.nan

    def vitesse(self, lien: str, i: int) -> float:
        serie = self.vitesses.get(lien) or []
        return abs(float(serie[i])) if i < len(serie) else 0.0

    def _traverse(self, lien: dict, i: int) -> bool:
        """L'eau traverse-t-elle cet ouvrage ? Lu sur la conduite qui le prolonge : son diamètre est souvent fictif."""
        for bout in (lien['from'], lien['to']):
            autres = [j for j, _ in self.voisins[bout] if j != lien['id']]
            if len(autres) == 1 and self.liens[autres[0]]['type'] == 'pipe':
                return self.vitesse(autres[0], i) >= LENTE
        return self.vitesse(lien['id'], i) >= LENTE

    def _duree(self, lien: dict, amont: str, aval: str, i: int) -> float:
        """Durée de passage en secondes ; infinie si l'eau n'y va pas."""
        chute = self.charge(amont, i) - self.charge(aval, i)
        if not math.isfinite(chute):
            return math.inf
        if lien['type'] == 'pump':
            plages = self.pompes.get(lien['id']) if len(self.heures) > 1 else None
            if plages is None:
                marche = chute < 0 and self._traverse(lien, i)
            else:
                h, fin = self.heures[i], self.heures[-1]
                marche = any(p[0] <= h and (h < p[1] or p[1] == fin) for p in plages)
            return 0.0 if lien['from'] == amont and marche else math.inf
        if lien['type'] == 'valve':
            return 0.0 if lien['from'] == amont and self._traverse(lien, i) else math.inf
        v = self.vitesse(lien['id'], i)
        if chute < -EGAL_M or (v < LENTE and (lien.get('ferme') or abs(chute) > EGAL_M)):
            return math.inf
        # Presque sans perte, le signe de la chute n'est plus sûr : passage permis, mais jamais préféré.
        return float(lien.get('length') or 0) / max(v, LENTE) * (10 if chute < 0 else 1)

    def trajet(self, cible: str, i: int) -> dict[str, Any] | None:
        """Trajet le plus rapide jusqu'à ce nœud, depuis un réservoir ou une bâche ; None si aucune eau n'y arrive."""
        durees, suite, faits, tas = {cible: 0.0}, {}, set(), [(0.0, cible)]
        depart = None
        while tas:
            duree, noeud = heapq.heappop(tas)
            if noeud in faits:
                continue
            faits.add(noeud)
            if noeud != cible and self.noeuds[noeud]['type'] != 'junction':
                depart = noeud
                break
            for lien, amont in self.voisins[noeud]:
                d = duree + self._duree(self.liens[lien], amont, noeud, i)
                if amont not in faits and d < durees.get(amont, math.inf):
                    durees[amont], suite[amont] = d, (lien, noeud)
                    heapq.heappush(tas, (d, amont))
        if depart is None:
            return None
        points, x, noeud, lien = [], 0.0, depart, None
        while True:
            charge, cote = self.charge(noeud, i), self.cote(noeud)
            longueur = float(lien.get('length') or 0) if lien and lien['type'] == 'pipe' else 0.0
            x += longueur
            jonction = self.noeuds[noeud]['type'] == 'junction'
            points.append({
                # Terrain connu aux seules jonctions : une bâche n'a que son niveau d'eau, un réservoir la cote de son radier.
                'noeud': noeud, 'type': self.noeuds[noeud]['type'], 'x': x, 'terrain': cote if jonction else None, 'charge': charge,
                'pression': charge - cote, 'lien': lien['id'] if lien else None, 'type_lien': lien['type'] if lien else None,
            })
            if noeud == cible:
                break
            identifiant, noeud = suite[noeud]
            lien = self.liens[identifiant]
        return {'source': depart, 'cible': cible, 'heure': self.heures[i], 'longueur': x, 'points': points}

    def plus_defavorable(self, exclus: set[str]) -> dict[str, Any] | None:
        """Trajet vers la pression la plus basse des jonctions hors `exclus` (sans abonné, altitude douteuse), à son heure."""
        candidats = []
        for identifiant, noeud in self.noeuds.items():
            serie = self.pressions.get(identifiant) or []
            if noeud['type'] == 'junction' and identifiant not in exclus and len(serie):
                candidats.append((float(min(serie)), identifiant))
        for minimum, identifiant in sorted(candidats, key=lambda c: c[0]):
            trajet = self.trajet(identifiant, [float(v) for v in self.pressions[identifiant]].index(minimum))
            if trajet:
                return trajet
        return None

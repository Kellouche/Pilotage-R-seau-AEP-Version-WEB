"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Limite de tentatives sur une fenêtre glissante : connexions échouées et courriels demandés. Compteurs en mémoire,
        propres à chaque processus serveur : avec deux processus, la limite réelle est au plus le double.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque

CLES_MAX = 10_000   # au-delà, les clés expirées sont retirées


class LimiteTentatives:
    """Au plus `maximum` tentatives par clé en `fenetre_s` secondes."""

    def __init__(self, maximum: int, fenetre_s: int):
        self.maximum, self.fenetre_s = maximum, fenetre_s
        self._essais: dict[str, deque[float]] = {}
        self._verrou = threading.Lock()

    def _recents(self, cle: str, maintenant: float) -> deque[float]:
        essais = self._essais.get(cle) or deque()
        while essais and maintenant - essais[0] >= self.fenetre_s:
            essais.popleft()
        return essais

    def attente(self, cle: str, maintenant: float | None = None) -> int:
        """Secondes à attendre avant une nouvelle tentative ; 0 si elle est permise."""
        maintenant = time.monotonic() if maintenant is None else maintenant
        with self._verrou:
            essais = self._recents(cle, maintenant)
            if len(essais) < self.maximum:
                return 0
            return max(1, math.ceil(self.fenetre_s - (maintenant - essais[0])))

    def noter(self, cle: str, maintenant: float | None = None) -> None:
        maintenant = time.monotonic() if maintenant is None else maintenant
        with self._verrou:
            essais = self._recents(cle, maintenant)
            essais.append(maintenant)
            self._essais[cle] = essais
            if len(self._essais) > CLES_MAX:
                self._essais = {c: e for c, e in self._essais.items() if maintenant - e[-1] < self.fenetre_s}

    def effacer(self, cle: str) -> None:
        with self._verrou:
            self._essais.pop(cle, None)

    def vider(self) -> None:
        with self._verrou:
            self._essais.clear()


# Connexion : 10 échecs en 15 min pour une adresse de courriel depuis un même poste, 50 tous postes confondus.
CONNEXION_POSTE = LimiteTentatives(10, 900)
CONNEXION_COMPTE = LimiteTentatives(50, 900)
# Liens d'activation et de réinitialisation : 5 par heure et par adresse de courriel.
COURRIELS = LimiteTentatives(5, 3600)

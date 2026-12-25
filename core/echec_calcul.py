"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Dire en français pourquoi EPANET n'a pas pu mener un calcul à son terme, et à quelle heure il s'est arrêté.
        Aucun résultat n'est produit ici : seule l'heure de l'arrêt est relevée, en rejouant le calcul.
"""

from __future__ import annotations

import logging
import re
import warnings

logger = logging.getLogger(__name__)

_CODE = re.compile(r'\berror (\d+)\b', re.IGNORECASE)
_SANS_SOLUTION = 110
_CAUSES = {
    101: "la mémoire du serveur ne suffit pas",
    223: "le réseau n'a pas assez de nœuds",
    224: "le réseau n'a ni bâche ni réservoir",
    233: "un nœud n'est relié à aucune conduite",
}


def heure_d_arret(wn) -> float | None:
    """Heure (depuis le début du calcul) où EPANET ne trouve plus de solution ; None si elle n'est pas retrouvée."""
    try:   # l'heure n'est qu'un complément du message : son absence ne doit pas remplacer la cause
        with warnings.catch_warnings(record=True) as captures:
            warnings.simplefilter('always')
            wn.api.ENopenH()
            try:
                wn.api.ENinitH(0)
                suite = 1
                while suite > 0:
                    t = wn.api.ENrunH()
                    if any(int(c) == _SANS_SOLUTION for w in captures for c in _CODE.findall(str(w.message))):
                        return t / 3600
                    suite = wn.api.ENnextH()
            finally:
                wn.api.ENcloseH()
    except Exception:
        logger.warning("Heure de l'arrêt d'EPANET introuvable", exc_info=True)
    return None


def _heure(h: float) -> str:
    minutes = round(h * 60)
    return f"{minutes // 60} h" + (f" {minutes % 60:02d}" if minutes % 60 else '')


def expliquer(wn, erreur: str) -> str:
    """Message destiné à l'utilisateur ; le texte d'EPANET reste cité à la fin, pour l'assistance."""
    trouve = _CODE.search(erreur)
    code = int(trouve.group(1)) if trouve else 0
    if code == _SANS_SOLUTION:
        h = heure_d_arret(wn)
        quand = '' if h is None else (" dès le premier instant" if h == 0 else f" à {_heure(h)} de calcul")
        conseil = " Vérifiez les pompes, les vannes et le niveau des réservoirs à cet instant"
        conseil += f", ou choisissez une durée plus courte que {_heure(h)}." if h else "."
        return f"EPANET ne trouve pas de solution hydraulique{quand}.{conseil} (EPANET : {erreur})"
    if code in _CAUSES:
        return f"EPANET n'a pas pu calculer le réseau : {_CAUSES[code]}. (EPANET : {erreur})"
    return f"EPANET n'a pas pu calculer le réseau : {erreur}"

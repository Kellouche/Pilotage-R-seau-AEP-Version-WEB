"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-26
Objet : Calculs d'EPANET déjà faits pendant le travail en cours. Une simulation demande dix fois le même calcul
        (plans, audit, profils, ouvrages…) : il est rendu depuis la mémoire si le modèle ouvert dans EPANET est
        dans un état strictement identique. Rien n'est gardé d'un travail à l'autre.
"""

import hashlib
import os
import tempfile
from collections import OrderedDict
from contextlib import contextmanager

import numpy as np

OCTETS_MAX = 256 * 1024 * 1024
# Codes du toolkit EPANET 2.3, relus en pleine précision : le fichier écrit par EPANET arrondit à 4 décimales.
_NOEUDS = (0, 1)               # altitude, demande de base
_LIENS = (0, 1, 2, 3, 4, 5)    # diamètre, longueur, rugosité, perte singulière, état et consigne de départ
_MULTIPLICATEUR = 4

_memoire = None


@contextmanager
def calculs_en_memoire():
    """Garde les calculs d'EPANET pendant le bloc, puis les oublie."""
    global _memoire
    precedente, _memoire = _memoire, OrderedDict()
    try:
        yield _memoire
    finally:
        _memoire = precedente


@contextmanager
def sans_memoire():
    """Essais en série, dont aucun ne resservira : ils ne doivent pas chasser les calculs gardés."""
    global _memoire
    precedente, _memoire = _memoire, None
    try:
        yield
    finally:
        _memoire = precedente


def active() -> bool:
    return _memoire is not None


def empreinte(wn) -> str:
    """Empreinte de tout ce qui décide du calcul : modèle ouvert, modifié ou non, et mode de demande."""
    api, somme = wn.api, hashlib.sha256()
    descripteur, chemin = tempfile.mkstemp(suffix='.inp', prefix='hp_etat_')
    os.close(descripteur)
    try:
        api.ENsaveinpfile(chemin)
        with open(chemin, 'rb') as f:
            somme.update(f.read())
    finally:
        os.remove(chemin)
    for lire, codes in ((api.ENgetnodevalues, _NOEUDS), (api.ENgetlinkvalues, _LIENS)):
        for code in codes:
            somme.update(np.asarray(lire(code), dtype=float).tobytes())
    somme.update(repr((list(api.ENgetdemandmodel()), float(api.ENgetoption(_MULTIPLICATEUR)),
                       getattr(wn, 'hp_restitution_s', 0), getattr(wn, 'hp_modele', ''))).encode())
    return somme.hexdigest()


def lire(cle, grandeurs):
    """(séries, messages) d'un calcul gardé, en copie ; None s'il manque une grandeur."""
    garde = _memoire.get(cle)
    if garde is None or any(g not in garde[0] for g in grandeurs):
        return None
    _memoire.move_to_end(cle)
    return {g: garde[0][g].copy() for g in ('Time', *grandeurs)}, list(garde[1])


def garder(cle, series: dict, messages) -> None:
    _memoire[cle] = (series, list(messages))
    _memoire.move_to_end(cle)
    while len(_memoire) > 1 and sum(v.nbytes for s, _ in _memoire.values() for v in s.values()) > OCTETS_MAX:
        _memoire.popitem(last=False)

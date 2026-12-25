"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Correction des unités d'un modèle .inp, proposée à partir des constats de core/qualite_modele.py et
        appliquée seulement après confirmation. Deux gestes : convertir la seule grandeur écrite dans une autre
        unité, ou corriger l'unité déclarée dans [OPTIONS] quand tout le fichier est dans l'autre système.
        Le reste du fichier (commentaires, ordre, codage) est conservé à l'octet près. Aucun calcul hydraulique.
"""

import hashlib
import re
import statistics
import tempfile
from pathlib import Path
from typing import Any, Optional

from core.donnees_terrain import nombre
from core.inp_parser import unites_modele
from core.qualite_modele import PIED_M, POUCE_MM, constats, lire_modele, rapport_plan

UNITES_METRIQUES = (('LPS', 'litres par seconde'), ('LPM', 'litres par minute'), ('MLD', 'mégalitres par jour'),
                    ('CMH', 'mètres cubes par heure'), ('CMD', 'mètres cubes par jour'))
UNITES_AMERICAINES = (('GPM', 'gallons par minute'), ('CFS', 'pieds cubes par seconde'), ('MGD', 'millions de gallons par jour'),
                      ('IMGD', 'millions de gallons impériaux par jour'), ('AFD', 'acre-pieds par jour'))

# Constat : (grandeur, facteur vers l'unité attendue par EPANET, unité d'écriture, unité attendue, autre système possible)
CONVERSIONS = {
    'longueurs_pieds': ('longueur', PIED_M, 'pieds', 'mètres', True),
    'longueurs_metres': ('longueur', 1 / PIED_M, 'mètres', 'pieds', True),
    'diametres_pouces': ('diametre', POUCE_MM, 'pouces', 'millimètres', True),
    'diametres_millimetres': ('diametre', 1 / POUCE_MM, 'millimètres', 'pouces', True),
    'diametres_metres': ('diametre', 1000.0, 'mètres', 'millimètres', False),
}
# Séparateurs d'EPANET seulement : lu octet par octet, un « à » contient un caractère que Python prend pour un espace.
_MOT = re.compile(r'[^ \t\r\n]+')
_LIGNE = re.compile(r'[^\n]*\n|[^\n]+')
# Rang de la valeur dans une ligne : [PIPES] nom, de, à, longueur, diamètre ; [VALVES] nom, de, à, diamètre.
_RANGS = {('PIPES', 'longueur'): 3, ('PIPES', 'diametre'): 4, ('VALVES', 'diametre'): 3}


class CorrectionImpossible(ValueError):
    """La correction demandée ne correspond pas au fichier, ou ne donne pas un modèle cohérent."""


def empreinte(contenu: bytes) -> str:
    """Identifie le fichier dont l'effet a été montré : la confirmation ne vaut que pour lui."""
    return hashlib.sha256(contenu).hexdigest()


def _lignes(texte: str):
    """(ligne, section) ; les fins de ligne sont conservées."""
    section = None
    for ligne in _LIGNE.findall(texte):
        mots = _MOT.findall(ligne.partition(';')[0])
        if mots and mots[0].startswith('['):
            section = mots[0].strip('[]').upper()
            yield ligne, None
        else:
            yield ligne, section


def _valeurs_vannes(texte: str) -> list[float]:
    lues = []
    for ligne, section in _lignes(texte):
        mots = _MOT.findall(ligne.partition(';')[0])
        if section == 'VALVES' and len(mots) > 3 and nombre(mots[3]) is not None:
            lues.append(nombre(mots[3]))
    return lues


def _bornes(valeurs: list[float], facteur: float = 1.0) -> Optional[list[float]]:
    return [min(valeurs) * facteur, max(valeurs) * facteur] if valeurs else None


def proposer(inp_path) -> list[dict[str, Any]]:
    """Corrections possibles, avec leur effet chiffré ; vide si aucune unité n'est contredite."""
    modele = lire_modele(inp_path)
    if not modele['conduites']:
        return []
    unite, us = unites_modele(inp_path)
    plan = rapport_plan(modele)
    codes = [c['code'] for c in constats(modele, unite, us, plan) if c['code'] in CONVERSIONS]
    if not codes:
        return []
    texte = Path(inp_path).read_bytes().decode('latin-1')
    lues = {g: [c[g] for c in modele['conduites'] if c[g] is not None] for g in ('longueur', 'diametre')}
    propositions = []
    if len(codes) == 1:
        grandeur, facteur, ecrite, attendue, _ = CONVERSIONS[codes[0]]
        vannes = _valeurs_vannes(texte) if grandeur == 'diametre' else []
        propositions.append({
            'mode': 'valeurs', 'code': codes[0], 'grandeur': grandeur, 'ecrite': ecrite, 'attendue': attendue,
            'conduites': len(lues[grandeur]), 'vannes': len(vannes),
            'avant': _bornes(lues[grandeur] + vannes), 'apres': _bornes(lues[grandeur] + vannes, facteur),
        })
    # Des longueurs égales à celles du plan ne prouvent pas l'unité : le plan d'un modèle américain est souvent en pieds.
    if all(CONVERSIONS[c][4] for c in codes):
        avant_l, avant_d = (PIED_M, POUCE_MM) if us else (1.0, 1.0)
        apres_l, apres_d = (1.0, 1.0) if us else (PIED_M, POUCE_MM)
        propositions.append({
            'mode': 'unite', 'code': None, 'actuelle': unite, 'systeme': 'métrique' if us else 'américain',
            'choix': [{'unite': u, 'nom': n} for u, n in (UNITES_METRIQUES if us else UNITES_AMERICAINES)],
            'diametre_mm': {'avant': _bornes(lues['diametre'], avant_d), 'apres': _bornes(lues['diametre'], apres_d)},
            'longueur_mediane_m': {'avant': statistics.median(lues['longueur']) * avant_l,
                                   'apres': statistics.median(lues['longueur']) * apres_l} if lues['longueur'] else None,
        })
    return propositions


def _convertir(texte: str, grandeur: str, facteur: float) -> str:
    """Multiplie une grandeur ; seules les valeurs concernées changent dans le texte."""
    sortie = []
    for ligne, section in _lignes(texte):
        rang = _RANGS.get((section, grandeur))
        donnees, separateur, commentaire = ligne.partition(';')
        mots = list(_MOT.finditer(donnees))
        valeur = nombre(mots[rang].group()) if rang is not None and len(mots) > rang else None
        if valeur is not None:
            m = mots[rang]
            ligne = donnees[:m.start()] + format(valeur * facteur, '.10g') + donnees[m.end():] + separateur + commentaire
        sortie.append(ligne)
    return ''.join(sortie)


def _declarer_unite(texte: str, unite: str) -> str:
    """Remplace l'unité de [OPTIONS] ; l'ajoute si le fichier n'en donne pas (EPANET prend alors le GPM)."""
    sortie, faite, entete = [], False, None
    for ligne, section in _lignes(texte):
        donnees, separateur, commentaire = ligne.partition(';')
        mots = list(_MOT.finditer(donnees))
        if not faite and section == 'OPTIONS' and len(mots) > 1 and mots[0].group().upper() == 'UNITS':
            ligne = donnees[:mots[1].start()] + unite + donnees[mots[1].end():] + separateur + commentaire
            faite = True
        sortie.append(ligne)
        if entete is None and mots and mots[0].group().upper().startswith('[OPTIONS'):
            entete = len(sortie)
    if not faite:
        fin = '\r\n' if '\r\n' in texte else '\n'
        ajout = f' Units {unite}{fin}'
        if entete is None:
            sortie.insert(0, f'[OPTIONS]{fin}{ajout}{fin}')
        else:
            sortie.insert(entete, ajout)
    return ''.join(sortie)


def corriger(inp_path, mode: str, unite: str = '') -> tuple[bytes, dict[str, Any]]:
    """(contenu corrigé, proposition appliquée) ; le fichier donné n'est pas modifié.

    Le résultat est relu avant d'être rendu : les contradictions d'unités doivent avoir disparu.
    """
    proposition = next((p for p in proposer(inp_path) if p['mode'] == mode), None)
    if proposition is None:
        raise CorrectionImpossible('Cette correction ne correspond pas au modèle.')
    texte = Path(inp_path).read_bytes().decode('latin-1')   # un octet, un caractère : rien n'est perdu
    if mode == 'valeurs':
        grandeur, facteur = CONVERSIONS[proposition['code']][:2]
        nouveau = _convertir(texte, grandeur, facteur)
    else:
        if unite not in [c['unite'] for c in proposition['choix']]:
            raise CorrectionImpossible('Choisissez l\'unité de débit du modèle.')
        nouveau = _declarer_unite(texte, unite)
        proposition = {**proposition, 'unite': unite}
    contenu = nouveau.encode('latin-1')
    with tempfile.TemporaryDirectory() as dossier:
        copie = Path(dossier) / 'modele.inp'
        copie.write_bytes(contenu)
        if proposer(copie):
            raise CorrectionImpossible('Après cette correction, le modèle contient encore une contradiction d\'unités.')
    return contenu, proposition

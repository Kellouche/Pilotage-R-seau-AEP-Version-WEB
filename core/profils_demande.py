"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Profils de demande d'un projet (ADR 0031), écrits comme dans EPANET : un multiplicateur de demande et, au besoin,
        une courbe de 24 coefficients appliquée à la demande de base de chaque nœud. Le profil du modèle (multiplicateur 1,
        courbes du fichier) existe toujours et ne s'enregistre pas. Les autres portent un nom choisi par l'utilisateur et
        sont gardés dans projects/<id>/profils_demande.json. Un profil supprimé ne change pas les calculs déjà faits.
"""

import json
import logging
import re
import threading
from pathlib import Path

from core.epanet_patterns import DEFAULT_SCENARIOS, facteur_demande, profil_type
from core.etat_calcul import remplacer_fichier
from core.profils_reference import PROFILS_REFERENCE, nom_complet, pour_l_atelier

logger = logging.getLogger(__name__)

FICHIER = 'profils_demande.json'
NOM_MODELE = 'Celui du modèle'
NOM_SANS_ENREGISTREMENT = 'Demande modifiée'
CODE_MODELE, CODE_SANS_ENREGISTREMENT = 'NORMAL', 'PROFIL'
MULTIPLICATEUR_MAX, COEFFICIENT_MAX, NOM_MAX, PROFILS_MAX = 10.0, 20.0, 60, 50
COMPARES_MIN, COMPARES_MAX = 2, 4
_IDENTIFIANT = re.compile(r'P[1-9]\d{0,8}')
_INTERDITS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')   # le nom est repris dans des noms de fichiers
_REFERENCES = {p['id'] for p in PROFILS_REFERENCE}
_RESERVES = {NOM_MODELE.lower(), NOM_SANS_ENREGISTREMENT.lower(), 'normal', *(nom_complet(p).lower() for p in PROFILS_REFERENCE)}
_verrou = threading.Lock()


class DemandeInvalide(ValueError):
    """Le profil de demande reçu n'a pas de sens ; le message est destiné à l'utilisateur."""


class ProfilAbsent(LookupError):
    """Le profil demandé n'existe pas ou plus dans ce projet."""


def _nombre(valeur) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise DemandeInvalide('Profil de demande illisible : un nombre est attendu.')
    return float(valeur)


def _lire_nom(valeur) -> str:
    nom = ' '.join(str(valeur or '').split())
    if not nom:
        raise DemandeInvalide('Donnez un nom à ce profil.')
    if len(nom) > NOM_MAX:
        raise DemandeInvalide(f'Le nom du profil ne doit pas dépasser {NOM_MAX} caractères.')
    if _INTERDITS.search(nom):
        raise DemandeInvalide('Le nom du profil ne peut pas contenir / \\ : * ? " < > |')
    return nom


def lire_valeurs(corps) -> dict:
    """{multiplicateur, courbe} contrôlés ; courbe None : celles du modèle, nœud par nœud."""
    if not isinstance(corps, dict):
        raise DemandeInvalide('Profil de demande illisible.')
    multiplicateur = _nombre(corps.get('multiplicateur', 1.0))
    if not 0 < multiplicateur <= MULTIPLICATEUR_MAX:   # NaN et infini refusés aussi
        raise DemandeInvalide(f'Le multiplicateur de demande doit être supérieur à 0, {MULTIPLICATEUR_MAX:g} au plus.')
    courbe = corps.get('courbe')
    if courbe is not None:
        if not isinstance(courbe, list) or len(courbe) != 24:
            raise DemandeInvalide('La courbe de demande doit compter 24 coefficients, un par heure.')
        courbe = [_nombre(v) for v in courbe]
        if not all(0 <= v <= COEFFICIENT_MAX for v in courbe):
            raise DemandeInvalide(f'Chaque coefficient de la courbe doit être un nombre de 0 à {COEFFICIENT_MAX:g}.')
        if not any(courbe):
            raise DemandeInvalide('La courbe de demande est nulle toute la journée.')
    return {'multiplicateur': multiplicateur, 'courbe': courbe}


def lire_demande(corps) -> dict | None:
    """Demande d'un calcul : {nom, multiplicateur, courbe}, ou None pour celle du modèle telle quelle."""
    if not corps:
        return None
    valeurs = lire_valeurs(corps)
    if valeurs['multiplicateur'] == 1 and valeurs['courbe'] is None:
        return None
    return {'nom': _lire_nom(corps.get('nom') or NOM_SANS_ENREGISTREMENT), **valeurs}


def code_demande(scenario) -> str:
    """Code d'un calcul fait avec un profil : il nomme un dossier de résultats, contrairement au nom choisi."""
    code = str(scenario or '').upper()
    return code if _IDENTIFIANT.fullmatch(code) or code in _REFERENCES else CODE_SANS_ENREGISTREMENT


def demande_ancienne(reglages) -> dict | None:
    """Demande équivalente à un scénario et à un profil type proposés avant l'ADR 0031 : mêmes valeurs, même calcul."""
    scenario = str(reglages.get('scenario') or 'NORMAL').upper()
    courbe = profil_type(reglages.get('demand_profile'))
    if scenario == 'NORMAL' and courbe is None:
        return None
    noms = [] if scenario == 'NORMAL' else [(DEFAULT_SCENARIOS.get(scenario) or {}).get('label') or scenario.replace('_', ' ').capitalize()]
    if courbe:
        noms.append(str(reglages['demand_profile']).capitalize())
    return {'nom': ', '.join(noms), 'multiplicateur': facteur_demande(scenario), 'courbe': courbe}


# ---------- Profils enregistrés d'un projet ----------
def _charger(projet) -> dict:
    fichier = Path(projet) / FICHIER
    if not fichier.exists():
        return {'suivant': 1, 'profils': []}
    try:
        lu = json.loads(fichier.read_text(encoding='utf-8'))
        profils = [{'id': str(p['id']), 'nom': str(p['nom']), **lire_valeurs(p)}
                   for p in lu['profils'] if _IDENTIFIANT.fullmatch(str(p['id']))]
        dernier = max([int(p['id'][1:]) for p in profils] + [int(lu.get('suivant') or 1) - 1])
        return {'suivant': dernier + 1, 'profils': profils}
    except (OSError, ValueError, KeyError, TypeError) as erreur:
        # Ne jamais repartir d'une liste vide : le prochain enregistrement effacerait les profils de l'utilisateur.
        logger.error('Profils de demande illisibles (%s) : %s', fichier, erreur)
        raise DemandeInvalide('Les profils de demande de ce projet sont illisibles.') from erreur


def _ecrire(projet, contenu) -> None:
    fichier = Path(projet) / FICHIER
    temporaire = fichier.with_name(f'{FICHIER}.{threading.get_ident()}.tmp')
    temporaire.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding='utf-8')
    remplacer_fichier(temporaire, fichier)


def lister(projet) -> list:
    """Profils enregistrés, dans l'ordre où ils ont été créés : [{id, nom, multiplicateur, courbe}]."""
    return _charger(projet)['profils']


def _nom_libre(nom, profils, sauf=None) -> str:
    nom = _lire_nom(nom)
    if nom.lower() in _RESERVES:
        raise DemandeInvalide('Ce nom est réservé. Choisissez-en un autre.')
    if any(p['nom'].lower() == nom.lower() and p['id'] != sauf for p in profils):
        raise DemandeInvalide('Un profil porte déjà ce nom. Choisissez-en un autre.')
    return nom


def creer(projet, corps) -> dict:
    valeurs = lire_valeurs(corps)
    with _verrou:
        contenu = _charger(projet)
        if len(contenu['profils']) >= PROFILS_MAX:
            raise DemandeInvalide(f'Ce projet compte déjà {PROFILS_MAX} profils. Supprimez-en un avant d\'en ajouter.')
        profil = {'id': f"P{contenu['suivant']}", 'nom': _nom_libre(corps.get('nom'), contenu['profils']), **valeurs}
        contenu['profils'].append(profil)
        contenu['suivant'] += 1   # un identifiant ne resert jamais : d'anciens résultats peuvent le porter
        _ecrire(projet, contenu)
    return profil


def modifier(projet, identifiant, corps) -> dict:
    """Nouveau nom, nouvelles valeurs, ou les deux ; ce qui n'est pas donné ne change pas."""
    if not isinstance(corps, dict):
        raise DemandeInvalide('Profil de demande illisible.')
    with _verrou:
        contenu = _charger(projet)
        profil = _trouver(contenu['profils'], identifiant)
        if 'nom' in corps:
            profil['nom'] = _nom_libre(corps['nom'], contenu['profils'], sauf=profil['id'])
        if 'multiplicateur' in corps or 'courbe' in corps:
            profil.update(lire_valeurs({**profil, **corps}))
        _ecrire(projet, contenu)
    return profil


def supprimer(projet, identifiant) -> dict:
    with _verrou:
        contenu = _charger(projet)
        profil = _trouver(contenu['profils'], identifiant)
        contenu['profils'].remove(profil)
        _ecrire(projet, contenu)
    return profil


def _trouver(profils, identifiant) -> dict:
    trouve = next((p for p in profils if p['id'] == str(identifiant)), None)
    if trouve is None:
        raise ProfilAbsent('Ce profil n\'existe plus dans ce projet. Rechargez la page.')
    return trouve


def profils_a_comparer(projet, codes) -> list:
    """[{code, nom, demande}] des profils cochés, dans l'ordre ; « NORMAL » désigne celui du modèle,
    « R1 » et suivants les profils de référence.

    Les valeurs sont figées ici : modifier ou supprimer un profil ensuite ne change pas la comparaison lancée.
    """
    codes = list(dict.fromkeys(str(c or CODE_MODELE) for c in codes)) if isinstance(codes, list) else []
    if not COMPARES_MIN <= len(codes) <= COMPARES_MAX:
        raise DemandeInvalide(f'Choisissez de {COMPARES_MIN} à {COMPARES_MAX} profils de demande à comparer.')
    profils, retenus = lister(projet) + pour_l_atelier(), []
    for code in codes:
        if code == CODE_MODELE:
            retenus.append({'code': code, 'nom': NOM_MODELE, 'demande': None})
            continue
        try:
            p = _trouver(profils, code)
        except ProfilAbsent as absent:
            raise DemandeInvalide(str(absent)) from absent
        retenus.append({'code': code, 'nom': p['nom'], 'demande': {c: p[c] for c in ('nom', 'multiplicateur', 'courbe')}})
    return retenus

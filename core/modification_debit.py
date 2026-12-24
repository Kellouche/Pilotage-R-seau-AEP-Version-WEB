"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Modification de débit (ADR 0011) : ajouter ou retirer un débit à un nœud ou à tout le réseau.
        Seule la demande écrite dans la copie du modèle .inp change ; EPANET additionne les demandes et
        calcule pressions, vitesses et débits des sources, avant et après. Ce module ne fait que lire
        ces deux calculs : aucune formule hydraulique ici.
"""

import math
from pathlib import Path

from core.donnees_terrain import nombre, sections_inp
from core.limites_pression import DEMANDE_NULLE_LS
from core.modele_inp import (
    MOTIF_CONSTANT,
    UNITES_PAR_LS,
    _temporaire,
    inp_avec_facteur_demande,
    options_inp,
)
from core.series_horaires import selectionner_noeuds_defavorables


class ModificationImpossible(ValueError):
    """La modification demandée est mal saisie ou retirerait plus que ce qui est consommé."""


def lire_modification(brut) -> dict | None:
    """{noeud (None : tout le réseau), debit_ls} depuis les réglages de l'atelier ; None sans modification."""
    if not brut:
        return None
    if not isinstance(brut, dict):
        raise ModificationImpossible('Modification de débit illisible.')
    debit = nombre(brut.get('debit_ls'))
    if debit is None or not math.isfinite(debit):
        raise ModificationImpossible('Saisissez le débit à ajouter ou à retirer, en l/s.')
    if debit == 0:
        return None
    noeud = brut.get('noeud')
    if noeud is not None and (not isinstance(noeud, str) or not noeud.strip()):
        raise ModificationImpossible('Indiquez le nœud dont le débit change.')
    return {'noeud': noeud.strip() if noeud else None, 'debit_ls': debit}


def moyenne(serie, heures) -> float:
    """Moyenne sur la durée simulée d'une série d'EPANET, constante entre deux instants."""
    duree = heures[-1] - heures[0]
    if duree <= 0:
        return serie[0]
    return sum(v * (b - a) for v, a, b in zip(serie, heures, heures[1:], strict=False)) / duree


def _ls(valeur) -> str:
    return f'{valeur:.2f}'.rstrip('0').rstrip('.').replace('.', ',')


def _inp_noeud(inp_path, noeud, debit_ls) -> str:
    """Copie temporaire où le nœud porte une demande de plus ([DEMANDS]) ; EPANET en fait la somme.

    Dès qu'un nœud figure dans [DEMANDS], EPANET ignore sa demande de [JUNCTIONS] : elle y est reportée.
    """
    sections = sections_inp(inp_path)
    unite, motif_defaut, multiplicateur, _ = options_inp(sections)
    motifs = {}
    for mots in sections.get('PATTERNS', []):
        motifs.setdefault(mots[0], []).extend(v for v in (nombre(m) for m in mots[1:]) if v is not None)
    motif_defaut = motif_defaut or '1'
    existantes = [m for m in sections.get('DEMANDS', []) if m[0] == noeud and len(m) > 1]
    lignes = []
    if not existantes:
        propre = next((m for m in sections.get('JUNCTIONS', []) if m[0] == noeud and len(m) > 2), None)
        if propre:
            existantes = [[noeud, *propre[2:4]]]
            lignes.append(' '.join(existantes[0]))
    motif = next((m[2] for m in existantes if len(m) > 2), motif_defaut)
    valeurs = motifs.get(motif) or [1.0]
    facteur_moyen = sum(valeurs) / len(valeurs)
    if facteur_moyen <= 0:
        motif, facteur_moyen = MOTIF_CONSTANT, 1.0
    base = debit_ls * UNITES_PAR_LS.get(unite, 1.0) / (facteur_moyen * multiplicateur)
    lignes.append(f'{noeud} {base:.8g}' + (f' {motif}' if motif in motifs or motif == MOTIF_CONSTANT else ''))

    sortie = Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines()

    def inserer(section, contenu):
        rang = next((i for i, x in enumerate(sortie) if x.strip().upper() == section), None)
        if rang is None:
            fin = next((i for i, x in enumerate(sortie) if x.strip().upper() == '[END]'), len(sortie))
            sortie[fin:fin] = [section, *contenu]
        else:
            sortie[rang + 1:rang + 1] = contenu

    inserer('[DEMANDS]', lignes)
    if motif == MOTIF_CONSTANT and MOTIF_CONSTANT not in motifs:
        inserer('[PATTERNS]', [f'{MOTIF_CONSTANT} 1'])
    return _temporaire(sortie)


def inp_avec_modification(inp_path, modification, avant, mesures_fixes=()) -> str:
    """Copie temporaire du modèle avec le débit ajouté ou retiré ; « avant » : calcul EPANET sans lui.

    Tout le réseau : chaque demande garde sa part et son profil, sauf les nœuds de « mesures_fixes »
    (gros consommateurs mesurés, ADR 0010).
    """
    noeud, debit = modification['noeud'], modification['debit_ls']
    if noeud is not None:
        if noeud not in avant['demande']:
            raise ModificationImpossible(f'Le nœud « {noeud} » n\'existe pas dans le modèle, ou c\'est une source.')
        actuel = moyenne(avant['demande'][noeud], avant['heures'])
        if debit < 0 and actuel + debit < -1e-3:
            raise ModificationImpossible(f'Le nœud {noeud} consomme {_ls(actuel)} l/s en moyenne : impossible d\'en retirer {_ls(-debit)}.')
        return _inp_noeud(inp_path, noeud, debit)
    if avant['modele_demande'] not in ('DDA', ''):
        raise ModificationImpossible('Le modèle utilise une demande dépendante de la pression : modifiez le débit nœud par nœud.')
    actuel = sum(moyenne(v, avant['heures']) for n, v in avant['demande'].items() if n not in mesures_fixes)
    if actuel <= 0:
        raise ModificationImpossible('Le réseau n\'a aucune demande à modifier : choisissez un nœud.')
    if actuel + debit <= 0:
        raise ModificationImpossible(f'Le réseau consomme {_ls(actuel)} l/s en moyenne : impossible d\'en retirer {_ls(-debit)}.')
    return inp_avec_facteur_demande(inp_path, (actuel + debit) / actuel, sauf=mesures_fixes)


def _lecture(sim, noeud, seuils) -> dict:
    """Ce que dit un calcul EPANET, avec les définitions de la page de résultats (min et max sur la durée)."""
    h = sim['heures']
    toutes = {n: sim['pression'][n] for n in sim['demande']}
    sans = {n for n, d in sim['demande'].items() if max(d) <= DEMANDE_NULLE_LS}
    # Le seuil du projet ne juge que les nœuds desservis ; sans aucune demande, il les juge tous.
    jonctions = {n: p for n, p in toutes.items() if n not in sans} or toutes
    pire = selectionner_noeuds_defavorables(toutes, 1, sans_abonne=sans)[0]
    fermees = set(sim.get('fermees', ()))
    pointes = {n: max(v) for n, v in sim['vitesse'].items()}
    return {
        'demande': sum(moyenne(v, h) for v in sim['demande'].values()),
        'demande_noeud': moyenne(sim['demande'][noeud], h) if noeud else None,
        'pression_noeud': min(sim['pression'][noeud]) if noeud else None,
        'sources': {s: moyenne(v, h) for s, v in sim['fourni'].items()},
        'pression_min': min(toutes[pire]),
        'noeud_min': pire,
        'jonctions_sous': sum(min(v) < seuils['seuil'] for v in jonctions.values()),
        'jonctions_dessus': sum(max(v) > seuils['seuil_max'] for v in jonctions.values()),
        'conduites_hors': sum((p < seuils['seuil_vitesse_min'] and n not in fermees) or p > seuils['seuil_vitesse_max']
                              for n, p in pointes.items()),
        'jonctions': len(toutes), 'desservis': len(jonctions),
        'conduites': len(pointes),
    }


def bilan_modification(modification, avant, apres, seuils) -> dict:
    """Avant et après la modification, lus dans deux calculs EPANET ; à garder avec les résultats."""
    noeud = modification['noeud']
    return {**modification, 'seuils': seuils,
            'avant': _lecture(avant, noeud, seuils), 'apres': _lecture(apres, noeud, seuils)}

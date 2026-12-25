"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-25
Objet : Copies temporaires d'un fichier .inp avec des réglages modifiés : profil horaire, facteur de
        demande, gros consommateurs mesurés, durée simulée. Le fichier d'origine n'est jamais modifié ; chaque
        copie est à supprimer par l'appelant (voir core.calage_terrain.ModeleTerrain).
"""

import math
import shutil
import tempfile
from pathlib import Path

from core.donnees_terrain import inp_du_projet, nombre, sections_inp
from core.inp_parser import MARQUE_RESTITUTION

# Unités de débit d'EPANET pour 1 l/s ; GPM est l'unité par défaut d'EPANET.
UNITES_PAR_LS = {
    'CFS': 0.0353147, 'GPM': 15.850323, 'MGD': 0.0228245, 'IMGD': 0.0190053, 'AFD': 0.0700457,
    'LPS': 1.0, 'LPM': 60.0, 'MLD': 0.0864, 'CMH': 3.6, 'CMD': 86.4, 'CMS': 0.001,
}
MOTIF_CONSTANT = 'HP_CONSTANT'
PATTERN_HORAIRE_ID = 'HP_HORAIRE'
MODELE_CALCUL = 'modele_calcul.inp'


def _temporaire(lignes) -> str:
    with tempfile.NamedTemporaryFile('w', suffix='.inp', delete=False, encoding='utf-8') as f:
        f.write('\n'.join(lignes) + '\n')
    return f.name


def options_inp(sections):
    unite, motif, multiplicateur, modele = 'GPM', None, 1.0, 'DDA'
    for mots in sections.get('OPTIONS', []):
        cle = mots[0].upper()
        if cle == 'UNITS' and len(mots) > 1:
            unite = mots[1].upper()
        elif cle == 'PATTERN' and len(mots) > 1:
            motif = mots[1]
        elif cle == 'DEMAND' and len(mots) > 2 and mots[1].upper() == 'MULTIPLIER':
            multiplicateur = nombre(mots[2]) or 1.0
        elif cle == 'DEMAND' and len(mots) > 2 and mots[1].upper() == 'MODEL':
            modele = mots[2].upper()
    return unite, motif, multiplicateur, modele


def inp_avec_consommateurs(inp_path, consommateurs) -> str:
    """Copie temporaire où la demande du nœud devient la consommation mesurée (elle la remplace)."""
    sections = sections_inp(inp_path)
    unite, motif_defaut, multiplicateur, _ = options_inp(sections)
    motifs = {}
    for mots in sections.get('PATTERNS', []):
        motifs.setdefault(mots[0], []).extend(v for v in (nombre(m) for m in mots[1:]) if v is not None)
    motif_defaut = motif_defaut or ('1' if '1' in motifs else None)
    actuels = {m[0]: m[3] for m in sections.get('JUNCTIONS', []) if len(m) > 3}
    actuels.update({m[0]: m[2] for m in reversed(sections.get('DEMANDS', [])) if len(m) > 2})

    remplacements = {}
    for c in consommateurs:
        motif = MOTIF_CONSTANT
        if c['repartition'] == 'profil':
            motif = actuels.get(c['noeud'], motif_defaut)
            motif = motif if motifs.get(motif) else MOTIF_CONSTANT
        valeurs = motifs.get(motif) or [1.0]
        moyenne = sum(valeurs) / len(valeurs)
        if moyenne <= 0:
            motif, moyenne = MOTIF_CONSTANT, 1.0
        base = float(c['debit_ls']) * UNITES_PAR_LS.get(unite, 1.0) / (moyenne * multiplicateur)
        remplacements[c['noeud']] = f'{base:.8g} {motif}'

    sortie, section, motif_ecrit = [], '', False
    for ligne in Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines():
        texte = ligne.split(';', 1)[0].strip()
        if texte.startswith('['):
            section = texte.upper()
            sortie.append(ligne)
            if section == '[PATTERNS]' and not motif_ecrit:
                sortie.append(f'{MOTIF_CONSTANT} 1')
                motif_ecrit = True
            continue
        mots = texte.split()
        if mots and mots[0] in remplacements:
            if section == '[JUNCTIONS]':
                sortie.append(f'{mots[0]} {mots[1]} {remplacements[mots[0]]}')
                continue
            if section == '[DEMANDS]':
                continue
        sortie.append(ligne)
    if not motif_ecrit:
        fin = next((i for i, x in enumerate(sortie) if x.strip().upper() == '[END]'), len(sortie))
        sortie[fin:fin] = ['[PATTERNS]', f'{MOTIF_CONSTANT} 1']
    return _temporaire(sortie)


def inp_avec_pattern_horaire(inp_path, valeurs) -> str:
    """Copie temporaire de l'INP où le profil horaire devient le pattern global.

    Le pattern est ajouté à [PATTERNS], imposé dans [OPTIONS] Pattern et affecté à chaque
    jonction et à chaque demande, pour qu'il s'applique à tout le réseau. « valeurs » donne un
    facteur par heure d'horloge ; il est converti au pas des profils du modèle. Le fichier
    temporaire est à supprimer par l'appelant.
    """
    ident = PATTERN_HORAIRE_ID
    valeurs = _valeurs_au_pas(inp_path, valeurs)
    lignes = Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines()
    bloc = [
        ident + ' ' + ' '.join(f'{float(v):.4f}'.rstrip('0').rstrip('.') for v in valeurs[i:i + 6])
        for i in range(0, len(valeurs), 6)
    ]
    sortie, section, patterns_vus = [], '', False
    for ligne in lignes:
        brut = ligne.strip()
        if brut.startswith('[') and brut.endswith(']'):
            section = brut.upper()
            sortie.append(ligne)
            if section == '[PATTERNS]':
                sortie.extend(bloc)
                patterns_vus = True
            elif section == '[OPTIONS]':
                sortie.append(' Pattern ' + ident)
            continue
        if not brut or brut.startswith(';'):
            sortie.append(ligne)
            continue
        corps = ligne.split(';', 1)[0].rstrip()
        commentaire = ligne[len(corps):]
        parts = corps.split()
        if section == '[PATTERNS]' and parts and parts[0] == ident:
            continue
        if section == '[OPTIONS]' and parts and parts[0].lower() == 'pattern':
            continue
        if section == '[JUNCTIONS]' and len(parts) >= 3:
            while len(parts) < 4:
                parts.append('')
            parts[3] = ident
            sortie.append(' '.join(parts) + commentaire)
            continue
        if section == '[DEMANDS]' and len(parts) >= 2:
            while len(parts) < 3:
                parts.append('')
            parts[2] = ident
            sortie.append(' '.join(parts) + commentaire)
            continue
        sortie.append(ligne)
    if not patterns_vus:
        sortie = [ligne for ligne in sortie if ligne.strip().upper() != '[END]'] + ['[PATTERNS]'] + bloc + ['[END]']
    return _temporaire(sortie)


def inp_avec_facteur_demande(inp_path, facteur, sauf=()) -> str:
    """Copie temporaire de l'INP où les demandes des jonctions sont multipliées par facteur, sauf celles de « sauf ».

    Le fichier temporaire est à supprimer par l'appelant.
    """
    facteur = float(facteur)
    lignes = Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines()
    sortie, section = [], ''
    for ligne in lignes:
        brut = ligne.strip()
        if brut.startswith('[') and brut.endswith(']'):
            section = brut.upper()
            sortie.append(ligne)
            continue
        if not brut or brut.startswith(';'):
            sortie.append(ligne)
            continue
        corps = ligne.split(';', 1)[0].rstrip()
        commentaire = ligne[len(corps):]
        parts = corps.split()
        if parts and parts[0] in sauf and section in ('[JUNCTIONS]', '[DEMANDS]'):
            sortie.append(ligne)
            continue
        if section == '[JUNCTIONS]' and len(parts) >= 3:
            try:
                parts[2] = f'{float(parts[2]) * facteur:.6g}'
            except ValueError:
                pass
        elif section == '[DEMANDS]' and len(parts) >= 2:
            try:
                parts[1] = f'{float(parts[1]) * facteur:.6g}'
            except ValueError:
                pass
        sortie.append(' '.join(parts) + commentaire)
    return _temporaire(sortie)


def duree_du_modele(inp_path) -> float:
    """Durée simulée du modèle, en heures ; 0 pour un calcul en régime permanent (défaut d'EPANET)."""
    return _temps_du_modele(inp_path).get('DURATION', 0.0)


def pas_du_modele(inp_path) -> tuple[int, int]:
    """(pas de calcul réellement utilisé, pas des profils), en secondes.

    EPANET ramène lui-même le pas hydraulique sous ceux des profils et du rapport ; une heure par défaut.
    """
    temps = _temps_du_modele(inp_path)
    hydraulique, profils, rapport = (
        round((temps.get(cle) or 1.0) * 3600) for cle in ('HYDRAULIC TIMESTEP', 'PATTERN TIMESTEP', 'REPORT TIMESTEP'))
    return min(hydraulique, profils, rapport), profils


def duree_proposee(inp_path) -> dict | None:
    """Durée à proposer quand le fichier n'en donne pas (un seul instant) alors que le réseau évolue.

    {heures, raison}, ou None si la durée du modèle convient : durée non nulle, ou réseau sans
    réservoir ni demande variable, pour lequel un instant suffit.
    """
    if duree_du_modele(inp_path) > 0:
        return None
    raisons = []
    valeurs = profil_du_modele(inp_path)['valeurs']
    if max(valeurs) > min(valeurs):
        facteurs = ' à '.join(f'{v:.2f}'.replace('.', ',') for v in (min(valeurs), max(valeurs)))
        raisons.append(f'une demande qui varie dans la journée (facteur {facteurs})')
    cuves = len(sections_inp(inp_path).get('TANKS', []))
    if cuves:
        raisons.append(f'{cuves} réservoir{"s" if cuves > 1 else ""}')
    if not raisons:
        return None
    return {'heures': 24, 'raison': 'Le fichier ne prévoit qu\'un seul instant, mais il contient ' + ' et '.join(raisons)
            + ' : 24 h sont proposées.'}


def inp_avec_duree(inp_path, heures) -> str:
    """Copie temporaire de l'INP avec la durée simulée demandée ([TIMES] Duration).

    Au-delà de leur longueur, EPANET répète les profils. Copie à supprimer par l'appelant.
    """
    ligne_duree = f' Duration {float(heures):g} HOURS'
    sortie, section, ecrite = [], '', False
    for ligne in Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines():
        brut = ligne.strip()
        if brut.startswith('['):
            section = brut.upper()
            sortie.append(ligne)
            if section == '[TIMES]' and not ecrite:
                sortie.append(ligne_duree)
                ecrite = True
            continue
        if section == '[TIMES]' and brut.split(maxsplit=1)[:1] and brut.split(maxsplit=1)[0].upper() == 'DURATION':
            continue
        sortie.append(ligne)
    if not ecrite:
        fin = next((i for i, x in enumerate(sortie) if x.strip().upper() == '[END]'), len(sortie))
        sortie[fin:fin] = ['[TIMES]', ligne_duree]
    return _temporaire(sortie)


def inp_avec_pas(inp_path, pas_s, restitution_s=0) -> str:
    """Copie temporaire de l'INP avec le pas de calcul hydraulique demandé, en secondes (ADR 0013).

    EPANET ramène le pas hydraulique sous celui du rapport : ce dernier est relevé s'il est plus petit.
    « restitution_s » : écart entre deux instants gardés, s'il diffère du pas. Copie à supprimer par l'appelant.
    """
    def duree(secondes):
        return f'{secondes // 3600}:{secondes % 3600 // 60:02d}:{secondes % 60:02d}'

    pas_s = int(pas_s)
    # EPANET s'arrête exactement à chaque instant de rapport, même décalé par une pompe qui démarre.
    rapport = max(pas_s, int(restitution_s) or round((_temps_du_modele(inp_path).get('REPORT TIMESTEP') or 1.0) * 3600))
    bloc = [f' Hydraulic Timestep {duree(pas_s)}', f' Report Timestep {duree(rapport)}']
    if restitution_s:
        bloc.append(f'{MARQUE_RESTITUTION} {int(restitution_s)}')
    sortie, section, ecrit = [], '', False
    for ligne in Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines():
        brut = ligne.strip()
        if brut.startswith('['):
            section = brut.upper()
            sortie.append(ligne)
            if section == '[TIMES]' and not ecrit:
                sortie.extend(bloc)
                ecrit = True
            continue
        if section == '[TIMES]' and (' '.join(brut.upper().split()[:2]) in ('HYDRAULIC TIMESTEP', 'REPORT TIMESTEP')
                                     or brut.startswith(MARQUE_RESTITUTION)):
            continue
        sortie.append(ligne)
    if not ecrit:
        fin = next((i for i, x in enumerate(sortie) if x.strip().upper() == '[END]'), len(sortie))
        sortie[fin:fin] = ['[TIMES]', *bloc]
    return _temporaire(sortie)


def _temps_du_modele(inp_path) -> dict:
    """[TIMES] en heures : DURATION, HYDRAULIC TIMESTEP, PATTERN TIMESTEP, PATTERN START, REPORT TIMESTEP, START CLOCKTIME."""
    temps = {}
    for mots in sections_inp(inp_path).get('TIMES', []):
        mots = [m.upper() for m in mots]
        if mots[0] == 'DURATION' and len(mots) > 1:
            temps['DURATION'] = _heures(mots[1:])
        elif len(mots) > 2 and ' '.join(mots[:2]) in ('HYDRAULIC TIMESTEP', 'PATTERN TIMESTEP', 'PATTERN START', 'REPORT TIMESTEP', 'START CLOCKTIME'):
            valeur = _heures(mots[2:])
            if mots[0] == 'START' and mots[-1] in ('AM', 'PM'):
                valeur = _heures(mots[2:3]) % 12 + (12 if mots[-1] == 'PM' else 0)
            temps[' '.join(mots[:2])] = valeur
    return temps


def _pas_et_decalage(inp_path) -> tuple[float, float]:
    """Pas des profils et heure d'horloge à laquelle commence leur première période."""
    temps = _temps_du_modele(inp_path)
    return temps.get('PATTERN TIMESTEP') or 1.0, temps.get('START CLOCKTIME', 0.0) - temps.get('PATTERN START', 0.0)


def _valeurs_au_pas(inp_path, valeurs) -> list:
    """24 facteurs horaires convertis au pas des profils du modèle, à partir de son heure de départ.

    Le pas est commun à tous les profils (pompes, réservoirs) : on ne le change pas.
    """
    pas, depart = _pas_et_decalage(inp_path)
    if abs(pas - 1.0) < 1e-9 and depart % 24 == 0:
        return list(valeurs)
    # Plus petit nombre de périodes couvrant un nombre entier de jours.
    nombre_periodes = next((n for n in range(1, 24 * 60 + 1) if abs(n * pas / 24 - round(n * pas / 24)) < 1e-9 and n * pas >= 24 - 1e-9), 0)
    if not nombre_periodes:
        raise ValueError(f'Pas des profils du modèle ({pas:g} h) incompatible avec un profil journalier.')

    def moyenne(debut, fin):
        """Moyenne du profil horaire entre deux instants, pour conserver les volumes."""
        total, t = 0.0, debut
        while t < fin - 1e-9:
            suivant = min(math.floor(t + 1e-9) + 1, fin)
            total += valeurs[math.floor(t + 1e-9) % 24] * (suivant - t)
            t = suivant
        return total / (fin - debut)

    return [moyenne(depart + i * pas, depart + (i + 1) * pas) for i in range(nombre_periodes)]


def _heures(mots) -> float:
    """Durée EPANET (« 1:30 », « 2 », « 90 MIN ») en heures."""
    if ':' in mots[0]:
        parties = [nombre(p) or 0.0 for p in mots[0].split(':')]
        return parties[0] + parties[1] / 60 + (parties[2] / 3600 if len(parties) > 2 else 0.0)
    unite = (mots[1] if len(mots) > 1 else 'HOURS').upper()
    diviseur = {'S': 3600.0, 'M': 60.0, 'D': 1 / 24.0}.get(unite[0], 1.0)
    return (nombre(mots[0]) or 0.0) / diviseur


def _moyenne_horaire(valeurs, pas, depart, heure) -> float:
    """Moyenne d'un motif EPANET entre « heure » et l'heure suivante, à l'horloge."""
    total, t = 0.0, float(heure)
    while t < heure + 1 - 1e-9:
        periode = math.floor((t - depart) / pas + 1e-9)
        suivant = min(depart + (periode + 1) * pas, heure + 1)
        total += valeurs[periode % len(valeurs)] * (suivant - t)
        t = suivant
    return total


def demande_du_modele(inp_path, seulement=None, sauf=()) -> dict:
    """Demande du réseau heure par heure : {base_m3h, valeurs, motifs}, telle qu'EPANET la calcule.

    « valeurs » : 24 coefficients, moyenne des motifs de chaque nœud pondérée par sa demande de base. Une demande de
    [DEMANDS] remplace celle de [JUNCTIONS]. Les apports (demandes négatives) ne sont pas de la consommation.
    « seulement » et « sauf » limitent le calcul à certains nœuds. « motifs » : ceux qui servent réellement.
    """
    sections = sections_inp(inp_path)
    unite, motif_defaut, multiplicateur, _ = options_inp(sections)
    motifs = {}
    for mots in sections.get('PATTERNS', []):
        motifs.setdefault(mots[0], []).extend(v for v in (nombre(m) for m in mots[1:]) if v is not None)
    motif_defaut = motif_defaut or '1'
    demandes = {}
    for mots in sections.get('JUNCTIONS', []):
        demandes[mots[0]] = [((nombre(mots[2]) if len(mots) > 2 else 0) or 0.0, mots[3] if len(mots) > 3 else motif_defaut)]
    detaillees = {}
    for mots in sections.get('DEMANDS', []):
        if len(mots) > 1 and mots[0] in demandes:
            detaillees.setdefault(mots[0], []).append((nombre(mots[1]) or 0.0, mots[2] if len(mots) > 2 else motif_defaut))
    demandes.update(detaillees)
    bases = {}
    for noeud, lignes in demandes.items():
        if noeud in sauf or (seulement is not None and noeud not in seulement):
            continue
        for base, motif in lignes:
            if base > 0:
                motif = motif if motifs.get(motif) else None   # motif absent du fichier : demande constante
                bases[motif] = bases.get(motif, 0.0) + base
    if not bases:
        bases = {motif_defaut if motifs.get(motif_defaut) else None: 0.0}
    total = sum(bases.values())
    pas, depart = _pas_et_decalage(inp_path)
    courbes = {m: [_moyenne_horaire(motifs[m], pas, depart, h) for h in range(24)] if m else [1.0] * 24 for m in bases}
    return {
        'base_m3h': total * multiplicateur * 3.6 / UNITES_PAR_LS.get(unite, 1.0),
        'valeurs': [sum(b * courbes[m][h] for m, b in bases.items()) / total for h in range(24)] if total else next(iter(courbes.values())),
        'motifs': [m for m in bases if m],
    }


def profil_du_modele(inp_path) -> dict:
    """Profil de demande du modèle, heure par heure : {id, motifs, valeurs}. « id » : le motif s'il n'y en a qu'un."""
    demande = demande_du_modele(inp_path)
    motifs = demande['motifs']
    return {'id': motifs[0] if len(motifs) == 1 else None, 'motifs': len(motifs), 'valeurs': demande['valeurs']}


def conserver_modele_calcul(projet, inp_effectif, inp_origine) -> None:
    """Garde le modèle réellement calculé : cartes et profils tracés plus tard doivent partir de lui."""
    cible = Path(projet) / MODELE_CALCUL
    if Path(inp_effectif) == Path(inp_origine):
        cible.unlink(missing_ok=True)
    else:
        shutil.copyfile(inp_effectif, cible)


def modele_du_calcul(projet):
    """Modèle du dernier calcul (scénario, durée, profil, calage), sinon le fichier .inp du projet."""
    origine, calcule = inp_du_projet(projet), Path(projet) / MODELE_CALCUL
    if calcule.exists() and (origine is None or calcule.stat().st_mtime >= origine.stat().st_mtime):
        return calcule
    return origine

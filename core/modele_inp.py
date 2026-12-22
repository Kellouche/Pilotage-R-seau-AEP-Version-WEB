"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Copies temporaires d'un fichier .inp avec des demandes modifiées : profil horaire, facteur de
        demande, gros consommateurs mesurés. Le fichier d'origine n'est jamais modifié ; chaque
        copie est à supprimer par l'appelant (voir core.calage_terrain.ModeleTerrain).
"""

import tempfile
from pathlib import Path

from core.donnees_terrain import nombre, sections_inp

# Unités de débit d'EPANET pour 1 l/s ; GPM est l'unité par défaut d'EPANET.
UNITES_PAR_LS = {
    'CFS': 0.0353147, 'GPM': 15.850323, 'MGD': 0.0228245, 'IMGD': 0.0190053, 'AFD': 0.0700457,
    'LPS': 1.0, 'LPM': 60.0, 'MLD': 0.0864, 'CMH': 3.6, 'CMD': 86.4, 'CMS': 0.001,
}
UNITES_US = {'CFS', 'GPM', 'MGD', 'IMGD', 'AFD'}
MOTIF_CONSTANT = 'HP_CONSTANT'
PATTERN_HORAIRE_ID = 'HP_HORAIRE'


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
    jonction et à chaque demande, pour qu'il s'applique à tout le réseau. Le fichier
    temporaire est à supprimer par l'appelant.
    """
    ident = PATTERN_HORAIRE_ID
    lignes = Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines()
    bloc = [
        ident + ' ' + ' '.join(f'{float(v):.4f}'.rstrip('0').rstrip('.') for v in valeurs[i:i + 6])
        for i in range(0, min(len(valeurs), 24), 6)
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


def inp_avec_facteur_demande(inp_path, facteur) -> str:
    """Copie temporaire de l'INP où les demandes des jonctions sont multipliées par facteur.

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


def _heures(mots) -> float:
    """Durée EPANET (« 1:30 », « 2 », « 90 MIN ») en heures."""
    if ':' in mots[0]:
        parties = [nombre(p) or 0.0 for p in mots[0].split(':')]
        return parties[0] + parties[1] / 60 + (parties[2] / 3600 if len(parties) > 2 else 0.0)
    unite = (mots[1] if len(mots) > 1 else 'HOURS').upper()
    diviseur = {'S': 3600.0, 'M': 60.0, 'D': 1 / 24.0}.get(unite[0], 1.0)
    return (nombre(mots[0]) or 0.0) / diviseur


def profil_du_modele(inp_path) -> dict:
    """Pattern de demande par défaut du modèle, lu heure par heure : {id, valeurs} (24 facteurs)."""
    sections = sections_inp(inp_path)
    motifs = {}
    for mots in sections.get('PATTERNS', []):
        motifs.setdefault(mots[0], []).extend(v for v in (nombre(m) for m in mots[1:]) if v is not None)
    motif = options_inp(sections)[1] or '1'
    valeurs, pas = motifs.get(motif) or [1.0], 1.0
    for mots in sections.get('TIMES', []):
        if [m.upper() for m in mots[:2]] == ['PATTERN', 'TIMESTEP'] and len(mots) > 2:
            pas = _heures(mots[2:]) or 1.0
    return {'id': motif if motif in motifs else None, 'valeurs': [valeurs[int(h / pas + 1e-9) % len(valeurs)] for h in range(24)]}

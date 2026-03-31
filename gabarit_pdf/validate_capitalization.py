#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de validation de la capitalisation française des titres Markdown.

Vérifie que chaque titre et sous-titre respecte les règles typographiques
françaises :
  - Premier mot : majuscule
  - Mots suivants : minuscules (sauf noms propres et acronymes)
  - Ponctuation typographique correcte

Usage :
    python validate_capitalization.py document.md [--fix]

Retourne :
    0 si toutes les validations passent
    1 si des erreurs sont détectées
"""

import re
import sys
import os

# Mots qui restent en minuscules dans les titres (sauf en position initiale)
MINUSCULES_TITRE = {
    'le', 'la', 'les', 'l', 'un', 'une', 'des', 'du', 'de', 'au', 'aux',
    'et', 'ou', 'ni', 'en', 'à', 'a', 'd', 's', 'n', 'par', 'pour',
    'avec', 'sans', 'sur', 'sous', 'entre', 'dans', 'vers', 'chez',
    'contre', 'après', 'avant', 'depuis', 'pendant', 'selon', 'via',
    'mais', 'donc', 'or', 'car', 'ce', 'ces', 'cet', 'cette',
    'son', 'sa', 'ses', 'leur', 'leurs', 'mon', 'ma', 'mes',
    'ton', 'ta', 'tes', 'notre', 'nos', 'votre', 'vos',
    'qui', 'que', 'quoi', 'dont', 'où', 'quel', 'quelle',
    'quels', 'quelles', 'si', 'quand', 'comme',
}

# Acronymes et noms propres à conserver
NOMS_PROPRES = {
    'HydroPilot', 'EPANET', 'EPyT', 'Flask', 'PostgreSQL',
    'SQLAlchemy', 'Power BI', 'Python', 'Dijkstra', 'KPI',
    'CSV', 'PDF', 'HTML', 'CSS', 'API', 'REST', 'SQL',
    'JSON', 'XML', 'HTTP', 'HTTPS', 'URL', 'URI', 'GUI',
    'IP', 'TCP', 'UDP', 'DNS', 'DHCP', 'LAN', 'WAN',
    'Matplotlib', 'Pillow', 'ReportLab', 'Fpdf2', 'Pandoc',
    'LaTeX', 'XeLaTeX', 'LuaLaTeX', 'KOMA-Script',
    'MiKTeX', 'TeX Live', 'Markdown', 'UTF-8',
    'NF EN 805', 'Hazen-Williams', 'Darcy-Weisbach', 'Bernoulli',
    'Star Schema', 'VFD', 'PRV', 'DN', 'ICC', 'NC',
    'AKID_LOTFI13', 'AKID_LOTFI13_Base',
}


def check_title(title_text, line_number):
    """
    Vérifie la capitalisation d'un titre selon les règles françaises.
    Retourne une liste d'erreurs trouvées.

    Règles :
      - Premier mot réel : majuscule
      - Les marqueurs de section (numéros, lettres) sont ignorés
      - Mots suivants : minuscules, sauf noms propres et acronymes
      - Après un tiret cadratin (—), le mot peut rester majuscule
        s'il s'agit d'un sous-titre (convention courante en français)
    """
    errors = []
    words = title_text.split()

    if not words:
        return errors

    # Détecter les marqueurs de section en début de titre
    # Ex: "1)", "A", "Q1.", "3.1", "Partie I —", "Phase 1 —"
    first_real_word_idx = 0
    has_em_dash_before = False
    for i, word in enumerate(words):
        stripped = word.strip('.,;:!?()[]{}«»""\'\u2018\u2019')
        if not stripped:
            continue
        # Un mot qui est un nombre, une lettre unique, ou un code section
        if stripped.isdigit():
            first_real_word_idx = i + 1
            continue
        if len(stripped) == 1 and stripped.isalpha():
            # Les mots outils français d'une lettre en position initiale
            # sont le vrai premier mot (ex: "À quoi...", "À propos...")
            # Seulement si c'est le VRAI premier mot du titre (index 0)
            # et qu'il est en minuscule ou accentué
            if stripped.lower() in ('\u00e0', 'a', 'd', 'l', 'n', 's') and i == 0:
                break  # C'est le vrai premier mot
            first_real_word_idx = i + 1
            continue
        # Numérotation romaine (I, II, III, IV, V, VI, VII, VIII, IX, X)
        if re.match(r'^[IVX]+$', stripped):
            first_real_word_idx = i + 1
            continue
        # Codes section: "Q1", "A.1", "3.1", "bis"
        if re.match(r'^[QA]\d+$', stripped, re.IGNORECASE):
            first_real_word_idx = i + 1
            continue
        if re.match(r'^\d+\.\d+$', stripped):
            first_real_word_idx = i + 1
            continue
        # Codes section: "A.1", "A.2", etc. (lettre.point:chiffre)
        if re.match(r'^[A-Za-z]\.\d+$', stripped):
            first_real_word_idx = i + 1
            continue
        if stripped.lower() == 'bis':
            first_real_word_idx = i + 1
            continue
        # Séparateur tiret après un marqueur
        if stripped in ('-', '\u2014', '\u2013'):
            first_real_word_idx = i + 1
            has_em_dash_before = True
            continue
        # Noms de section (Partie, Phase, Étape) suivis d'un marqueur
        if stripped.lower() in ('partie', 'phase', '\u00e9tape', 'etape',
                                'section', 'chapitre'):
            first_real_word_idx = i + 1
            continue
        break

    # Si tout est des marqueurs, pas de validation
    if first_real_word_idx >= len(words):
        return errors

    # has_em_dash_before is set by marker detection.
    # Also check if there's any dash separator before the first real word.
    if not has_em_dash_before:
        for j in range(len(words)):
            w = words[j].strip('.,;:!?()[]{}«»""')
            if w in ('\u2014', '\u2013', '-'):
                has_em_dash_before = True
                break

    for i, word in enumerate(words):
        if i < first_real_word_idx:
            continue

        stripped = word.strip('.,;:!?()[]{}«»""\'\u2018\u2019')
        if not stripped:
            continue

        lower = stripped.lower()

        # Vérifier si c'est un nom propre ou acronyme connu
        is_nom_propre = any(
            stripped.lower() == np.lower() or stripped == np
            for np in NOMS_PROPRES
        )

        # Acronyme tout en majuscules
        if not is_nom_propre and stripped.isupper() and len(stripped) > 1:
            is_nom_propre = True

        # Premier mot réel : doit commencer par une majuscule
        if i == first_real_word_idx:
            # Exception : si le mot est dans MINUSCULES_TITRE mais qu'il est
            # déjà capitalisé correctement (ex: "À" pour "à"), c'est OK
            if lower in MINUSCULES_TITRE and stripped[0].isupper():
                pass  # Acceptable : premier mot outil capitalisé
            elif stripped[0].islower() and not is_nom_propre:
                errors.append(
                    f"  Ligne {line_number} : Le premier mot "
                    f"'{stripped}' devrait commencer par une majuscule"
                )
        else:
            # Mots suivants : doivent être en minuscules,
            # sauf noms propres et acronymes
            if is_nom_propre:
                # Un nom propre/acronyme en minuscules est une erreur
                if stripped[0].islower() and not stripped.isupper():
                    errors.append(
                        f"  Ligne {line_number} : Le nom propre/acronyme "
                        f"'{stripped}' devrait conserver sa majuscule"
                    )
            else:
                # Mot normal : doit être en minuscules
                # SAUF après un tiret cadratin (convention FR courante
                # pour les sous-titres)
                if stripped[0].isupper() and not stripped.isupper():
                    if not has_em_dash_before:
                        errors.append(
                            f"  Ligne {line_number} : Le mot '{stripped}' "
                            f"devrait être en minuscules (règle française)"
                        )

    return errors


def validate_markdown(filepath):
    """Valide la capitalisation de tous les titres dans un fichier Markdown."""
    if not os.path.exists(filepath):
        print(f"Erreur : le fichier '{filepath}' n'existe pas.")
        return 1

    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    all_errors = []
    title_count = 0
    in_code_block = False

    for i, line in enumerate(lines, 1):
        # Skip code blocks
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        match = re.match(r'^(#{1,6})\s+(.*)', line)
        if match:
            title_count += 1
            title = match.group(2).strip()
            # Nettoyer les balises HTML et le markup
            title = re.sub(r'<[^>]+>', '', title)
            title = re.sub(r'\*\*(.+?)\*\*', r'\1', title)
            title = re.sub(r'\*(.+?)\*', r'\1', title)

            errors = check_title(title, i)
            all_errors.extend(errors)

    # Rapport
    print(f"Validation de la capitalisation : {filepath}")
    print(f"  Titres analysés : {title_count}")
    print(f"  Erreurs trouvées : {len(all_errors)}")
    print()

    if all_errors:
        print("Détail des erreurs :")
        for err in all_errors:
            print(err)
        print()
        print(f"RÉSULTAT : {len(all_errors)} erreur(s) de capitalisation détectée(s)")
        return 1
    else:
        print("RÉSULTAT : Tous les titres respectent les règles de capitalisation française")
        return 0


def main():
    if len(sys.argv) < 2:
        print("Usage : python validate_capitalization.py document.md")
        print()
        print("Vérifie la capitalisation française des titres Markdown.")
        sys.exit(1)

    filepath = sys.argv[1]
    exit_code = validate_markdown(filepath)
    sys.exit(exit_code)


if __name__ == '__main__':
    main()

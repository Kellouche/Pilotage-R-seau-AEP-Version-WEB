"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Profils de demande de référence (ADR 0032) : courbes publiées, reprises telles quelles avec leur source, pour un
        modèle sans courbe horaire. Proposées, jamais appliquées d'office. Ne rien ajouter ici sans avoir lu les valeurs
        dans le document cité.
"""

MENTION = ' (profil de référence)'


def _par_tranches(*tranches) -> list:
    """24 coefficients à partir de (heure de fin, coefficient)."""
    courbe = []
    for fin, coefficient in tranches:
        courbe += [coefficient] * (fin - len(courbe))
    return courbe


# Tableau 4, ligne « Biskra ».
_BISKRA = _par_tranches((7, 0.40), (10, 1.40), (13, 2.10), (20, 1.30), (24, 0.40))
# Tableau 1, colonne « 10 000 < N < 50 000 » : pourcentage du volume journalier consommé à chaque heure.
_POURCENTAGES = (1.5, 1.5, 1.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.25, 6.25, 6.25, 6.25, 5, 5, 5.5, 6, 6, 5.5, 5, 4.5, 4, 3, 2, 1.5)

PROFILS_REFERENCE = (
    {
        'id': 'R1', 'nom': 'Biskra, usage domestique', 'multiplicateur': 1.0, 'courbe': _BISKRA,
        'description': 'Mesuré chez 142 abonnés domestiques de Biskra alimentés en continu. Coefficients moyens par tranche '
                       'horaire, sans les pertes du réseau.',
        'source': 'R. Masmoudi, A. Kettab et B. Brémond, « Évaluation des paramètres de fonctionnement et de performance des '
                  'systèmes de distribution d\'eau potable en Algérie. Cas de la région de Biskra », Congrès mondial de '
                  'l\'eau (IWRA), Montpellier, 2008, tableau 4',
        'citation': 'Masmoudi, Kettab et Brémond, 2008, tableau 4',
        'lien': 'https://iwra.org/proceedings/congress/resource/abs354_article.pdf',
    },
    {
        'id': 'R2', 'nom': 'Ville de 10 000 à 50 000 habitants', 'multiplicateur': 1.0,
        'courbe': [round(p * 24 / 100, 4) for p in _POURCENTAGES],
        'description': 'Valeurs de dimensionnement enseignées en Algérie, sans campagne de mesure citée.',
        'source': 'S. Guergazi, « Les réservoirs », cours d\'alimentation en eau potable, Université de Biskra, 2024-2025, '
                  'tableau 1',
        'citation': 'Guergazi, Université de Biskra, 2024-2025, tableau 1',
        'lien': 'https://elearning.univ-biskra.dz/moodle2024/pluginfile.php/790317/mod_resource/content/1/Les%20R%C3%A9servoirs.pdf',
    },
)


def nom_complet(profil) -> str:
    """Nom repris dans les résultats : la mention dit que la courbe ne vient ni du modèle ni de mesures sur ce réseau."""
    return profil['nom'] + MENTION


def source_de(courbe) -> str:
    """Source publiée d'une courbe ; vide si ce n'est pas, à l'identique, celle d'un profil de référence."""
    if not courbe or len(courbe) != 24:
        return ''
    return next((p['source'] for p in PROFILS_REFERENCE
                 if all(abs(a - b) < 1e-6 for a, b in zip(courbe, p['courbe'], strict=True))), '')


def pour_l_atelier() -> list:
    return [{**p, 'nom': nom_complet(p)} for p in PROFILS_REFERENCE]

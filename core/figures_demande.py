"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-24
Objet : Figures produites à la demande depuis un calcul enregistré : figure dans un style choisi,
        lot de figures à 300 DPI, profils de perte de charge. Exécutées dans leur propre processus
        (core.processus_epanet) : ni EPANET ni matplotlib ne supportent deux requêtes simultanées.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from core.modele_inp import modele_du_calcul
from core.results_manager import load_results

DOSSIER_300_DPI = 'graphiques_300_dpi'
DPI_MIN, DPI_MAX = 72, 600
TEXTE_MIN, TEXTE_MAX = 4, 40   # points ; à 400, une figure dépasse 300 millions de pixels
NB_BARRES = 15


def _projet(arguments: dict[str, Any]) -> Path:
    return Path('projects') / arguments['project_id']


def _lignes_seuils(seuils: dict, grandeur: str) -> list | None:
    """Traits horizontaux des seuils du calcul enregistré ; aucun seuil n'est inventé."""
    from core.plot_layout import formater_nombre
    if grandeur == 'pression':
        definitions = [('pression_min', '#d62728', 'Seuil minimal', 'm', ()), ('pression_max', '#2ca02c', 'Seuil maximal', 'm', ())]
    else:
        definitions = [('vitesse_min', '#d97706', 'Seuil bas', 'm/s', (2,)), ('vitesse_max', '#dc2626', 'Seuil haut', 'm/s', (2,))]
    lignes = [
        {'value': seuils[cle], 'color': couleur, 'style': '--',
         'label': f'{libelle} ({formater_nombre(seuils[cle], *decimales)} {unite})'}
        for cle, couleur, libelle, unite, decimales in definitions if seuils.get(cle) is not None
    ]
    return lignes or None


def _contenu_figure(nom: str, sim: dict, seuils: dict) -> dict | None:
    """Titre, séries et axes de la figure reconnue d'après son nom ; None si elle n'est pas traçable ici."""
    from core.series_horaires import selectionner_conduites_defavorables, selectionner_noeuds_defavorables
    heures = list(sim.get('time_hours') or [])
    sources, sans = set(sim.get('source_node_ids') or ()), set(sim.get('sans_abonne_ids') or ())
    ecartes = sources | sans   # la plage du projet ne s'applique ni aux réservoirs ni aux points sans abonné

    def horaire(series, choix, absolu):
        valeurs = [[abs(float(v)) if absolu else float(v) for v in series[i]] for i in choix]
        n = max((len(s) for s in valeurs), default=len(heures))
        return (heures[:n] if len(heures) >= n else list(range(n))), valeurs

    if 'pressure_time_series' in nom and sim.get('node_pressure_ts'):
        choix = selectionner_noeuds_defavorables(sim['node_pressure_ts'], exclure=sources, sans_abonne=sans)
        x, y = horaire(sim['node_pressure_ts'], choix, False)
        return {'title': 'Pressions horaires aux jonctions les plus défavorables', 'x_data': x, 'y_data': y, 'labels': choix,
                'x_label': 'Temps (h)', 'y_label': 'Pression (m)', 'horizontal_lines': _lignes_seuils(seuils, 'pression')}
    if 'velocity_time_series' in nom and sim.get('link_velocity_ts'):
        choix = selectionner_conduites_defavorables(sim['link_velocity_ts'])
        x, y = horaire(sim['link_velocity_ts'], choix, True)
        return {'title': 'Vitesses horaires dans les conduites les plus défavorables', 'x_data': x, 'y_data': y, 'labels': choix,
                'x_label': 'Temps (h)', 'y_label': 'Vitesse (m/s)', 'horizontal_lines': _lignes_seuils(seuils, 'vitesse')}
    if 'comparatif_pressions' in nom and sim.get('pressure_node_ids') and sim.get('pressures'):
        valeurs = sorted(v for n, v in zip(sim['pressure_node_ids'], sim['pressures']) if n not in ecartes)[:NB_BARRES]
        return {'title': 'Pressions comparées des jonctions les plus défavorables', 'x_data': list(range(len(valeurs))),
                'y_data': [valeurs], 'labels': ['Pression (m)'], 'x_label': 'Jonction', 'y_label': 'Pression (m)',
                'horizontal_lines': _lignes_seuils(seuils, 'pression')}
    if 'comparatif_vitesses' in nom and sim.get('velocity_link_ids') and sim.get('velocities'):
        valeurs = sorted(sim['velocities'], reverse=True)[:NB_BARRES]
        return {'title': 'Vitesses comparées des conduites les plus défavorables', 'x_data': list(range(len(valeurs))),
                'y_data': [valeurs], 'labels': ['Vitesse (m/s)'], 'x_label': 'Conduite', 'y_label': 'Vitesse (m/s)',
                'horizontal_lines': _lignes_seuils(seuils, 'vitesse')}
    if 'statistiques_pression' in nom and sim.get('node_pressure_stats'):
        stats = sorted((s for n, s in sim['node_pressure_stats'].items() if n not in ecartes), key=lambda s: s.get('min', 0))[:NB_BARRES]
        return {'title': 'Statistiques de pression par nœud', 'x_data': list(range(len(stats))),
                'y_data': [[s.get(cle, float('nan')) for s in stats] for cle in ('avg', 'min', 'max')],
                'labels': ['Moyenne', 'Minimale', 'Maximale'], 'x_label': 'Jonction', 'y_label': 'Pression (m)',
                'horizontal_lines': _lignes_seuils(seuils, 'pression')}
    return None


def adopter_limite_physique(arguments: dict[str, Any]) -> None:
    """Les notes des figures emploient la limite de pression du modèle calculé (ADR 0020)."""
    from core.pression_vapeur import adopter
    adopter(modele_du_calcul(_projet(arguments)))


def figure_avec_style(arguments: dict[str, Any]) -> dict[str, Any]:
    """Retrace une figure avec le style reçu ; « regeneree » est faux si elle ne peut pas l'être."""
    from core.high_res_output import _generate_high_res_curve
    from core.inp_parser import completer_roles
    from core.series_horaires import seuils_projet
    cible = Path(arguments['cible'])
    try:
        resultats = load_results(_projet(arguments), load_export=True)
    except Exception:
        return {'regeneree': False}
    sim = completer_roles(resultats.get('simulation') or {}, modele_du_calcul(_projet(arguments)))
    contenu = _contenu_figure(arguments['nom'], sim, seuils_projet(resultats.get('params_used') or {}))
    if contenu is None:
        return {'regeneree': False}
    _generate_high_res_curve(output_dir=cible.parent, filename=cible.stem, style=arguments['style'], **contenu)
    return {'regeneree': True}


def figures_300_dpi(arguments: dict[str, Any]) -> dict[str, Any]:
    """Retrace le lot de figures sur le modèle réellement calculé.

    Les figures en place ne sont remplacées qu'une fois le nouveau lot complet.
    """
    from core.high_res_output import generate_high_res_outputs
    projet = _projet(arguments)
    resultats = load_results(projet, load_export=True)
    cible = projet / 'outputs' / DOSSIER_300_DPI
    with tempfile.TemporaryDirectory(prefix='hp_figures_', ignore_cleanup_errors=True) as temporaire:
        generate_high_res_outputs(
            project_id=arguments['project_id'],
            sim_snapshot=resultats.get('simulation') or {},
            base_output_dir=temporaire,
            config_overrides={
                'genererGraphiquesHauteResolution': True,
                'params_used': dict(resultats.get('params_used') or {}),
                'inp_path': str(modele_du_calcul(projet) or ''),
                'ouvrages': resultats.get('ouvrages'),
                'altitudes_douteuses': ((resultats.get('limites_pression') or {}).get('altitudes') or {}).get('noeuds') or [],
            },
        )
        produits = [f for f in (Path(temporaire) / DOSSIER_300_DPI).rglob('*') if f.is_file()]
        for fichier in produits:
            destination = cible / fichier.relative_to(Path(temporaire) / DOSSIER_300_DPI)
            destination.parent.mkdir(parents=True, exist_ok=True)
            provisoire = destination.with_name(destination.name + '.tmp')
            shutil.copyfile(fichier, provisoire)
            os.replace(provisoire, destination)
    return {'nombre': sum(f.suffix == '.png' for f in produits), 'dossier': cible.as_posix()}


def profils_perte_de_charge(arguments: dict[str, Any]) -> dict[str, Any]:
    """Trace les profils de perte de charge du dernier calcul ; chemins relatifs à outputs."""
    from core.pressure_loss_profiles import generate_all_pressure_loss_profiles
    sorties = _projet(arguments) / 'outputs'
    fichiers = generate_all_pressure_loss_profiles(
        _projet(arguments), output_dir=sorties / 'courbes' / 'pression_vitesse',
        max_profiles=5, show_pressure=True, show_segments=True,
    )
    return {'fichiers': [{'nom': f.stem, 'chemin': f.relative_to(sorties).as_posix(), 'taille': f.stat().st_size}
                         for f in map(Path, fichiers)]}

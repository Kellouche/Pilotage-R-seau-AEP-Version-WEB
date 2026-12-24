#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-24
Objet : Cartes des profils critiques (simulation source seule ou ensemble) et génération
        des profils de perte de charge qui leur sont associés.
        Préparation des données extraite dans core/profils_critiques.py.
        Scénarios source seule en demande dépendante de la pression (PDA, ADR 0009) avec le
        seuil de pression du projet ; le scénario ensemble reste en demande imposée (DDA).

Profils critiques - scénarios hydrauliques réels :
1) Chaque réservoir agit seul (autres réservoirs hors service).
2) Tous les réservoirs actifs ensemble.

Usage:
  python scripts/visualize_branches_critiques.py projects/AKID_LOTFI --top-per-zone 5
"""

from __future__ import annotations

import argparse
import math
import shutil
import sys
import tempfile
from pathlib import Path

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.carte_habillage import coin_le_plus_libre, placer_etiquette
from core.donnees_terrain import inp_du_projet
from core.limites_pression import parametres_pda
from core.plot_layout import (
    apply_standard_layout,
    create_standard_figure,
    formater_nombre,
    formater_scenario,
    habiller_carte,
    habiller_figure,
    libelle_pression_negative,
    notes_pression_negatives,
    sauvegarder_figure,
    tighten_axes,
)
from core.profils_critiques import (
    _export_profile_csv,
    _links_touching_reservoirs,
    _norm_id,
    _safe_name,
    _select_top,
    _simulate_profiles_for_sources,
    _write_inp_with_closed_links,
    ecrire_bilan_epanet,
    parse_inp_coordinates,
    parse_links,
    parse_section_ids,
)
from core.pressure_loss_profiles import (
    export_profiles_csv,
    load_profiles_from_branch_data,
    plot_pressure_loss_profiles,
)

# Configuration globale des polices pour les graphiques
# Utiliser les paramètres directs (fontsize, fontweight) au lieu de fontdict
TITLE_FONTSIZE = 13
TITLE_FONTWEIGHT = 'bold'
SUBTITLE_FONTSIZE = 11
LABEL_FONTSIZE = 10
LEGEND_FONTSIZE = 8

# Longueur max des titres avant retour à la ligne
MAX_TITLE_LENGTH = 60

# Couleurs professionnelles - palette cohérente pour présentations techniques
ZONE_COLORS = [
    "#1e40af",  # Bleu foncé professionnel
    "#0d9488",  # Teal
    "#6366f1",  # Indigo
    "#0891b2",  # Cyan
    "#8b5cf6",  # Violet
    "#14b8a6",  # Teal clair
]

# Configuration matplotlib globale - Style professionnel
mpl.rcParams['font.family'] = 'DejaVu Sans'
mpl.rcParams['axes.titleweight'] = 'bold'
mpl.rcParams['axes.labelweight'] = 'normal'
mpl.rcParams['figure.titleweight'] = 'bold'
mpl.rcParams['axes.linewidth'] = 1.2
mpl.rcParams['grid.alpha'] = 0.3
mpl.rcParams['grid.linewidth'] = 0.5

REPORT_FIGSIZE = (14.8, 8.2)


def _wrap_title(title: str, max_len: int = MAX_TITLE_LENGTH) -> str:
    """Coupe un titre long en plusieurs lignes."""
    if len(title) <= max_len:
        return title
    words = title.split()
    lines = []
    current_line = []
    current_len = 0
    for word in words:
        if current_len + len(word) + 1 > max_len and current_line:
            lines.append(" ".join(current_line))
            current_line = [word]
            current_len = len(word)
        else:
            current_line.append(word)
            current_len += len(word) + 1
    if current_line:
        lines.append(" ".join(current_line))
    return "\n".join(lines)


def _draw_map(
    output_png: Path,
    output_txt: Path,
    title: str,
    coordinates: dict[str, tuple[float, float]],
    pipes: list[tuple[str, str, str]],
    pumps: list[tuple[str, str, str]],
    valves: list[tuple[str, str, str]],
    reservoirs: list[str],
    tanks: list[str],
    branches: dict,
    selected: dict[str, list[tuple[str, float, float]]],
    scenario_name: str | None = None,
    add_title: bool = True,
    add_branding: bool = True,
):
    # Remove stale artifacts first so users never read old content.
    try:
        output_png.unlink(missing_ok=True)
    except Exception:
        pass
    try:
        output_txt.unlink(missing_ok=True)
    except Exception:
        pass

    fig, ax, ax_leg = create_standard_figure(has_legend=False)
    title_txt = f"{title} | Scénario : {formater_scenario(scenario_name)}" if scenario_name else title
    fit_x = []
    fit_y = []

    for _, n1, n2 in pipes:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]
            x2, y2 = coordinates[n2]
            ax.plot([x1, x2], [y1, y2], color="#94a3b8", linewidth=1.0, alpha=0.6, zorder=1)
    ax.scatter(
        [xy[0] for xy in coordinates.values()],
        [xy[1] for xy in coordinates.values()],
        c="#64748b",
        s=12,
        alpha=0.5,
        zorder=2,
    )

    legend_handles = []
    legend_labels = []

    # Organes speciaux (seulement presents)
    if reservoirs:
        rx = [coordinates[n][0] for n in reservoirs if n in coordinates]
        ry = [coordinates[n][1] for n in reservoirs if n in coordinates]
        if rx:
            fit_x.extend(rx)
            fit_y.extend(ry)
            h = ax.scatter(rx, ry, marker="s", c="#0f766e", s=100, edgecolors="#134e4a", linewidth=1.0, zorder=7)
            legend_handles.append(h); legend_labels.append("Réservoirs")
    if tanks:
        tx = [coordinates[n][0] for n in tanks if n in coordinates]
        ty = [coordinates[n][1] for n in tanks if n in coordinates]
        if tx:
            fit_x.extend(tx)
            fit_y.extend(ty)
            h = ax.scatter(tx, ty, marker="D", c="#0369a1", s=90, edgecolors="#164e63", linewidth=1.0, zorder=7)
            legend_handles.append(h); legend_labels.append("Bâches")
    pump_x, pump_y = [], []
    for _, n1, n2 in pumps:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]; x2, y2 = coordinates[n2]
            pump_x.append((x1 + x2) * 0.5); pump_y.append((y1 + y2) * 0.5)
    if pump_x:
        h = ax.scatter(pump_x, pump_y, marker="^", c="#b91c1c", s=100, edgecolors="#7f1d1d", linewidth=1.0, zorder=7)
        legend_handles.append(h); legend_labels.append("Pompes")
    valve_x, valve_y = [], []
    for _, n1, n2 in valves:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]; x2, y2 = coordinates[n2]
            valve_x.append((x1 + x2) * 0.5); valve_y.append((y1 + y2) * 0.5)
    if valve_x:
        h = ax.scatter(valve_x, valve_y, marker="P", c="#9333ea", s=100, edgecolors="#581c87", linewidth=1.0, zorder=7)
        legend_handles.append(h); legend_labels.append("Vannes")

    zone_colors = ZONE_COLORS
    prof_legend = False
    source_legend_handles = []
    source_legend_labels = []
    terminaux_a_etiqueter = []
    pressions_negatives = []
    min_drop_m = 1e-3
    for zidx, src in enumerate(sorted(selected.keys())):
        src_profiles = [
            x
            for x in list(selected.get(src, []))
            if math.isfinite(float(x[1])) and float(x[1]) >= min_drop_m and round(float(x[1]), 3) > 0.0
        ]
        if not src_profiles:
            continue
        color = zone_colors[zidx % len(zone_colors)]
        # Entree de legende par source (utile surtout pour le cas ensemble).
        h_src = ax.plot([], [], color=color, linewidth=2.0)[0]
        source_legend_handles.append(h_src)
        source_legend_labels.append(f"Profils depuis {src}")
        for pidx, (target, _md, _l) in enumerate(src_profiles, start=1):
            rows = branches[target]["rows"]
            xs = [coordinates[r["noeud"]][0] for r in rows if r["noeud"] in coordinates]
            ys = [coordinates[r["noeud"]][1] for r in rows if r["noeud"] in coordinates]
            if len(xs) < 2:
                continue
            fit_x.extend(xs)
            fit_y.extend(ys)
            label = "Critical profiles" if not prof_legend else None
            prof_legend = True
            ax.plot(xs, ys, color=color, linewidth=2.0, alpha=0.9, zorder=6, label=label)
            ex, ey = xs[-1], ys[-1]
            ax.scatter(ex, ey, c=color, s=80, marker="*", edgecolors="white", linewidth=0.8, zorder=8)
            try:
                pression = float(rows[-1].get("pression_m"))
            except (TypeError, ValueError):
                pression = None
            if pression is None:
                texte = target
            elif pression < 0:
                texte = f"{target} · {libelle_pression_negative(pression)}"
            else:
                texte = target + " · " + formater_nombre(pression) + " m"
            if pression is not None and pression < 0:
                pressions_negatives.append(pression)
            terminaux_a_etiqueter.append((ex, ey, texte, color))

    h_full = ax.plot([], [], color="#94a3b8", linewidth=1.0, alpha=0.6)[0]
    legend_handles.insert(0, h_full); legend_labels.insert(0, "Réseau complet")
    h_nodes = ax.scatter([], [], c="#6b7280", s=7, alpha=0.45)
    legend_handles.insert(1, h_nodes); legend_labels.insert(1, "Autres jonctions")
    if prof_legend and not source_legend_handles:
        h_prof = ax.plot([], [], color=zone_colors[0], linewidth=2.0)[0]
        legend_handles.append(h_prof); legend_labels.append("Profils critiques")
    if source_legend_handles:
        legend_handles.extend(source_legend_handles)
        legend_labels.extend(source_legend_labels)
    coin_legende = coin_le_plus_libre((coordinates or {}).values())
    ancrage = {
        "bas-gauche": (0.02, 0.02), "bas-droite": (0.98, 0.02),
        "haut-gauche": (0.02, 0.98), "haut-droite": (0.98, 0.98),
    }[coin_legende]
    ax.legend(
        legend_handles,
        legend_labels,
        loc={"bas-gauche": "lower left", "bas-droite": "lower right",
             "haut-gauche": "upper left", "haut-droite": "upper right"}[coin_legende],
        bbox_to_anchor=ancrage,
        ncol=min(3, max(1, len(legend_labels))),
        borderaxespad=0.3,
        fontsize=LEGEND_FONTSIZE,
        framealpha=0.95,
        fancybox=False,
        edgecolor="#cccccc",
        shadow=False,
    )

    if fit_x and fit_y:
        xmin, xmax = min(fit_x), max(fit_x)
        ymin, ymax = min(fit_y), max(fit_y)
        all_x = [xy[0] for xy in coordinates.values()] if coordinates else fit_x
        all_y = [xy[1] for xy in coordinates.values()] if coordinates else fit_y
        network_xspan = max(1.0, max(all_x) - min(all_x))
        network_yspan = max(1.0, max(all_y) - min(all_y))
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        pad_x = max(0.02 * network_xspan, 0.08 * xspan)
        pad_y = max(0.02 * network_yspan, 0.08 * yspan)
        ax.set_xlim(xmin - pad_x, xmax + pad_x)
        ax.set_ylim(ymin - pad_y, ymax + pad_y)
    elif coordinates:
        xs = [xy[0] for xy in coordinates.values()]
        ys = [xy[1] for xy in coordinates.values()]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        ax.set_xlim(xmin - 0.005 * xspan, xmax + 0.005 * xspan)
        ax.set_ylim(ymin - 0.005 * yspan, ymax + 0.005 * yspan)
    # Étiquettes des terminaux : placées après les limites, sans chevauchement.
    places = []
    xlim, ylim = ax.get_xlim(), ax.get_ylim()
    for ex, ey, texte, color in terminaux_a_etiqueter:
        position = placer_etiquette(ex, ey, texte, places, xlim, ylim)
        ax.annotate(
            texte,
            (ex, ey),
            xytext=position,
            textcoords="data",
            ha="left",
            va="bottom",
            fontsize=7,
            color=color,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.9, edgecolor=color),
            annotation_clip=True,
            zorder=12,
        )

    # If no profile was plotted, state it explicitly on the figure.
    if not prof_legend:
        ax.text(
            0.5,
            0.03,
            "Aucun profil critique significatif pour ce scenario (chute arrondie <= 0.000 m).",
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=9,
            color="#374151",
            bbox={"facecolor": "white", "edgecolor": "#9ca3af", "alpha": 0.9, "boxstyle": "round,pad=0.25"},
            zorder=20,
        )

    ax.set_aspect("equal", adjustable="box")
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    segments_unite = []
    for _target, _branche in (branches or {}).items():
        _rows = _branche.get("rows") or []
        for _avant, _apres in zip(_rows, _rows[1:]):
            try:
                _longueur = (float(_apres.get("distance_km", 0)) - float(_avant.get("distance_km", 0))) * 1000
            except (TypeError, ValueError):
                _longueur = None
            segments_unite.append({
                "link_id": _avant.get("segment"),
                "from": _avant.get("noeud"),
                "to": _apres.get("noeud"),
                "length_m": _longueur,
            })
    habiller_carte(
        ax,
        reseau={"node_coords": coordinates or {}, "segments": segments_unite},
        coins_reserves=(coin_legende,),
    )
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.0)
        spine.set_color("#64748b")
    # Branding standardisé au-dessus du cadre (à l'extérieur)
    apply_standard_layout(fig)
    note_negative = "\n".join(notes_pression_negatives(pressions_negatives)) or None
    habiller_figure(fig, _wrap_title(title_txt) if add_title else None, note_pied=note_negative, signature=add_branding)
    sauvegarder_figure(fig, output_png, dpi=300, bbox_inches=None)
    plt.close(fig)

    with output_txt.open("w", encoding="utf-8", newline="") as f:
        f.write(f"{title}\n")
        f.write(f"Programme: {PROGRAM_NAME}\n")
        f.write(f"Auteur: {AUTHOR_NAME}\n")
        if scenario_name:
            f.write(f"Scenario: {formater_scenario(scenario_name)}\n")
        f.write(f"Generated at: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 80 + "\n\n")
        if not selected:
            f.write("Aucun profil retenu.\n")
        selected_by_lower = {_norm_id(k): list(v or []) for k, v in dict(selected or {}).items()}
        for src in sorted(reservoirs):
            src_profiles_raw = selected_by_lower.get(_norm_id(src), [])
            src_profiles = [
                x
                for x in list(src_profiles_raw)
                if math.isfinite(float(x[1])) and float(x[1]) >= 1e-3 and round(float(x[1]), 3) > 0.0
            ]
            if not src_profiles:
                f.write(f"Zone source: {src}\n")
                f.write("  Aucun profil critique significatif (chute arrondie > 0.000 m).\n\n")
                continue
            f.write(f"Zone source: {src}\n")
            for idx, (target, max_drop, length) in enumerate(src_profiles, start=1):
                rate = (max_drop / length) if length > 0 else 0.0
                b = branches.get(target, {}) or {}
                h_start = float(b.get("head_start_m", 0.0) or 0.0)
                h_end = float(b.get("head_end_m", 0.0) or 0.0)
                d_h = float(b.get("delta_h_total_m", max_drop) or 0.0)
                f.write(f"  Profil #{idx}: {target}\n")
                f.write(f"    Charge amont: {h_start:.3f} m\n")
                f.write(f"    Charge aval: {h_end:.3f} m\n")
                f.write(f"    ΔH total: {d_h:.3f} m\n")
                f.write(f"    Chute max: {max_drop:.3f} m\n")
                f.write(f"    Longueur: {length:.3f} km\n")
                f.write(f"    Taux de perte: {rate:.2f} m/km\n")
            f.write("\n")


def _retirer_sources_seules(cartes: Path, courbes: Path, projet: str) -> None:
    """Sorties « source seule » d'un calcul antérieur : elles ne correspondent plus au calcul affiché."""
    perimes = [
        *cartes.glob(f"branches_critiques_{projet}_source_*"),
        *cartes.glob("carte_profils_chute_pression_*.png"),
        *courbes.glob("profils_chute_pression_source_*.csv"),
        *courbes.glob("profil_pdc_source_*"),
        *courbes.glob("profil_pdc_profils_chute_pression_source_*"),
    ]
    for fichier in perimes:
        fichier.unlink(missing_ok=True)


def create_map(project_path: Path, output_dir: Path, top_per_zone: int = 5, scenario_name: str | None = None, add_title: bool = True, add_branding: bool = True, seuil_service: float | None = None, inp_path: Path | str | None = None, sources_seules: bool = True) -> bool:
    """
    Procedure generique pour tout projet:
    - detecte reservoirs,
    - simule "source seule" (autres reservoirs hors service),
    - simule "ensemble",
    - genere les 3+ cartes/rapports.

    « seuil_service » (facultatif) est la pression de service minimale du projet. Quand elle est
    fournie, les scénarios « source seule » sont calculés en demande dépendante de la pression
    (PDA, ADR 0009). Sans elle, ils restent en demande imposée (DDA) et le bilan l'indique.

    « sources_seules » à False : seul le réseau complet est analysé, et les fichiers « source seule »
    d'un calcul antérieur sont retirés (ADR 0017).
    """
    project_path = Path(project_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # « inp_path » : modèle réellement calculé (scénario, durée, calage) ; à défaut, celui du projet.
    inp_base = Path(inp_path) if inp_path else inp_du_projet(project_path)
    if inp_base is None:
        print(f"Erreur: aucun INP dans {project_path / 'data'}")
        return False
    profile_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    profile_dir.mkdir(parents=True, exist_ok=True)

    coordinates = parse_inp_coordinates(inp_base)
    reservoirs = sorted(parse_section_ids(inp_base, "[RESERVOIRS]"))
    tanks = sorted(parse_section_ids(inp_base, "[TANKS]"))
    pipes = parse_links(inp_base, "[PIPES]")
    pumps = parse_links(inp_base, "[PUMPS]")
    valves = parse_links(inp_base, "[VALVES]")
    if not reservoirs:
        print("Erreur: aucun reservoir detecte.")
        return False

    all_res_set = set(reservoirs)
    generated = []
    bilans_epanet: dict = {}

    if not sources_seules:
        _retirer_sources_seules(output_dir, profile_dir, project_path.name)

    # Scenarios source seule
    for src in reservoirs if sources_seules else []:
        inactive = sorted(all_res_set - {src})
        to_close = _links_touching_reservoirs(inp_base, set(inactive))
        # Ensure active source is not accidentally isolated if its link was closed in the base INP.
        to_open = _links_touching_reservoirs(inp_base, {src})
        demande_pression = None
        if seuil_service is not None:
            demande_pression = parametres_pda(inp_base, seuil_service)
        bilan_src = bilans_epanet.setdefault(f"source_only:{src}", {})
        with tempfile.TemporaryDirectory(prefix="hydropilot_src_") as td:
            inp_case = Path(td) / f"{_safe_name(inp_base.stem)}_{_safe_name(src)}_only.inp"
            _write_inp_with_closed_links(inp_base, inp_case, to_close, links_to_open=to_open)
            branches = _simulate_profiles_for_sources(
                inp_case, [src], bilan=bilan_src, demande_pression=demande_pression)
        if demande_pression is None:
            bilan_src.setdefault("demande", {})["raison"] = (
                "seuil de pression du projet non défini"
            )

        selected = _select_top(branches, top_per_zone=top_per_zone)
        suffix = f"source_{_safe_name(src)}"
        png = output_dir / f"branches_critiques_{project_path.name}_{suffix}.png"
        txt = output_dir / f"branches_critiques_{project_path.name}_{suffix}.txt"
        _draw_map(
            output_png=png,
            output_txt=txt,
            title=f"Profils critiques - source {src} seule (autres fermées) - {project_path.name}",
            coordinates=coordinates,
            pipes=pipes,
            pumps=pumps,
            valves=valves,
            reservoirs=[src],
            tanks=tanks,
            branches=branches,
            selected=selected,
            scenario_name=scenario_name,
            add_title=add_title,
            add_branding=add_branding,
        )
        _export_profile_csv(profile_dir / f"profils_chute_pression_{suffix}.csv", branches, scenario_name=f"source_only:{src}")
        generated.append(png)

        # Générer le profil PDC détaillé (chute de pression vs distance)
        try:
            pdc_data = load_profiles_from_branch_data(branches, scenario_name=f"source_only:{src}")
            pdc_png = profile_dir / f"profil_pdc_{suffix}.png"
            plot_pressure_loss_profiles(
                pdc_data,
                source_id=src,
                output_path=pdc_png,
                max_profiles=top_per_zone,
                show_pressure=True,
                show_segments=True,
            )
            generated.append(pdc_png)
            # Export CSV associé
            pdc_csv = profile_dir / f"profil_pdc_{suffix}.csv"
            export_profiles_csv(pdc_data, source_id=src, output_path=pdc_csv, max_profiles=top_per_zone)
            generated.append(pdc_csv)
        except Exception as e:
            print(f"  Avertissement: profil PDC non genere pour {src}: {e}")

    # Scenario ensemble
    branches_all = _simulate_profiles_for_sources(inp_base, reservoirs, bilan=bilans_epanet.setdefault("ensemble", {}))
    generated.append(ecrire_bilan_epanet(profile_dir / "profils_bilan_epanet.json", bilans_epanet))
    selected_all = _select_top(branches_all, top_per_zone=top_per_zone)
    png_all = output_dir / f"branches_critiques_{project_path.name}_ensemble.png"
    txt_all = output_dir / f"branches_critiques_{project_path.name}_ensemble.txt"
    _draw_map(
        output_png=png_all,
        output_txt=txt_all,
        title=f"Profils critiques - toutes les sources - {project_path.name}",
        coordinates=coordinates,
        pipes=pipes,
        pumps=pumps,
        valves=valves,
        reservoirs=reservoirs,
        tanks=tanks,
        branches=branches_all,
        selected=selected_all,
        scenario_name=scenario_name,
        add_title=add_title,
        add_branding=add_branding,
    )
    _export_profile_csv(profile_dir / "profils_chute_pression_ensemble.csv", branches_all, scenario_name="ensemble")
    generated.append(png_all)

    # Générer les profils PDC détaillés pour le scénario ensemble
    try:
        pdc_data_all = load_profiles_from_branch_data(branches_all, scenario_name="ensemble")
        for src in reservoirs:
            if src in pdc_data_all.get("sources", {}):
                pdc_png = profile_dir / f"profil_pdc_ensemble_{_safe_name(src)}.png"
                plot_pressure_loss_profiles(
                    pdc_data_all,
                    source_id=src,
                    output_path=pdc_png,
                    max_profiles=top_per_zone,
                    show_pressure=True,
                    show_segments=True,
                )
                generated.append(pdc_png)
                # Export CSV associé
                pdc_csv = profile_dir / f"profil_pdc_ensemble_{_safe_name(src)}.csv"
                export_profiles_csv(pdc_data_all, source_id=src, output_path=pdc_csv, max_profiles=top_per_zone)
                generated.append(pdc_csv)
    except Exception as e:
        print(f"  Avertissement: profils PDC ensemble non generes: {e}")

    # Alias standard (pour UI/pipeline): carte ensemble
    std_png = output_dir / f"branches_critiques_{project_path.name}.png"
    std_txt = output_dir / f"branches_critiques_{project_path.name}.txt"
    shutil.copyfile(png_all, std_png)
    shutil.copyfile(txt_all, std_txt)

    print("Cartes generees:")
    for p in generated:
        print(f"- {p}")
    print(f"- {std_png} (alias ensemble)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Profils critiques - simulation source seule / ensemble")
    parser.add_argument("project_path", help="Chemin du projet")
    parser.add_argument("--output", "-o", default=None, help="Dossier de sortie (defaut: outputs/cartes)")
    parser.add_argument("--top-per-zone", type=int, default=5, help="Top profils par zone/source (defaut: 5)")
    args = parser.parse_args()

    project = Path(args.project_path)
    out = Path(args.output) if args.output else project / "outputs" / "cartes"
    ok = create_map(project, out, top_per_zone=args.top_per_zone)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

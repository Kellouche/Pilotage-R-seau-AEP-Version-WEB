"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Pipeline Web aligné sur le pipeline desktop multi-agents.
        Les figures fictives (heatmap inventée, croisement illisible, comparatif distance) sont supprimées (phase 6c).
"""
from datetime import datetime
from pathlib import Path
import json
import logging
import os
import math

import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from core.app_config import build_parser
from core.calage_terrain import ModeleTerrain, bilan_releves
from core.donnees_terrain import lire, types_elements
from core.modification_debit import bilan_modification, lire_modification
from core.simulation_pipeline import execute_simulation
from core.simulation_profiles import apply_profile
from core.epanet_interface import ErreurCalculEpanet, charger_reseau, lancer_simulation
from core.network_inventory import as_list
from core.epanet_patterns import PROFIL_MODELE, build_simulation_metadata, facteur_demande, lire_scenario, profil_type
from core.profils_demande import code_demande, lire_demande
from core.profils_reference import source_de
from core.limites_pression import completer_rapports, controler_pressions
from core.modele_inp import conserver_modele_calcul, duree_du_modele
from core.ouvrages import calculer_ouvrages
from core.decision_intelligence import (
    build_curve_robustness_metrics,
    build_decision_confidence,
)
from core.plot_layout import (
    apply_standard_layout,
    create_standard_figure,
    formater_nombre,
    habiller_figure,
    move_legend_to_axis,
    sauvegarder_figure,
    tighten_axes,
)
from core.series_horaires import (
    selectionner_conduites_defavorables,
    selectionner_noeuds_defavorables,
    seuils_projet,
    style_serie,
)
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map
from core.high_res_output import generate_high_res_outputs, is_high_res_enabled
from core.results_manager import (
    write_split_results,
    RESULTS_CORE_FILE,
    RESULTS_EXPORT_FILE,
)


# Callback global pour la progression de la simulation
_progress_callback = None


def set_progress_callback(callback):
    """Configure le callback de progression pour la simulation web."""
    global _progress_callback
    _progress_callback = callback


def update_progress(progress: int, message: str):
    """Met à jour la progression de la simulation si un callback est configuré."""
    global _progress_callback
    if _progress_callback:
        try:
            _progress_callback(progress, message)
        except Exception:
            pass


_OVERRIDES_MAP = {
    "seuil_min": "seuil",
    "pressureMin": "seuil",
    "pressureMax": "seuil_max",
    "velocityMin": "seuil_vitesse_min",
    "velocityMax": "seuil_vitesse_max",
    "consigneStart": "speed_start",
    "consigne_start": "speed_start",
    "maxRounds": "max_rounds",
    "timeStep": "time_step_s",
    "pumpMode": "mode_pompe",
    "skipCourbes": "skip_courbes",
    "skipAuditHydraulique": "skip_audit_hydraulique",
    "consoleCompact": "console_compact",
    "genererGraphiquesHauteResolution": "generer_graphiques_haute_resolution",
    "skipDbWrite": "skip_db_write",
    "skip_db_write": "skip_db_write",
    "skipPdfReports": "skip_pdf_reports",
    "skip_pdf_reports": "skip_pdf_reports",
    "skipPressureProfiles": "skip_pressure_profiles",
    "skip_pressure_profiles": "skip_pressure_profiles",
}


def _to_float(value, default):
    try:
        return float(value)
    except Exception:
        return float(default)


def lire_pattern_horaire(project_path) -> list:
    """24 multiplicateurs horaires du CSV du projet, ou liste vide s'ils sont absents ou invalides."""
    fichier = Path(project_path) / 'inputs' / 'daily' / 'hourly_demand_pattern.csv'
    if not fichier.exists():
        return []
    valeurs = []
    try:
        import csv
        with fichier.open('r', encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f, delimiter=';'):
                try:
                    valeurs.append(float(str(row.get('multiplier', '')).replace(',', '.')))
                except ValueError:
                    return []
    except OSError:
        return []
    return valeurs if len(valeurs) == 24 and all(v > 0 for v in valeurs) else []


def _to_int(value, default):
    try:
        return int(value)
    except Exception:
        return int(default)


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "on"}


def _load_profile_data(csv_file: Path, source_id: str):
    """Charge un CSV de profils et renvoie terminaux + points ordonnés pour une courbe propre."""
    try:
        df = pd.read_csv(csv_file)
    except Exception:
        return [], None, []

    if df is None or df.empty:
        return [], None, []

    src_text = str(source_id)
    if "source" in df.columns:
        df = df[df["source"].astype(str).str.strip() == src_text]
        if df.empty:
            return [], None, []

    if "distance_km" in df.columns:
        df["distance_km"] = pd.to_numeric(df["distance_km"], errors="coerce")
    if "pression_m" in df.columns:
        df["pression_m"] = pd.to_numeric(df["pression_m"], errors="coerce")
    if "chute_pression_m" in df.columns:
        df["chute_pression_m"] = pd.to_numeric(df["chute_pression_m"], errors="coerce")

    terminals = []
    if "cible" in df.columns:
        terminals = [str(x) for x in df["cible"].dropna().unique().tolist()]

    target_choice = None
    if "cible" in df.columns:
        best_score = None
        for tgt, grp in df.groupby("cible"):
            if "chute_pression_m" in grp.columns:
                score = grp["chute_pression_m"].abs().max()
            elif "distance_km" in grp.columns:
                score = grp["distance_km"].max()
            else:
                score = len(grp)
            if best_score is None or (score is not None and score > best_score):
                best_score = score
                target_choice = str(tgt)

        if target_choice is not None:
            df = df[df["cible"].astype(str) == target_choice]

    if "distance_km" in df.columns and "pression_m" in df.columns:
        df = df.dropna(subset=["distance_km", "pression_m"])
        df = df.sort_values("distance_km")
        if not df.empty:
            df = df.drop_duplicates(subset=["distance_km"], keep="last")

    points = []
    for _, row in df.iterrows():
        node_id = str(row.get("noeud") or row.get("segment") or "").strip()
        if not node_id:
            continue
        try:
            dist_km = float(row.get("distance_km", 0.0))
            press_m = float(row.get("pression_m", 0.0))
        except Exception:
            continue
        if not math.isfinite(dist_km) or not math.isfinite(press_m):
            continue
        points.append({"node": node_id, "distance_km": dist_km, "pressure_m": press_m})

    return terminals, target_choice, points


def _build_args(project_id, inp_path, scenario, config_overrides):
    parser = build_parser()
    args = parser.parse_args([])

    project_dir = str(Path("projects") / project_id)
    args.project = project_dir
    args.inp = inp_path
    args.scenario_name = scenario
    args.no_console_output = True
    args.console_compact = True
    # Options web-only (peuvent venir des overrides JSON)
    if not hasattr(args, "skip_pdf_reports"):
        args.skip_pdf_reports = True
    if not hasattr(args, "skip_pressure_profiles"):
        args.skip_pressure_profiles = True

    reports_dir = Path(project_dir) / "reports"
    outputs_dir = Path(project_dir) / "outputs"
    args.log_technique = str(reports_dir / "logs" / "technique.log")
    args.log_exploitation = str(reports_dir / "logs" / "exploitation.log")
    args.rapport_decision = str(reports_dir / "rapports" / "decision_report.txt")
    args.rapport_listing_non_conformites = str(reports_dir / "rapports" / "non_conformites_listing.txt")
    args.rapport_audit_hydraulique = str(reports_dir / "rapports" / "audit_hydraulique.txt")
    args.carte_reseau = str(outputs_dir / "cartes" / "non_conformites.png")
    args.carte_reseau_futur = str(outputs_dir / "cartes" / "recommandations.png")
    args.courbes_dir = str(outputs_dir / "courbes" / "pression_vitesse")

    normalized = {}
    for key, value in dict(config_overrides or {}).items():
        normalized[_OVERRIDES_MAP.get(key, key)] = value

    numeric_fields = {
        "seuil": float,
        "seuil_max": float,
        "seuil_vitesse_min": float,
        "seuil_vitesse_max": float,
        "speed_start": float,
        "speed_min": float,
        "speed_max": float,
        "speed_step": float,
        "time_step_s": float,
        "max_rounds": int,
        "etat_start": int,
        "seuil_recurrence_pression": float,
        "seuil_recurrence_energie": float,
        "seuil_recurrence_vitesse": float,
        "seuil_listing_non_conformites": float,
    }
    bool_fields = {
        "skip_courbes",
        "skip_audit_hydraulique",
        "console_compact",
        "generer_listing_non_conformites",
        "generer_graphiques_haute_resolution",
        "skip_db_write",
        "skip_pdf_reports",
        "skip_pressure_profiles",
    }
    enum_fields = {
        "mode_pompe": {"speed", "onoff"},
        "comparatif_scope": {"all", "demand-only"},
    }

    # Appliquer le preset de profil (normal/pointe/nuit/...) avant exécution,
    # puis laisser les overrides spécifiques faire foi s'ils sont fournis.
    if getattr(args, "profile", None):
        args = apply_profile(args, args.profile)

    for key, value in normalized.items():
        if not hasattr(args, key):
            continue
        if key in bool_fields:
            setattr(args, key, _to_bool(value))
            continue
        if key in numeric_fields:
            caster = numeric_fields[key]
            if caster is int:
                setattr(args, key, _to_int(value, getattr(args, key)))
            else:
                setattr(args, key, _to_float(value, getattr(args, key)))
            continue
        if key in enum_fields:
            text = str(value).strip().lower()
            if text in enum_fields[key]:
                setattr(args, key, text)
            continue
        # Tout le reste (modèle, dossiers, journaux, rapports) est fixé ici, jamais par la demande : sinon elle pourrait
        # faire lire ou écrire dans le projet d'une autre organisation.
        if key == "profile":
            setattr(args, key, value)

    return args


def _compute_stats(values):
    cleaned = [float(v) for v in (values or []) if v is not None]
    if not cleaned:
        return {"min": 0.0, "max": 0.0, "avg": 0.0}
    return {
        "min": float(min(cleaned)),
        "max": float(max(cleaned)),
        "avg": float(sum(cleaned) / len(cleaned)),
    }


def _build_node_velocity_stats(wn, velocity_ts):
    node_ids = as_list(wn.getNodeNameID())
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    pipe_ids = set(as_list(wn.getLinkPipeNameID()))

    adjacency = {node_id: [] for node_id in node_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        n1 = node_ids[from_idx]
        n2 = node_ids[to_idx]
        adjacency[n1].append(link_id)
        adjacency[n2].append(link_id)

    stats_map = {}
    for node_id in node_ids:
        links = adjacency.get(node_id, [])
        pipe_links = [lid for lid in links if lid in pipe_ids]
        candidates = pipe_links if pipe_links else links
        best_link = None
        best_mean = -1.0
        for link_id in candidates:
            series = velocity_ts.get(link_id, [])
            vals = [abs(float(v)) for v in series if float(v) == float(v) and math.isfinite(float(v))]
            if not vals:
                continue
            mean_v = sum(vals) / len(vals)
            if mean_v > best_mean:
                best_mean = mean_v
                best_link = link_id
        if best_link:
            stats_map[node_id] = _compute_stats(velocity_ts.get(best_link, []))
    return stats_map


def _compute_node_average_velocity(wn, velocity_ts, last_timestep_idx: int = -1):
    """
    Calcule la vitesse MOYENNE de tous les tronçons connectés à chaque nœud.
    
    Pour chaque nœud:
    - Trouver tous les tronçons 连接és
    - Prendre la vitesse de chaque tronçon au dernier pas de temps
    - Calculer la moyenne
    
    Args:
        wn: Network EPANET chargé
        velocity_ts: {link_id: [v_t0, v_t1, ...]} series temporelles
        last_timestep_idx: Index du pas de temps (-1 = dernier)
    
    Returns:
        {node_id: avg_velocity}
    """
    import math
    
    node_ids = as_list(wn.getNodeNameID())
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    
    # Construire l'adjacence: node -> [link_ids]
    adjacency = {node_id: [] for node_id in node_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx >= 0 and to_idx >= 0 and from_idx < len(node_ids) and to_idx < len(node_ids):
            n1 = node_ids[from_idx]
            n2 = node_ids[to_idx]
            adjacency[n1].append(link_id)
            adjacency[n2].append(link_id)
    
    # Calculer vitesse moyenne par nœud
    node_avg_velocity = {}
    for node_id in node_ids:
        connected_links = adjacency.get(node_id, [])
        if not connected_links:
            node_avg_velocity[node_id] = 0.0
            continue
        
        velocities = []
        for link_id in connected_links:
            series = velocity_ts.get(link_id, [])
            if last_timestep_idx < len(series):
                v = float(series[last_timestep_idx])
                if math.isfinite(v) and v > 0:
                    velocities.append(v)
        
        if velocities:
            node_avg_velocity[node_id] = sum(velocities) / len(velocities)
        else:
            node_avg_velocity[node_id] = 0.0
    
    return node_avg_velocity


def _compute_distances_from_sources(wn):
    """Calcule la distance (km) de chaque nœud par rapport à la source la plus proche."""
    import heapq
    
    node_ids = as_list(wn.getNodeNameID())
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    
    reservoir_ids = as_list(wn.getNodeReservoirNameID())
    tank_ids = as_list(wn.getNodeTankNameID())
    source_nodes = set(reservoir_ids + tank_ids)
    
    if not source_nodes:
        return {}
    
    topo_adj = {nid: [] for nid in node_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        n1, n2 = node_ids[from_idx], node_ids[to_idx]
        
        length = 0.0
        try:
            length = float(wn.getLinkLength(i + 1))
            if not math.isfinite(length) or length <= 0:
                length = 100.0
        except Exception:
            length = 100.0
        
        topo_adj[n1].append((n2, length))
        topo_adj[n2].append((n1, length))
    
    distances = {nid: float('inf') for nid in node_ids}
    heap = []
    
    for src in source_nodes:
        if src in distances:
            distances[src] = 0.0
            heapq.heappush(heap, (0.0, src))
    
    while heap:
        dist, node = heapq.heappop(heap)
        if dist > distances[node]:
            continue
        for neighbor, link_len in topo_adj.get(node, []):
            new_dist = dist + link_len
            if new_dist < distances[neighbor]:
                distances[neighbor] = new_dist
                heapq.heappush(heap, (new_dist, neighbor))
    
    return {nid: distances.get(nid, 0.0) / 1000.0 for nid in node_ids if math.isfinite(distances.get(nid, float('inf')))}


def _safe_epanet_snapshot(inp_path):
    try:
        from core.inp_parser import noeuds_sans_abonne, unites_modele
        unite_modele, unites_us = unites_modele(inp_path)
        wn = charger_reseau(inp_path)
        try:
            sim = lancer_simulation(wn)

            node_pressure = (sim.get("node", {}) or {}).get("pressure", {}) or {}
            node_pressure_ts = (sim.get("node", {}) or {}).get("pressure_ts", {}) or {}
            link_velocity = (sim.get("link", {}) or {}).get("velocity", {}) or {}
            link_velocity_ts = (sim.get("link", {}) or {}).get("velocity_ts", {}) or {}
            pressure_node_ids = list(node_pressure.keys())
            velocity_link_ids = list(link_velocity.keys())

            node_pressure_stats = {
                node_id: _compute_stats(series)
                for node_id, series in node_pressure_ts.items()
            }
            link_velocity_stats = {
                link_id: _compute_stats(series)
                for link_id, series in link_velocity_ts.items()
            }
            node_velocity_stats = _build_node_velocity_stats(wn, link_velocity_ts)
            
            node_distances = _compute_distances_from_sources(wn)
            
            # Calculer les vitesses moyennes des noeuds (moyenne des troncons connectes)
            node_avg_velocity = _compute_node_average_velocity(wn, link_velocity_ts, last_timestep_idx=-1)

            return {
                "network": Path(inp_path).name,
                "pressures": list(node_pressure.values()),
                "velocities": list(link_velocity.values()),
                "pressure_node_ids": pressure_node_ids,
                "velocity_link_ids": velocity_link_ids,
                "time_hours": list((sim.get("time", {}) or {}).get("hours", []) or []),
                "warnings": list(sim.get("warnings", []) or []),
                "node_pressure_stats": node_pressure_stats,
                "link_velocity_stats": link_velocity_stats,
                "node_velocity_stats": node_velocity_stats,
                "node_pressure_ts": node_pressure_ts,
                "link_velocity_ts": link_velocity_ts,
                "node_distances_km": node_distances,
                "source_node_ids": list(as_list(wn.getNodeReservoirNameID()))
                + list(as_list(wn.getNodeTankNameID())),
                "sans_abonne_ids": noeuds_sans_abonne(inp_path),
                "node_avg_velocity": node_avg_velocity,
                "unites_modele": unite_modele, "unites_us": unites_us, "unites_converties": unites_us,
            }
        finally:
            wn.unload()
    except ErreurCalculEpanet:
        # Un verdict sans les séries qui le justifient serait trompeur : le calcul échoue franchement.
        raise
    except Exception:
        return {
            "network": Path(inp_path).name,
            "pressures": [],
            "velocities": [],
            "time_hours": [],
            "warnings": [],
            "node_pressure_stats": {},
            "link_velocity_stats": {},
            "node_velocity_stats": {},
            "node_pressure_ts": {},
            "link_velocity_ts": {},
            "unites_modele": "", "unites_us": False,
        }


def _generate_time_series_curves(project_id: str, sim_snapshot: dict, seuils: dict = None) -> dict:
    """Trace les séries horaires de pression et de vitesse des éléments les plus défavorables.

    Les nœuds sont triés par pression minimale croissante, les conduites par vitesse maximale
    décroissante ; les seuils affichés sont ceux du calcul en cours (params_used).
    """
    output_dir = Path("projects") / project_id / "outputs" / "courbes" / "pression_vitesse"
    output_dir.mkdir(parents=True, exist_ok=True)

    pressure_png = output_dir / "pressure_time_series.png"
    velocity_png = output_dir / "velocity_time_series.png"

    pressure_ts = dict(sim_snapshot.get("node_pressure_ts", {}) or {})
    velocity_ts = dict(sim_snapshot.get("link_velocity_ts", {}) or {})
    time_hours = [float(v) for v in list(sim_snapshot.get("time_hours", []) or [])]
    sources = list(sim_snapshot.get("source_node_ids", []) or [])
    seuils = dict(seuils or {})

    # Pression : les jonctions les plus basses d'abord (réservoirs et bâches exclus)
    if pressure_ts:
        fig_p, ax_p, ax_leg_p = create_standard_figure(has_legend=True)
        selected_nodes = selectionner_noeuds_defavorables(pressure_ts, exclure=sources, sans_abonne=sim_snapshot.get("sans_abonne_ids") or ())
        for rang, node_id in enumerate(selected_nodes):
            series = [float(v) for v in pressure_ts.get(node_id, [])]
            if not series:
                continue
            if len(time_hours) == len(series):
                t = list(time_hours)
            else:
                t = [float(i) for i in range(len(series))]
            couleur, style = style_serie(rang)
            ax_p.plot(t, series, lw=1.15, alpha=0.92, label=node_id, color=couleur, ls=style)
        if seuils.get("pression_min") is not None:
            ax_p.axhline(
                seuils["pression_min"], color="#d62728", ls="--", lw=1.0,
                label=f"Seuil minimal ({formater_nombre(seuils['pression_min'])} m)",
            )
        if seuils.get("pression_max") is not None:
            ax_p.axhline(
                seuils["pression_max"], color="#2ca02c", ls="--", lw=1.0,
                label=f"Seuil maximal ({formater_nombre(seuils['pression_max'])} m)",
            )
        ax_p.set_xlabel("Temps simulé (h)", fontsize=13)
        ax_p.set_ylabel("Pression (m)", fontsize=13)
        ax_p.tick_params(axis="both", labelsize=11)
        ax_p.grid(True, linestyle="--", alpha=0.25)
        tighten_axes(ax_p)
        move_legend_to_axis(ax_p, ax_leg_p, loc="upper left", fontsize=11)
        apply_standard_layout(fig_p)
        habiller_figure(fig_p, "Pressions horaires aux jonctions les plus défavorables")
        sauvegarder_figure(fig_p, pressure_png, dpi=300)
        plt.close(fig_p)

    # Vitesse : les conduites les plus rapides d'abord
    if velocity_ts:
        fig_v, ax_v, ax_leg_v = create_standard_figure(has_legend=True)
        selected_links = selectionner_conduites_defavorables(velocity_ts)
        for rang, link_id in enumerate(selected_links):
            series = [abs(float(v)) for v in velocity_ts.get(link_id, [])]
            if not series:
                continue
            if len(time_hours) == len(series):
                t = list(time_hours)
            else:
                t = [float(i) for i in range(len(series))]
            couleur, style = style_serie(rang)
            ax_v.plot(t, series, lw=1.15, alpha=0.92, label=link_id, color=couleur, ls=style)
        if seuils.get("vitesse_min") is not None:
            ax_v.axhline(
                seuils["vitesse_min"], color="#d97706", ls="--", lw=1.0,
                label=f"Seuil bas ({formater_nombre(seuils['vitesse_min'], 2)} m/s)",
            )
        if seuils.get("vitesse_max") is not None:
            ax_v.axhline(
                seuils["vitesse_max"], color="#dc2626", ls="--", lw=1.0,
                label=f"Seuil haut ({formater_nombre(seuils['vitesse_max'], 2)} m/s)",
            )
        ax_v.set_xlabel("Temps simulé (h)", fontsize=13)
        ax_v.set_ylabel("Vitesse (m/s)", fontsize=13)
        ax_v.tick_params(axis="both", labelsize=11)
        ax_v.grid(True, linestyle="--", alpha=0.25)
        tighten_axes(ax_v)
        move_legend_to_axis(ax_v, ax_leg_v, loc="upper left", fontsize=11)
        apply_standard_layout(fig_v)
        habiller_figure(fig_v, "Vitesses horaires dans les conduites les plus défavorables")
        sauvegarder_figure(fig_v, velocity_png, dpi=300)
        plt.close(fig_v)

    return {
        "pressure_time_series": str(pressure_png),
        "velocity_time_series": str(velocity_png),
        "pressure_created": pressure_png.exists(),
        "velocity_created": velocity_png.exists(),
    }


def _build_simulation_metadata(inp_path: str, scenario: str, profil=None, inp_simulation=None, demande=None) -> dict:
    """Scénario, profil et durée réellement appliqués au calcul."""
    profil = profil or PROFIL_MODELE
    meta = build_simulation_metadata(profil, str(scenario or "NORMAL").upper(), "24h", inp_path)
    meta["pattern"]["label"] = {PROFIL_MODELE: "celui du modèle", "MESURE": "mesuré (données terrain)", "PROFIL": "propre à ce calcul"}.get(profil, profil.lower())
    if profil in (PROFIL_MODELE, "MESURE", "PROFIL"):
        meta["pattern"].update(description=meta["pattern"]["label"].capitalize(), category="modele", source="projet")
    if demande:   # profil de demande choisi pour ce calcul (ADR 0031)
        meta["scenario"].update(description=demande["nom"], category="profil", demand_factor=demande["multiplicateur"])
        meta["demande"] = demande
        source = source_de(demande["courbe"])
        if source:   # courbe publiée : les résultats disent d'où elle vient (ADR 0032)
            meta["pattern"].update(label=f"profil de référence, {source}", description="Profil de référence", source=source)
    heures = duree_du_modele(inp_simulation or inp_path)
    libelle = f"{heures:g} heures" if heures else "Régime permanent"
    meta["time_variation"] = {"id": f"{heures:g}h", "label": libelle, "hours": heures}
    return meta


def _to_web_path(raw_path) -> str:
    if not raw_path:
        return ""
    text = str(raw_path).strip().replace("\\", "/")
    if text.upper() in {"N/A", "NONE"}:
        return ""
    if "/projects/" in text:
        idx = text.find("/projects/")
        text = text[idx:]
    if text.startswith("/"):
        return text
    return f"/{text}"


def _build_web_payload(project_id, inp_path, scenario, desktop_result, config_overrides=None, inp_simulation=None, profil=None, demande=None):
    nom_scenario = demande["nom"] if demande else scenario
    now_iso = datetime.now().isoformat()
    config = dict(config_overrides or {}) if config_overrides else {}
    final_analysis = dict(desktop_result.get("final_analysis", {}) or {})
    pressure_diag = dict(desktop_result.get("pressure_diag", {}) or {})
    energy_diag = dict(desktop_result.get("energy_diag", {}) or {})
    kpis = dict(desktop_result.get("kpis", {}) or {})
    service = dict(kpis.get("service", {}) or {})
    hydraulique = dict(kpis.get("hydraulique", {}) or {})
    vitesse_risque = dict(kpis.get("vitesse_risque", {}) or {})
    crossing = dict(desktop_result.get("crossing_analysis", {}) or {})
    decision_readiness = dict(desktop_result.get("decision_data_readiness", {}) or {})
    decision_contradictions = dict(desktop_result.get("decision_contradictions", {}) or {})
    decision_confidence = dict(desktop_result.get("decision_confidence", {}) or {})
    traceable_actions = list(desktop_result.get("traceable_actions", []) or [])
    actions_by_horizon = dict(desktop_result.get("actions_by_horizon", {}) or {})
    pumping_context = dict(desktop_result.get("pumping_context", {}) or {})
    params_used = dict(desktop_result.get("params_used", {}) or {})
    inlet_flow_context = dict(pumping_context.get("inlet_flow_context", {}) or {})
    inlet_bounds = dict((inlet_flow_context.get("bounds", {}) or {}).get("global", {}) or {})

    overall = str(service.get("verdict_global", desktop_result.get("verdict", "INCONNU"))).upper()
    if overall == "NON_OK":
        overall = "ALERTE"
    
    sim_snapshot = _safe_epanet_snapshot(inp_simulation or inp_path)
    curve_robustness = build_curve_robustness_metrics(sim_snapshot)
    # Toujours recalculer le score de confiance pour refléter l'état actuel des données
    decision_confidence = build_decision_confidence(
        readiness=decision_readiness,
        contradiction_summary=decision_contradictions,
        pressure_diag=pressure_diag,
        energy_diag=energy_diag,
        curve_robustness=curve_robustness,
    )
    pressure_stats = sim_snapshot.get("node_pressure_stats", {}) or {}
    velocity_stats = sim_snapshot.get("node_velocity_stats", {}) or {}
    pressure_fallback = _compute_stats(sim_snapshot.get("pressures", []))
    velocity_fallback = _compute_stats(sim_snapshot.get("velocities", []))

    def _as_float(v, default=0.0):
        try:
            return float(v)
        except Exception:
            return float(default)

    def _is_pressure_non_conform(item):
        if not isinstance(item, dict):
            return False
        under_count = _as_float(item.get("under_count", 0.0), 0.0)
        over_count = _as_float(item.get("over_count", 0.0), 0.0)
        rate_pct = _as_float(item.get("rate_pct", 0.0), 0.0)
        return (under_count > 0.0) or (over_count > 0.0) or (rate_pct > 0.0)

    def _is_velocity_non_conform(item):
        if not isinstance(item, dict):
            return False
        low_count = _as_float(item.get("low_count", 0.0), 0.0)
        high_count = _as_float(item.get("high_count", 0.0), 0.0)
        rate_pct = _as_float(item.get("rate_pct", 0.0), 0.0)
        return (low_count > 0.0) or (high_count > 0.0) or (rate_pct > 0.0)

    node_non_conf_raw = list(final_analysis.get("node_non_conformity", []) or [])
    vel_non_conf_raw = list(final_analysis.get("node_velocity_non_conformity", []) or [])
    node_non_conf = [item for item in node_non_conf_raw if _is_pressure_non_conform(item)]
    vel_non_conf = [item for item in vel_non_conf_raw if _is_velocity_non_conform(item)]
    under_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("under_count", 0.0), 0.0) > 0.0])
    over_pressure_nodes = len([x for x in node_non_conf if _as_float(x.get("over_count", 0.0), 0.0) > 0.0])
    pressure_non_conform_nodes = len(node_non_conf)
    critical_pressure_values = {}
    for row in list(final_analysis.get("under", []) or []):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
    for row in list(final_analysis.get("over", []) or []):
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            critical_pressure_values[str(row[0])] = float(row[1])
    
    # Classification améliorée : critique si sous-pression > 10% des nœuds
    total_nodes = len(pressure_stats) if pressure_stats else under_pressure_nodes
    under_pressure_ratio = under_pressure_nodes / max(total_nodes, 1)
    
    # Seuil critique : > 10% des nœuds en sous-pression OU > 50 nœuds sous-pression
    is_pressure_critical = under_pressure_ratio > 0.10 or under_pressure_nodes > 50
    
    persistent_under_nodes = int(hydraulique.get("persistent_under_nodes_count", 0) or 0)
    critical_issues = max(under_pressure_nodes, persistent_under_nodes) if is_pressure_critical else persistent_under_nodes
    warnings_count = max(len(vel_non_conf), over_pressure_nodes)

    # Statuts hydrauliques séparés, puis verdict global par sévérité max
    total_nodes = max(len(pressure_stats) if pressure_stats else len(node_non_conf), 1)
    velocity_non_conform_nodes = len(vel_non_conf)
    velocity_non_conform_ratio = velocity_non_conform_nodes / total_nodes

    if critical_issues > 0:
        pressure_status = "CRITIQUE"
    elif over_pressure_nodes > 0:
        pressure_status = "ALERTE"
    else:
        pressure_status = "OK"

    if velocity_non_conform_ratio > 0.25 or velocity_non_conform_nodes > 150:
        velocity_status = "CRITIQUE"
    elif velocity_non_conform_nodes > 0:
        velocity_status = "ALERTE"
    else:
        velocity_status = "OK"

    severity = {"OK": 0, "ALERTE": 1, "CRITIQUE": 2}
    reverse_severity = {0: "OK", 1: "ALERTE", 2: "CRITIQUE"}
    overall = reverse_severity.get(
        max(
            severity.get(str(overall).upper(), 0),
            severity.get(pressure_status, 0),
            severity.get(velocity_status, 0),
        ),
        "INCONNU",
    )
    performance_nodes = []
    for item in node_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = pressure_stats.get(node_id, pressure_fallback)
        p_critical = critical_pressure_values.get(node_id)
        pressure_min = stats.get("min", 0.0)
        pressure_max = stats.get("max", 0.0)
        pressure_avg = stats.get("avg", 0.0)
        if p_critical is not None:
            p_crit = float(p_critical)
            under_count = float(item.get("under_count", 0) or 0.0)
            over_count = float(item.get("over_count", 0) or 0.0)
            if under_count > 0 and p_crit < pressure_min:
                pressure_min = p_crit
            if over_count > 0 and p_crit > pressure_max:
                pressure_max = p_crit
        steps = float(item.get("steps") or item.get("steps_total") or 0.0)
        under_count = float(item.get("under_count", 0) or 0.0)
        over_count = float(item.get("over_count", 0) or 0.0)
        if steps:
            under_pct = (under_count / steps) * 100.0
            over_pct = (over_count / steps) * 100.0
        else:
            under_pct = float(item.get("rate_pct", 0.0) or 0.0)
            over_pct = 0.0
        performance_nodes.append(
            {
                "node": node_id,
                "pressure_under_pct": under_pct,
                "pressure_over_pct": over_pct,
                "pressure_min": pressure_min,
                "pressure_max": pressure_max,
                "pressure_avg": pressure_avg,
                "pressure_steps": steps,
            }
        )

    velocity_nodes = []
    for item in vel_non_conf:
        node_id = str(item.get("node", "N/A"))
        stats = velocity_stats.get(node_id, velocity_fallback)
        steps = float(item.get("steps") or item.get("steps_total") or 0.0)
        low_count = float(item.get("low_count", 0) or 0.0)
        high_count = float(item.get("high_count", 0) or 0.0)
        if steps:
            low_pct = (low_count / steps) * 100.0
            high_pct = (high_count / steps) * 100.0
        else:
            low_pct = 0.0
            high_pct = 0.0
        velocity_nodes.append(
            {
                "node": node_id,
                "avg_velocity": stats.get("avg", 0.0),
                "min_velocity": stats.get("min", 0.0),
                "max_velocity": stats.get("max", 0.0),
                "low_count": int(low_count),
                "high_count": int(high_count),
                "low_pct": low_pct,
                "high_pct": high_pct,
                "velocity_steps": steps,
            }
        )

    conference = dict(desktop_result.get("agent_conference", {}) or {})
    technical_actions = list(desktop_result.get("agent_actions_technique", []) or [])
    operations_actions = list(desktop_result.get("agent_actions_exploitation", []) or [])
    variants = list(desktop_result.get("future_variants", []) or [])

    recommendations = []
    for action in traceable_actions[:10]:
        recommendations.append(
            {
                "type": str(action.get("type", "multi_agents")),
                "priority": "high" if action.get("horizon") == "immediat_0_24h" else "medium",
                "title": "Action traçable",
                "description": str(action.get("action", "")),
                "actions": [str(action.get("expected_impact", ""))],
                "traceability": {
                    "agent": action.get("agent_source", "Coordinateur"),
                    "horizon": action.get("horizon", "court_terme_1_7j"),
                    "trigger_threshold": action.get("trigger_threshold", "N/A"),
                    "evidence": list(action.get("evidence", []) or []),
                },
            }
        )
    if not recommendations:
        for action in technical_actions[:5]:
            recommendations.append(
                {
                    "type": "technique",
                    "priority": "high",
                    "title": "Action technique",
                    "description": str(action),
                    "actions": [str(action)],
                }
            )
        for action in operations_actions[:5]:
            recommendations.append(
                {
                    "type": "exploitation",
                    "priority": "medium",
                    "title": "Consigne exploitation",
                    "description": str(action),
                    "actions": [str(action)],
                }
            )

    
    crossing_payload = {}
    if crossing:
        # Utiliser directement temporal_spatial_crossing si disponible
        tsc = crossing.get("temporal_spatial_crossing", {})
        if tsc:
            crossing_results = list(tsc.get("crossing_results", []) or [])
            critical_segments = int(tsc.get("critical_segments", 0) or 0)
            localized = 0
            for row in crossing_results:
                if not isinstance(row, dict):
                    continue
                segment_id = str(row.get("segment_id", row.get("segment", row.get("target", ""))) or "").strip().upper()
                if segment_id and segment_id not in {"GLOBAL", "N/A", "NA", "NONE"}:
                    localized += 1
            if critical_segments <= 0 and crossing_results:
                critical_segments = localized if localized > 0 else 1
            crossing_payload = {
                "temporal_spatial_crossing": {
                    "critical_hours": tsc.get("critical_hours", 0),
                    "critical_segments": critical_segments,
                    "critical_segments_localized": localized,
                    "has_only_global_crossings": bool(crossing_results) and (localized == 0),
                    "crossing_results": crossing_results,
                }
            }
        else:
            # Fallback ancien format
            crossing_payload = {
                "temporal_spatial_crossing": {
                    "critical_hours": len(list(crossing.get("critical_hours", []) or [])),
                    "critical_segments": len(list((crossing.get("crossing_data", {}) or {}).get("critical_branches", []) or [])),
                    "crossing_results": list((crossing.get("crossing_data", {}) or {}).get("critical_branches", []) or []),
                }
            }

    project_dir = Path("projects") / project_id
    cartes_dir = project_dir / "outputs" / "cartes"
    ensemble_png = cartes_dir / f"branches_critiques_{project_id}_ensemble.png"
    # Déjà tracées par le calcul, avec le seuil de service (ADR 0009) : les refaire sans lui les fausserait.
    if not _to_web_path(desktop_result.get("map_branches")):
        try:
            create_critical_profiles_map(
                project_path=project_dir,
                output_dir=cartes_dir,
                top_per_zone=5,
                scenario_name=str(nom_scenario or "").strip() or None,
                seuil_service=params_used.get("seuil"),
                inp_path=inp_simulation or inp_path,
            )
        except Exception:
            pass

    source_map_entries = []
    for source_png in sorted(cartes_dir.glob(f"branches_critiques_{project_id}_source_*.png")):
        source_suffix = source_png.stem.replace(f"branches_critiques_{project_id}_source_", "")
        source_map_entries.append(
            {
                "source": source_suffix,
                "label": f"Source {source_suffix.replace('_', ' ')}",
                "url": _to_web_path(source_png.as_posix()),
            }
        )
    ensemble_web = _to_web_path(ensemble_png.as_posix()) if ensemble_png.exists() else ""
    branches_web = _to_web_path(desktop_result.get("map_branches", ""))
    if not ensemble_web:
        ensemble_web = branches_web

    payload = {
        "project_info": {
            "name": project_id,
            "inp_path": inp_path,
            "mode": "web_aligned_desktop",
            "timestamp": now_iso,
            "scenario": scenario,
            "inp_mtime": os.path.getmtime(inp_path) if inp_path and os.path.exists(inp_path) else None,
        },
        "params_used": params_used,
        "workflow": {
            "status": "completed",
            "engine": "core.simulation_pipeline.execute_simulation",
            "multi_agents": True,
            "readiness_gate": {
                "status": decision_readiness.get("status", "indicatif_uniquement"),
                "missing_inputs": list(decision_readiness.get("missing_inputs", []) or []),
                "can_run": decision_readiness.get("status") != "indicatif_uniquement",
            },
        },
        "summary": {
            "overall_status": overall,
            "pressure_status": pressure_status,
            "velocity_status": velocity_status,
            "critical_issues": critical_issues,
            "warnings": warnings_count,
            "nodes_total": len(pressure_stats) if pressure_stats else len(node_non_conf),
            "nodes_non_conform": under_pressure_nodes,
            "nodes_over_pressure": over_pressure_nodes,
            "nodes_pressure_non_conform_total": pressure_non_conform_nodes,
            "links_non_conform": len(vel_non_conf),
            "worst_node": str(final_analysis.get("min_node") or (performance_nodes[0].get("node", "N/A") if performance_nodes else "N/A")),
            "worst_pressure": round(float(final_analysis.get("min_p", performance_nodes[0].get("pressure_min", 0) if performance_nodes else 0) or 0), 2),
            "worst_pressure_under_pct": round(performance_nodes[0].get("pressure_under_pct", 0), 1) if performance_nodes else 0,
            "pressure_min": round(float(final_analysis.get("min_p", min([p.get("pressure_min", float('inf')) for p in performance_nodes]) if performance_nodes else 0) or 0), 2),
            "pressure_max": round(float(final_analysis.get("max_p", max([p.get("pressure_max", 0) for p in performance_nodes]) if performance_nodes else 0) or 0), 2),
            "pumping_mode": pumping_context.get("mode", "inconnu"),
            "pumping_missing_inputs": list(pumping_context.get("missing_inputs", []) or []),
            "inlet_demand_multiplier": params_used.get("inlet_demand_multiplier", 1.0),
            "inlet_flow_bounds_min_m3_h": inlet_bounds.get("min_m3_h"),
            "inlet_flow_bounds_max_m3_h": inlet_bounds.get("max_m3_h"),
            "inlet_flow_values_used": inlet_flow_context.get("used_count", 0),
            "inlet_flow_values_valid": inlet_flow_context.get("valid_count", 0),
            "inlet_flow_values_rejected": inlet_flow_context.get("rejected_out_of_bounds", 0),
        },
        "simulation_metadata": _build_simulation_metadata(inp_path, scenario, profil, inp_simulation, demande),
        "simulation": {
            "pressures": [p.get("pressure_avg", 0) for p in performance_nodes] if performance_nodes else [],
            "velocities": [v.get("avg_velocity", 0) for v in velocity_nodes] if velocity_nodes else [],
        },
        "analysis": {
            "performance": {"nodes": performance_nodes},
            "velocity": velocity_nodes,
            "crossing": crossing_payload,
        },
        "agents": {
            "pressure": {
                "status": "ALERTE" if pressure_diag.get("recurrence") else "OK",
                "critical_nodes": critical_issues,
                "analysis": str((conference.get("coordinator_decision") or "")).strip(),
            },
            "energy": {
                "status": "ALERTE" if energy_diag.get("recurrence") else "OK",
                "analysis": "Oscillation détectée" if energy_diag.get("oscillation") else "Pilotage stable",
            },
            "hydraulic": {
                "status": "ALERTE" if bool(crossing_payload.get("temporal_spatial_crossing", {}).get("crossing_results")) else "OK",
                "analysis": str((desktop_result.get("crossing_analysis", {}) or {}).get("summary", "") or "Analyse hydraulique croisée disponible"),
            },
        },
        "variants": {
            "variants": variants,
            "selected": ((kpis.get("comparatif_futur", {}) or {}).get("selected_variant")),
            "coordinator": desktop_result.get("coordinator", {}),
        },
        "recommendations": recommendations,
        "decision_intelligence": {
            "confidence": decision_confidence,
            "contradictions": decision_contradictions,
            "curve_robustness": curve_robustness,
            "traceable_actions": traceable_actions,
            "actions_by_horizon": actions_by_horizon,
            "decision_audit_log": desktop_result.get("decision_audit_log", "N/A"),
            "critical_paths_analysis": desktop_result.get("critical_paths_analysis"),
        },
        "visualizations": {
            "pressure_chart": {
                "nodes": [x.get("node", "N/A") for x in performance_nodes[:20]],
                "pressures": [x.get("pressure_under_pct", 0.0) for x in performance_nodes[:20]],
                "thresholds": [0.0, 100.0],
            },
            "velocity_chart": {
                "nodes": [x.get("node", "N/A") for x in velocity_nodes[:20]],
                "velocities": [x.get("high_count", 0) for x in velocity_nodes[:20]],
                "thresholds": [0, 1],
            },
        },
        "outputs": {
            "maps": {
                "current": desktop_result.get("map_current", "N/A"),
                "future": desktop_result.get("map_future", "N/A"),
                "branches": desktop_result.get("map_branches", "N/A"),
            },
            "curves_dir": desktop_result.get("curves_dir", "N/A"),
            "decision_report": desktop_result.get("decision_report", "N/A"),
            "tech_log": desktop_result.get("tech_log", "N/A"),
            "exploit_log": desktop_result.get("exploit_log", "N/A"),
            "synthesis_report": desktop_result.get("synthesis_report", "N/A"),
            "audit_report": desktop_result.get("audit_report", "N/A"),
            "decision_audit_log": desktop_result.get("decision_audit_log", "N/A"),
        },
        "simulation": sim_snapshot,
        "desktop_result": desktop_result,
        "workflow_auto": {
            "enabled": False,
            "maps": {
                "future_map": _to_web_path(desktop_result.get("map_future", "")),
                "critical_branches_map": branches_web,
                "critical_branches_map_ensemble": ensemble_web,
                "critical_branches_source_maps": source_map_entries,
                "selected_visual_map": _to_web_path(desktop_result.get("map_future", "")) or ensemble_web,
            },
        },
    }

    # Les séries horaires de publication sont produites par generate_high_res_outputs
    # (enveloppe, nœud critique, carte des durées, vitesses) : plus de PNG « pressure_time_series ».

    # ---------------------------------------------------------------------------
    # Export données brutes CSV (data_csv/) — reproductibles sous Excel
    # ---------------------------------------------------------------------------
    try:
        from core.csv_curve_exporter import export_all_curves_from_simulation
        _crossing_results = []
        _tsc = (desktop_result.get("crossing_analysis") or {}).get("temporal_spatial_crossing") or {}
        if _tsc:
            _crossing_results = list(_tsc.get("crossing_results") or [])
        _scenario_name = str(nom_scenario or "sim")
        _seuils_export = seuils_projet(params_used)
        _options_seuils = {
            cle: valeur
            for cle, valeur in (
                ("pressure_min", _seuils_export["pression_min"]),
                ("pressure_max", _seuils_export["pression_max"]),
                ("velocity_min", _seuils_export["vitesse_min"]),
                ("velocity_max", _seuils_export["vitesse_max"]),
            )
            if valeur is not None
        }
        _csv_files = export_all_curves_from_simulation(
            project_path=str(Path("projects") / project_id),
            sim_snapshot=sim_snapshot,
            scenario=_scenario_name,
            crossing_results=_crossing_results if _crossing_results else None,
            **_options_seuils,
        )
        payload["outputs"]["data_csv"] = {
            "folder": f"projects/{project_id}/data_csv",
            "files": _csv_files,
            "count": sum(1 for k in _csv_files if not k.endswith("_error")),
        }
    except Exception as _csv_err:
        payload["outputs"]["data_csv"] = {"error": str(_csv_err)}

    return payload


class WebSimulationPipeline:
    def __init__(self, project_id, inp_path):
        self.project_id = project_id
        self.inp_path = inp_path
        self.project_path = Path("projects") / project_id

    def run_web_simulation(self, scenario="normal", config_overrides=None):
        self.demande = lire_demande((config_overrides or {}).get("demande"))
        scenario = code_demande(scenario) if self.demande else lire_scenario(scenario)
        from core.high_res_output import set_default_dpi
        set_default_dpi()
        
        self.config_overrides = config_overrides or {}  # Store for later use
        
        # Mise à jour progression: Exécution EPANET
        update_progress(35, "Exécution de la simulation EPANET...")
        
        modele_terrain, donnees = self._modele(scenario)
        try:
            self.bilan_releves = bilan_releves(self.inp_path, donnees)
        except Exception as erreur:   # information d'accompagnement : ne doit pas faire échouer le calcul
            logging.getLogger(__name__).warning("Bilan des relevés terrain impossible : %s", erreur)
            self.bilan_releves = None
        with modele_terrain as modele:
            return self._calculer(modele, scenario, config_overrides)

    def apercu_debit(self, scenario, config_overrides):
        """Avant et après une modification de débit : deux calculs EPANET, rien n'est enregistré."""
        self.config_overrides = config_overrides or {}
        self.demande = lire_demande(self.config_overrides.get("demande"))
        with self._modele(scenario)[0] as modele:
            return self._bilan_debit(modele)

    def _bilan_debit(self, modele):
        if not modele.modification:
            return None
        defauts = {'seuil': 20, 'seuil_max': 70, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2}
        seuils = {c: _to_float(self.config_overrides.get(c), v) for c, v in defauts.items()}
        return bilan_modification(modele.modification, modele.avant, modele.apres, seuils)

    def _modele(self, scenario):
        """(modèle EPANET effectif, données terrain) : un seul modèle pour tout le calcul (agents, séries,
        chemins critiques, aperçu de débit), ADR 0010."""
        facteur = self.demande['multiplicateur'] if self.demande else facteur_demande(scenario)
        courbe = self.demande['courbe'] if self.demande else None
        types = types_elements(self.inp_path) if Path(self.inp_path).exists() else {}
        donnees = lire(self.project_path, types)
        if not donnees['profil'] and self.config_overrides.get('use_hourly_pattern'):
            donnees['profil'] = lire_pattern_horaire(self.project_path)
        profil_mesure = bool(donnees['profil'])
        if not profil_mesure:
            donnees['profil'] = profil_type(self.config_overrides.get('profile'))
        self.profil_applique = 'PROFIL' if courbe else 'MESURE' if profil_mesure else (
            str(self.config_overrides.get('profile')).upper() if donnees['profil'] else PROFIL_MODELE)
        modification = lire_modification(self.config_overrides.get('modification_debit'))
        return ModeleTerrain(self.inp_path, donnees, facteur, duree_h=self.config_overrides.get('duree_h'),
                             modification=modification, pas_s=self.config_overrides.get('time_step_s') or 0, courbe=courbe), donnees

    def _calculer(self, modele, scenario, config_overrides):
        """Tout le calcul et toutes ses sorties partent du même modèle EPANET effectif."""
        inp_effectif = modele.chemin
        nom_scenario = self.demande["nom"] if self.demande else scenario   # affiché ; « scenario » nomme les fichiers
        args = _build_args(self.project_id, inp_effectif, nom_scenario, config_overrides)
        args.sources_seules = bool((config_overrides or {}).get('sources_seules'))   # à la demande (ADR 0017)
        args.time_step_s = float(modele.pas['pas_s'])   # pas réellement calculé, repris dans les rapports
        if not getattr(args, "skip_db_write", False):
            try:
                from core.database import get_db_engine
                engine = get_db_engine()
                if engine is None or engine.dialect.name != "postgresql":
                    # Entrepôt en étoile écrit pour PostgreSQL (database/schema_star.sql) : sans objet sous SQLite.
                    setattr(args, "skip_db_write", True)
                else:
                    try:
                        engine.dispose()
                    except Exception:
                        pass
            except Exception:
                setattr(args, "skip_db_write", True)
        setattr(
            args,
            "use_document_daily_inputs",
            bool((dict(config_overrides or {})).get("use_document_daily_inputs", False)),
        )
        setattr(args, "coefficient_calage", modele.coefficient)
        setattr(args, "inp_origine", str(self.inp_path))
    
        def sim_progress_callback(progress_pct, message):
            """Callback pour la progression de la simulation EPANET."""
            # progress_pct est un pourcentage (0-100) venant de execute_simulation
            # On le map de 35-55% pour la phase EPANET
            progress = int(35 + (progress_pct / 100.0) * 20)  # 35-55%
            update_progress(progress, f"Simulation EPANET: {message}")
    
        desktop_result = execute_simulation(args, progress_cb=sim_progress_callback)

        # Mise à jour progression: Post-traitement (étapes détaillées)
        update_progress(55, "Post-traitement: Préparation du payload...")
        payload = _build_web_payload(self.project_id, self.inp_path, scenario, desktop_result, dict(config_overrides or {}), inp_simulation=inp_effectif, profil=self.profil_applique, demande=self.demande)
        payload["simulation_metadata"]["pas_calcul"] = modele.pas
        try:
            payload["ouvrages"] = calculer_ouvrages(inp_effectif)
        except Exception as erreur:   # thème complémentaire : ne doit pas faire perdre le reste du calcul
            logging.getLogger(__name__).warning("Fonctionnement des pompes et réservoirs non disponible : %s", erreur)
        try:
            limites = controler_pressions(inp_effectif, args.seuil_max, (config_overrides or {}).get("pn_bar"))
            payload["limites_pression"] = limites
            completer_rapports([desktop_result.get("decision_report"), desktop_result.get("audit_report")], limites)
        except Exception as erreur:
            logging.getLogger(__name__).warning("Contrôle des limites de pression non disponible : %s", erreur)
        if self.bilan_releves:
            payload["simulation_metadata"]["releves_terrain"] = self.bilan_releves
        if modele.modification:
            payload["simulation_metadata"]["modification_debit"] = self._bilan_debit(modele)

        update_progress(56, "Post-traitement: Export données CSV...")

        self.project_path.mkdir(parents=True, exist_ok=True)
        
        output_dir = self.project_path / "outputs"
        output_dir.mkdir(parents=True, exist_ok=True)
        base_output_dir = str(output_dir)
        sim_snapshot = payload.get("simulation", {})
        
        # Ajouter inp_path à config_overrides pour les graphiques chemins critiques
        config_with_inp = dict(config_overrides or {})
        config_with_inp["inp_path"] = inp_effectif
        config_with_inp["params_used"] = dict(payload.get("params_used", {}) or {})
        
        # Marche des pompes et altitudes douteuses, pour la ligne piézométrique
        config_with_inp["ouvrages"] = payload.get("ouvrages")
        config_with_inp["altitudes_douteuses"] = ((payload.get("limites_pression") or {}).get("altitudes") or {}).get("noeuds") or []

        # Ajouter critical_paths_analysis à sim_snapshot
        sim_snapshot["critical_paths_analysis"] = desktop_result.get("critical_paths_analysis", {})
        
        # Mise à jour progression: Graphiques haute résolution
        if is_high_res_enabled(config_overrides or getattr(self, 'config_overrides', {})):
            update_progress(62, "Génération des graphiques haute résolution...")
            try:
                high_res_results = generate_high_res_outputs(
                    project_id=self.project_id,
                    sim_snapshot=sim_snapshot,
                    base_output_dir=base_output_dir,
                    config_overrides=config_with_inp,
                )
                payload["outputs"]["high_res_output"] = high_res_results
            except Exception as e:
                pass
        else:
            update_progress(62, "Graphiques haute résolution désactivés.")
        
        update_progress(65, "Génération des rapports PDF...")
        
        # Mise à jour progression: Rapports et graphiques
        if getattr(args, "skip_pdf_reports", False):
            update_progress(70, "Rapports et graphiques désactivés.")
        else:
            update_progress(70, "Génération des rapports et profils graphiques...")
            
            # Générer les profils de chute de pression critiques
            try:
                from scripts.generate_pdf_reports import process_project_outputs
                pdf_results = process_project_outputs(
                    self.project_path,
                    skip_profiles=getattr(args, "skip_pressure_profiles", False),
                )
                payload["outputs"]["pdf_reports"] = pdf_results
            except Exception as e:
                pass

        # Mise à jour progression: Cartes de pression
        update_progress(75, "Génération des cartes de pression...")

        # Sauvegarde de secours au cas où un payload partiel écraserait les résultats complets
        payload_guard = payload

        # Générer les cartes de profils de chute de pression (UNIQUEMENT carte 1/2 pour l'instant)
        try:
            from core.pressure_map_overlay import export_pressure_drop_map
            
            output_dir_maps = self.project_path / "outputs" / "cartes"
            output_dir_maps.mkdir(parents=True, exist_ok=True)
            
            courbes_dir = self.project_path / "outputs" / "courbes" / "pression_vitesse"
            _seuils_cartes = seuils_projet(payload.get("params_used", {}) or {})
            _pression_min = _seuils_cartes.get("pression_min")
            _pression_max = _seuils_cartes.get("pression_max")
            total_sources = 0
            
            if courbes_dir.exists():
                sources_data = {}
                for csv_file in courbes_dir.glob("profils_chute_pression_source_*.csv"):
                    source_name = csv_file.stem.replace("profils_chute_pression_source_", "")
                    terminals, target_choice, profile_points = _load_profile_data(csv_file, source_name)
                    if terminals:
                        sources_data[source_name] = {
                            "terminals": terminals[:10],
                            "target_choice": target_choice,
                        }
                        total_sources += 1
                
                for idx, (source_id, source_payload) in enumerate(sources_data.items()):
                    terminals = source_payload.get("terminals", [])
                    if not terminals:
                        continue
                    
                    try:
                        map_path1 = output_dir_maps / f"carte_profils_chute_pression_{source_id}.png"
                        if _pression_min is not None and _pression_max is not None:
                            export_pressure_drop_map(
                                inp_path=inp_effectif,
                                source_node=source_id,
                                target_nodes=terminals,
                                output_path=str(map_path1),
                                pressure_min=_pression_min,
                                pressure_max=_pression_max,
                                scenario_name=nom_scenario,
                            )
                        else:
                            print(f"[WARN] Carte profils {source_id} non produite : seuils de pression absents du calcul.")
                    except Exception as ex:
                        pass
                    
                    card_progress = 80
                    if total_sources > 1:
                        card_progress = 80 + int((idx + 1) / total_sources * 10)
                    update_progress(card_progress, f"Carte profils pour {source_id}")
                    
                    update_progress(85, "Finalisation en cours...")
                    
        except Exception as e:
            pass

        # Restauration de secours si le payload a été écrasé par erreur
        if (
            not (isinstance(payload, dict) and payload.get("summary") and payload.get("project_info"))
            and isinstance(payload_guard, dict)
            and payload_guard.get("summary")
            and payload_guard.get("project_info")
        ):
            payload = payload_guard

        # Mise à jour progression: Finalisation
        update_progress(90, "Finalisation des résultats...")
        
        config = getattr(self, 'config_overrides', {}) or {}
        export_csv = config.get("export_csv", True)
        generate_png = config.get("generate_png", True)
        
        if not (isinstance(payload, dict) and payload.get("summary") and payload.get("project_info")):
            partial_path = self.project_path / "results_partial.json"
            with partial_path.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            print("  [WARN] Payload incomplet: écriture dans results_partial.json.")
        else:
            write_split_results(
                self.project_path,
                payload,
                write_export=(export_csv or generate_png)
            )
            conserver_modele_calcul(self.project_path, inp_effectif, self.inp_path)
        
        update_progress(100, "Simulation terminée avec succès!")
        
        return payload


def run_web_simulation(project_id, inp_path, scenario="normal", config_overrides=None):
    pipeline = WebSimulationPipeline(project_id, inp_path)
    return pipeline.run_web_simulation(scenario=scenario, config_overrides=config_overrides)

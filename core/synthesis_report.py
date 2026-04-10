"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 10/04/2026
Date de modification : 10/04/2026
Descriptif        : Générateur de document de synthèse regroupant l'audit, la décision et les recommandations.
"""

from __future__ import annotations
import re
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.synthesis_utils import (
    _read_file_content, _extract_section, _parse_audit_inventaire, _parse_decision_kpis,
    _extract_dialogue_agents, _extract_theses_agents, _extract_actions_exploitation,
    _extract_actions_technique, _extract_variantes, _extract_plages_critiques
)

def generate_synthesis_report(audit_path, decision_path, exploit_path, tech_path, output_path, net_name=None, scen_name=None) -> str:
    """Produit un document consolidé fusionnant les audits techniques et les rapports de décision multi-agents."""
    a_cont, d_cont, e_cont, t_cont = _read_file_content(audit_path), _read_file_content(decision_path), _read_file_content(exploit_path), _read_file_content(tech_path)
    if not net_name:
        m = re.search(r"Nom du réseau:\s*(.+)", d_cont or "")
        net_name = m.group(1).strip() if m else "Réseau non spécifié"
    if not scen_name:
        m = re.search(r"Scénario:\s*(.+)", d_cont or "")
        scen_name = m.group(1).strip() if m else "non_precise"
    
    a_dat, d_kpi, diag, theses = _parse_audit_inventaire(a_cont), _parse_decision_kpis(d_cont), _extract_dialogue_agents(d_cont), _extract_theses_agents(d_cont)
    act_e, act_t, vars_f, p_crit = _extract_actions_exploitation(e_cont, d_cont), _extract_actions_technique(t_cont, d_cont), _extract_variantes(d_cont), _extract_plages_critiques(d_cont)
    
    now = datetime.now()
    lines = [
        "="*80, "DOCUMENT DE SYNTHÈSE MULTI-AGENTS HYDROPILOT AEP", f"Programme : {PROGRAM_NAME}", f"Auteur    : {AUTHOR_NAME}",
        f"Date      : {now.strftime('%Y-%m-%d %H:%M:%S')}", f"Réseau    : {net_name}", f"Scénario  : {scen_name}", "="*80, "",
        "### RÉCAPITULATIF", "-"*40, f"Verdict global : {d_kpi.get('verdict','N/A')}", f"KPI Pression   : {d_kpi.get('pressure_mean_rate','N/A')}%",
        f"KPI Vitesse    : {d_kpi.get('velocity_mean_rate','N/A')}%", f"Variante retenue : {d_kpi.get('variant_selected','N/A')}", "",
        "### AUDIT HYDRAULIQUE", "-"*40, "** Inventaire **", f"  Nœuds: {a_dat.get('nodes','?')}, Conduites: {a_dat.get('pipes','?')}, Pompes: {a_dat.get('pumps','?')}, Vannes: {a_dat.get('valves','?')}, Sources: {a_dat.get('sources','?')}",
        "** Qualité **", f"  Points invalides: {a_dat.get('invalid_points',0)} ({a_dat.get('invalid_pct',0)}%)", f"  Pressions négatives: {a_dat.get('negative_points',0)} ({a_dat.get('negative_pct',0)}%)", ""
    ]
    if a_cont:
        a_acts = _extract_section(a_cont, "Actions recommandées:", "Priorités recommandées")
        if a_acts: lines.extend(["** Actions audit **"] + [f"  - {l.strip()}" for l in a_acts.splitlines() if l.strip().startswith(("1)","2)","3)","4)"))])
    
    lines.extend(["", "### DÉCISION MULTI-AGENTS", "-"*40])
    if d_cont:
        u_l = _extract_section(d_cont, "Liste < min:", "Liste > max:")
        if u_l: lines.extend(["** Nœuds critiques **"] + [f"  - {n.strip()}" for n in u_l.replace("Liste < min:","").split(",")[:5]])
    
    lines.extend(["", "** Dialogue agents **"] + [f"  [{d['agent']}] {d['message'][:100]}..." for d in diag[:6]])
    lines.extend(["", "** Thèses techniques **"] + [f"  - {t['agent']}: {t['constat'][:80]}... Recommande: {t['proposition'][:80]}..." for t in theses[:3]])
    lines.extend(["", "** Variantes d'évolution **"] + [f"  [{v['statut']}] {v['nom']} : {v.get('constat','')}" for v in vars_f])
    if d_kpi.get('gain_pressure'): lines.append(f"  Gain moyen projeté: +{d_kpi['gain_pressure']} pts")
    
    lines.extend(["", "### EXPLOITATION & TECHNIQUE", "-"*40, "** Consignes terrain **"] + [f"  - {a[:100]}..." for a in act_e[:8]])
    lines.extend(["", "** Recommandations structurelles **"] + [f"  - {a[:100]}..." for a in act_t[:8]])
    lines.extend(["", "="*80, f"Généré par {PROGRAM_NAME} | {AUTHOR_NAME}", "="*80])
    
    out = Path(output_path); out.parent.mkdir(parents=True, exist_ok=True); out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)

def generate_synthesis_from_project(p_dir, d_str=None, o_path=None) -> str:
    """Orchestre la génération de la synthèse à partir de l'arborescence d'un projet spécifique."""
    proj, dv = Path(p_dir), d_str or datetime.now().strftime("%Y-%m-%d")
    return generate_synthesis_report(str(proj/"outputs"/"reports"/f"hydraulic_audit_{dv}.txt"), str(proj/"outputs"/"reports"/f"decision_report_{dv}.txt"), str(proj/"outputs"/"logs"/f"exploitation_{dv}.log"), str(proj/"outputs"/"logs"/f"technique_{dv}.log"), o_path or str(proj/"outputs"/"reports"/f"synthesis_{dv}.txt"))

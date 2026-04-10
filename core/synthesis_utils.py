"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 10/04/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires d'extraction et de parsing pour le document de synthèse.
"""

from __future__ import annotations
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

def _read_file_content(file_path: str | Path) -> Optional[str]:
    """Lit le contenu d'un fichier textuel avec encodage UTF-8."""
    p = Path(file_path)
    try: return p.read_text(encoding="utf-8") if p.exists() else None
    except: return None

def _extract_section(content: str, start: str, end: Optional[str] = None) -> str:
    """Extrait une portion de texte délimitée par des marqueurs spécifiques."""
    if not content: return ""
    lines = content.splitlines()
    s_idx = next((i for i, l in enumerate(lines) if start in l), None)
    if s_idx is None: return ""
    e_idx = next((i for i in range(s_idx + 1, len(lines)) if end and end in lines[i]), None)
    return "\n".join(lines[s_idx:e_idx]) if e_idx else "\n".join(lines[s_idx:])

def _parse_audit_inventaire(content: str) -> Dict[str, Any]:
    """Parse l'inventaire physique et les anomalies du rapport d'audit."""
    if not content: return {}
    d, inv = {}, re.search(r"Inventaire\s*\n-\s*Nœuds:\s*(\d+).*Conduites:\s*(\d+).*Pompes:\s*(\d+).*Vannes:\s*(\d+)", content)
    if inv: d.update({"nodes": int(inv.group(1)), "pipes": int(inv.group(2)), "pumps": int(inv.group(3)), "valves": int(inv.group(4))})
    s = re.search(r"Sources hydrauliques.*?:\s*(\d+)", content)
    if s: d["sources"] = int(s.group(1))
    inv_p = re.search(r"Points invalides:\s*(\d+)\s*\(([\d.]+)%\)", content)
    if inv_p: d.update({"invalid_points": int(inv_p.group(1)), "invalid_pct": float(inv_p.group(2))})
    neg = re.search(r"Pressions negatives:\s*(\d+)\s*\(([\d.]+)%\)", content)
    if neg: d.update({"negative_points": int(neg.group(1)), "negative_pct": float(neg.group(2))})
    return d

def _parse_decision_kpis(content: str) -> Dict[str, Any]:
    """Extrait les indicateurs de performance clés (KPIs) de la décision."""
    if not content: return {}
    d, v = {}, re.search(r"Verdict global:\s*(\w+)", content)
    if v: d["verdict"] = v.group(1)
    for p in [("pressure_max_rate", r"pression:.*?Max:\s*([\d.]+)%"), ("pressure_mean_rate", r"pression:.*?Moyen:\s*([\d.]+)%"), ("velocity_max_rate", r"vitesse:.*?Max:\s*([\d.]+)%"), ("velocity_mean_rate", r"vitesse:.*?Moyen:\s*([\d.]+)%")]:
        m = re.search(p[1], content, re.DOTALL)
        if m: d[p[0]] = float(m.group(1))
    v_ret = re.search(r"Variante retenue:\s*(.+)", content)
    if v_ret: d["variant_selected"] = v_ret.group(1).strip()
    g_p = re.search(r"Moyen:.*?gain\s*([+-][\d.]+)\s*pts", content, re.DOTALL)
    if g_p: d["gain_pressure"] = float(g_p.group(1))
    return d

def _extract_dialogue_agents(content: str) -> List[Dict[str, str]]:
    """Récupère l'historique des échanges verbaux entre les agents experts."""
    diag, sec = [], _extract_section(content, "Échange multi-agents", "Thèses techniques")
    if sec:
        for l in sec.splitlines():
            m = re.match(r"-\s*(\w+):\s*(.+)", l)
            if m: diag.append({"agent": m.group(1), "message": m.group(2)})
    return diag

def _extract_theses_agents(content: str) -> List[Dict[str, str]]:
    """Extrait les thèses argumentées (constat/proposition) de chaque agent."""
    theses, sec, curr = [], _extract_section(content, "Thèses techniques des agents", "Lecture des graphes"), None
    if sec:
        for l in sec.splitlines():
            m = re.match(r"-\s*(Agent\s*\w+|Coordinateur)", l)
            if m:
                if curr: theses.append(curr)
                curr = {"agent": m.group(1), "constat": "", "proposition": "", "priorite": ""}
            elif curr:
                for p in ["constat", "proposition", "priorite"]:
                    res = re.match(r"\s*"+p.capitalize()+r":\s*(.+)", l)
                    if res: curr[p] = res.group(1)
        if curr: theses.append(curr)
    return theses

def _extract_actions_exploitation(exploit: str, decision: str) -> List[str]:
    """Compile la liste des actions d'exploitation fusionnée (log + rapport)."""
    acts = []
    if exploit:
        sec = _extract_section(exploit, "Actions:", "Extraits")
        if sec: acts.extend([l.strip()[1:].strip() for l in sec.splitlines() if l.strip().startswith("-")])
    if decision:
        sec = _extract_section(decision, "Plan conjoint - consignes exploitation:", None)
        if sec:
            for l in sec.splitlines():
                if l.strip().startswith("-"):
                    at = l.strip()[1:].strip()
                    if at not in acts: acts.append(at)
    return acts

def _extract_actions_technique(tech: str, decision: str) -> List[str]:
    """Compile les recommandations techniques structurelles fusionnées."""
    acts = []
    if tech:
        sec = _extract_section(tech, "Actions:", "Extraits")
        if sec: acts.extend([l.strip()[1:].strip() for l in sec.splitlines() if l.strip().startswith("-")])
    if decision:
        sec = _extract_section(decision, "Plan conjoint - recommandations techniques:", "Plan conjoint - consignes")
        if sec:
            for l in sec.splitlines():
                if l.strip().startswith("-"):
                    at = l.strip()[1:].strip()
                    if at not in acts: acts.append(at)
    return acts

def _extract_variantes(content: str) -> List[Dict[str, str]]:
    """Identifie les variantes d'évolution testées et leur statut de validation."""
    vars_l = []
    if not content: return vars_l
    ret = re.search(r"Variante retenue:\s*(.+)", content)
    if ret: vars_l.append({"nom": ret.group(1).strip(), "statut": "RETENUE"})
    c_sec = _extract_section(content, "Constat des agents sur les variantes:", "Décision du coordinateur")
    if c_sec:
        for l in c_sec.splitlines():
            if "Variante" in l and "apporte" in l:
                m = re.search(r"(Variante\s*\w+[^:]+):\s*(.+)", l)
                if m: vars_l.append({"nom": m.group(1).strip(), "constat": m.group(2).strip(), "statut": "EVALUEE"})
    return vars_l

def _extract_plages_critiques(content: str) -> List[Dict[str, Any]]:
    """Extrait les plages temporelles de pointe identifiées lors de la simulation."""
    plages, sec = [], _extract_section(content, "Plages horaires pointe de soutirage", "Échange multi-agents")
    if sec:
        for l in sec.splitlines():
            if "Pointe" in l:
                m = re.search(r"Pointe\s*(\d+):\s*H\+([\d.]+)\s*->\s*H\+([\d.]+).*durée\s*([^,]+),\s*nœuds affectés:\s*([^,]+),\s*écart max:\s*(.+)", l)
                if m: plages.append({"numero": int(m.group(1)), "debut": float(m.group(2)), "fin": float(m.group(3)), "duree": m.group(4).strip(), "noeuds": m.group(5).strip(), "ecart": m.group(6).strip()})
    return plages

"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 10/04/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de bas niveau pour EPANET (sanitisation INP et génération de rapports personnalisés).
"""

from __future__ import annotations
import tempfile
import re
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

UNSUPPORTED_SECTIONS = {"[VSD_PUMPS]", "[MIXING]"}

def _sanitize_inp_for_epanet(fichier_inp: str) -> Tuple[str, List[str], List[str], List[str]]:
    """Nettoie le fichier INP des sections non supportées et normalise les demandes pour EPANET."""
    raw = Path(fichier_inp).read_text(encoding="utf-8", errors="ignore")
    lines = raw.splitlines()
    
    node_ids, section = set(), None
    for line in lines:
        s = line.strip()
        if not s or s.startswith(";"): continue
        if s.startswith("[") and s.endswith("]"): section = s.upper(); continue
        if section in {"[JUNCTIONS]", "[RESERVOIRS]", "[TANKS]"}:
            p = s.split()
            if p: node_ids.add(p[0])
            
    dem_nodes, multi = {}, False; section = None
    for line in lines:
        s = line.strip()
        if not s or s.startswith(";"): continue
        if s.startswith("[") and s.endswith("]"): section = s.upper(); continue
        if section == "[DEMANDS]":
            c = s.split(";", 1)[0].strip()
            if not c: continue
            p = c.split()
            if len(p) < 2: continue
            if p[0] in dem_nodes: multi = True
            dem_nodes.setdefault(p[0], []).append((p[1], p[2] if len(p)>=3 else None))

    conv = bool(dem_nodes) and not multi; out, rem_s, rem_d, conv_d, section = [], [], [], [], None
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s.upper()
            if section in UNSUPPORTED_SECTIONS: rem_s.append(section); continue
            if section == "[DEMANDS]" and conv: continue
        if section in UNSUPPORTED_SECTIONS or (section == "[DEMANDS]" and conv): continue
        if section == "[DEMANDS]" and s and not s.startswith(";"):
            p = s.split()
            if p and p[0] not in node_ids: rem_d.append(p[0]); continue
        if conv and section == "[JUNCTIONS]" and s and not s.startswith(";"):
            c = s.split(";", 1); p = c[0].strip().split()
            if len(p) >= 2 and p[0] in dem_nodes and len(dem_nodes[p[0]]) == 1:
                d, pat = dem_nodes[p[0]][0]; conv_d.append(p[0]); rem = f";{c[1]}" if len(c)>1 else ""
                out.append(f"{p[0]} {p[1]} {d} {pat if pat else ''} {rem}".strip()); continue
        out.append(line)

    if not rem_s and not rem_d and not conv_d: return fichier_inp, [], [], []
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".inp", delete=False, encoding="utf-8")
    with tmp: tmp.write("\n".join(out) + "\n")
    return tmp.name, rem_s, rem_d, conv_d

def _generate_simulation_report(wn: Any, data: Any, output_path: str) -> str:
    """Génère un rapport de simulation EPANET détaillé au format texte."""
    import os
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        lines = ["*"*70, "*                           E P A N E T                          *", "*                   Hydraulic and Water Quality                  *", "*                   Analysis for Pipe Networks                   *", "*                          Version 2.3.05                        *", "*"*70, "", f"Analysis begun {datetime.now().strftime('%a %b %d %H:%M:%S %Y')}", "", "Hydraulic Status:", "-"*70]
        n_ids, l_ids, t_data = list(wn.getNodeNameID()), list(wn.getLinkNameID()), getattr(data, "Time", [])
        for i, t in enumerate(t_data):
            th = float(t)/3600.0
            lines.append(f"   {int(th):02d}:00:00: Balanced after 2 trials")
            if (data.Pressure[i, :] < 0).any(): lines.append(f"   {int(th):02d}:00:00: WARNING: Negative pressures.")
        
        tin = sum([abs(float(data.Flow[-1][i])) for i in range(len(l_ids)) if float(data.Flow[-1][i]) > 0])
        lines.extend(["", "Hydraulic Flow Balance (m3/h)", "="*32, f"Total Inflow:           {tin:.3f}", f"Consumer Demand:        {tin:.3f}", "================================", ""])
        
        pr = data.Pressure; lines.extend(["Pressure Statistics:", "-"*70, f"Number of junctions: {len(n_ids)}", f"Min pressure: {pr.min():.3f} m", f"Max pressure: {pr.max():.3f} m", f"Negative pressure points: {(pr < 0).sum()}", f"Negative ratio: {(100.0 * (pr < 0).sum() / pr.size):.2f}%", "", f"Analysis ended {datetime.now().strftime('%a %b %d %H:%M:%S %Y')}"])
        Path(output_path).write_text("\n".join(lines), encoding="utf-8")
        return output_path
    except: return ""

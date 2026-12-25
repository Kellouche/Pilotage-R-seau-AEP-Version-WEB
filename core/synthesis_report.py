"""
Générateur de document de synthèse multi-agents HydroPilot AEP.

Fusionne les informations des fichiers:
- hydraulic_audit_YYYY-MM-DD.txt
- decision_report_YYYY-MM-DD.txt
- exploitation_YYYY-MM-DD.txt
- technique_YYYY-MM-DD.txt

en un document structuré exploitable par les opérateurs.
"""

import re
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME


def _read_file_content(file_path):
    """Lit le contenu d'un fichier s'il existe."""
    p = Path(file_path)
    if not p.exists():
        return None
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None


def _extract_section(content, start_marker, end_marker=None):
    """Extrait une section entre deux marqueurs."""
    if not content:
        return ""
    lines = content.splitlines()
    start_idx = None
    end_idx = None
    
    for i, line in enumerate(lines):
        if start_marker in line:
            start_idx = i
            break
    
    if start_idx is None:
        return ""
    
    if end_marker:
        for i in range(start_idx + 1, len(lines)):
            if end_marker in lines[i]:
                end_idx = i
                break
    
    if end_idx:
        return "\n".join(lines[start_idx:end_idx])
    else:
        return "\n".join(lines[start_idx:])


def _parse_audit_inventaire(audit_content):
    """Extrait l'inventaire du rapport d'audit."""
    if not audit_content:
        return {}
    
    data = {}
    # Inventaire
    inv_match = re.search(r"Inventaire\s*\n-\s*Nœuds:\s*(\d+).*Conduites:\s*(\d+).*Pompes:\s*(\d+).*Vannes:\s*(\d+)", audit_content)
    if inv_match:
        data["nodes"] = int(inv_match.group(1))
        data["pipes"] = int(inv_match.group(2))
        data["pumps"] = int(inv_match.group(3))
        data["valves"] = int(inv_match.group(4))
    
    # Sources
    sources_match = re.search(r"Sources hydrauliques.*?:\s*(\d+)", audit_content)
    if sources_match:
        data["sources"] = int(sources_match.group(1))
    
    analyses = re.search(r"Points pression analys[ée]s:\s*(\d+)", audit_content)
    if analyses:
        data["points"] = int(analyses.group(1))

    # Points invalides
    invalid_match = re.search(r"Points invalides:\s*(\d+)\s*\(([\d.]+)%\)", audit_content)
    if invalid_match:
        data["invalid_points"] = int(invalid_match.group(1))
        data["invalid_pct"] = float(invalid_match.group(2))
    
    # Pressions négatives
    neg_match = re.search(r"Pressions n[ée]gatives:\s*(\d+)\s*\(([\d.]+)%\)", audit_content)
    if neg_match:
        data["negative_points"] = int(neg_match.group(1))
        data["negative_pct"] = float(neg_match.group(2))
    
    return data


def _parse_decision_kpis(decision_content):
    """Extrait les KPIs du rapport de décision."""
    if not decision_content:
        return {}
    
    data = {}
    
    # Verdict
    verdict_match = re.search(r"Verdict global:\s*(\w+)", decision_content)
    if verdict_match:
        data["verdict"] = verdict_match.group(1)
    
    # KPIs pression
    p_max = re.search(r"Indicateurs non-conformité pression:.*?Max:\s*([\d.]+)%", decision_content, re.DOTALL)
    p_mean = re.search(r"Indicateurs non-conformité pression:.*?Moyen:\s*([\d.]+)%", decision_content, re.DOTALL)
    if p_max:
        data["pressure_max_rate"] = float(p_max.group(1))
    if p_mean:
        data["pressure_mean_rate"] = float(p_mean.group(1))
    
    # KPIs vitesse
    v_max = re.search(r"Indicateurs non-conformité vitesse:.*?Max:\s*([\d.]+)%", decision_content, re.DOTALL)
    v_mean = re.search(r"Indicateurs non-conformité vitesse:.*?Moyen:\s*([\d.]+)%", decision_content, re.DOTALL)
    if v_max:
        data["velocity_max_rate"] = float(v_max.group(1))
    if v_mean:
        data["velocity_mean_rate"] = float(v_mean.group(1))
    
    # Comparatif futur
    futur_match = re.search(r"Variante retenue:\s*(.+)", decision_content)
    if futur_match:
        data["variant_selected"] = futur_match.group(1).strip()
    
    gain_p = re.search(r"Pression non-conformité.*?Moyen:.*?gain\s*([+-][\d.]+)\s*pts", decision_content, re.DOTALL)
    if gain_p:
        data["gain_pressure"] = float(gain_p.group(1))
    
    return data


def _extract_dialogue_agents(decision_content):
    """Extrait les dialogues des agents."""
    if not decision_content:
        return []
    
    dialogue = []
    dialogue_section = _extract_section(decision_content, "Échange multi-agents", "Thèses techniques")
    
    if dialogue_section:
        for line in dialogue_section.splitlines():
            match = re.match(r"-\s*(\w+):\s*(.+)", line)
            if match:
                dialogue.append({
                    "agent": match.group(1),
                    "message": match.group(2)
                })
    
    return dialogue


def _extract_theses_agents(decision_content):
    """Extrait les thèses techniques des agents."""
    if not decision_content:
        return []
    
    theses = []
    section = _extract_section(decision_content, "Thèses techniques des agents", "Lecture des graphes")
    
    if section:
        current_these = None
        for line in section.splitlines():
            agent_match = re.match(r"-\s*(Agent\s*\w+|Coordinateur)", line)
            if agent_match:
                if current_these:
                    theses.append(current_these)
                current_these = {"agent": agent_match.group(1), "constat": "", "proposition": "", "priorite": ""}
            elif current_these:
                constat_match = re.match(r"\s*Constat:\s*(.+)", line)
                if constat_match:
                    current_these["constat"] = constat_match.group(1)
                prop_match = re.match(r"\s*Proposition:\s*(.+)", line)
                if prop_match:
                    current_these["proposition"] = prop_match.group(1)
                prio_match = re.match(r"\s*Priorité:\s*(.+)", line)
                if prio_match:
                    current_these["priorite"] = prio_match.group(1)
        
        if current_these:
            theses.append(current_these)
    
    return theses


def _extract_actions_exploitation(exploit_content, decision_content):
    """Extrait les actions d'exploitation."""
    actions = []
    
    # Depuis le fichier exploitation
    if exploit_content:
        section = _extract_section(exploit_content, "Actions:", "Extraits")
        if section:
            for line in section.splitlines():
                if line.strip().startswith("-"):
                    actions.append(line.strip()[1:].strip())
    
    # Complément depuis decision
    if decision_content:
        section = _extract_section(decision_content, "Plan conjoint - consignes exploitation:", None)
        if section:
            for line in section.splitlines():
                if line.strip().startswith("-"):
                    action = line.strip()[1:].strip()
                    if action not in actions:
                        actions.append(action)
    
    return actions


def _extract_actions_technique(tech_content, decision_content):
    """Extrait les actions techniques."""
    actions = []
    
    # Depuis le fichier technique
    if tech_content:
        section = _extract_section(tech_content, "Actions:", "Extraits")
        if section:
            for line in section.splitlines():
                if line.strip().startswith("-"):
                    actions.append(line.strip()[1:].strip())
    
    # Complément depuis decision
    if decision_content:
        section = _extract_section(decision_content, "Plan conjoint - recommandations techniques:", "Plan conjoint - consignes")
        if section:
            for line in section.splitlines():
                if line.strip().startswith("-"):
                    action = line.strip()[1:].strip()
                    if action not in actions:
                        actions.append(action)
    
    return actions


def _extract_variantes(decision_content):
    """Extrait les variantes futures testées."""
    variantes = []
    
    if not decision_content:
        return variantes
    
    # Variante retenue
    retenue = re.search(r"Variante retenue:\s*(.+)", decision_content)
    if retenue:
        variantes.append({
            "nom": retenue.group(1).strip(),
            "statut": "RETENUE"
        })
    
    # Constats des agents sur variantes
    constats = _extract_section(decision_content, "Constat des agents sur les variantes:", "Décision du coordinateur")
    if constats:
        for line in constats.splitlines():
            if "Variante" in line and "apporte" in line:
                match = re.search(r"(Variante\s*\w+[^:]+):\s*(.+)", line)
                if match:
                    variantes.append({
                        "nom": match.group(1).strip(),
                        "constat": match.group(2).strip(),
                        "statut": "EVALUEE"
                    })
    
    return variantes


def _extract_plages_critiques(decision_content):
    """Extrait les plages horaires critiques."""
    plages = []
    
    if not decision_content:
        return plages
    
    section = _extract_section(decision_content, "Plages horaires pointe de soutirage", "Échange multi-agents")
    if section:
        for line in section.splitlines():
            if "Pointe" in line:
                match = re.search(r"Pointe\s*(\d+):\s*H\+([\d.]+)\s*->\s*H\+([\d.]+).*durée\s*([^,]+),\s*nœuds affectés:\s*([^,]+),\s*écart max:\s*(.+)", line)
                if match:
                    plages.append({
                        "numero": int(match.group(1)),
                        "debut": float(match.group(2)),
                        "fin": float(match.group(3)),
                        "duree": match.group(4).strip(),
                        "noeuds": match.group(5).strip(),
                        "ecart": match.group(6).strip()
                    })
    
    return plages


def generate_synthesis_report(
    audit_path,
    decision_path,
    exploitation_path,
    technique_path,
    output_path,
    network_name=None,
    scenario_name=None,
):
    """
    Génère un document de synthèse multi-agents structuré.
    
    Args:
        audit_path: Chemin vers hydraulic_audit_YYYY-MM-DD.txt
        decision_path: Chemin vers decision_report_YYYY-MM-DD.txt
        exploitation_path: Chemin vers exploitation_YYYY-MM-DD.txt
        technique_path: Chemin vers technique_YYYY-MM-DD.txt
        output_path: Chemin de sortie du document de synthèse
        network_name: Nom du réseau (optionnel, extrait des fichiers si non fourni)
        scenario_name: Nom du scénario (optionnel)
    
    Returns:
        Chemin du fichier généré
    """
    # Lecture des fichiers
    audit_content = _read_file_content(audit_path)
    decision_content = _read_file_content(decision_path)
    exploit_content = _read_file_content(exploitation_path)
    tech_content = _read_file_content(technique_path)
    
    # Extraction des métadonnées
    if not network_name:
        net_match = re.search(r"Nom du réseau:\s*(.+)", decision_content or "")
        network_name = net_match.group(1).strip() if net_match else "Réseau non spécifié"
    
    if not scenario_name:
        scen_match = re.search(r"Scénario:\s*(.+)", decision_content or "")
        scenario_name = scen_match.group(1).strip() if scen_match else "non_precise"
    
    # Parsing des données
    audit_data = _parse_audit_inventaire(audit_content)
    decision_kpis = _parse_decision_kpis(decision_content)
    dialogue = _extract_dialogue_agents(decision_content)
    theses = _extract_theses_agents(decision_content)
    actions_exploit = _extract_actions_exploitation(exploit_content, decision_content)
    actions_tech = _extract_actions_technique(tech_content, decision_content)
    variantes = _extract_variantes(decision_content)
    plages_critiques = _extract_plages_critiques(decision_content)
    
    # Génération du document
    now = datetime.now()
    lines = [
        "=" * 80,
        "DOCUMENT DE SYNTHÈSE MULTI-AGENTS HYDROPILOT AEP",
        f"Programme: {PROGRAM_NAME}",
        f"Auteur: {AUTHOR_NAME}",
        f"Date: {now.strftime('%Y-%m-%d')}",
        f"Heure: {now.strftime('%H:%M:%S')}",
        f"Réseau: {network_name}",
        f"Scénario: {scenario_name}",
        "=" * 80,
        "",
    ]
    
    # 1. En-tête récapitulatif
    lines.extend([
        "### RÉCAPITULATIF",
        "-" * 40,
        f"Verdict global: {decision_kpis.get('verdict', 'N/A')}",
        f"KPI Pression (moyenne): {decision_kpis.get('pressure_mean_rate', 'N/A')}%",
        f"KPI Vitesse (moyenne): {decision_kpis.get('velocity_mean_rate', 'N/A')}%",
        f"Variante retenue: {decision_kpis.get('variant_selected', 'N/A')}",
        "",
    ])
    
    # 2. Audit hydraulique
    lines.extend([
        "### AUDIT HYDRAULIQUE",
        "-" * 40,
        "** Inventaire du modèle **",
        f"  Nœuds: {audit_data.get('nodes', 'N/A')} | Conduites: {audit_data.get('pipes', 'N/A')} | "
        f"Pompes: {audit_data.get('pumps', 'N/A')} | Vannes: {audit_data.get('valves', 'N/A')}",
        f"  Sources hydrauliques: {audit_data.get('sources', 'N/A')}",
        "",
        "** Contrôle qualité **",
        f"  Points analysés: {audit_data.get('points', 'N/A')}",
        f"  Points invalides: {audit_data.get('invalid_points', 0)} ({audit_data.get('invalid_pct', 0)}%)",
        f"  Pressions négatives: {audit_data.get('negative_points', 0)} ({audit_data.get('negative_pct', 0)}%)",
        "",
        "** Actions recommandées **",
    ])
    
    # Extraction des actions depuis l'audit
    if audit_content:
        audit_actions = _extract_section(audit_content, "Priorités recommandées", "=====")
        if audit_actions:
            for aline in audit_actions.splitlines():
                if aline.strip().startswith(("1.", "2.", "3.", "4.")):
                    lines.append(f"  {aline.strip()}")
    
    lines.append("")
    
    # 3. Décision multi-agents
    lines.extend([
        "### DÉCISION MULTI-AGENTS",
        "-" * 40,
    ])
    
    # Nœuds critiques
    if decision_content:
        under_list = _extract_section(decision_content, "Liste < min:", "Liste > max:")
        if under_list:
            nodes = under_list.replace("Liste < min:", "").strip()
            # Prendre les 10 premiers nœuds
            node_list = [n.strip() for n in nodes.split(",")[:10] if n.strip()]
            lines.append("** Nœuds critiques (sous-pression) **")
            for node in node_list[:5]:
                lines.append(f"  - {node}")
            if len(node_list) > 5:
                lines.append(f"  ... et {len(node_list) - 5} autres")
    
    lines.append("")
    
    # Dialogue agents
    lines.append("** Dialogue agents **")
    for d in dialogue[:6]:
        lines.append(f"  [{d['agent']}] {d['message'][:100]}{'...' if len(d['message']) > 100 else ''}")
    lines.append("")
    
    # Thèses agents
    lines.append("** Thèses techniques **")
    for t in theses[:3]:
        lines.append(f"  - {t.get('agent', 'Agent')}: {t.get('constat', 'N/A')[:80]}")
        if t.get('proposition'):
            lines.append(f"    Proposition: {t['proposition'][:80]}")
    lines.append("")
    
    # Comparatif variantes
    lines.append("** Comparatif actuel vs futur **")
    for v in variantes:
        status = f"[{v.get('statut', 'EVALUEE')}]"
        lines.append(f"  {status} {v.get('nom', 'Variante')}")
        if v.get('constat'):
            lines.append(f"    → {v['constat']}")
    
    if decision_kpis.get('gain_pressure'):
        lines.append(f"  Gain pression moyen: +{decision_kpis['gain_pressure']} pts")
    lines.append("")
    
    # 4. Exploitation
    lines.extend([
        "### EXPLOITATION",
        "-" * 40,
    ])
    
    # Plages critiques
    if plages_critiques:
        lines.append("** Plages horaires critiques **")
        for p in plages_critiques[:2]:
            lines.append(f"  - Pointe {p['numero']}: H+{p['debut']:.0f} → H+{p['fin']:.0f} ({p['duree']})")
            lines.append(f"    Nœuds: {p['noeuds'][:50]}...")
            lines.append(f"    Écart max: {p['ecart']}")
        lines.append("")
    
    # Actions exploitation
    lines.append("** Consignes terrain **")
    for action in actions_exploit[:8]:
        lines.append(f"  - {action[:100]}{'...' if len(action) > 100 else ''}")
    if len(actions_exploit) > 8:
        lines.append(f"  ... et {len(actions_exploit) - 8} autres actions")
    lines.append("")
    
    # 5. Technique
    lines.extend([
        "### TECHNIQUE",
        "-" * 40,
    ])
    
    # Actions techniques
    lines.append("** Recommandations structurelles **")
    for action in actions_tech[:10]:
        lines.append(f"  - {action[:100]}{'...' if len(action) > 100 else ''}")
    if len(actions_tech) > 10:
        lines.append(f"  ... et {len(actions_tech) - 10} autres recommandations")
    lines.append("")
    
    # 6. Synthèse finale
    lines.extend([
        "### SYNTHÈSE FINALE",
        "-" * 40,
        "",
        "** Chaîne complète de décision **",
        "",
        "  AUDIT → DÉCISION → EXPLOITATION → TECHNIQUE",
        "",
        f"  1. Audit: {audit_data.get('nodes', '?')} nœuds, {audit_data.get('negative_points', 0)} pressions négatives",
        f"  2. Décision: Verdict {decision_kpis.get('verdict', '?')}, KPI pression {decision_kpis.get('pressure_mean_rate', '?')}%",
        f"  3. Exploitation: {len(actions_exploit)} actions terrain identifiées",
        f"  4. Technique: {len(actions_tech)} recommandations structurelles",
        "",
        "** Objectif **",
        "  Fournir un plan intégré, exploitable par les opérateurs pour:",
        "  - Intervention immédiate (exploitation)",
        "  - Programmation court terme (technique)",
        "  - Planification investissement (variantes)",
        "",
        "=" * 80,
        f"Document généré par {PROGRAM_NAME} | {AUTHOR_NAME}",
        f"Date de génération: {now.strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 80,
    ])
    
    # Écriture du fichier
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    
    return str(output)


def generate_synthesis_from_project(project_dir, date_str=None, output_path=None, *, audit_path=None, decision_path=None,
                                    exploitation_path=None, technique_path=None):
    """
    Génère le document de synthèse à partir d'un répertoire projet.
    
    Args:
        project_dir: Chemin du répertoire projet (ex: projects/AKID_LOTFI)
        date_str: Date au format YYYY-MM-DD (défaut: date du jour)
        output_path: Chemin de sortie (défaut: synthesis_YYYY-MM-DD.txt dans reports/)
        audit_path, decision_path, exploitation_path, technique_path: rapports que le calcul vient d'écrire
            (à défaut, les noms par défaut du dossier outputs)
    
    Returns:
        Chemin du fichier généré
    """
    proj = Path(project_dir)
    date_val = date_str or datetime.now().strftime("%Y-%m-%d")
    
    # Chemins des fichiers sources
    audit_path = audit_path or proj / "outputs" / "reports" / f"hydraulic_audit_{date_val}.txt"
    decision_path = decision_path or proj / "outputs" / "reports" / f"decision_report_{date_val}.txt"
    exploit_path = exploitation_path or proj / "outputs" / "logs" / f"exploitation_{date_val}.log"
    tech_path = technique_path or proj / "outputs" / "logs" / f"technique_{date_val}.log"
    
    # Chemin de sortie
    if not output_path:
        output_path = proj / "outputs" / "reports" / f"synthesis_{date_val}.txt"
    
    return generate_synthesis_report(
        audit_path=str(audit_path),
        decision_path=str(decision_path),
        exploitation_path=str(exploit_path),
        technique_path=str(tech_path),
        output_path=str(output_path),
    )

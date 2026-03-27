from collections import Counter

from core.branding import AUTHOR_NAME, PROGRAM_NAME


def _libelle_mode_pompe(mode):
    m = str(mode).strip().lower()
    if m == "onoff":
        return "Marche/Arrêt"
    if m == "speed":
        return "Vitesse variable"
    return str(mode)


def format_nodes(nodes):
    if not nodes:
        return "Aucun"
    return ", ".join(f"{node} ({pressure:.2f} m)" for node, pressure in nodes)


def print_element_listing(lines):
    for line in lines:
        print(line)


def print_configuration(args, pump_id, node_id):
    print(f"{PROGRAM_NAME} | Auteur: {AUTHOR_NAME}")
    print("=== Configuration ===")
    print(f"Réseau            : {args.inp}")
    print(f"Pompe             : {pump_id if pump_id is not None else 'Aucune (réseau gravitaire ou sans pompe)'}")
    print(f"Nœud focus        : {node_id}")
    print(f"Mode pompe        : {_libelle_mode_pompe(args.mode_pompe)}")
    print(f"Plage pression    : [{args.seuil:.2f}, {args.seuil_max:.2f}] m")
    time_step_txt = "INP" if float(getattr(args, "time_step_s", 0.0) or 0.0) <= 0 else f"{float(args.time_step_s):.0f} s"
    print(f"Pas de temps      : {time_step_txt}")
    if args.mode_pompe == "speed":
        print(f"Vitesse départ    : {args.speed_start:.2f}")
        print(
            f"Bornes/pas vitesse: [{args.speed_min:.2f}, {args.speed_max:.2f}] pas {args.speed_step:.2f}"
        )
    else:
        print(f"État initial      : {'MARCHE' if args.etat_start >= 1 else 'ARRÊT'}")
    print("")


def print_rounds_journal(rounds, mode_pompe, node_id, compact=False):
    def _warning_to_operational(msg):
        txt = str(msg).lower()
        if "negative pressures" in txt:
            return (
                "Pressions négatives détectées sur certains pas: déficit de charge local probable. "
                "Actions: vérifier fuites/positions vannes et consigne pompe sur la plage critique."
            )
        if "cannot deliver enough flow or head" in txt:
            return (
                "Capacité de pompage insuffisante (débit/hauteur). "
                "Actions: réduire la pointe, activer secours, vérifier point H-Q."
            )
        if "system hydraulically unbalanced" in txt:
            return (
                "Déséquilibre hydraulique détecté. "
                "Actions: contrôler connectivité réseau et états réels des organes."
            )
        return f"Avertissement EPANET: {msg}"

    print("=== Journal agents ===")
    for entry in rounds:
        analysis = entry["analysis"]
        if mode_pompe == "onoff":
            consigne_txt = "MARCHE" if int(entry["consigne"]) >= 1 else "ARRÊT"
        else:
            consigne_txt = f"{float(entry['consigne']):.2f}"
        counts = Counter(entry["warnings"]) if entry["warnings"] else Counter()
        total_warn = sum(int(v) for v in counts.values())
        if compact:
            print(
                f"R{entry['round']} | consigne={consigne_txt} | verdict={analysis['verdict']} "
                f"| Pmin={analysis['min_p']:.2f}({analysis['min_node']}) "
                f"| Pmax={analysis['max_p']:.2f}({analysis['max_node']}) "
                f"| Pfocus={entry['focus_pressure']:.2f}({node_id}) "
                f"| warn={total_warn}"
            )
            continue
        print(f"Itération {entry['round']}:")
        print(f"- Agent Énergie  -> consigne appliquée: {consigne_txt}")
        print(
            f"- Agent Pression -> verdict {analysis['verdict']}, "
            f"Pmin {analysis['min_p']:.2f} ({analysis['min_node']}), "
            f"Pmax {analysis['max_p']:.2f} ({analysis['max_node']})"
        )
        if analysis.get("time_hour") is not None:
            print(f"- Heure critique  : H+{analysis['time_hour']:.2f} h")
            print(
                f"- Couverture      : {analysis.get('steps_total', 0)} pas "
                f"(valides={analysis.get('steps_valid', analysis.get('steps_total', 0))}, "
                f"invalides={analysis.get('steps_invalid', 0)}), "
                f"{analysis.get('steps_non_ok', 0)} non conformes, "
                f"verdict global {analysis.get('verdict_global', analysis['verdict'])}"
            )
        print(f"- Agent Pression -> message: {entry['pressure_msg']}")
        print(f"- Agent Énergie  -> message: {entry['energy_msg']}")
        print(f"- Pression focus : {entry['focus_pressure']:.2f} m ({node_id})")
        if entry["warnings"]:
            print(
                f"- Avertissements : {len(counts)} type(s), {total_warn} occurrence(s)"
            )
            for msg, count in counts.items():
                print(f"  x{count} {_warning_to_operational(msg)}")
        print("")


def print_decision(
    final,
    final_analysis,
    consigne_finale,
    final_actions_technique,
    final_actions_exploitation,
    log_technique,
    log_exploitation,
    rapport_decision,
    carte_reseau_actuelle,
    carte_reseau_future,
    courbes_dir,
    courbes_index,
    courbes_overview,
    courbes_zone_balance_nodes_csv,
    courbes_compare_pressure,
    courbes_compare_velocity,
    courbes_pressure_profile,
    courbes_top_nodes,
    courbes_profile_csv,
    courbes_profile_summary_csv,
    courbes_count,
    audit_report_path,
    procedure_declenchee,
    seuil_recurrence_pression,
    seuil_recurrence_energie,
    taux_non_conformite_global,
    decision_data_readiness=None,
    scenario_name=None,
    compact=False,
):
    print("=== Décision exploitant ===")
    print(f"Scénario          : {scenario_name or 'non_precise'}")
    print(f"Itération retenue : {final['round']}")
    print(f"Verdict final     : {final_analysis['verdict']}")
    if final_analysis.get("time_hour") is not None:
        print(f"Heure critique    : H+{final_analysis['time_hour']:.2f} h")
        print(f"Verdict global    : {final_analysis.get('verdict_global', final_analysis['verdict'])}")
    print(f"Consigne retenue  : {consigne_finale}")
    if compact:
        print(
            f"Sous pression     : {len(final_analysis['under'])} nœud(s) | "
            f"Surpression : {len(final_analysis['over'])} nœud(s)"
        )
    else:
        print(f"Liste < min       : {format_nodes(final_analysis['under'])}")
        print(f"Liste > max       : {format_nodes(final_analysis['over'])}")
    node_non_conformity = final_analysis.get("node_non_conformity", [])
    if node_non_conformity and not compact:
        print("Taux de non-conformité pression par nœud:")
        for item in node_non_conformity:
            print(
                f"- {item['node']}: {item['rate_pct']:.1f}% "
                f"({item['non_ok_count']}/{item['steps']}, "
                f"sous={item['under_count']}, sur={item['over_count']})"
            )
    if compact:
        print(
            f"Actions techniques: {len(final_actions_technique)} | "
            f"Actions exploitation: {len(final_actions_exploitation)}"
        )
    else:
        print("Actions techniques recommandées:")
        for action in final_actions_technique:
            print(f"- {action}")
        print("Actions exploitation recommandées:")
        for action in final_actions_exploitation:
            print(f"- {action}")
    print("")
    print(f"Procédure déclenchée : {'OUI' if procedure_declenchee else 'NON'}")
    print(
        "Critère déclenchement : "
        f"taux global={100.0*float(taux_non_conformite_global):.1f}% "
        f"(seuil P>={100.0*float(seuil_recurrence_pression):.0f}%, "
        f"E>={100.0*float(seuil_recurrence_energie):.0f}%)"
    )
    if decision_data_readiness:
        status = str((decision_data_readiness or {}).get("status", "indicatif_uniquement"))
        missing = list((decision_data_readiness or {}).get("missing_inputs", []) or [])
        print(f"Statut données      : {status}")
        if missing:
            print(f"Données manquantes  : {', '.join(missing)}")
    print(f"Logs écrits          : {log_technique} | {log_exploitation}")
    print(f"Rapport écrit        : {rapport_decision}")
    print(f"Carte actuelle       : {carte_reseau_actuelle}")
    if procedure_declenchee and carte_reseau_future:
        print(f"Carte future         : {carte_reseau_future}")
    if courbes_dir:
        print(f"Courbes P-v par nœud: {courbes_dir} ({int(courbes_count)} fichiers)")
    if courbes_index:
        print(f"Index des courbes    : {courbes_index}")
    if courbes_overview:
        print(f"Heatmap pression     : {courbes_overview}")
    if courbes_zone_balance_nodes_csv:
        print(f"Noeuds suivi balance : {courbes_zone_balance_nodes_csv}")
    if courbes_compare_pressure:
        print(f"Comparatif pressions : {courbes_compare_pressure}")
    if courbes_compare_velocity:
        print(f"Comparatif vitesses  : {courbes_compare_velocity}")
    if courbes_pressure_profile:
        print(f"Profil chute P       : {courbes_pressure_profile}")
    if courbes_top_nodes:
        print(f"Top 10 noeuds crit.  : {courbes_top_nodes}")
    if courbes_profile_csv:
        print(f"Table profil chute P : {courbes_profile_csv}")
    if courbes_profile_summary_csv:
        print(f"Table segments crit. : {courbes_profile_summary_csv}")
    if audit_report_path:
        print(f"Audit hydraulique    : {audit_report_path}")

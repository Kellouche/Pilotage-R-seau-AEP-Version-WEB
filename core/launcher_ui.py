import json
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.decision_readiness import INPUT_REQUIREMENTS, missing_inputs_user_lines


def _libelle_mode_pompe(value):
    v = str(value).strip().lower()
    if v == "onoff":
        return "Marche/Arrêt"
    if v == "speed":
        return "Vitesse variable"
    return str(value)


def _libelle_portee_comparatif(value):
    v = str(value).strip().lower()
    if v == "all":
        return "Toutes les jonctions"
    if v == "demand-only":
        return "Jonctions avec demande"
    return str(value)


def _oui_non(value):
    return "Oui" if bool(value) else "Non"


def _missing_inputs_bullets(readiness):
    missing = list((readiness or {}).get("missing_inputs", []) or [])
    if not missing:
        return ["- Non précisées"]
    lines = []
    for key in missing:
        meta = INPUT_REQUIREMENTS.get(key, {})
        label = str(meta.get("label", key))
        lines.append(f"- {label}")
    return lines


def _fields_schema():
    return [
        {"name": "inp", "label": "Fichier INP", "type": "str"},
        {"name": "mode_pompe", "label": "Mode de pilotage pompe", "type": "choice", "choices": ["onoff", "speed"]},
        {"name": "seuil", "label": "Seuil pression min (m)", "type": "float"},
        {"name": "seuil_max", "label": "Seuil pression max (m)", "type": "float"},
        {"name": "seuil_vitesse_min", "label": "Seuil vitesse min (m/s)", "type": "float"},
        {"name": "seuil_vitesse_max", "label": "Seuil vitesse max (m/s)", "type": "float"},
        {"name": "speed_start", "label": "Vitesse départ", "type": "float"},
        {"name": "speed_min", "label": "Vitesse min", "type": "float"},
        {"name": "speed_max", "label": "Vitesse max", "type": "float"},
        {"name": "speed_step", "label": "Pas vitesse", "type": "float"},
        {"name": "time_step_s", "label": "Pas de temps (s)", "type": "float"},
        {"name": "etat_start", "label": "État initial (onoff)", "type": "int"},
        {"name": "max_rounds", "label": "Nombre d'itérations", "type": "int"},
        {"name": "generer_listing_non_conformites", "label": "Générer listing non-conformités", "type": "bool"},
        {"name": "seuil_listing_non_conformites", "label": "Seuil listing non-conformités (%)", "type": "float"},
        {"name": "rapport_listing_non_conformites", "label": "Rapport listing détaillé", "type": "str"},
        {"name": "seuil_recurrence_pression", "label": "Seuil récurrence pression", "type": "float"},
        {"name": "seuil_recurrence_energie", "label": "Seuil récurrence énergie", "type": "float"},
        {"name": "seuil_recurrence_vitesse", "label": "Seuil récurrence vitesse", "type": "float"},
        {"name": "comparatif_scope", "label": "Portée du comparatif", "type": "choice", "choices": ["demand-only", "all"]},
        {"name": "skip_courbes", "label": "Ignorer les courbes", "type": "bool"},
        {"name": "skip_audit_hydraulique", "label": "Ignorer l'audit hydraulique", "type": "bool"},
        {"name": "console_compact", "label": "Console compacte", "type": "bool"},
    ]


def _to_typed(raw, typ):
    if typ == "float":
        return float(raw)
    if typ == "int":
        return int(float(raw))
    if typ == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in {"1", "true", "vrai", "yes", "oui", "on"}
    return str(raw)


def _center_window(window, width, height, parent=None):
    window.update_idletasks()
    if parent is None:
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        x = max(0, int((screen_w - width) / 2))
        y = max(0, int((screen_h - height) / 2))
    else:
        parent.update_idletasks()
        x = parent.winfo_x() + max(0, int((parent.winfo_width() - width) / 2))
        y = parent.winfo_y() + max(0, int((parent.winfo_height() - height) / 2))
    window.geometry(f"{width}x{height}+{x}+{y}")


def launch_startup_window(current_config, profiles, run_callback):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    schema = _fields_schema()
    profile_names = sorted(profiles.keys())
    project_dir_raw = current_config.get("project")
    if project_dir_raw:
        scenarios_dir = Path(str(project_dir_raw)) / "outputs" / "scenarios"
    else:
        scenarios_dir = Path(str(current_config.get("scenarios_dir", "reports/scenarios")))
    scenarios_dir.mkdir(parents=True, exist_ok=True)

    root = tk.Tk()
    root.title("HydroPilot - Démarrage")
    root.minsize(760, 560)
    _center_window(root, 760, 560)

    container = ttk.Frame(root, padding=10)
    container.pack(fill="both", expand=True)

    header = ttk.Frame(container)
    header.pack(fill="x", pady=(0, 8))
    ttk.Label(header, text=PROGRAM_NAME, font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(header, text=f"Auteur: {AUTHOR_NAME}", font=("Segoe UI", 9)).pack(anchor="w")

    main_tabs = ttk.Notebook(container)
    main_tabs.pack(fill="both", expand=True)

    tab_params = ttk.Frame(main_tabs, padding=10)
    tab_sim = ttk.Frame(main_tabs, padding=10)
    tab_help = ttk.Frame(main_tabs, padding=10)
    main_tabs.add(tab_params, text="Paramétrage")
    main_tabs.add(tab_sim, text="Simulation")
    main_tabs.add(tab_help, text="Fonctionnement")

    widgets = {}

    def set_values(data):
        merged = dict(current_config)
        merged.update(data or {})
        for item in schema:
            name = item["name"]
            if name not in merged:
                continue
            v = widgets[name]["var"]
            value = merged[name]
            if item["type"] == "bool":
                v.set(bool(value))
            else:
                v.set(str(value))

    def read_form():
        out = dict(current_config)
        for item in schema:
            name = item["name"]
            typ = item["type"]
            out[name] = _to_typed(widgets[name]["var"].get(), typ)
        return out

    top = ttk.Frame(tab_params)
    top.pack(fill="x", pady=(0, 10))
    ttk.Label(top, text="Profil").pack(side="left")
    profile_var = tk.StringVar(value="normal" if "normal" in profile_names else (profile_names[0] if profile_names else ""))
    profile_box = ttk.Combobox(top, textvariable=profile_var, values=profile_names, state="readonly", width=20)
    profile_box.pack(side="left", padx=(8, 8))

    form = ttk.Frame(tab_params)
    form.pack(fill="both", expand=True)
    form.columnconfigure(0, weight=1)
    form.columnconfigure(1, weight=1)

    left_fields = schema[: (len(schema) + 1) // 2]
    right_fields = schema[(len(schema) + 1) // 2 :]
    left = ttk.Frame(form)
    right = ttk.Frame(form)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
    right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

    def build_fields(frame, fields):
        for r, item in enumerate(fields):
            name = item["name"]
            ttk.Label(frame, text=item["label"]).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=4)
            if item["name"] == "inp":
                wrap = ttk.Frame(frame)
                wrap.grid(row=r, column=1, sticky="ew", pady=4)
                var = tk.StringVar(value=str(current_config.get(name, "")))
                ttk.Entry(wrap, textvariable=var).pack(side="left", fill="x", expand=True)

                def pick_inp():
                    p = filedialog.askopenfilename(
                        title="Choisir un fichier INP",
                        filetypes=[("EPANET INP", "*.inp"), ("Tous fichiers", "*.*")],
                    )
                    if p:
                        var.set(p)

                ttk.Button(wrap, text="...", width=4, command=pick_inp).pack(side="left", padx=(6, 0))
                widgets[name] = {"var": var, "type": item["type"]}
                frame.columnconfigure(1, weight=1)
                continue
            if item["type"] == "choice":
                var = tk.StringVar(value=str(current_config.get(name, "")))
                ttk.Combobox(frame, textvariable=var, values=item["choices"], state="readonly", width=20).grid(
                    row=r, column=1, sticky="ew", pady=4
                )
            elif item["type"] == "bool":
                var = tk.BooleanVar(value=bool(current_config.get(name, False)))
                ttk.Checkbutton(frame, variable=var, text="activé").grid(row=r, column=1, sticky="w", pady=4)
            else:
                var = tk.StringVar(value=str(current_config.get(name, "")))
                justify = "right" if item["type"] in {"float", "int"} else "left"
                ttk.Entry(frame, textvariable=var, width=22, justify=justify).grid(
                    row=r, column=1, sticky="ew", pady=4
                )
            widgets[name] = {"var": var, "type": item["type"]}
        frame.columnconfigure(1, weight=1)

    build_fields(left, left_fields)
    build_fields(right, right_fields)

    def apply_profile_ui(*_):
        set_values(profiles.get(profile_var.get().strip().lower(), {}))

    def save_scenario():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        profile_name = profile_var.get().strip().lower() or "profil"
        data = read_form()
        data["profile"] = profile_name
        for existing_path in sorted(scenarios_dir.glob("*.json")):
            try:
                existing_data = json.loads(existing_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if existing_data == data:
                scenario_var.set(str(existing_path))
                status_var.set(f"Scénario déjà existant: {existing_path.name}")
                messagebox.showinfo(
                    "Scénario",
                    (
                        "Un scénario strictement identique existe déjà.\n"
                        "Aucune nouvelle sauvegarde n'a été faite.\n\n"
                        f"Fichier: {existing_path.name}"
                    ),
                )
                return

        base_name = f"scenario_{profile_name}_{ts}"
        target = scenarios_dir / f"{base_name}.json"
        i = 1
        while target.exists():
            target = scenarios_dir / f"{base_name}_{i}.json"
            i += 1
        target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        messagebox.showinfo("Scénario", f"Scénario enregistré:\n{target}")

    bar = ttk.Frame(tab_params)
    bar.pack(fill="x", pady=(8, 0))
    ttk.Button(bar, text="Sauvegarder scénario", command=save_scenario).pack(side="left")

    sim_tabs = ttk.Notebook(tab_sim)
    sim_tabs.pack(fill="both", expand=True)
    sub_launch = ttk.Frame(sim_tabs, padding=8)
    sub_result = ttk.Frame(sim_tabs, padding=8)
    sim_tabs.add(sub_launch, text="Lancement")
    sim_tabs.add(sub_result, text="Résultats")

    run_box = ttk.LabelFrame(sub_launch, text="Scénario enregistré", padding=10)
    run_box.pack(fill="x", pady=(0, 10))
    scenario_var = tk.StringVar(value="")
    ttk.Entry(run_box, textvariable=scenario_var).pack(side="left", fill="x", expand=True)

    def pick_scenario_from_project():
        files = sorted(scenarios_dir.glob("*.json"), key=lambda p: p.name.lower())
        if not files:
            messagebox.showwarning(
                "Aucun scénario",
                f"Aucun fichier JSON trouvé dans:\n{scenarios_dir}",
            )
            return None

        dlg = tk.Toplevel(root)
        dlg.title("Scénarios du projet")
        dlg.transient(root)
        dlg.grab_set()
        dlg.resizable(False, False)

        body = ttk.Frame(dlg, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Dossier: {scenarios_dir}").pack(anchor="w", pady=(0, 6))

        lb = tk.Listbox(body, height=min(12, max(4, len(files))), width=60, activestyle="none")
        lb.pack(fill="both", expand=True)
        for fp in files:
            lb.insert("end", fp.name)
        lb.selection_set(0)
        lb.activate(0)

        selected = {"path": None}

        def _ok():
            sel = lb.curselection()
            if not sel:
                return
            selected["path"] = files[sel[0]]
            dlg.destroy()

        def _cancel():
            dlg.destroy()

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Charger", command=_ok).pack(side="right")
        ttk.Button(actions, text="Annuler", command=_cancel).pack(side="right", padx=(0, 8))
        lb.bind("<Double-Button-1>", lambda _e: _ok())

        w, h = 560, 320
        _center_window(dlg, w, h, parent=root)
        root.wait_window(dlg)
        return selected["path"]

    def load_scenario():
        p = pick_scenario_from_project()
        if not p:
            return
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        set_values(data)
        scenario_var.set(str(p))
        progress_var.set(0.0)
        status_var.set(f"Scénario chargé: {Path(p).name}")

    ttk.Button(run_box, text="Charger...", command=load_scenario).pack(side="left", padx=(8, 0))

    progress_var = tk.DoubleVar(value=0.0)
    ttk.Progressbar(sub_launch, orient="horizontal", mode="determinate", maximum=100.0, variable=progress_var).pack(
        fill="x", pady=(8, 6)
    )
    status_var = tk.StringVar(value="Prêt.")
    status_label = ttk.Label(sub_launch, textvariable=status_var, justify="left", anchor="w")
    status_label.pack(fill="x", anchor="w")
    status_label.configure(wraplength=700)

    def _update_status_wrap(_event=None):
        w = max(320, int(sub_launch.winfo_width()) - 24)
        status_label.configure(wraplength=w)

    sub_launch.bind("<Configure>", _update_status_wrap)

    results_text = tk.Text(sub_result, height=14, wrap="word")
    results_text.pack(fill="both", expand=True)
    results_text.insert("1.0", "Les résultats clés de simulation apparaîtront ici.")
    results_text.config(state="disabled")

    def write_results(summary):
        params = summary.get("params_used", {}) if isinstance(summary, dict) else {}
        kpis = summary.get("kpis", {}) if isinstance(summary, dict) else {}
        k_service = kpis.get("service", {}) if isinstance(kpis, dict) else {}
        k_hyd = kpis.get("hydraulique", {}) if isinstance(kpis, dict) else {}
        k_v = kpis.get("vitesse_risque", {}) if isinstance(kpis, dict) else {}
        hot = summary.get("velocity_hotspots", []) if isinstance(summary, dict) else []
        readiness = summary.get("decision_data_readiness", {}) if isinstance(summary, dict) else {}
        missing_bullets = _missing_inputs_bullets(readiness)
        missing_help = missing_inputs_user_lines(readiness)
        lines = [
            f"Réseau: {summary.get('network', 'N/A')}",
            f"Scénario: {summary.get('scenario_name', 'N/A')}",
            f"Verdict: {summary.get('verdict', 'N/A')}",
            f"Consigne retenue: {summary.get('consigne', 'N/A')}",
            f"Heure critique: {summary.get('critical_hour', 'N/A')}",
            f"Procédure déclenchée: {'OUI' if summary.get('procedure') else 'NON'}",
            f"Statut qualification données: {readiness.get('status', 'indicatif_uniquement')}",
            "Données minimales manquantes:",
            *missing_bullets,
            "Détail des données minimales:",
            *missing_help,
            "",
            "KPI - Service:",
            f"- Conformité pression: {float(k_service.get('pressure_conformity_pct', 0.0)):.1f}%",
            f"- Pas de temps simulés: {k_service.get('steps_total', 'N/A')}",
            f"- Pas valides: {k_service.get('steps_valid', 'N/A')}",
            f"- Pas pression non conformes: {k_service.get('steps_non_ok', 'N/A')}",
            f"- Verdict global: {k_service.get('verdict_global', 'N/A')}",
            f"- Heure critique (h): {k_service.get('critical_hour_h', 'N/A')}",
            "",
            "KPI - Hydraulique:",
            f"- Nuds sous-pression (pas critique): {k_hyd.get('node_under_count_critical_step', 'N/A')}",
            f"- Nuds surpression (pas critique): {k_hyd.get('node_over_count_critical_step', 'N/A')}",
            f"- Point le plus faible: {k_hyd.get('worst_pressure_node', 'N/A')} ({float(k_hyd.get('worst_pressure_m', 0.0)):.2f} m)",
            f"- Récurrence pression: {float(k_hyd.get('pressure_recurrence_ratio_pct', 0.0)):.1f}%",
            (
                f"- Nuds persistants sous/sur: "
                f"{k_hyd.get('persistent_under_nodes_count', 'N/A')}/"
                f"{k_hyd.get('persistent_over_nodes_count', 'N/A')}"
            ),
            "",
            "KPI - Vitesse et risque:",
            f"- Nœuds avec non-conformité vitesse: {k_v.get('velocity_non_ok_nodes_count', 'N/A')}",
            f"- Pas non conformes vitesse: {k_v.get('velocity_steps_non_ok', 'N/A')}",
            (
                f"- Nuds persistants vitesse basse/haute: "
                f"{k_v.get('persistent_low_velocity_nodes_count', 'N/A')}/"
                f"{k_v.get('persistent_high_velocity_nodes_count', 'N/A')}"
            ),
            f"- Procédure déclenchée (risque): {'OUI' if k_v.get('procedure_declenchee', False) else 'NON'}",
            "",
            "Localisation vitesse hors seuil (où / quand):",
        ]
        if hot:
            for item in hot[:5]:
                windows = item.get("windows", []) or []
                windows_txt = "; ".join(windows[:3]) if windows else "N/A"
                lines.append(
                    f"- {item.get('node', 'N/A')}: {item.get('non_ok_count', 'N/A')}/{item.get('steps', 'N/A')} "
                    f"({float(item.get('rate_pct', 0.0)):.1f}%), basse={item.get('low_count', 'N/A')}, "
                    f"haute={item.get('high_count', 'N/A')} | plages: {windows_txt}"
                )
        else:
            lines.append("- Aucun nœud hors seuil vitesse détecté.")
        lines.extend(
            [
                "",
                "Paramètres réellement utilisés:",
                f"- Profil: {params.get('profile', 'N/A')}",
                (
                    f"- Mode pompe: {_libelle_mode_pompe(params.get('mode_pompe', 'N/A'))} "
                    f"| Itérations max: {params.get('max_rounds', 'N/A')}"
                ),
                f"- Pas de temps (s): {params.get('time_step_s', 'N/A')} (0 = INP)",
                f"- Seuils pression: [{params.get('seuil', 'N/A')}, {params.get('seuil_max', 'N/A')}]",
                f"- Seuils vitesse: [{params.get('seuil_vitesse_min', 'N/A')}, {params.get('seuil_vitesse_max', 'N/A')}]",
                (
                    f"- Récurrence P/E/V: "
                    f"{params.get('seuil_recurrence_pression', 'N/A')}/"
                    f"{params.get('seuil_recurrence_energie', 'N/A')}/"
                    f"{params.get('seuil_recurrence_vitesse', 'N/A')}"
                ),
                f"- Portée comparatif: {_libelle_portee_comparatif(params.get('comparatif_scope', 'N/A'))}",
                (
                    f"- Ignorer les courbes: {_oui_non(params.get('skip_courbes', False))} "
                    f"| Ignorer l'audit: {_oui_non(params.get('skip_audit_hydraulique', False))}"
                ),
                "",
                f"Rapport décision: {summary.get('decision_report', 'N/A')}",
                f"Log technique: {summary.get('tech_log', 'N/A')}",
                f"Log exploitation: {summary.get('exploit_log', 'N/A')}",
                f"Carte actuelle: {summary.get('map_current', 'N/A')}",
                f"Carte future: {summary.get('map_future', 'N/A')}",
                f"Carte profils critiques: {summary.get('map_branches', 'N/A')}",
                f"Courbes: {summary.get('curves_dir', 'N/A')}",
                f"Noeuds suivi zone balance: {summary.get('zone_balance_nodes_csv', 'N/A')}",
                f"Audit: {summary.get('audit_report', 'N/A')}",
            ]
        )
        lines[8:8] = missing_help
        results_text.config(state="normal")
        results_text.delete("1.0", "end")
        results_text.insert("1.0", "\n".join(lines))
        results_text.config(state="disabled")
        sim_tabs.select(sub_result)

    running = {"flag": False}

    def on_progress(pct, msg):
        progress_var.set(float(pct))
        status_var.set(str(msg))
        root.update_idletasks()

    def run_simulation_ui():
        if running["flag"]:
            return
        if not str(scenario_var.get()).strip():
            messagebox.showwarning(
                "Scénario requis",
                "Charge d'abord un scénario JSON dans l'onglet Simulation avant de lancer.",
            )
            return
        try:
            cfg = read_form()
            selected_scenario = str(scenario_var.get()).strip()
            if selected_scenario:
                cfg["scenario_name"] = Path(selected_scenario).stem
            else:
                cfg["scenario_name"] = profile_var.get().strip().lower() or "non_precise"
        except Exception as exc:
            messagebox.showerror("Paramètres invalides", str(exc))
            return
        running["flag"] = True
        progress_var.set(0.0)
        status_var.set("Démarrage...")
        try:
            summary = run_callback(cfg, on_progress)
            on_progress(100.0, "Simulation terminée.")
            write_results(summary or {})
            main_tabs.select(tab_sim)
        except Exception as exc:
            messagebox.showerror("Erreur simulation", str(exc))
            status_var.set("Erreur.")
        finally:
            running["flag"] = False

    actions = ttk.Frame(sub_launch)
    actions.pack(fill="x", pady=(10, 0))
    ttk.Button(actions, text="Lancer simulation", command=run_simulation_ui).pack(side="right")
    ttk.Button(actions, text="Fermer", command=root.destroy).pack(side="right", padx=(0, 8))

    help_text = tk.Text(tab_help, wrap="word", height=18)
    help_text.pack(fill="both", expand=True)
    help_text.insert(
        "1.0",
        (
            "1) Onglet Paramétrage:\n"
            "- Choisir un profil.\n"
            "- Ajuster les paramètres (dont le fichier INP via le bouton ...).\n"
            "- Sauvegarder le scénario au format JSON.\n\n"
            "2) Onglet Simulation:\n"
            "- Charger un scénario JSON.\n"
            "- Lancer la simulation.\n"
            "- Suivre la barre de progression.\n"
            "- Lire les KPI et localisations 'où/quand' dans Résultats.\n\n"
            "3) Sorties générées:\n"
            "- Rapport décision, logs, cartes, courbes et audit."
        ),
    )
    help_text.config(state="disabled")

    profile_box.bind("<<ComboboxSelected>>", apply_profile_ui)
    apply_profile_ui()
    try:
        root.mainloop()
    except KeyboardInterrupt:
        try:
            root.destroy()
        except Exception:
            pass





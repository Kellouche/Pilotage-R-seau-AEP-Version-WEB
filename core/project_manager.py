import json
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.epanet_interface import charger_reseau
from core.app_config import load_config_json
from core.decision_readiness import evaluate_data_readiness
from core.network_map import export_non_conformity_map


PROJECTS_ROOT = Path("projects")


def _center_window(window, width, height, parent=None):
    try:
        window.wait_visibility()
    except Exception:
        pass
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


def _safe_project_name(name):
    src = unicodedata.normalize("NFKD", str(name).strip())
    ascii_src = src.encode("ascii", "ignore").decode("ascii")
    cleaned = "".join(c if (c.isalnum() or c in ("-", "_")) else "_" for c in ascii_src)
    cleaned = cleaned.strip("_")
    return cleaned or "projet"


def _project_defaults(project_dir, inp_path):
    outputs = project_dir / "outputs"
    return {
        "project": str(project_dir),
        "inp": str(inp_path),
        "log_technique": str(outputs / "logs" / "technique.log"),
        "log_exploitation": str(outputs / "logs" / "exploitation.log"),
        "rapport_decision": str(outputs / "reports" / "decision_report.txt"),
        "carte_reseau": str(outputs / "cartes" / "non_conformite_pression_actuelle.png"),
        "carte_reseau_futur": str(outputs / "cartes" / "non_conformite_pression_futur.png"),
        "courbes_dir": str(outputs / "courbes" / "pression_vitesse"),
        "rapport_audit_hydraulique": str(outputs / "reports" / "hydraulic_audit.txt"),
        "scenarios_dir": str(outputs / "scenarios"),
        "time_step_s": 0.0,
    }


def _default_units_reference(inp_path=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return {
        "generated_at": now,
        "reference_source": "default",
        "reference_inp": str(inp_path) if inp_path else None,
        "epanet": {
            "flow": "CMH",
            "pressure": "METERS",
        },
        "working": {
            "flow_input": "l/s",
            "flow_internal": "m3/h",
            "pressure_input": "m",
            "pressure_internal": "m",
        },
    }


def _infer_units_reference_from_inp(inp_path):
    payload = _default_units_reference(inp_path=inp_path)
    path = Path(inp_path)
    if not path.exists():
        return payload
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        in_options = False
        for raw in lines:
            line = str(raw or "").strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]"):
                in_options = line.upper() == "[OPTIONS]"
                continue
            if not in_options:
                continue
            compact = " ".join(line.replace("\t", " ").split())
            upper = compact.upper()
            if upper.startswith("UNITS "):
                payload["epanet"]["flow"] = compact.split(" ", 1)[1].strip().upper()
            elif upper.startswith("PRESSURE "):
                payload["epanet"]["pressure"] = compact.split(" ", 1)[1].strip().upper()
        flow_unit = str(payload["epanet"]["flow"]).upper()
        pressure_unit = str(payload["epanet"]["pressure"]).upper()
        if flow_unit in {"CMH"}:
            payload["working"]["flow_input"] = "l/s"
            payload["working"]["flow_internal"] = "m3/h"
        elif flow_unit in {"LPS", "L/S"}:
            payload["working"]["flow_input"] = "l/s"
            payload["working"]["flow_internal"] = "l/s"
        else:
            payload["working"]["flow_input"] = flow_unit.lower()
            payload["working"]["flow_internal"] = flow_unit.lower()
        if pressure_unit == "METERS":
            payload["working"]["pressure_input"] = "m"
            payload["working"]["pressure_internal"] = "m"
        elif pressure_unit == "PSI":
            payload["working"]["pressure_input"] = "psi"
            payload["working"]["pressure_internal"] = "psi"
        else:
            payload["working"]["pressure_input"] = pressure_unit.lower()
            payload["working"]["pressure_internal"] = pressure_unit.lower()
        payload["reference_source"] = "inp"
    except Exception:
        return payload
    return payload


def _units_reference_path(project_dir):
    return Path(project_dir) / "config" / "units_reference.json"


def ensure_units_reference(project_dir, inp_path=None):
    project_dir = Path(project_dir)
    target = _units_reference_path(project_dir)
    if target.exists():
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                return payload
        except Exception:
            pass
    if inp_path is None:
        inp_files = sorted((project_dir / "data").glob("*.inp"))
        inp_path = inp_files[0] if inp_files else None
    payload = _infer_units_reference_from_inp(inp_path) if inp_path else _default_units_reference()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def _generate_project_jsons(project_dir, inp_path):
    wn = charger_reseau(str(inp_path))
    try:
        pumps = [str(x) for x in wn.getLinkPumpNameID()]
        valves = [str(x) for x in wn.getLinkValveNameID()]
        reservoirs = [str(x) for x in wn.getNodeReservoirNameID()]
        tanks = [str(x) for x in wn.getNodeTankNameID()]
        junctions = [str(x) for x in wn.getNodeJunctionNameID()]
        links = [str(x) for x in wn.getLinkNameID()]
        nodes = [str(x) for x in wn.getNodeNameID()]
    finally:
        wn.unload()

    config_dir = project_dir / "config"
    profile = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "network_file": str(inp_path),
        "counts": {
            "nodes": len(nodes),
            "junctions": len(junctions),
            "links": len(links),
            "pumps": len(pumps),
            "valves": len(valves),
            "reservoirs": len(reservoirs),
            "tanks": len(tanks),
        },
    }
    mapping = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "roles": {
            "main_pump": pumps[0] if pumps else None,
            "focus_node": junctions[0] if junctions else (nodes[0] if nodes else None),
            "priority_nodes": junctions[:5],
        },
        "assets": {
            "pumps": pumps,
            "valves": valves,
            "reservoirs": reservoirs,
            "tanks": tanks,
            "junctions": junctions,
        },
    }
    (config_dir / "network_profile.json").write_text(
        json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (config_dir / "mapping.json").write_text(
        json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _generate_initial_network_map(project_dir, inp_path):
    cartes_dir = project_dir / "outputs" / "cartes"
    map_path = cartes_dir / "schema_reseau_initial.png"
    metadata = {
        "datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    export_non_conformity_map(
        inp_path=str(inp_path),
        node_non_conformity=[],
        output_path=str(map_path),
        title="Initial network layout",
        metadata=metadata,
        show_non_conformity_scale=False,
        uniform_junction_color="#4f9bbd",
    )
    return str(map_path)


def list_projects():
    PROJECTS_ROOT.mkdir(parents=True, exist_ok=True)
    return sorted([p for p in PROJECTS_ROOT.iterdir() if p.is_dir()], key=lambda p: p.name.lower())


def create_project(project_name, inp_source):
    PROJECTS_ROOT.mkdir(parents=True, exist_ok=True)
    safe = _safe_project_name(project_name)
    project_dir = PROJECTS_ROOT / safe
    if project_dir.exists():
        raise FileExistsError(f"Projet déjà existant: {project_dir.name}")
    project_dir.mkdir(parents=True, exist_ok=False)
    for rel in [
        "data",
        "config",
        "inputs/daily",
        "outputs/logs",
        "outputs/reports",
        "outputs/cartes",
        "outputs/courbes/pression_vitesse",
        "outputs/scenarios",
    ]:
        (project_dir / rel).mkdir(parents=True, exist_ok=True)

    inp_source_path = Path(inp_source)
    if not inp_source_path.exists():
        raise FileNotFoundError(f"Fichier INP introuvable: {inp_source}")
    # Conserver le nom d'origine du fichier pour la traçabilité projet.
    inp_target = project_dir / "data" / inp_source_path.name
    shutil.copy2(inp_source_path, inp_target)

    defaults = _project_defaults(project_dir, inp_target)
    (project_dir / "config" / "run_defaults.json").write_text(
        json.dumps(defaults, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    ensure_units_reference(project_dir, inp_target)
    _generate_project_jsons(project_dir, inp_target)
    _generate_initial_network_map(project_dir, inp_target)
    return project_dir


def delete_project(project_name):
    safe = _safe_project_name(project_name)
    project_dir = PROJECTS_ROOT / safe
    if not project_dir.exists():
        raise FileNotFoundError(f"Projet introuvable: {safe}")
    shutil.rmtree(project_dir)


def load_project_defaults(project_dir):
    project_dir = Path(project_dir)
    cfg = project_dir / "config" / "run_defaults.json"
    if not cfg.exists():
        raise FileNotFoundError(f"Configuration projet introuvable: {cfg}")
    ensure_units_reference(project_dir)
    
    # Vérifier si la carte initiale existe, sinon la générer
    initial_map_path = project_dir / "outputs" / "cartes" / "schema_reseau_initial.png"
    if not initial_map_path.exists():
        # Trouver le fichier INP du projet
        inp_files = list((project_dir / "data").glob("*.inp"))
        if inp_files:
            inp_path = inp_files[0]
            try:
                _generate_initial_network_map(project_dir, inp_path)
                print(f"Carte initiale générée: {initial_map_path}")
            except Exception as e:
                print(f"Erreur lors de la génération de la carte initiale: {e}")
    
    return load_config_json(str(cfg))


def project_selector_dialog():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    selected = {"path": None}
    root = tk.Tk()
    root.title("Gestion des projets")
    width, height = 500, 330
    root.resizable(False, False)
    _center_window(root, width, height)

    frame = ttk.Frame(root, padding=10)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=PROGRAM_NAME, font=("Segoe UI", 11, "bold")).pack(anchor="w")
    ttk.Label(frame, text=f"Auteur: {AUTHOR_NAME}", font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 8))
    ttk.Label(frame, text="Projets existants", font=("Segoe UI", 10, "bold")).pack(anchor="w")

    listbox = tk.Listbox(
        frame,
        height=10,
        activestyle="none",  # évite le soulignement de l'élément actif
        font=("Segoe UI", 10, "normal"),
    )
    listbox.pack(fill="both", expand=True, pady=(6, 10))

    def refresh():
        listbox.delete(0, "end")
        for p in list_projects():
            listbox.insert("end", p.name)
        if listbox.size() > 0:
            listbox.selection_clear(0, "end")
            listbox.selection_set(0)
            listbox.activate(0)
            listbox.see(0)

    def get_selected_name():
        sel = listbox.curselection()
        if not sel:
            return None
        return listbox.get(sel[0])

    def create_action():
        name = simpledialog.askstring("Nouveau projet", "Nom du projet:", parent=root)
        if not name:
            return
        inp = filedialog.askopenfilename(
            title="Choisir le schéma INP",
            filetypes=[("EPANET INP", "*.inp"), ("Tous fichiers", "*.*")],
        )
        if not inp:
            return
        try:
            create_project(name, inp)
            refresh()
            messagebox.showinfo("Projet", f"Projet créé: {_safe_project_name(name)}")
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))

    def load_action():
        name = get_selected_name()
        if not name:
            messagebox.showwarning("Projet", "Sélectionne un projet.")
            return
        project_path = PROJECTS_ROOT / name
        readiness = evaluate_data_readiness(project_dir=project_path)
        try:
            defaults = load_project_defaults(project_path)
            network_name = Path(str(defaults.get("inp", "reseau_inconnu.inp"))).name
        except Exception:
            network_name = "reseau_inconnu.inp"
        status = str(readiness.get("status", "indicatif_uniquement"))
        status_txt = "décisionnel" if status == "admissible_exploitation" else "indicatif"
        dlg = tk.Toplevel(root)
        dlg.title("Qualification données")
        dlg.transient(root)
        dlg.grab_set()
        dlg.resizable(False, False)

        body = ttk.Frame(dlg, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text=f"Les données du réseau ({network_name}) servent à dresser un statut indicatif ou décisionnel.",
            wraplength=460,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(body, text="").pack(anchor="w")  # retour à la ligne
        ttk.Label(
            body,
            text=f"Statut actuel : {status_txt}.",
            font=("Segoe UI", 10, "bold"),
            justify="left",
        ).pack(anchor="w")
        ttk.Button(body, text="OK", command=dlg.destroy).pack(anchor="e", pady=(10, 0))

        dw, dh = 520, 160
        _center_window(dlg, dw, dh, parent=None)
        root.wait_window(dlg)
        selected["path"] = str(project_path)
        root.destroy()

    def delete_action():
        name = get_selected_name()
        if not name:
            messagebox.showwarning("Projet", "Sélectionne un projet.")
            return
        ok = messagebox.askyesno(
            "Suppression",
            f"Supprimer le projet '{name}' avec tout son contenu ",
            icon="warning",
        )
        if not ok:
            return
        try:
            delete_project(name)
            refresh()
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))

    actions = ttk.Frame(frame)
    actions.pack(fill="x")
    ttk.Button(actions, text="Nouveau", command=create_action).pack(side="left")
    ttk.Button(actions, text="Charger", command=load_action).pack(side="left", padx=(8, 0))
    ttk.Button(actions, text="Supprimer", command=delete_action).pack(side="left", padx=(8, 0))
    ttk.Button(actions, text="Annuler", command=root.destroy).pack(side="right")

    refresh()
    root.mainloop()
    return selected["path"]

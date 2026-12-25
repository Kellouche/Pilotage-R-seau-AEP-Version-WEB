#!/usr/bin/env python3
"""
Photo de référence (golden master) HydroPilot — garantie métier.

Cet outil fige les résultats hydrauliques d'un projet comme référence officielle, puis
vérifie après chaque modification du logiciel que les résultats restent identiques.

Trois modes :
  compare     (défaut) Compare les résultats ACTUELS du projet avec la photo gelée.
              Non destructif : rien n'est relancé, rien n'est modifié.
  resimulate  Copie le projet, rejoue la simulation COMPLÈTE sur la copie, puis compare
              les nouveaux résultats à la photo. C'est la preuve complète. La copie est
              supprimée après comparaison (sauf --keep).
  refreeze    Regèle la photo à partir des résultats actuels (action explicite, à réserver
              aux évolutions métier volontaires).

Utilisation :
  python tests/compare_golden_master.py --project SC2026-Base
  python tests/compare_golden_master.py --project SC2026-Base --mode resimulate --keep
  python tests/compare_golden_master.py --project SC2026-Base --mode refreeze

Codes de retour : 0 = PASS, 1 = différences détectées, 2 = erreur d'utilisation.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = Path(__file__).resolve().parent / "golden_master"
TOLERANCES_FILE = GOLDEN_DIR / "tolerances.json"

PRESSURE_FIELDS = [
    "pressure_under_pct", "pressure_over_pct",
    "pressure_min", "pressure_max", "pressure_avg", "pressure_steps",
]
VELOCITY_FIELDS = [
    "avg_velocity", "min_velocity", "max_velocity",
    "low_count", "high_count", "low_pct", "high_pct", "velocity_steps",
]
# Clés de configuration reprises telles quelles pour rejouer une simulation identique
RUN_CONFIG_KEYS = [
    "profile", "mode_pompe", "time_step_s", "max_rounds",
    "seuil", "seuil_max", "seuil_vitesse_min", "seuil_vitesse_max",
    "seuil_recurrence_pression", "seuil_recurrence_energie", "seuil_recurrence_vitesse",
    "comparatif_scope", "skip_courbes", "skip_audit_hydraulique",
    "inlet_demand_multiplier",
]
CONFIDENCE_FIELDS = ["score", "level", "status_data", "conflicts_count"]
CROSSING_FIELDS = [
    "critical_hours", "critical_segments", "critical_segments_localized",
    "has_only_global_crossings",
]

SCRIPT_VERSION = "1.0"


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
            capture_output=True, text=True, timeout=10,
        )
        return out.stdout.strip() if out.returncode == 0 else "inconnu"
    except Exception:
        return "inconnu"


def package_versions() -> dict:
    versions = {}
    for pkg in ("epyt", "numpy", "pandas", "matplotlib"):
        try:
            from importlib.metadata import version
            versions[pkg] = version(pkg)
        except Exception:
            versions[pkg] = "inconnue"
    return versions


def load_tolerances() -> dict:
    with open(TOLERANCES_FILE, encoding="utf-8") as f:
        return json.load(f)


def load_results_core(project_path: Path) -> dict:
    path = project_path / "results_core.json"
    if not path.exists():
        sys.exit(f"ERREUR: {path} introuvable. Lancez d'abord une simulation pour ce projet.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Extraction des métriques (la « photo »)
# ---------------------------------------------------------------------------

def extract_metrics(data: dict) -> dict:
    """Extrait les métriques métier déterministes d'un results_core.json.

    Sont volontairement EXCLUES les données non déterministes : horodatages, chemins
    disque, durées d'exécution, textes d'analyse rédigés.
    """
    summary = dict(data.get("summary") or {})
    analysis = data.get("analysis") or {}
    perf_nodes = list((analysis.get("performance") or {}).get("nodes") or [])
    vel_nodes = list(analysis.get("velocity") or [])
    variants = data.get("variants") or {}
    crossing = ((analysis.get("crossing") or {}).get("temporal_spatial_crossing")) or {}
    confidence = (data.get("decision_intelligence") or {}).get("confidence") or {}
    metadata = data.get("simulation_metadata") or {}
    agents = data.get("agents") or {}

    return {
        "summary": summary,
        "params_used": dict(data.get("params_used") or {}),
        "nodes_pressure": {
            str(row.get("node")): {k: row.get(k) for k in PRESSURE_FIELDS}
            for row in perf_nodes
        },
        "nodes_velocity": {
            str(row.get("node")): {k: row.get(k) for k in VELOCITY_FIELDS}
            for row in vel_nodes
        },
        "agents": {k: v.get("status") for k, v in agents.items()},
        "agent_critical_nodes": agents.get("pressure", {}).get("critical_nodes"),
        "variants": {
            "count": len(variants.get("variants") or []),
            "selected": variants.get("selected"),
        },
        "crossing": {k: crossing.get(k) for k in CROSSING_FIELDS},
        "crossing_results_count": len(crossing.get("crossing_results") or []),
        "confidence": {k: confidence.get(k) for k in CONFIDENCE_FIELDS},
        "metadata": {
            "pattern_id": (metadata.get("pattern") or {}).get("id"),
            "pattern_multipliers_count": (metadata.get("pattern") or {}).get("multipliers_count"),
            "scenario_id": (metadata.get("scenario") or {}).get("id"),
            "demand_factor": (metadata.get("scenario") or {}).get("demand_factor"),
            "workflow_status": (data.get("workflow") or {}).get("status"),
        },
    }


def extract_run_config(data: dict) -> dict:
    """Configuration permettant de rejouer la simulation à l'identique."""
    params = data.get("params_used") or {}
    run_config = {k: params[k] for k in RUN_CONFIG_KEYS if k in params}
    scenario = (data.get("project_info") or {}).get("scenario") or "normal"
    inp_path = (data.get("project_info") or {}).get("inp_path") or ""
    inp_file = Path(inp_path).name if inp_path else ""
    return {"scenario": scenario, "inp_file": inp_file, "config_overrides": run_config}


# ---------------------------------------------------------------------------
# Comparaison
# ---------------------------------------------------------------------------

class Checks:
    def __init__(self):
        self.passed = 0
        self.failures = []  # (chemin, reference, nouveau, detail)

    def fail(self, path, ref, new, detail=""):
        self.failures.append((path, ref, new, detail))

    def ok(self):
        self.passed += 1

    @property
    def total(self):
        return self.passed + len(self.failures)


def _tolerance_for(leaf_name: str, ref_value: float, tol: dict) -> float:
    """Marge d'erreur admissible pour un champ numérique.

    Pressions (m CE) : tolérance absolue en mètres (±1 cm par défaut).
    Vitesses (m/s) : tolérance relative en % + plancher absolu.
    Tout le reste : tolérance relative générique + plancher absolu.
    """
    name = leaf_name.lower()
    if "pressure" in name and not name.endswith("pct") and "steps" not in name:
        return tol.get("pressure_abs_m", 0.01)
    if "velocity" in name:
        return max(tol.get("velocity_abs", 1e-6), tol.get("velocity_rel_pct", 0.1) / 100.0 * abs(ref_value))
    return max(tol.get("generic_abs", 1e-9), tol.get("generic_rel_pct", 0.1) / 100.0 * abs(ref_value))


def _diff(path: str, ref, new, tol: dict, checks: Checks) -> None:
    if isinstance(ref, bool) or isinstance(new, bool):
        if ref is new:
            checks.ok()
        else:
            checks.fail(path, ref, new, "valeur booléenne différente")
        return

    ref_num = isinstance(ref, (int, float)) and not isinstance(ref, bool)
    new_num = isinstance(new, (int, float)) and not isinstance(new, bool)
    if ref_num or new_num:
        if not (ref_num and new_num):
            checks.fail(path, ref, new, "type différent (nombre attendu)")
            return
        ref_f, new_f = float(ref), float(new)
        if math.isnan(ref_f) and math.isnan(new_f):
            checks.ok()
            return
        margin = _tolerance_for(path.split(".")[-1], ref_f, tol)
        delta = abs(new_f - ref_f)
        if delta <= margin:
            checks.ok()
        else:
            checks.fail(path, ref_f, new_f, f"écart {delta:.6g} > marge {margin:.6g}")
        return

    if isinstance(ref, dict):
        if not isinstance(new, dict):
            checks.fail(path, ref, new, "structure différente (dictionnaire attendu)")
            return
        for key in sorted(set(ref) - set(new)):
            checks.fail(f"{path}.{key}", ref[key], "<absent>", "clé manquante dans les nouveaux résultats")
        for key in sorted(set(new) - set(ref)):
            checks.fail(f"{path}.{key}", "<absent>", new[key], "clé inattendue dans les nouveaux résultats")
        for key in sorted(set(ref) & set(new)):
            _diff(f"{path}.{key}", ref[key], new[key], tol, checks)
        return

    if isinstance(ref, list):
        if not isinstance(new, list):
            checks.fail(path, ref, new, "structure différente (liste attendue)")
            return
        if len(ref) != len(new):
            checks.fail(f"{path} [longueur]", len(ref), len(new), "nombre d'éléments différent")
            return
        for i, (r, n) in enumerate(zip(ref, new)):
            _diff(f"{path}[{i}]", r, n, tol, checks)
        return

    if ref == new:
        checks.ok()
    else:
        checks.fail(path, ref, new, "valeur différente")


def check_input_freeze(project_path: Path, reference: dict) -> list[str]:
    """Vérifie que les réseaux (.inp) n'ont pas changé depuis le gel."""
    problems = []
    frozen_inputs = (reference.get("meta") or {}).get("input_files") or {}
    for filename, frozen_hash in sorted(frozen_inputs.items()):
        current = project_path / "data" / filename
        if not current.exists():
            problems.append(f"Réseau absent : data/{filename}")
            continue
        current_hash = sha256_file(current)
        # Tolérer les variations de séparateurs de ligne Windows (CRLF) vs Linux (LF)
        content = current.read_bytes()
        crlf_hash = hashlib.sha256(content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
        lf_hash = hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()
        if current_hash != frozen_hash and crlf_hash != frozen_hash and lf_hash != frozen_hash:
            problems.append(
                f"Le réseau data/{filename} a changé depuis le gel "
                f"(sha256 {frozen_hash[:12]}… → {current_hash[:12]}…). "
                "La photo de référence ne correspond plus à ce réseau."
            )
    return problems


def compare(reference: dict, new_metrics: dict, tol: dict) -> Checks:
    checks = Checks()
    _diff("metrics", reference.get("metrics"), new_metrics, tol, checks)
    return checks


def print_report(checks: Checks, context: str) -> bool:
    print()
    print(f"--- Rapport de comparaison ({context}) ---")
    print(f"Points contrôlés : {checks.total} | Conformes : {checks.passed} | Écarts : {len(checks.failures)}")
    for path, ref, new, detail in checks.failures[:20]:
        print(f"  ✗ {path}")
        print(f"      référence : {ref!r}")
        print(f"      nouveau   : {new!r}")
        if detail:
            print(f"      ({detail})")
    if len(checks.failures) > 20:
        print(f"  … et {len(checks.failures) - 20} autre(s) écart(s)")
    if not checks.failures:
        print("  ✓ Tous les points contrôlés sont identiques à la photo de référence.")
        print()
        print("RÉSULTAT : PASS — les résultats hydrauliques sont inchangés.")
        return True
    print()
    print("RÉSULTAT : ÉCHEC — des résultats ont changé. Ne pas valider la modification.")
    return False


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

def reference_path(project: str) -> Path:
    return GOLDEN_DIR / project / "reference.json"


def load_reference(project: str) -> dict:
    path = reference_path(project)
    if not path.exists():
        sys.exit(
            f"ERREUR: aucune photo de référence pour « {project} ».\n"
            f"Créez-la avec : python tests/compare_golden_master.py --project {project} --mode refreeze"
        )
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def photo_a_la_date(reference: dict, calcule_le: str | None) -> dict:
    """Photo valable à la date d'un résultat enregistré : une évolution décidée après ce calcul y est remise à « avant ».

    Réservé à la relecture de résultats enregistrés. Le rejeu, lui, exige toujours les valeurs d'aujourd'hui.
    """
    photo = copy.deepcopy(reference)
    for evolution in reversed((reference.get("meta") or {}).get("evolutions") or []):
        if not calcule_le or str(calcule_le) >= evolution["date"]:
            continue
        print(f"  [NOTE] Résultats enregistrés avant l'ADR {evolution['adr']} : {len(evolution['points'])} point(s) de décision "
              "comparés à leur valeur d'alors.")
        for point in evolution["points"]:
            *parents, feuille = point["chemin"].split(".")
            cible = photo
            for cle in parents:
                cible = cible[cle]
            cible[feuille] = point["avant"]
    return photo


def warn_environment(reference: dict) -> None:
    frozen_env = (reference.get("meta") or {}).get("environment") or {}
    current_env = package_versions()
    for pkg, frozen in sorted(frozen_env.items()):
        current = current_env.get(pkg, "inconnue")
        if frozen != current:
            print(f"  [ATTENTION] version de {pkg} : gelée={frozen}, actuelle={current}")


def mode_compare(project: str) -> int:
    reference = load_reference(project)
    warn_environment(reference)
    project_path = REPO_ROOT / "projects" / project

    input_problems = check_input_freeze(project_path, reference)
    if input_problems:
        for problem in input_problems:
            print(f"  ✗ {problem}")
        print()
        print("RÉSULTAT : ÉCHEC — les réseaux d'entrée ne correspondent plus à la photo gelée.")
        print("Si ce changement est volontaire, reglez la photo : --mode refreeze")
        return 1

    resultats = load_results_core(project_path)
    photo = photo_a_la_date(reference, (resultats.get("project_info") or {}).get("timestamp"))
    checks = compare(photo, extract_metrics(resultats), load_tolerances())
    return 0 if print_report(checks, f"comparaison des résultats actuels — projet {project}") else 1


def mode_resimulate(project: str, keep: bool) -> int:
    reference = load_reference(project)
    warn_environment(reference)
    src = REPO_ROOT / "projects" / project
    tmp_id = f"{project}_golden_tmp"
    tmp_dir = REPO_ROOT / "projects" / tmp_id

    print(f"1/4 Copie du projet vers « {tmp_id} » (l'original n'est pas touché)…")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    shutil.copytree(src, tmp_dir)

    run = reference.get("run") or {}
    inp_file = run.get("inp_file")
    # Chemin RELATIF obligatoire : le toolkit EPANET (code C) ne sait pas ouvrir
    # les chemins absolus contenant des caractères non ASCII (ex. « Réseau »).
    inp_path = Path("projects") / tmp_id / "data" / inp_file
    if not inp_path.exists():
        sys.exit(f"ERREUR: réseau introuvable dans la copie : {inp_path}")

    shutil.rmtree(tmp_dir / "outputs", ignore_errors=True)   # projet neuf : rien d'un calcul antérieur

    print(f"2/4 Rejoue la simulation complète (scénario {run.get('scenario')}) — cela peut prendre plusieurs minutes…")
    sys.path.insert(0, str(REPO_ROOT))
    try:
        from core.epanet_patterns import PROFIL_MODELE
        from web_core.web_simulation_pipeline import run_web_simulation
        # La photo date d'avant le 23/12/2026 : le profil demandé y était noté, mais le calcul suivait celui du
        # fichier .inp (d'où « pattern_id » = BASE). Depuis, le profil demandé est appliqué : pour refaire le même
        # calcul, il faut donc demander celui du fichier. Seuls ces deux noms sont repris de la photo.
        figees = reference["metrics"]
        recette = dict(run.get("config_overrides") or {})
        ancienne = figees["metadata"].get("pattern_id") != recette.get("profile")
        if ancienne:
            recette["profile"] = PROFIL_MODELE
        run_web_simulation(
            project_id=tmp_id,
            inp_path=str(inp_path),
            scenario=run.get("scenario", "normal"),
            config_overrides=recette,
        )
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    print("3/4 Comparaison des nouveaux résultats avec la photo de référence…")
    new_metrics = extract_metrics(load_results_core(tmp_dir))
    if ancienne and new_metrics["params_used"].get("profile") == PROFIL_MODELE == new_metrics["metadata"].get("pattern_id"):
        new_metrics["params_used"]["profile"] = figees["params_used"]["profile"]
        new_metrics["metadata"]["pattern_id"] = figees["metadata"]["pattern_id"]
    checks = compare(reference, new_metrics, load_tolerances())
    ok = print_report(checks, f"re-simulation complète sur copie — projet {project}")

    print("4/4 Nettoyage…")
    if keep:
        print(f"   Copie conservée : {tmp_dir} (--keep)")
    else:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print("   Copie de travail supprimée.")

    return 0 if ok else 1


def mode_refreeze(project: str) -> int:
    project_path = REPO_ROOT / "projects" / project
    data = load_results_core(project_path)

    previous = load_reference(project) if reference_path(project).exists() else None
    input_problems = check_input_freeze(project_path, previous) if previous else []

    input_files = {
        p.name: sha256_file(p) for p in sorted((project_path / "data").glob("*.inp"))
    }
    if not input_files:
        sys.exit(f"ERREUR: aucun fichier .inp dans {project_path / 'data'}")

    reference = {
        "meta": {
            "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "frozen_by": f"compare_golden_master.py v{SCRIPT_VERSION}",
            "git_commit": git_commit(),
            "source_project": project,
            "results_generated_at": (data.get("project_info") or {}).get("timestamp"),
            "simulation_mode": (data.get("project_info") or {}).get("mode"),
            "input_files": input_files,
            "environment": package_versions(),
        },
        "run": extract_run_config(data),
        "metrics": extract_metrics(data),
    }

    out = reference_path(project)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(reference, f, ensure_ascii=False, indent=1, sort_keys=True)

    metrics = reference["metrics"]
    summary = metrics.get("summary") or {}
    print(f"Photo de référence gelée : {out}")
    print(f"  Réseaux figés (sha256) : {', '.join(input_files)}")
    print(f"  Commit : {reference['meta']['git_commit']}")
    print(f"  Contenu : {len(metrics.get('nodes_pressure', {}))} nœuds de pression, "
          f"{len(metrics.get('nodes_velocity', {}))} nœuds de vitesse, "
          f"{len(summary)} KPIs de synthèse, agents, variantes, croisements, confiance décisionnelle.")
    if previous:
        checks = Checks()
        _diff("metrics", previous.get("metrics"), reference.get("metrics"), load_tolerances(), checks)
        print(f"  Changement par rapport à la photo précédente : {len(checks.failures)} écart(s) sur "
              f"{checks.total} points contrôlés.")
    if input_problems:
        print("  [NOTE] Les réseaux d'entrée avaient changé depuis la photo précédente — nouveau gel justifié.")
    print()
    print("À partir de maintenant, toute modification du logiciel sera comparée à cette photo :")
    print(f"  python tests/compare_golden_master.py --project {project}")
    return 0


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Photo de référence (golden master) HydroPilot")
    parser.add_argument("--project", default="SC2026-Base", help="identifiant du projet (dossier dans projects/)")
    parser.add_argument("--mode", choices=["compare", "resimulate", "refreeze"], default="compare")
    parser.add_argument("--keep", action="store_true",
                        help="(resimulate) conserve la copie de travail après comparaison")
    args = parser.parse_args()

    print(f"HydroPilot — photo de référence | projet « {args.project} » | mode {args.mode}")
    print()

    # Le pipeline écrit dans « projects/... » en chemin relatif : forcer la racine du dépôt.
    os.chdir(REPO_ROOT)

    if args.mode == "compare":
        return mode_compare(args.project)
    if args.mode == "resimulate":
        return mode_resimulate(args.project, keep=args.keep)
    return mode_refreeze(args.project)


if __name__ == "__main__":
    sys.exit(main())

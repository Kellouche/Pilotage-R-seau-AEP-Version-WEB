"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Vérifier que les variantes .inp de réseaux futurs sont écrites dans
        projects/<projet>/outputs/reseaux_futurs/ sous le nom du modèle
        d'origine (args.inp_origine), sans polluer data/, et que la galerie
        relit aussi bien les anciens chemins data/ que les nouveaux chemins
        outputs/reseaux_futurs/.
"""

from pathlib import Path

import pytest

from core.app_config import build_parser
from core.simulation_pipeline import execute_simulation
from web_core import web_routes_galerie

INP_MINIMAL = """[TITLE]
Réseau minimal pour test des réseaux futurs

[JUNCTIONS]
;ID              Elev        Demand      Pattern
 J1              100.0       10.0        1
 J2              95.0        8.0         1

[RESERVOIRS]
;ID              Head        Pattern
 R1              150.0

[PIPES]
;ID              Node1   Node2   Length  Diameter    Roughness   MinorLoss   Status
 P1              R1      J1      500     200         100         0           Open
 P2              J1      J2      400     150         100         0           Open

[PATTERNS]
;ID              Multipliers
 1               0.8  1.0  1.2  1.0

[TIMES]
 Duration        4:00
 Hydraulic Timestep 1:00
 Report Timestep 1:00

[OPTIONS]
 Units           LPS
 Headloss        H-W

[COORDINATES]
 R1              0       0
 J1              100     0
 J2              200     0

[END]
"""


def _args_simulation(tmp_path: Path, inp_path: Path, project_dir: Path | None, inp_origine: str | None = None):
    parser = build_parser()
    args = parser.parse_args([])
    args.project = str(project_dir) if project_dir is not None else None
    args.inp = str(inp_path)
    if inp_origine is not None:
        args.inp_origine = inp_origine
    args.scenario_name = "test_futurs"
    args.no_console_output = True
    args.console_compact = True
    args.skip_courbes = True
    args.skip_audit_hydraulique = True
    args.skip_db_write = True
    args.skip_pdf_reports = True
    args.skip_pressure_profiles = True
    args.generer_graphiques_haute_resolution = False
    args.max_rounds = 1

    sorties = (project_dir or tmp_path / "sorties") / "outputs"
    rapports = (project_dir or tmp_path / "sorties") / "reports"
    args.log_technique = str(rapports / "logs" / "technique.log")
    args.log_exploitation = str(rapports / "logs" / "exploitation.log")
    args.rapport_decision = str(rapports / "rapports" / "decision_report.txt")
    args.rapport_listing_non_conformites = str(rapports / "rapports" / "non_conformites_listing.txt")
    args.rapport_audit_hydraulique = str(rapports / "rapports" / "audit_hydraulique.txt")
    args.carte_reseau = str(sorties / "cartes" / "non_conformites.png")
    args.carte_reseau_futur = str(sorties / "cartes" / "recommandations.png")
    args.courbes_dir = str(sorties / "courbes" / "pression_vitesse")
    return args


def _snapshot_dossier(dossier: Path) -> dict[str, bytes]:
    if not dossier.exists():
        return {}
    return {
        p.relative_to(dossier).as_posix(): p.read_bytes()
        for p in sorted(dossier.rglob("*"))
        if p.is_file()
    }


def _mocker_variantes(monkeypatch):
    """Évite de lancer EPANET tout en exécutant la vraie logique de nommage et de dossier."""
    from core import simulation_pipeline as sp

    def fake_build_future_inp(*, output_inp_path, **kwargs):
        dest = Path(output_inp_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(INP_MINIMAL, encoding="utf-8")
        return {"actions": ["action test"], "applied_consigne": 1.0}

    def fake_run_dialogue(*, inp_path, **kwargs):
        return [{
            "round": 1,
            "consigne": 1.0,
            "focus_pressure": 25.0,
            "warnings": [],
            "analysis": {
                "steps_valid": 1,
                "under": [],
                "over": [],
                "velocity_under": [],
                "velocity_over": [],
                "pressure_min": 25.0,
                "pressure_max": 50.0,
                "pressure_avg": 37.5,
                "velocity_min": 0.5,
                "velocity_max": 1.2,
                "velocity_avg": 0.85,
                "min_node": ("J2", 25.0),
                "max_node": ("J1", 50.0),
                "min_velocity_link": ("P2", 0.5),
                "max_velocity_link": ("P1", 1.2),
                "node_non_conformity": [],
                "node_velocity_non_conformity": [],
                "critical_nodes": [],
                "critical_velocity_nodes": [],
                "withdrawal_peaks": [],
                "pressure_by_node": {"J1": 50.0, "J2": 25.0},
                "velocity_by_link": {"P1": 1.2, "P2": 0.5},
                "verdict": "CONFORME",
            },
            "diag": {},
            "energy": {},
            "pressure": {},
            "decision": {"consigne": 1.0, "reason": "test"},
            "hydraulic_notes": [],
            "pressure_notes": [],
            "energy_notes": [],
            "warnings_count": 0,
        }]

    monkeypatch.setattr(sp, "build_future_inp", fake_build_future_inp)
    monkeypatch.setattr(sp, "run_dialogue", fake_run_dialogue)
    monkeypatch.setattr(
        sp,
        "propose_hydraulic_variants",
        lambda **kwargs: (
            [{"key": "pilotage", "label": "Variante pilotage", "design": {}}],
            ["note test"],
        ),
    )


def test_variantes_dossier_nom_et_data_inchange(tmp_path, monkeypatch):
    _mocker_variantes(monkeypatch)
    project_dir = tmp_path / "projet_test"
    data_dir = project_dir / "data"
    data_dir.mkdir(parents=True)
    inp_origine = data_dir / "reseau_client.inp"
    inp_origine.write_text(INP_MINIMAL, encoding="utf-8")
    snapshot_avant = _snapshot_dossier(data_dir)

    copie_tmp = tmp_path / "tmp_xyz999.inp"
    copie_tmp.write_text(INP_MINIMAL, encoding="utf-8")

    args = _args_simulation(tmp_path, copie_tmp, project_dir, inp_origine=str(inp_origine))
    execute_simulation(args)

    dossier_futurs = project_dir / "outputs" / "reseaux_futurs"
    assert dossier_futurs.is_dir()
    variantes = sorted(p.name for p in dossier_futurs.glob("*.inp"))
    assert variantes, "Au moins une variante .inp doit être écrite dans outputs/reseaux_futurs/."
    assert all(nom.startswith("reseau_client_future") for nom in variantes)
    assert all("tmp_xyz999" not in nom for nom in variantes)
    assert _snapshot_dossier(data_dir) == snapshot_avant


def test_deux_calculs_reecrivent_memes_fichiers(tmp_path, monkeypatch):
    _mocker_variantes(monkeypatch)
    project_dir = tmp_path / "projet_double"
    data_dir = project_dir / "data"
    data_dir.mkdir(parents=True)
    inp_origine = data_dir / "mon_reseau.inp"
    inp_origine.write_text(INP_MINIMAL, encoding="utf-8")
    snapshot_avant = _snapshot_dossier(data_dir)

    tmp1 = tmp_path / "tmp_premier.inp"
    tmp2 = tmp_path / "tmp_second.inp"
    tmp1.write_text(INP_MINIMAL, encoding="utf-8")
    tmp2.write_text(INP_MINIMAL, encoding="utf-8")

    dossier_futurs = project_dir / "outputs" / "reseaux_futurs"

    execute_simulation(_args_simulation(tmp_path, tmp1, project_dir, inp_origine=str(inp_origine)))
    fichiers_run_1 = sorted(p.name for p in dossier_futurs.glob("*.inp"))
    assert fichiers_run_1

    execute_simulation(_args_simulation(tmp_path, tmp2, project_dir, inp_origine=str(inp_origine)))
    fichiers_run_2 = sorted(p.name for p in dossier_futurs.glob("*.inp"))

    assert fichiers_run_2 == fichiers_run_1
    assert all("tmp_" not in nom for nom in fichiers_run_2)
    assert _snapshot_dossier(data_dir) == snapshot_avant


def test_sans_project_conserve_dossier_parent_inp(tmp_path, monkeypatch):
    from core import simulation_pipeline as sp

    _mocker_variantes(monkeypatch)
    # write_decision_audit_log attend un chemin non nul (comportement préexistant hors périmètre).
    monkeypatch.setattr(sp, "write_decision_audit_log", lambda **kwargs: "")
    dossier_isole = tmp_path / "sans_projet"
    dossier_isole.mkdir()
    inp_path = dossier_isole / "reseau_seul.inp"
    inp_path.write_text(INP_MINIMAL, encoding="utf-8")

    execute_simulation(_args_simulation(tmp_path, inp_path, project_dir=None))

    variantes = sorted(p.name for p in dossier_isole.glob("reseau_seul_future*.inp"))
    assert variantes, "Sans args.project, les variantes restent à côté de args.inp."


@pytest.mark.parametrize(
    ("cle_store", "contenu_attendu"),
    [
        ("outputs/reseaux_futurs/reseau_future_pilotage.inp", b"nouveau_chemin"),
        ("data/reseau_future_pilotage.inp", b"ancien_chemin"),
    ],
)
def test_galerie_lire_inp_artifact_nouveau_et_ancien_chemin(monkeypatch, cle_store, contenu_attendu):
    store = {cle_store: contenu_attendu}

    class FauxGestionnaire:
        def list_project_artifacts(self, org_id, project_id, prefix=""):
            return [cle for cle in store if cle.startswith(prefix)]

        def get_project_artifact(self, org_id, project_id, key):
            return store.get(key)

    monkeypatch.setattr(web_routes_galerie, "_org_id", lambda: "org-test")
    monkeypatch.setattr(web_routes_galerie, "get_project_manager_saas", lambda: FauxGestionnaire())

    lu = web_routes_galerie._lire_inp_artifact("proj-test", "reseau_future_pilotage.inp")
    assert lu == contenu_attendu


def test_galerie_lire_inp_artifact_absent(monkeypatch):
    class FauxGestionnaire:
        def list_project_artifacts(self, org_id, project_id, prefix=""):
            return []

        def get_project_artifact(self, org_id, project_id, key):
            return None

    monkeypatch.setattr(web_routes_galerie, "_org_id", lambda: "org-test")
    monkeypatch.setattr(web_routes_galerie, "get_project_manager_saas", lambda: FauxGestionnaire())

    assert web_routes_galerie._lire_inp_artifact("proj-test", "inexistant.inp") is None


def test_web_simulation_pipeline_renseigne_inp_origine():
    source = (Path(__file__).resolve().parent.parent / "web_core" / "web_simulation_pipeline.py").read_text(
        encoding="utf-8"
    )
    assert 'setattr(args, "inp_origine", str(self.inp_path))' in source

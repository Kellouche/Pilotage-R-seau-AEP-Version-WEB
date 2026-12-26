"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-26
Objet : Phase 6b — note de résultats (/report/<projet>) et galerie des sorties (/outputs/<projet>) :
        classement des figures (titres, thèmes, figures écartées, doublons, calcul antérieur),
        vignettes WebP, routes /galerie/<projet>/figures et /vignette (404 discret pour une autre
        organisation, ADR 0002 ; chemins hors du dossier des sorties refusés), structure des pages
        (aucun <style>, scripts de la note et de la galerie, retours terrain transmis à la note).
"""

import io
import json
import os
from pathlib import Path

import pytest
from PIL import Image

from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.galerie_sorties import chemin_sur, classer, decrire, vignette
from core.models import Project
from hydropilot import create_app

MOT_DE_PASSE = "MotDePasseTest123!"


def _png(couleur, taille=(900, 600)):
    tampon = io.BytesIO()
    Image.new("RGB", taille, couleur).save(tampon, format="PNG")
    return tampon.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_note.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    init_db()
    with get_db_session() as session:
        _, org_a, _ = create_user_with_org(
            session=session, email="ingenieur.a@regie-eaux.test", password=MOT_DE_PASSE,
            full_name="Ingénieur A", org_name="Régie autonome des eaux A",
        )
        create_user_with_org(
            session=session, email="ingenieur.b@regie-eaux.test", password=MOT_DE_PASSE,
            full_name="Ingénieur B", org_name="Régie autonome des eaux B",
        )
        session.add(Project(org_id=org_a.id, slug="reseau-a", name="Réseau A", nodes_count=12, pipes_count=15))
        session.commit()

    # Dossier de sorties local du projet (repli sur le système de fichiers).
    monkeypatch.chdir(tmp_path)
    sorties = tmp_path / "projects" / "reseau-a" / "outputs"
    (sorties / "cartes").mkdir(parents=True)
    (sorties / "courbes" / "pression_vitesse").mkdir(parents=True)
    (sorties / "rapports").mkdir()
    (sorties / "cartes" / "non_conformites.png").write_bytes(_png("red"))
    (sorties / "cartes" / "branches_critiques_reseau-a.png").write_bytes(_png("blue"))
    (sorties / "cartes" / "branches_critiques_reseau-a_ensemble.png").write_bytes(_png("blue"))
    (sorties / "courbes" / "pression_vitesse" / "equilibre_zones_pression_vitesse.png").write_bytes(_png("green"))
    ancienne = sorties / "courbes" / "pression_vitesse" / "top_noeuds_critiques.png"
    ancienne.write_bytes(_png("gray"))
    os.utime(ancienne, (1_700_000_000, 1_700_000_000))
    (sorties / "rapports" / "chemins_critiques_analyse.txt").write_text("analyse", encoding="utf-8")
    rapports = tmp_path / "projects" / "reseau-a" / "reports" / "rapports"
    rapports.mkdir(parents=True)
    (rapports / "field_feedback_log.jsonl").write_text(
        json.dumps({"action": "Purge BD12", "observed_result": "Pression rétablie", "effectiveness": "efficace"}) + "\n",
        encoding="utf-8",
    )

    # Données des cartes interactives : résultats déjà écrits, profils par source, réseau futur.
    projet = tmp_path / "projects" / "reseau-a"
    (projet / "data").mkdir(parents=True)
    (projet / "data" / "reseau-a_future.inp").write_text(
        "[JUNCTIONS]\n J1 100.0\n J2 95.0\n[RESERVOIRS]\n R1 150.0\n"
        "[PIPES]\n P1 R1 J1 100 200 0.25 0\n P2 J1 J2 200 150 0.25 0\n"
        "[COORDINATES]\n R1 100 200\n J1 300 200\n J2 500 200\n",
        encoding="utf-8",
    )
    (projet / "results_core.json").write_text(json.dumps({
        "project_info": {"name": "Réseau A"},
        "summary": {"overall_status": "OK"},
        "simulation": {},
        "params_used": {"seuil": 25.0, "seuil_max": 60.0, "seuil_vitesse_min": 0.5, "seuil_vitesse_max": 1.5},
        "desktop_result": {"future_inp": "projects/reseau-a/data/reseau-a_future.inp"},
        "future_variants": [{"key": "pilotage", "label": "Variante 1", "score": 12.0}],
    }), encoding="utf-8")
    (sorties / "courbes" / "pression_vitesse" / "profils_chute_pression_source_wNode_1.csv").write_text(
        "scenario,source,cible,heure_h,noeud,segment,distance_km,pression_m,chute_pression_m\n"
        "source_only:wNode_1,wNode_1,BD2206,9.00,wNode_2,wLink_1,0.001,29.977,0.000\n"
        "source_only:wNode_1,wNode_1,BD2206,9.00,wNode_3,wLink_2,0.004,29.841,0.136\n",
        encoding="utf-8",
    )
    (sorties / "courbes" / "pression_vitesse" / "profils_bilan_epanet.json").write_text(json.dumps({
        "source_only:wNode_1": {"pas_total": 25, "avertissements": {"WARNING: System has negative pressures.": 25}},
        "ensemble": {"pas_total": 25, "avertissements": {}},
    }), encoding="utf-8")
    with app.test_client() as test_client:
        yield test_client


def _connecter(client, email):
    client.post("/login", data={"email": email, "password": MOT_DE_PASSE}, follow_redirects=True)


# ---------- Classement (sans serveur) ----------

def test_titres_themes_et_figures_ecartees():
    assert decrire("cartes/non_conformites.png")["theme"] == "pressions"
    source = decrire("cartes/branches_critiques_X_source_wNode_7.png")
    assert source["titre"] == "Chemins critiques" and "wNode_7 seule" in source["sous"]
    # Les identifiants de source à tiret ne sont plus fondus dans « toutes les sources ensemble ».
    tiret = decrire("cartes/branches_critiques_ky9_source_R-1.png")
    assert "source R-1 seule" in tiret["sous"]
    assert "source R" in decrire("cartes/carte_profils_chute_pression_R-1.png")["sous"]
    assert decrire("courbes/pression_vitesse/profil_pdc_source_wNode_1.png")["theme"] == "chemins"
    assert decrire("courbes/ligne_piezometrique_chemin_critique.png")["theme"] == "chemins"
    assert decrire("cartes/recommandations.png")["theme"] == "interventions"
    for ecartee in ("equilibre_zones_pression_vitesse", "carte_comparatif_pression_distance_wNode_1",
                    "scatter_pression_vitesse",
                    "croisement_temporel_spatial", "schema_reseau_initial",
                    "pressure_time_series", "velocity_time_series"):
        assert decrire(f"x/{ecartee}.png")["ecartee"] is True
    for corrigee in ("pressions_enveloppe", "vitesses_enveloppe", "vitesses_carte_classes"):
        classe = decrire(f"graphiques_300_dpi/{corrigee}.png")
        assert classe["ecartee"] is False
    assert decrire("graphiques_300_dpi/pressions_enveloppe.png")["theme"] == "pressions"
    assert decrire("graphiques_300_dpi/vitesses_enveloppe.png")["theme"] == "vitesses"
    assert decrire("graphiques_300_dpi/vitesses_carte_classes.png")["theme"] == "vitesses"
    assert decrire("x/figure_inconnue.png")["theme"] == "annexes"


def test_doublons_et_calcul_anterieur():
    base = {"taille": 10, "dimensions": [10, 10]}
    resultat = classer([
        {**base, "chemin": "cartes/non_conformites.png", "empreinte": "a", "date": 2_000_000_000},
        {**base, "chemin": "cartes/branches_critiques_P.png", "empreinte": "b", "date": 2_000_000_000},
        {**base, "chemin": "cartes/branches_critiques_P_ensemble.png", "empreinte": "b", "date": 2_000_000_000},
        {**base, "chemin": "courbes/ancienne.png", "empreinte": "c", "date": 1_700_000_000},
        {**base, "chemin": "courbes/scatter_pression_vitesse.png", "empreinte": "d", "date": 2_000_000_000},
    ])
    assert [f["chemin"] for f in resultat["figures"]][0] == "cartes/non_conformites.png"
    assert resultat["doublons"] == [{"chemin": "cartes/branches_critiques_P_ensemble.png", "identique_a": "cartes/branches_critiques_P.png"}]
    assert [e["chemin"] for e in resultat["ecartees"]] == ["courbes/scatter_pression_vitesse.png"]
    ancienne = next(f for f in resultat["figures"] if f["chemin"] == "courbes/ancienne.png")
    assert ancienne["theme"] == "annexes" and "calcul du" in ancienne["sous"]
    assert [t["cle"] for t in resultat["themes"]] == ["pressions", "chemins", "annexes"]


def test_vignette_webp_et_chemins_surs():
    donnees = vignette(_png("navy", (3000, 2000)))
    with Image.open(io.BytesIO(donnees)) as image:
        assert image.format == "WEBP" and image.size == (640, 427)
    assert chemin_sur("cartes/a.png")
    for mauvais in ("../secret.png", "/etc/a.png", "C:/a.png", "cartes/../../a.png", ""):
        assert not chemin_sur(mauvais)


# ---------- Routes ----------

def test_route_des_figures_pour_le_proprietaire(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    reponse = client.get("/galerie/reseau-a/figures")
    assert reponse.status_code == 200
    donnees = reponse.get_json()
    chemins = [f["chemin"] for f in donnees["figures"]]
    assert chemins[0] == "cartes/non_conformites.png"
    assert "cartes/branches_critiques_reseau-a_ensemble.png" not in chemins
    assert donnees["doublons"][0]["identique_a"] == "cartes/branches_critiques_reseau-a.png"
    assert donnees["ecartees"][0]["chemin"].endswith("equilibre_zones_pression_vitesse.png")
    ancienne = next(f for f in donnees["figures"] if f["chemin"].endswith("top_noeuds_critiques.png"))
    assert ancienne["theme"] == "annexes"
    assert donnees["documents"][0]["chemin"] == "rapports/chemins_critiques_analyse.txt"
    assert donnees["figures"][0]["dimensions"] == [900, 600]
    # Courbes dessinées par la page : toujours annoncées, même sans image dans le dossier des sorties.
    assert [(c["titre"], c["theme"]) for c in donnees["courbes"]] == [
        ("Pressions horaires", "pressions"), ("Nœud le plus défavorable", "pressions"), ("Vitesses horaires", "vitesses"),
        ("Répartition du linéaire", "vitesses"),
        ("Ligne piézométrique", "chemins"), ("Carte des interventions", "interventions")]
    assert {c["theme"] for c in donnees["courbes"]} <= {t["cle"] for t in donnees["libelles_themes"]}
    assert donnees["figures"][0]["vignette"] == "/galerie/reseau-a/vignette/cartes/non_conformites.png"

    vignette_reponse = client.get("/galerie/reseau-a/vignette/cartes/non_conformites.png")
    assert vignette_reponse.status_code == 200 and vignette_reponse.mimetype == "image/webp"
    assert client.get("/galerie/reseau-a/vignette/cartes/absente.png").status_code == 404
    assert client.get("/galerie/reseau-a/vignette/rapports/chemins_critiques_analyse.txt").status_code == 404


def test_galerie_d_une_autre_organisation_404_discret(client):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get("/galerie/reseau-a/figures").status_code == 404
    assert client.get("/galerie/reseau-a/vignette/cartes/non_conformites.png").status_code == 404


# ---------- Pages ----------

def test_page_de_la_note(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/report/reseau-a").get_data(as_text=True)
    assert "<style" not in page
    for repere in ('id="noteConclusion"', 'id="noteIndicateurs"', 'id="noteFigures"', 'id="noteAgents"',
                   'id="noteActions"', 'id="noteFiabPhrase"', 'id="noteRetours"', 'id="noteTrace"',
                   "js/hp-note.js", "css/hp/note.css", 'href="/outputs_viewer/reseau-a"',
                   # Mêmes points défavorables que la page de résultats (ADR 0018).
                   "js/hp-trajet.js", "js/hp-analyse-piezometrie.js", "js/hp-chemins.js"):
        assert repere in page
    retours = page.split('id="noteRetoursTerrain">', 1)[1].split("</script>", 1)[0]
    assert json.loads(retours)[0]["action"] == "Purge BD12"


def test_page_de_la_galerie(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/outputs/reseau-a").get_data(as_text=True)
    assert "<style" not in page
    for repere in ('id="galerie"', 'id="galThemes"', 'id="galScene"', 'id="galPanneau"', 'id="galPng"', 'id="galCsv"', "js/hp-galerie-export.js",
                   "js/hp-galerie.js", "js/hp-galerie-plans.js", "js/hp-galerie-profil.js", "css/hp/galerie.css",
                   'id="galLecture"',
                   "/download_maps/reseau-a", "/download_curves/reseau-a"):
        assert repere in page


def test_route_des_plans_pour_le_proprietaire(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    reponse = client.get("/galerie/reseau-a/plans")
    assert reponse.status_code == 200
    donnees = reponse.get_json()
    assert donnees["seuils"] == {
        "pression_min": 25.0, "pression_max": 60.0, "vitesse_min": 0.5, "vitesse_max": 1.5,
    }
    assert len(donnees["profils_chute_pression"]) == 1
    profil = donnees["profils_chute_pression"][0]
    assert profil["source"] == "wNode_1" and profil["cible"] == "BD2206"
    assert len(profil["points"]) == 2 and profil["points"][1]["pression_m"] == 29.841
    # Avertissements EPANET du scénario conservés par le calcul, servis tels quels
    bilan = donnees["bilan_epanet"]["source_only:wNode_1"]
    assert bilan["pas_total"] == 25 and bilan["avertissements"]["WARNING: System has negative pressures."] == 25
    futur = donnees["reseau_futur"]
    assert futur["nodes"] and futur["variante"]["key"] == "pilotage" and futur["regles"] == 0


def test_plans_d_une_autre_organisation_404_discret(client):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get("/galerie/reseau-a/plans").status_code == 404


def test_plans_projet_inconnu_404(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    assert client.get("/galerie/projet-inconnu/plans").status_code == 404


def test_plans_chemin_futur_hors_projet_refuse(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    Path("../hors-projet.inp").write_text("[JUNCTIONS]\n J1 100.0\n", encoding="utf-8")
    resultats = Path("projects/reseau-a/results_core.json")
    donnees = json.loads(resultats.read_text(encoding="utf-8"))
    donnees["desktop_result"]["future_inp"] = "../hors-projet.inp"
    resultats.write_text(json.dumps(donnees), encoding="utf-8")

    reponse = client.get("/galerie/reseau-a/plans")
    assert reponse.status_code == 200
    assert reponse.get_json()["reseau_futur"] is None

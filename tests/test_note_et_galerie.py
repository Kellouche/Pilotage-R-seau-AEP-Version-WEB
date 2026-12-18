"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Phase 6b — note de résultats (/report/<projet>) et galerie des sorties (/outputs/<projet>) :
        classement des figures (titres, thèmes, figures écartées, doublons, calcul antérieur),
        vignettes WebP, routes /galerie/<projet>/figures et /vignette (404 discret pour une autre
        organisation, ADR 0002 ; chemins hors du dossier des sorties refusés), structure des pages
        (aucun <style>, scripts de la note et de la galerie, retours terrain transmis à la note).
"""

import io
import json
import os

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
    with app.test_client() as test_client:
        yield test_client


def _connecter(client, email):
    client.post("/login", data={"email": email, "password": MOT_DE_PASSE}, follow_redirects=True)


# ---------- Classement (sans serveur) ----------

def test_titres_themes_et_figures_ecartees():
    assert decrire("cartes/non_conformites.png")["theme"] == "ou"
    source = decrire("cartes/branches_critiques_X_source_wNode_7.png")
    assert source["titre"] == "Chemins critiques" and "wNode_7 seule" in source["sous"]
    assert decrire("courbes/pression_vitesse/profil_pdc_source_wNode_1.png")["theme"] == "chemins"
    assert decrire("cartes/recommandations.png")["theme"] == "interventions"
    for ecartee in ("equilibre_zones_pression_vitesse", "carte_comparatif_pression_distance_wNode_1",
                    "scatter_pression_vitesse",
                    "croisement_temporel_spatial", "schema_reseau_initial"):
        assert decrire(f"x/{ecartee}.png")["ecartee"] is True
    for corrigee in ("pressure_time_series", "velocity_time_series"):
        classe = decrire(f"courbes/pression_vitesse/{corrigee}.png")
        assert classe["ecartee"] is False and classe["theme"] == "ou"
    assert decrire("x/figure_inconnue.png")["theme"] == "autres"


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
    assert ancienne["theme"] == "anterieures" and "calcul du" in ancienne["sous"]
    assert [t["cle"] for t in resultat["themes"]] == ["ou", "chemins", "anterieures"]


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
    assert ancienne["theme"] == "anterieures"
    assert donnees["documents"][0]["chemin"] == "rapports/chemins_critiques_analyse.txt"
    assert donnees["figures"][0]["dimensions"] == [900, 600]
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
                   "js/hp-note.js", "css/hp/note.css", 'href="/outputs_viewer/reseau-a"'):
        assert repere in page
    retours = page.split('id="noteRetoursTerrain">', 1)[1].split("</script>", 1)[0]
    assert json.loads(retours)[0]["action"] == "Purge BD12"


def test_page_de_la_galerie(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/outputs/reseau-a").get_data(as_text=True)
    assert "<style" not in page
    for repere in ('id="galerie"', 'id="galVis"', 'id="galVisStyle"', "js/hp-galerie.js", "css/hp/galerie.css",
                   "/download_maps/reseau-a", "/download_curves/reseau-a"):
        assert repere in page

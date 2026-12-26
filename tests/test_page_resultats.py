"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-26
Objet : Atelier de simulation et page de résultats distincte (/simulation/<projet>/resultats) :
        rendu des deux vues pour l'organisation propriétaire, 404 discret (ADR 0002) pour une
        autre organisation ou un projet inconnu ; redirection des anciens tableaux de bord
        (/dashboard, /project_dashboard) ; structure de la vue résultats : barre latérale, quatre
        groupes (décision, diagnostic, leviers, fiabilité), quatre thèmes du diagnostic et formulaire
        de retour terrain (écran unique « Données terrain ») ; listes de choix des
        nœuds et des conduites ; outils des plans (zoom, échelle, curseur) ; bouton du journal
        d'audit de la page rapport.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.decision_readiness import ACCORD_NON_VERIFIE, completer_criteres_anterieurs
from core.models import Project
from hydropilot import create_app

RACINE = Path(__file__).resolve().parents[1]
MOT_DE_PASSE = "MotDePasseTest123!"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_resultats.db'}")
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
        session.add(Project(
            org_id=org_a.id, slug="reseau-a", name="Réseau A",
            nodes_count=12, pipes_count=15, tanks_count=1, pumps_count=2,
        ))
        session.commit()
    with app.test_client() as test_client:
        yield test_client


def _connecter(client, email):
    client.post("/login", data={"email": email, "password": MOT_DE_PASSE}, follow_redirects=True)


def test_atelier_et_resultats_pour_le_proprietaire(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")

    atelier = client.get("/simulation/reseau-a")
    assert atelier.status_code == 200
    page = atelier.get_data(as_text=True)
    assert 'data-vue="atelier"' in page
    assert "Réseau A" in page
    assert "12 nœuds" in page and "15 conduites" in page
    assert "/simulation/reseau-a/resultats" in page

    resultats = client.get("/simulation/reseau-a/resultats")
    assert resultats.status_code == 200
    page = resultats.get_data(as_text=True)
    assert 'data-vue="resultats"' in page
    assert "Sommaire des résultats" in page
    assert "Retour à l&#39;atelier" in page or "Retour à l'atelier" in page


@pytest.mark.parametrize("route", ["/simulation/reseau-a", "/simulation/reseau-a/resultats"])
def test_autre_organisation_recoit_404(client, route):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get(route).status_code == 404


@pytest.mark.parametrize("route", ["/simulation/inconnu", "/simulation/inconnu/resultats"])
def test_projet_inconnu_recoit_404(client, route):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    assert client.get(route).status_code == 404


@pytest.mark.parametrize("ancienne", ["/dashboard/reseau-a", "/project_dashboard/reseau-a"])
def test_anciens_tableaux_de_bord_redirigent_vers_les_resultats(client, ancienne):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    reponse = client.get(ancienne)
    assert reponse.status_code == 302
    assert reponse.headers["Location"].endswith("/simulation/reseau-a/resultats")
    assert client.get(ancienne, follow_redirects=True).status_code == 200


def test_ancien_tableau_de_bord_d_une_autre_organisation_finit_en_404(client):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get("/project_dashboard/reseau-a", follow_redirects=True).status_code == 404


def test_vue_resultats_quatre_groupes_et_quatre_themes(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    for ancre in ["resDecision", "resDiagnostic", "resLeviers", "resFiabilite",
                  "resVerdict", "resConfiance", "resCoordinateur",
                  "theme-pressions", "theme-vitesses", "theme-chemins", "theme-ouvrages",
                  "resActions", "resVariantes", "resTheses", "resDonnees", "resHypotheses", "resAmeliorer"]:
        assert f'id="{ancre}"' in page
        assert f'href="#{ancre}"' in page, f"entrée de sommaire manquante : {ancre}"
    # Les trois priorités ouvrent « Actions par horizon » : plus de bloc à part en tête de page.
    code = (RACINE / "static" / "js" / "hp-resultats.js").read_text(encoding="utf-8")
    assert "resPriorites" not in page and "resPriorites" not in code and "hp-res-action--priorite" in code
    # « Chemins critiques » a sa propre disposition (ADR 0018) et ne garde que les implications ; « Pompes et réservoirs »
    # se termine par les points à vérifier sur le terrain.
    for etape, nombre in {"Constat": 3, "Preuve": 3, "Détail": 3, "Implications": 3, "À vérifier": 1}.items():
        assert page.count(f'<div class="hp-res-etape__nom">{etape}</div>') == nombre
    for script in ["hp-carte.js", "hp-analyse.js", "hp-resultats.js"]:
        assert script in page
    assert "resultats.css" in page
    assert "hp-resultats-releves.js" in page and 'id="resReleves"' in page and '#donnees"' in page
    # Lien direct vers les sorties graphiques, à côté d'Atelier et Rapport.
    assert "Sorties graphiques" in page and "/outputs/reseau-a" in page
    # Deux limites de pression distinctes, dans le seul thème « Pressions ».
    assert page.count('id="resLimites"') == 1 and 'id="resAvertissements"' in page
    assert "hp-avertissements.js" in page and "avertissements.css" in page
    # Masqué tant que le script n'a pas trouvé de pompe ni de réservoir dans le calcul.
    assert "hp-ouvrages.js" in page and "ouvrages.css" in page
    assert page.split('id="theme-ouvrages"', 1)[1].split(">", 1)[0].rstrip().endswith("hidden")
    assert "_synthese" not in page and 'id="analyse"' not in page


def test_listes_de_choix_des_pressions_et_des_vitesses(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    for theme in ["pressions", "vitesses"]:
        # Une seule liste par thème, partagée par le champ de la barre latérale et celui du thème.
        assert page.count(f'<datalist id="liste-{theme}">') == 1
        for lieu in ["nav", "theme"]:
            assert f'id="choix-{theme}-{lieu}" list="liste-{theme}" data-choix="{theme}"' in page
    assert 'data-choix="chemins"' not in page
    assert page.count('data-role="resume"') == 2


def test_theme_chemins_critiques(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    theme = page.split('id="theme-chemins"', 1)[1].split("</section>", 1)[0]
    # Points défavorables, choix libre, ligne et son bilan, heure, valeurs, plan, pertes, goulots des agents.
    for role in ["top", "choix", "titre", "phrase", "bilan", "message", "piezo", "bulle", "cles", "instant", "table",
                 "graphe", "goulots", "sans-trajet", "image", "image-etat"]:
        assert theme.count(f'data-role="{role}"') == 1, role
    scripts = ["hp-analyse.js", "hp-lecture.js", "hp-trajet.js", "hp-analyse-piezometrie.js", "hp-chemins.js",
               "hp-galerie-export.js", "hp-resultats-chemins.js", "hp-resultats.js"]
    for script in scripts:
        assert page.count(f"js/{script}") == 1, script
    assert "chemins.css" in page


def test_outils_des_plans(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    assert "hp-plan-outils.js" in page
    # Une barre d'outils par plan (pressions, vitesses, chemins critiques).
    assert page.count('data-role="barre"') == 3
    for zoom in ["moins", "plus", "ajuster"]:
        assert page.count(f'data-zoom="{zoom}"') == 3
    for sortie in ['data-role="echelle"', 'data-role="curseur"', 'data-role="zoom"']:
        assert page.count(sortie) == 3


def test_bouton_du_journal_d_audit_appelle_la_route_existante(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/report/reseau-a").get_data(as_text=True)
    assert "/decision_audit_export" in page and "/export_audit/" not in page
    assert 'id="noteAvertissements"' in page and "hp-avertissements.js" in page
    assert 'id="exportAuditMessage"' in page
    # Sans journal, la route répond par un message lisible que la page affiche.
    reponse = client.get("/project/reseau-a/decision_audit_export")
    assert reponse.status_code == 404
    assert "Aucun journal d'audit disponible" in reponse.get_data(as_text=True)


def test_un_seul_ecran_de_retour_terrain(client):
    """« Retour terrain » d'une action ouvre l'écran « Données terrain » de l'atelier, sur ses éléments."""
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    assert "retourTerrain" not in page and "hp-retour-terrain.js" not in page
    assert 'data-url-atelier="/simulation/reseau-a"' in page
    resultats = (RACINE / "static/js/hp-resultats.js").read_text(encoding="utf-8")
    assert "poste.dataset.urlAtelier + '#donnees'" in resultats and "a.elements.map(encodeURIComponent)" in resultats
    terrain = (RACINE / "static/js/hp-terrain.js").read_text(encoding="utf-8")
    assert "/^#donnees=(.+)$/" in terrain and "ouvrir(attendus[0], true)" in terrain
    atelier = client.get("/simulation/reseau-a").get_data(as_text=True)
    assert 'id="voletDonnees"' in atelier and "hp-terrain.js" in atelier


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_elements_cites_par_une_action():
    """Toute écriture d'identifiant est reconnue ; un nombre du texte n'est pas pris pour un élément."""
    source = (RACINE / "static/js/hp-resultats-donnees.js").read_text(encoding="utf-8")
    fonction = source[source.index("    function gabarit("):source.index("    function themeAction(")]
    cas = [["Sous-pression sur J-592: lancer recherche de fuite.", ["J-592"], "Sous-pression sur {}: lancer recherche de fuite."],
           ["Couloir RV800→GD3557: chute 26.02 m, requalifier.", ["RV800", "GD3557"], "Couloir {}→{}: chute 26.02 m, requalifier."],
           ["Stagnation instantanée sur 3_512: lancer une purge.", ["3_512"], "Stagnation instantanée sur {}: lancer une purge."],
           ["Couloir de 12: excès 24 m, recalage.", ["12"], "Couloir de {}: excès 24 m, recalage."],
           ["Vérifier J-592.", ["J-592"], "Vérifier {}."],
           ["Vérifier le réglage des PRV du secteur.", [], "Vérifier le réglage des PRV du secteur."]]
    ids = ["J-592", "RV800", "GD3557", "3_512", "12", "24", "PRV", "secteur"]
    script = (fonction + "const c={};" + json.dumps(ids) + ".forEach(i=>c['#'+i]=true);"
              "console.log(JSON.stringify(" + json.dumps([c[0] for c in cas]) + ".map(t=>[gabarit(t,c).elements,gabarit(t,c).modele])))")
    sortie = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    assert json.loads(sortie) == [[c[1], c[2]] for c in cas]


def test_atelier_sans_vue_resultats(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a").get_data(as_text=True)
    assert "hp-ouvrages.js" not in page and "ouvrages.css" not in page
    # Pression nominale : facultative, inconnue par défaut, avec sa limite en mètres.
    assert '<select class="form-select" id="pressionNominale"' in page
    assert '<option value="">Inconnue' in page and '<option value="16" data-limite="163.2">PN16 — 163 m' in page
    assert 'id="modeleAvis"' in page and 'id="pressionAvis"' in page
    assert 'id="resultats"' not in page


def test_atelier_ne_relance_pas_le_suivi_sans_accord(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a").get_data(as_text=True)
    # Un calcul déjà marqué en cours est seulement signalé : l'utilisateur peut le suivre ou le masquer.
    assert 'id="simRepriseInfo"' in page and 'id="suivreSimBtn"' in page
    assert 'data-hp-masquer="simRepriseInfo"' in page


def test_ecran_donnees_terrain_sur_le_plan(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a").get_data(as_text=True)
    for repere in ['id="planTerrain"', 'id="ficheTerrain"', 'id="terrainFichier"', 'id="terrainCaler"',
                   'id="terrainBarres"', 'id="terrainEnregistrer"', 'id="terrainLancer"']:
        assert repere in page
    assert 'id="planTerrain"' not in client.get("/simulation/reseau-a/resultats").get_data(as_text=True)


def test_donnees_terrain_d_une_autre_organisation_404(client):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get("/donnees_terrain/reseau-a").status_code == 404
    assert client.post("/donnees_terrain/reseau-a", json={}).status_code == 404


def test_resultats_d_un_scenario(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    dossier = Path("projects") / "reseau-a" / "outputs" / "scenarios" / "TESTSCEN"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "results_core.json").write_text(
        json.dumps({"summary": {"overall_status": "OK"}, "marqueur": "scenario-test"}), encoding="utf-8"
    )
    try:
        ok = client.get("/get_project_results/reseau-a?scenario=TESTSCEN")
        assert ok.status_code == 200 and ok.get_json()["marqueur"] == "scenario-test"
        assert client.get("/get_project_results/reseau-a?scenario=INCONNU").status_code == 404
        assert client.get("/get_project_results/reseau-a?scenario=..%2Fx").status_code == 400
    finally:
        shutil.rmtree(dossier, ignore_errors=True)
        try:
            dossier.parent.rmdir()
        except OSError:
            pass


def _projet_compare(tmp_path, monkeypatch, workflow):
    """Projet comparé, puis dernier calcul portant « workflow » dans ses résultats."""
    monkeypatch.chdir(tmp_path)
    dossier = tmp_path / "projects" / "reseau-a"
    comparaison = {"phase": "screening_completed", "worst_scenario": "POINTE", "screening_summary": [{"scenario": "POINTE"}],
                   "comparaison": {"NORMAL": {}, "POINTE": {}}}
    for sous, scenario, contenu in (("", "NORMAL", workflow or comparaison), ("outputs/scenarios/POINTE", "POINTE", {"enabled": False})):
        (dossier / sous).mkdir(parents=True, exist_ok=True)
        (dossier / sous / "results_core.json").write_text(json.dumps({
            "summary": {}, "project_info": {"scenario": scenario, "timestamp": "2026-12-23T03:56:14"}, "workflow_auto": contenu,
        }), encoding="utf-8")
    (dossier / "outputs" / "workflow_auto.json").write_text(json.dumps(comparaison), encoding="utf-8")


@pytest.mark.parametrize("workflow", [{"enabled": False}, {"phase": "detailed_completed", "worst_scenario": "POINTE"}])
def test_calcul_seul_sans_ancienne_comparaison(client, tmp_path, monkeypatch, workflow):
    """Un calcul lancé seul ne rend que son scénario ; l'ancienne comparaison est seulement signalée."""
    _projet_compare(tmp_path, monkeypatch, workflow)
    _connecter(client, "ingenieur.a@regie-eaux.test")
    seul = client.get("/get_project_results/reseau-a").get_json()
    assert seul["workflow_auto"] == workflow
    assert seul["comparaison_enregistree"]["scenario"] == "POINTE"
    # La comparaison reste consultable à part, avec un retour vers le dernier calcul.
    vue = client.get("/get_project_results/reseau-a?scenario=POINTE").get_json()
    assert vue["workflow_auto"]["phase"] == "screening_completed"
    assert vue["dernier_calcul"] == {"scenario": "NORMAL", "date": "2026-12-23T03:56:14"}


def test_comparaison_juste_terminee(client, tmp_path, monkeypatch):
    _projet_compare(tmp_path, monkeypatch, None)
    _connecter(client, "ingenieur.a@regie-eaux.test")
    resultats = client.get("/get_project_results/reseau-a").get_json()
    assert resultats["workflow_auto"]["phase"] == "screening_completed" and "comparaison_enregistree" not in resultats
    assert "dernier_calcul" not in client.get("/get_project_results/reseau-a?scenario=POINTE").get_json()


@pytest.mark.parametrize("route", ["/simulation/reseau-a", "/simulation/reseau-a/resultats"])
def test_page_jamais_resservie_depuis_le_navigateur(client, route):
    """Sans cette consigne, un retour en arrière réaffiche l'ancienne version de la page."""
    _connecter(client, "ingenieur.a@regie-eaux.test")
    assert client.get(route).headers["Cache-Control"] == "no-store"


def _resultat(verifs, manque=()):
    statut = "indicatif_uniquement" if manque else "admissible_exploitation"
    return {
        "workflow": {"readiness_gate": {"status": statut, "missing_inputs": list(manque), "can_run": not manque}},
        "decision_intelligence": {"confidence": {"status_data": statut}},
        "desktop_result": {
            "decision_confidence": {"status_data": statut},
            "decision_data_readiness": {"status": statut, "missing_inputs": list(manque), "checks": verifs},
        },
    }


def test_resultat_anterieur_au_controle_de_l_accord():
    vu = completer_criteres_anterieurs(_resultat({"inp_model": {"ok": True}}))
    controle = vu["desktop_result"]["decision_data_readiness"]
    assert controle["checks"]["releves_concordants"] == {"ok": False, "detail": ACCORD_NON_VERIFIE, "non_verifie": True}
    assert controle["missing_inputs"] == vu["workflow"]["readiness_gate"]["missing_inputs"] == ["releves_concordants"]
    assert vu["decision_intelligence"]["confidence"]["status_data"] == "indicatif_uniquement"
    assert vu["desktop_result"]["decision_confidence"]["status_data"] == "indicatif_uniquement"


@pytest.mark.parametrize("verifs, manque", [
    ({"inp_model": {"ok": True}, "releves_concordants": {"ok": True}}, ()),
    ({"inp_model": {"ok": True}, "inlet_flow_timeseries": {"ok": False}}, ("inlet_flow_timeseries",)),
])
def test_resultat_recent_ou_incomplet_inchange(verifs, manque):
    assert completer_criteres_anterieurs(_resultat(dict(verifs), manque)) == _resultat(dict(verifs), manque)


def test_le_reseau_attend_tous_les_scripts():
    """Une réponse arrivée avant hp-resultats.js était perdue : la page restait sur « Chargement des résultats… »."""
    source = (Path(__file__).resolve().parents[1] / 'static/js/hp-poste.js').read_text(encoding='utf-8')
    assert 'Promise.all([lecture, scriptsPrets])' in source and source.count("new CustomEvent('hp:reseau'") == 1
    assert "'DOMContentLoaded'" in source

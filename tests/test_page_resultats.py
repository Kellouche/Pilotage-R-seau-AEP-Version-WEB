"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Atelier de simulation et page de résultats distincte (/simulation/<projet>/resultats) :
        rendu des deux vues pour l'organisation propriétaire, 404 discret (ADR 0002) pour une
        autre organisation ou un projet inconnu ; redirection des anciens tableaux de bord
        (/dashboard, /project_dashboard) ; structure de la vue résultats : barre latérale, quatre
        groupes (décision, diagnostic, leviers, fiabilité), trois thèmes du diagnostic et formulaire
        de retour terrain (qui remplace les prompt() de recordFeedback) ; listes de choix des
        nœuds et des conduites ; outils des plans (zoom, échelle, curseur) ; bouton du journal
        d'audit de la page rapport.
"""

import pytest

from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.models import Project
from hydropilot import create_app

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


def test_vue_resultats_quatre_groupes_et_trois_themes(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    for ancre in ["resDecision", "resDiagnostic", "resLeviers", "resFiabilite",
                  "resVerdict", "resConfiance", "resPriorites", "resCoordinateur",
                  "theme-pressions", "theme-vitesses", "theme-chemins",
                  "resActions", "resVariantes", "resTheses", "resDonnees", "resHypotheses", "resAmeliorer"]:
        assert f'id="{ancre}"' in page
        assert f'href="#{ancre}"' in page, f"entrée de sommaire manquante : {ancre}"
    for etape in ["Constat", "Preuve", "Détail", "Implications"]:
        assert page.count(f'<div class="hp-res-etape__nom">{etape}</div>') == 3
    for script in ["hp-carte.js", "hp-analyse.js", "hp-resultats.js", "hp-retour-terrain.js"]:
        assert script in page
    assert "resultats.css" in page
    # Lien direct vers les sorties graphiques, à côté d'Atelier et Rapport.
    assert "Sorties graphiques" in page and "/outputs/reseau-a" in page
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
    assert page.count('data-role="resume"') == 3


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
    assert 'id="exportAuditMessage"' in page
    # Sans journal, la route répond par un message lisible que la page affiche.
    reponse = client.get("/project/reseau-a/decision_audit_export")
    assert reponse.status_code == 404
    assert "Aucun journal d'audit disponible" in reponse.get_data(as_text=True)


def test_formulaire_de_retour_terrain(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a/resultats").get_data(as_text=True)
    assert 'id="retourTerrain"' in page
    for champ in ['id="retourObserve"', 'name="efficacite"', 'id="retourOperateur"', 'id="retourNotes"']:
        assert champ in page
    for valeur in ["efficace", "partiellement_efficace", "inefficace", "non_renseigne"]:
        assert f'value="{valeur}"' in page
    assert "prompt(" not in page.split("function recordFeedback", 1)[1].split("function ", 1)[0]


def test_atelier_sans_vue_resultats(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    page = client.get("/simulation/reseau-a").get_data(as_text=True)
    assert 'id="resultats"' not in page and 'id="retourTerrain"' not in page

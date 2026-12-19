"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Cloisonnement de /network_data (ADR 0002) : 200 pour l'organisation propriétaire,
        404 discret pour une autre organisation et pour un projet inconnu, et aucune
        pression fabriquée dans la réponse (seule la géométrie du .inp est exposée).
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.auth import create_user_with_org, generate_api_key
from core.models import ApiKey, Base, Project
from hydropilot import create_app
from web_core import web_routes_network

MINI_INP = """[TITLE]
 Mini réseau

[JUNCTIONS]
 J1 100.0
 J2 95.0

[RESERVOIRS]
 R1 150.0

[PIPES]
 P1 R1 J1 100 200 0.25 0
 P2 J1 J2 200 150 0.25 0

[COORDINATES]
 R1 100 200
 J1 300 200
 J2 500 200
"""


@pytest.fixture
def client_reseau(monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'reseau.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-network-data-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")

    import core.database
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)

    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    # Le .inp est lu dans un fichier temporaire : aucun dossier projects/ n'est touché.
    inp = tmp_path / "mini.inp"
    inp.write_text(MINI_INP, encoding="utf-8")
    monkeypatch.setattr(
        web_routes_network, "find_inp_file",
        lambda project_id: inp if project_id == "reseau-a" else None,
    )

    with session_factory() as session:
        user_a, org_a, _ = create_user_with_org(
            session=session, email="ingenieur.a@regie-eaux.test", password="MotDePasseTest123!",
            full_name="Ingénieur A", org_name="Régie autonome des eaux A", role="owner",
        )
        cle_a, prefixe_a, hash_a = generate_api_key("hp_live")
        session.add(ApiKey(org_id=org_a.id, key_hash=hash_a, prefix=prefixe_a, name="Clé A", scopes="read"))
        session.add(Project(org_id=org_a.id, slug="reseau-a", name="Réseau A", created_by_id=user_a.id))

        user_b, org_b, _ = create_user_with_org(
            session=session, email="ingenieur.b@regie-eaux.test", password="MotDePasseTest123!",
            full_name="Ingénieur B", org_name="Régie autonome des eaux B", role="owner",
        )
        cle_b, prefixe_b, hash_b = generate_api_key("hp_live")
        session.add(ApiKey(org_id=org_b.id, key_hash=hash_b, prefix=prefixe_b, name="Clé B", scopes="read"))
        session.add(Project(org_id=org_b.id, slug="reseau-b", name="Réseau B", created_by_id=user_b.id))
        session.commit()

    with app.test_client() as client:
        yield client, {"a": cle_a, "b": cle_b}


def _entetes(cle):
    return {"Authorization": f"Bearer {cle}", "Accept": "application/json"}


def test_network_data_200_pour_son_organisation(client_reseau):
    client, cles = client_reseau
    reponse = client.get("/network_data/reseau-a", headers=_entetes(cles["a"]))
    assert reponse.status_code == 200
    donnees = reponse.get_json()
    assert donnees["success"] is True
    assert donnees["nodes"] and donnees["links"]
    # Aucune pression inventée : la route n'expose que la géométrie du .inp.
    assert all("pressure" not in noeud for noeud in donnees["nodes"])


def test_network_data_404_pour_autre_organisation(client_reseau):
    client, cles = client_reseau
    reponse = client.get("/network_data/reseau-a", headers=_entetes(cles["b"]))
    assert reponse.status_code == 404


def test_network_data_404_pour_projet_inconnu(client_reseau):
    client, cles = client_reseau
    reponse = client.get("/network_data/projet-inconnu", headers=_entetes(cles["a"]))
    assert reponse.status_code == 404

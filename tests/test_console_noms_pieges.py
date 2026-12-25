"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Console d'administration : le nom d'une organisation, son courriel et la référence d'une commande, choisis par le
        client, arrivent intacts aux boutons et ne sont jamais lus comme du code, même avec une apostrophe.
"""

import json
from html.parser import HTMLParser

import pytest

from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.models import PurchaseOrder
from hydropilot import create_app

NOM = "Régie de l'eau');window.__piege=1;(\"</script><img src=x onerror=alert(1)>"
REFERENCE = "BC-2026');alert(1);('"
MOT_DE_PASSE = "Essai-2026-solide!"


class Balises(HTMLParser):
    def __init__(self):
        super().__init__()
        self.balises = []

    def handle_starttag(self, nom, attributs):
        self.balises.append((nom, dict(attributs)))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'console.db').as_posix()}")
    app = create_app("testing")
    init_db()
    with get_db_session() as s:
        admin = create_user_with_org(session=s, email="editeur@regie-eaux.test", password=MOT_DE_PASSE, full_name="É", org_name="Éditeur")[0]
        admin.is_superadmin = True
        org = create_user_with_org(session=s, email="client@regie-eaux.test", password=MOT_DE_PASSE, full_name="C", org_name=NOM,
                                   billing_plan="trial")[1]
        s.add(PurchaseOrder(org_id=org.id, order_ref=REFERENCE, entity_name=NOM[:150], target_plan="bet", duration_months=12, status="pending"))
        s.commit()
    c = app.test_client()
    c.post("/login", data={"email": "editeur@regie-eaux.test", "password": MOT_DE_PASSE})
    return c


@pytest.mark.parametrize("page", ["/admin/cockpit", "/admin/subscribers", "/admin/licenses"])
def test_un_nom_piege_reste_du_texte(client, page):
    reponse = client.get(page)
    assert reponse.status_code == 200
    lecteur = Balises()
    lecteur.feed(reponse.get_data(as_text=True))
    assert [b for b in lecteur.balises if any(a.startswith("on") for a in b[1])] == []
    assert not [b for b in lecteur.balises if b[0] == "img" and b[1].get("src") == "x"]
    assert not [b for b in lecteur.balises if b[0] == "script" and "src" not in b[1] and b[1].get("type") != "application/json"]


def test_les_boutons_recoivent_les_valeurs_exactes(client):
    lecteur = Balises()
    lecteur.feed(client.get("/admin/cockpit").get_data(as_text=True))
    arguments = [json.loads(a["data-args"]) for _, a in lecteur.balises if "data-args" in a]
    assert [a for a in arguments if NOM in a and REFERENCE in a]
    assert [a for a in arguments if NOM in a and "client@regie-eaux.test" in a]

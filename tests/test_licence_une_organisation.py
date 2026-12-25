"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Une clé de licence n'active que l'organisation pour laquelle elle a été émise, et pour sa seule durée. Être rattaché à
        une autre organisation ne change pas celle où travaille un utilisateur.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from core.licensing import activate_license_by_token
from core.models import Base, Membership, Organization, PurchaseOrder, User


@pytest.fixture
def session():
    moteur = create_engine("sqlite://")
    Base.metadata.create_all(moteur)
    with sessionmaker(bind=moteur)() as s:
        yield s
    moteur.dispose()


def _organisation(s, nom):
    o = Organization(name=nom, slug=f"{nom}-{uuid.uuid4().hex[:6]}")
    s.add(o)
    s.commit()
    return o


def test_cle_refusee_a_une_autre_organisation(session):
    cliente, autre = _organisation(session, "cliente"), _organisation(session, "autre")
    session.add(PurchaseOrder(org_id=cliente.id, order_ref="BC-1", entity_name="Régie", status="approved", target_plan="exploitation",
                              license_token="HP-LIC-EXPLOITATION-2026-AAAAAAAA"))
    session.commit()
    avant = (autre.billing_plan, autre.billing_status, autre.license_valid_until)
    refus = activate_license_by_token(session, autre.id, "HP-LIC-EXPLOITATION-2026-AAAAAAAA")
    assert refus == activate_license_by_token(session, autre.id, "HP-LIC-EXPLOITATION-2026-ZZZZZZZZ")   # même réponse : la clé n'est pas révélée
    assert refus[0] is False and (autre.billing_plan, autre.billing_status, autre.license_valid_until) == avant
    assert activate_license_by_token(session, cliente.id, "HP-LIC-EXPLOITATION-2026-AAAAAAAA")[0] is True
    assert cliente.billing_plan == "exploitation"


def test_organisation_active_est_la_premiere_rejointe(session):
    """Sans ordre explicite, PostgreSQL rend les adhésions dans un ordre quelconque : les imports pouvaient partir ailleurs."""
    sienne, autre = _organisation(session, "sienne"), _organisation(session, "autre")
    u = User(email="ingenieur@regie-eaux.test", password_hash="x")
    session.add(u)
    session.flush()
    jour = datetime(2026, 1, 1, tzinfo=timezone.utc)
    session.add(Membership(org_id=autre.id, user_id=u.id, role="viewer", created_at=jour + timedelta(days=30)))
    session.flush()
    session.add(Membership(org_id=sienne.id, user_id=u.id, role="owner", created_at=jour))
    session.commit()
    session.expire_all()
    assert [m.org_id for m in session.execute(select(User)).scalar_one().memberships] == [sienne.id, autre.id]


def test_licence_directe_ne_repart_pas_pour_un_tour(connecter, monkeypatch):
    """Licence créée par l'administrateur : active tout de suite. La clé saisie plus tard ne donne pas une seconde durée."""
    from app import app
    from core.database import get_db_session
    client = connecter(app)
    with get_db_session() as s:
        s.execute(select(User)).scalars().first().is_superadmin = True
        org_id = s.execute(select(Organization)).scalars().first().id
        s.commit()
    assert client.post("/admin/licenses/create-token", data={"org_id": org_id, "plan": "bet", "duration_months": "12"}).status_code == 302
    with get_db_session() as s:
        commande = s.execute(select(PurchaseOrder).where(PurchaseOrder.org_id == org_id)).scalar_one()
        fin, cle = commande.valid_until, commande.license_token
        monkeypatch.setattr("core.licensing._utc_now", lambda: datetime.now(timezone.utc) + timedelta(days=200))
        assert activate_license_by_token(s, org_id, cle)[0] is True
        s.refresh(commande)
        assert commande.valid_until == fin and s.get(Organization, org_id).license_valid_until == fin

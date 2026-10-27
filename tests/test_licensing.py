"""
Tests unitaires et d'intégration pour le module de validation des licences B2B / B2G (core/licensing.py).
Conforme à la Roadmap SaaS Phase 3.3 (D6 — Pivot Marché B2B/B2G Dinars Algériens).
"""

from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy import select

from core.database import get_db_session
from core.models import User, Organization, Membership, PurchaseOrder
from core.auth import create_user_with_org
from core.licensing import (
    generate_license_token,
    calculate_default_amount_dzd,
    submit_purchase_order,
    approve_purchase_order,
    reject_purchase_order,
    activate_license_by_token,
    get_organization_license_summary,
)


@pytest.fixture
def test_setup():
    """Crée une organisation de test et un superadmin."""
    from core.database import init_db
    init_db()

    with get_db_session() as session:
        # Créer utilisateur client
        user_client, org_client, _ = create_user_with_org(
            session=session,
            email=f"client_{datetime.now().timestamp()}@ade.dz",
            password="SecurePassword2026!",
            full_name="Ingénieur ADE",
            org_name="Algérienne Des Eaux - Unité Oran",
            org_slug=f"ade-oran-{int(datetime.now().timestamp())}",
            role="owner",
            billing_plan="trial",
        )

        # Créer SuperAdmin
        admin_user = User(
            email=f"superadmin_{datetime.now().timestamp()}@hydropilot.local",
            password_hash="argon2id$mocked",
            full_name="Super Administrateur Plateforme",
            is_superadmin=True,
            is_active=True,
        )
        session.add(admin_user)
        session.commit()

        user_id = user_client.id
        org_id = org_client.id
        admin_id = admin_user.id

    yield {
        "user_id": user_id,
        "org_id": org_id,
        "admin_id": admin_id,
    }


def test_token_generation_and_amounts():
    """Vérifie le format du token de licence et le calcul des montants en DZD."""
    token_bet = generate_license_token("bet", 12)
    assert token_bet.startswith("HP-LIC-BET-")
    assert str(datetime.now().year) in token_bet

    token_exp = generate_license_token("exploitation", 24)
    assert token_exp.startswith("HP-LIC-EXPLOITATION-")

    # Calcul DZD
    amount_bet = calculate_default_amount_dzd("bet", 12)
    # 35 000 * 12 = 420 000 - 10% = 378 000 DZD
    assert amount_bet == 378000.0

    amount_edu = calculate_default_amount_dzd("education", 12)
    assert amount_edu == 0.0


def test_purchase_order_lifecycle(test_setup):
    """Vérifie le cycle complet : soumission BC -> validation admin -> activation licence."""
    org_id = test_setup["org_id"]
    admin_id = test_setup["admin_id"]

    order_ref = f"BC-2026-TEST-{int(datetime.now().timestamp())}"

    with get_db_session() as session:
        # 1. Soumission d'un Bon de Commande ADE
        order = submit_purchase_order(
            session=session,
            org_id=org_id,
            order_ref=order_ref,
            client_type="ade",
            entity_name="ADE Unité Oran",
            contact_name="M. Hydraulicien",
            contact_email="hydraulicien@ade.dz",
            contact_phone="0550112233",
            target_plan="exploitation",
            duration_months=12,
            notes="Visa d'engagement budgétaire n° 441/2026",
        )
        assert order.status == "pending"
        assert order.target_plan == "exploitation"
        assert order.amount_dzd > 0
        order_id = order.id

    # 2. Vérification de l'état avant approbation
    with get_db_session() as session:
        org = session.get(Organization, org_id)
        assert org.billing_plan == "trial"

        admin_user = session.get(User, admin_id)
        # Validation par le SuperAdmin
        approved_order = approve_purchase_order(
            session=session,
            order_id=order_id,
            admin_user=admin_user,
            notes="Engagement financier vérifié auprès de l'agent comptable.",
        )
        assert approved_order.status == "approved"
        assert approved_order.license_token is not None
        assert approved_order.license_token.startswith("HP-LIC-EXPLOITATION-")
        token = approved_order.license_token

    # 3. Vérification de la prise d'effet immédiate sur l'organisation
    with get_db_session() as session:
        org = session.get(Organization, org_id)
        assert org.billing_plan == "exploitation"
        assert org.billing_status == "active"
        assert org.license_valid_until is not None
        valid_until_utc = org.license_valid_until.replace(tzinfo=timezone.utc) if org.license_valid_until.tzinfo is None else org.license_valid_until
        assert valid_until_utc > datetime.now(timezone.utc)

        # Synthèse de licence
        summary = get_organization_license_summary(session, org)
        assert summary["is_active"] is True
        assert summary["is_expired"] is False
        assert summary["plan_code"] == "exploitation"
        assert len(summary["orders"]) >= 1


def test_reject_purchase_order(test_setup):
    """Vérifie le rejet motivé d'un bon de commande non conforme."""
    org_id = test_setup["org_id"]
    admin_id = test_setup["admin_id"]
    order_ref = f"BC-REJECT-{int(datetime.now().timestamp())}"

    with get_db_session() as session:
        order = submit_purchase_order(
            session=session,
            org_id=org_id,
            order_ref=order_ref,
            client_type="bet",
            entity_name="BET Hydraulique",
            contact_name="Directeur",
            contact_email="directeur@bet.dz",
            contact_phone="0550445566",
            target_plan="bet",
            duration_months=6,
        )
        order_id = order.id

    with get_db_session() as session:
        admin_user = session.get(User, admin_id)
        rejected = reject_purchase_order(
            session=session,
            order_id=order_id,
            admin_user=admin_user,
            reason="Signature ou cachet humide manquant sur le bon de commande.",
        )
        assert rejected.status == "rejected"
        assert "Signature" in rejected.admin_notes


def test_activate_by_token(test_setup):
    """Vérifie l'activation directe par clé/jeton de licence."""
    org_id = test_setup["org_id"]
    admin_id = test_setup["admin_id"]
    order_ref = f"BC-TOKEN-{int(datetime.now().timestamp())}"

    # Créer un bon approuvé avec token
    with get_db_session() as session:
        order = submit_purchase_order(
            session=session,
            org_id=org_id,
            order_ref=order_ref,
            client_type="bet",
            entity_name="BET Test",
            contact_name="Contact",
            contact_email="contact@bet.dz",
            contact_phone="0550111111",
            target_plan="bet",
            duration_months=12,
        )
        admin_user = session.get(User, admin_id)
        approved = approve_purchase_order(session, order.id, admin_user)
        token = approved.license_token

    # Activation via le token
    with get_db_session() as session:
        success, msg = activate_license_by_token(session, org_id, token)
        assert success is True
        assert "succès" in msg.lower()

        # Token inexistant
        fail, fail_msg = activate_license_by_token(session, org_id, "HP-LIC-INVALID-0000")
        assert fail is False


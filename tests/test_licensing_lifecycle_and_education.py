import pytest
from datetime import datetime, timezone, timedelta
from core.database import get_db_session
from core.auth import is_academic_email, create_user_with_org
from core.licensing import (
    submit_purchase_order,
    approve_purchase_order,
    activate_license_by_token,
    get_organization_license_summary,
)
from core.models import User, Organization, PurchaseOrder


def test_is_academic_email():
    # University domains in Algeria and international
    assert is_academic_email("student@univ-tlemcen.dz") is True
    assert is_academic_email("prof@usthb.dz") is True
    assert is_academic_email("dr@esi.dz") is True
    assert is_academic_email("researcher@mit.edu") is True
    assert is_academic_email("ens@ens-alger.dz") is True

    # Generic domains rejected for education plan
    assert is_academic_email("test@gmail.com") is False
    assert is_academic_email("bet@yahoo.fr") is False
    assert is_academic_email("user@hotmail.com") is False
    assert is_academic_email("bet@outlook.com") is False
    assert is_academic_email("fake@proton.me") is False


def test_license_lifecycle_key_transmission_and_activation():
    suffix = datetime.now(timezone.utc).strftime("%H%M%S%f")
    with get_db_session() as session:
        # Create test admin & test org
        admin = User(
            email=f"admin_{suffix}@hydropilot.internal",
            password_hash="fakehash",
            full_name="Admin Test",
            is_superadmin=True,
            is_active=True,
            email_verified=True,
        )
        session.add(admin)
        session.flush()

        org = Organization(
            name=f"BET Test {suffix}",
            slug=f"bet-test-{suffix}",
            billing_plan="trial",
            billing_status="trial",
        )
        session.add(org)
        session.flush()

        # 1. Submit PO
        po = submit_purchase_order(
            session=session,
            org_id=org.id,
            order_ref=f"BC-TEST-LIFECYCLE-{suffix[:6]}",
            client_type="bet",
            entity_name=f"Bureau Hydraulique {suffix}",
            contact_name="Ing. Test",
            contact_email=f"contact_{suffix}@bet-test.dz",
            contact_phone="0550000000",
            target_plan="bet",
            duration_months=12,
        )
        assert po.status == "pending"
        assert po.license_token is None
        assert po.activated_at is None

        # 2. Admin approves PO: Key transmitted (not activated yet)
        approved_po = approve_purchase_order(
            session=session,
            order_id=po.id,
            admin_user=admin,
        )
        assert approved_po.status == "approved"
        assert approved_po.license_token is not None
        assert approved_po.license_token.startswith("HP-LIC-BET-")
        assert approved_po.activated_at is None  # Not activated yet by customer
        assert approved_po.activation_deadline is not None

        summary = get_organization_license_summary(session, org)
        assert summary["pending_activation_order"] is not None
        assert summary["pending_activation_order"].id == approved_po.id

        # 3. Client enters or clicks activate token
        success, msg = activate_license_by_token(
            session=session,
            org_id=org.id,
            token_str=approved_po.license_token,
        )
        assert success is True
        assert "Licence activée avec succès" in msg

        session.refresh(approved_po)
        session.refresh(org)

        assert approved_po.activated_at is not None
        assert org.billing_plan == "bet"
        assert org.billing_status == "active"
        assert org.license_valid_until is not None

        # Summary no longer has pending_activation_order
        summary_after = get_organization_license_summary(session, org)
        assert summary_after["pending_activation_order"] is None

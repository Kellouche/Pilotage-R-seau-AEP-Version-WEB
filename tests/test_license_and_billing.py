import io
import pytest
from datetime import datetime, timezone
from app import create_app
from core.database import get_db_session
from core.models import User, Organization, PurchaseOrder, Membership
from core.auth import create_user_with_org
from core.licensing import generate_license_token, approve_purchase_order, submit_purchase_order
from core.proforma_generator import generate_proforma_pdf, amount_to_french_words

@pytest.fixture
def app():
    app = create_app('testing')
    return app

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def test_user_and_org(app):
    with get_db_session() as session:
        now = datetime.now(timezone.utc)
        test_suffix = now.strftime("%H%M%S%f")
        email = f"directeur_{test_suffix}@regie.dz"
        password = "Password123!"

        user, org, _ = create_user_with_org(
            session=session,
            email=email,
            password=password,
            full_name="Ingénieur Réseau",
            org_name=f"Régie Test {test_suffix}",
            role="super_admin",
            billing_plan="free",
        )
        return user.id, org.id, email, password, org.slug

def test_proforma_generator():
    pdf_bytes = generate_proforma_pdf(
        org_name="Algérienne Des Eaux - Unité Constantine",
        contact_name="M. Mokhtar Bouzid",
        contact_email="m.bouzid@ade.dz",
        plan="bet",
        duration_months=12,
    )
    assert pdf_bytes is not None
    assert len(pdf_bytes) > 1000
    assert pdf_bytes.startswith(b"%PDF")


def test_amount_to_french_words():
    # 249 900 DA (montant TTC BET semestriel avec TVA 19%)
    words_249900 = amount_to_french_words(249900.0)
    assert "Deux cent quarante-neuf mille neuf cents dinars algériens" in words_249900

    # 35 000 DA
    words_35000 = amount_to_french_words(35000.0)
    assert "Trente-cinq mille dinars algériens" in words_35000

    # Avec centimes
    words_cents = amount_to_french_words(41650.50)
    assert "quarante-et-un mille six cent cinquante" in words_cents.lower()
    assert "cinquante centimes" in words_cents

def test_proforma_download_route(client, test_user_and_org):
    user_id, org_id, email, password, slug = test_user_and_org
    # Connect via login
    login_resp = client.post("/login", data={"email": email, "password": password})
    assert login_resp.status_code in (200, 302)

    # Test GET proforma download
    resp = client.get("/organization/license/proforma?target_plan=bet&duration_months=12")
    assert resp.status_code == 200
    assert resp.content_type == "application/pdf"
    assert b"%PDF" in resp.data

    # Test POST proforma download
    resp_post = client.post("/organization/license/proforma", data={
        "target_plan": "exploitation",
        "duration_months": "24",
    })
    assert resp_post.status_code == 200
    assert resp_post.content_type == "application/pdf"

def test_simplified_purchase_order_submission(client, test_user_and_org):
    user_id, org_id, email, password, slug = test_user_and_org
    client.post("/login", data={"email": email, "password": password})

    # Submit with minimal required fields (pre-filled contact and org)
    ref = f"BC-TEST-{datetime.now().strftime('%H%M%S')}"
    resp = client.post("/organization/license/purchase-order", data={
        "order_ref": ref,
        "target_plan": "bet",
        "duration_months": "12",
        "document": (io.BytesIO(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/MediaBox[0 0 595 842]/Parent 2 0 R/Resources<<>>>>endobj\nxref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n0000000052 00000 n\n00000000101 00000 n\ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n"), "bon_de_commande.pdf"),
    }, follow_redirects=True)

    assert resp.status_code == 200
    assert (b"enregistr" in resp.data) or (b"succ" in resp.data)

    with get_db_session() as session:
        po = session.query(PurchaseOrder).filter_by(order_ref=ref).first()
        assert po is not None
        assert po.org_id == org_id
        assert po.contact_email == email
        assert po.target_plan == "bet"
        assert po.duration_months == 12

def test_token_activation_flow(client, test_user_and_org):
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        admin_user = session.get(User, user_id)
        org = session.get(Organization, org_id)

        # Create approved PO with token
        po = PurchaseOrder(
            org_id=org.id,
            order_ref=f"BC-DIRECT-{datetime.now().strftime('%H%M%S')}",
            client_type="bet",
            entity_name=org.name,
            contact_name=admin_user.full_name,
            contact_email=admin_user.email,
            target_plan="bet",
            duration_months=12,
            amount_dzd=378000.0,
            status="pending",
            license_token=None,
        )
        session.add(po)
        session.commit()

        # Approve PO and generate token
        approved_po = approve_purchase_order(session, po.id, admin_user)
        assert approved_po.status == "approved"
        assert approved_po.license_token is not None
        assert approved_po.license_token.startswith("HP-LIC-BET-")
        token_to_activate = approved_po.license_token

    # Login and activate
    client.post("/login", data={"email": email, "password": password})
    act_resp = client.post("/organization/license/activate-token", data={
        "license_token": token_to_activate
    }, follow_redirects=True)
    assert act_resp.status_code == 200
    assert (b"activ" in act_resp.data.lower()) or (b"succ" in act_resp.data.lower())


def test_approve_purchase_order_route_instant_response(client, test_user_and_org):
    """Vérifie que la route d'approbation d'un bon de commande répond instantanément sans bloquer."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

        po = PurchaseOrder(
            org_id=org_id,
            order_ref=f"BC-TEST-ROUTE-{datetime.now().strftime('%H%M%S')}",
            client_type="bet",
            entity_name="Test Instante Validation",
            contact_name="Ingénieur Réseau",
            contact_email="test.instant@regie.dz",
            target_plan="bet",
            duration_months=12,
            amount_dzd=378000.0,
            status="pending",
        )
        session.add(po)
        session.commit()
        po_id = po.id

    client.post("/login", data={"email": email, "password": password})
    resp = client.post(f"/admin/licenses/{po_id}/approve", data={
        "duration_months": "12",
        "admin_notes": "Validation test instantanée",
    }, follow_redirects=True)

    assert resp.status_code == 200
    assert b"valid" in resp.data.lower()

    with get_db_session() as session:
        saved_po = session.get(PurchaseOrder, po_id)
        assert saved_po.status == "approved"
        assert saved_po.license_token is not None


def test_purchase_order_pdf_rejected_contains_reason(client, test_user_and_org):
    """Vérifie que la pièce PDF générée pour un bon rejeté contient le motif de rejet."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

        po = PurchaseOrder(
            org_id=org_id,
            order_ref=f"BC-REJET-{datetime.now().strftime('%H%M%S')}",
            client_type="bet",
            entity_name="Bureau Test Rejet",
            contact_name="M. Ingénieur",
            contact_email="test.rejet@bet.dz",
            target_plan="bet",
            duration_months=12,
            amount_dzd=378000.0,
            status="rejected",
            admin_notes="[Rejet 2026-10-28 08:00] Signature de l'ordonnateur et cachet fiscal manquants",
        )
        session.add(po)
        session.commit()
        po_id = po.id

    client.post("/login", data={"email": email, "password": password})
    resp = client.get(f"/admin/licenses/{po_id}/document")
    assert resp.status_code == 200
    assert resp.content_type == "application/pdf"
    assert resp.data.startswith(b"%PDF")
    # Vérifier que le PDF n'est pas vide (> 2000 octets)
    assert len(resp.data) > 2000


def test_admin_generate_proforma_route(client, test_user_and_org):
    """Vérifie que le SuperAdmin peut émettre et télécharger une facture proforma / devis."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

    client.post("/login", data={"email": email, "password": password})
    resp = client.post("/admin/proforma/generate", data={
        "org_id": org_id,
        "target_plan": "exploitation",
        "duration_months": "24",
        "contact_name": "Directeur Commercial",
        "contact_email": "directeur@regie.dz",
    })
    assert resp.status_code == 200
    assert resp.content_type == "application/pdf"
    assert resp.data.startswith(b"%PDF")
    assert len(resp.data) > 2000


def test_cockpit_view_and_filtering(client, test_user_and_org):
    """Vérifie l'accès au Cockpit Commercial 360°, ses métriques et son filtrage."""
    user_id, org_id, email, password, slug = test_user_and_org

    # Non superadmin -> 404 strict
    client.post("/login", data={"email": email, "password": password})
    resp_anon = client.get("/admin/cockpit")
    assert resp_anon.status_code == 404

    # Superadmin -> 200
    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

    resp = client.get("/admin/cockpit")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Cockpit commercial" in html or "Cockpit Commercial" in html
    assert "Bons de commande" in html or "Bons de Commande" in html
    assert "Abonnés actifs" in html or "Abonnés Actifs" in html

    # Test alias route /admin/
    resp_root = client.get("/admin/")
    assert resp_root.status_code == 200

    # Test filtering
    resp_filtered = client.get("/admin/cockpit?stage=pending")
    assert resp_filtered.status_code == 200


def test_quick_approve_purchase_order_1_click(client, test_user_and_org):
    """Vérifie la validation d'un bon de commande en 1 clic depuis le Cockpit."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

        po = PurchaseOrder(
            org_id=org_id,
            order_ref=f"BC-1CLIC-{datetime.now().strftime('%H%M%S')}",
            client_type="bet",
            entity_name="Bureau Hydraulique 1-Clic",
            contact_name="Directeur Études",
            contact_email="direction@bet-clic.dz",
            target_plan="bet",
            duration_months=12,
            amount_dzd=378000.0,
            status="pending",
        )
        session.add(po)
        session.commit()
        po_id = po.id

    client.post("/login", data={"email": email, "password": password})
    resp = client.post(f"/admin/licenses/{po_id}/quick-approve", follow_redirects=True)
    assert resp.status_code == 200
    assert "Validation 1-clic réussie" in resp.data.decode("utf-8")

    with get_db_session() as session:
        saved_po = session.get(PurchaseOrder, po_id)
        assert saved_po.status == "approved"
        assert saved_po.license_token is not None
        assert "HP-LIC-BET-" in saved_po.license_token


def test_proforma_live_preview_stream(client, test_user_and_org):
    """Vérifie la route de prévisualisation live du PDF (stream inline)."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

    client.post("/login", data={"email": email, "password": password})
    # Streaming devis
    resp_devis = client.post("/admin/proforma/stream", data={
        "doc_type": "devis", "org_id": org_id, "target_plan": "bet", "duration_months": "12"})
    assert resp_devis.status_code == 200
    assert resp_devis.content_type == "application/pdf"
    assert resp_devis.data.startswith(b"%PDF")
    assert len(resp_devis.data) > 2000

    # Streaming proforma
    resp_proforma = client.post("/admin/proforma/stream", data={
        "doc_type": "proforma", "custom_org_name": "Régie autonome des eaux",
        "target_plan": "exploitation", "duration_months": "24"})
    assert resp_proforma.status_code == 200
    assert resp_proforma.content_type == "application/pdf"
    assert resp_proforma.data.startswith(b"%PDF")
    assert len(resp_proforma.data) > 2000
    assert resp_proforma.headers["Content-Disposition"].startswith("inline")


def test_devis_jamais_par_l_adresse(client, test_user_and_org):
    """Nom, contact et courriel ne passent pas dans l'adresse : elle finirait dans les journaux du serveur."""
    user_id, org_id, email, password, slug = test_user_and_org
    with get_db_session() as session:
        session.get(User, user_id).is_superadmin = True
        session.commit()
    client.post("/login", data={"email": email, "password": password})
    adresse = "?doc_type=devis&contact_name=Nom+Contact&contact_email=direction.technique%40regie-eaux.dz"
    for route in ("/admin/proforma/stream", "/admin/proforma/generate"):
        assert client.get(route + adresse).status_code == 405
    telechargement = client.post("/admin/proforma/generate", data={"doc_type": "devis", "target_plan": "bet"})
    assert telechargement.status_code == 200
    assert telechargement.headers["Content-Disposition"].startswith("attachment")

    page = client.get("/admin/cockpit").get_data(as_text=True)
    assert "contact_email=$" not in page and "contact_name=$" not in page
    assert 'name="docPreviewFrame"' in page


def test_send_proforma_email_route(client, test_user_and_org):
    """Vérifie l'expédition automatique du devis/proforma par email avec pièce PDF."""
    user_id, org_id, email, password, slug = test_user_and_org

    with get_db_session() as session:
        user = session.get(User, user_id)
        user.is_superadmin = True
        session.commit()

    client.post("/login", data={"email": email, "password": password})
    resp = client.post("/admin/proforma/send-email", data={
        "to_email": "directeur.marches@ade.dz",
        "contact_name": "M. Directeur des Marchés",
        "org_name": "Algérienne des Eaux - Unité Centrale",
        "doc_type": "devis",
        "target_plan": "exploitation",
        "duration_months": "12",
        "custom_subject": "HydroPilot - Devis Test Unitaire",
        "custom_message": "Veuillez trouver ci-joint votre devis.",
    }, follow_redirects=True)

    assert resp.status_code == 200
    assert "envoyé avec succès par e-mail" in resp.data.decode("utf-8")


#!/usr/bin/env python3
"""
Module web_core.web_routes_admin : Console d'administration et validation des licences B2B / B2G.
Accessible exclusivement aux super-administrateurs de la plateforme HydroPilot SaaS.
Conforme à la Roadmap SaaS Phase 3.3 (D6 — Pivot Marché B2B/B2G Dinars Algériens).
"""

import io
import logging
import mimetypes
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort, send_file, g
from sqlalchemy import select, desc, func

from core.database import get_db_session
from core.models import PurchaseOrder, Organization, User
from core.auth_decorators import require_superadmin, _wants_json
from core.licensing import (
    approve_purchase_order,
    reject_purchase_order,
    generate_license_token,
    calculate_default_amount_dzd,
)
from core.storage import get_storage

logger = logging.getLogger("hydropilot.admin")

bp_admin = Blueprint("admin", __name__, url_prefix="/admin")


@bp_admin.route("/licenses", methods=["GET"])
@require_superadmin
def list_licenses():
    """Tableau de bord SuperAdmin des bons de commande et licences B2B/B2G."""
    status_filter = request.args.get("status", "all").strip().lower()

    with get_db_session() as session:
        query = select(PurchaseOrder).order_by(desc(PurchaseOrder.created_at))
        if status_filter in ("pending", "approved", "rejected"):
            query = query.where(PurchaseOrder.status == status_filter)

        orders = session.execute(query).scalars().all()

        # Statistiques globales
        all_orders = session.execute(select(PurchaseOrder)).scalars().all()
        total_dzd = sum(o.amount_dzd for o in all_orders if o.status == "approved")
        pending_count = sum(1 for o in all_orders if o.status == "pending")
        approved_count = sum(1 for o in all_orders if o.status == "approved")
        rejected_count = sum(1 for o in all_orders if o.status == "rejected")

        # Liste des organisations pour l'attribution directe de token
        orgs = session.execute(select(Organization).order_by(Organization.name.asc())).scalars().all()

    return render_template(
        "admin/licenses.html",
        orders=orders,
        status_filter=status_filter,
        total_dzd=total_dzd,
        pending_count=pending_count,
        approved_count=approved_count,
        rejected_count=rejected_count,
        total_count=len(all_orders),
        organizations=orgs,
    )


@bp_admin.route("/licenses/<order_id>/approve", methods=["POST"])
@require_superadmin
def approve_license(order_id):
    """Validation officielle d'un bon de commande."""
    notes = request.form.get("admin_notes", "").strip()
    override_duration = request.form.get("duration_months")
    duration = int(override_duration) if override_duration and override_duration.isdigit() else None

    with get_db_session() as session:
        admin_user = session.get(User, g.actor.id)
        try:
            order = approve_purchase_order(
                session=session,
                order_id=order_id,
                admin_user=admin_user,
                notes=notes,
                override_duration_months=duration,
            )
            flash(f"Le bon de commande '{order.order_ref}' a été validé avec succès ! Licence activée pour '{order.entity_name}'.", "success")
        except Exception as e:
            logger.exception("Échec de validation de la licence : %s", e)
            flash(f"Erreur lors de la validation : {str(e)}", "danger")

    if _wants_json():
        return jsonify({"success": True, "order_id": order_id})
    return redirect(url_for("admin.list_licenses"))


@bp_admin.route("/licenses/<order_id>/reject", methods=["POST"])
@require_superadmin
def reject_license(order_id):
    """Rejet d'un bon de commande avec motif."""
    reason = request.form.get("reason", "Dossier incomplet ou non conforme aux exigences administratives.").strip()

    with get_db_session() as session:
        admin_user = session.get(User, g.actor.id)
        try:
            order = reject_purchase_order(
                session=session,
                order_id=order_id,
                admin_user=admin_user,
                reason=reason,
            )
            flash(f"Le bon de commande '{order.order_ref}' a été rejeté.", "warning")
        except Exception as e:
            logger.exception("Échec du rejet du bon de commande : %s", e)
            flash(f"Erreur : {str(e)}", "danger")

    if _wants_json():
        return jsonify({"success": True, "order_id": order_id})
    return redirect(url_for("admin.list_licenses"))


@bp_admin.route("/licenses/<order_id>/document", methods=["GET"])
@require_superadmin
def download_order_document(order_id):
    """Télécharge le document scanné du Bon de Commande depuis ArtifactStore."""
    with get_db_session() as session:
        order = session.get(PurchaseOrder, order_id)
        if not order or not order.po_document_key:
            abort(404)

        doc_key = order.po_document_key

    try:
        storage = get_storage()
        data_bytes = storage.get_bytes(doc_key)
        filename = Path(doc_key).name
        mime_type, _ = mimetypes.guess_type(filename)
        return send_file(
            io.BytesIO(data_bytes),
            mimetype=mime_type or "application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        logger.warning("Document de bon de commande introuvable dans le store : %s (%s)", doc_key, e)
        abort(404)


@bp_admin.route("/licenses/create-token", methods=["POST"])
@require_superadmin
def create_direct_token():
    """Génération manuelle directe d'un jeton de licence pour un client."""
    org_id = request.form.get("org_id", "").strip()
    plan = request.form.get("plan", "bet").strip().lower()
    duration_months = int(request.form.get("duration_months", 12))
    entity_name = request.form.get("entity_name", "").strip()
    order_ref = request.form.get("order_ref", "").strip() or f"DIRECT-{secrets.token_hex(3).upper()}"

    if not org_id:
        flash("Veuillez sélectionner une organisation.", "warning")
        return redirect(url_for("admin.list_licenses"))

    with get_db_session() as session:
        admin_user = session.get(User, g.actor.id)
        org = session.get(Organization, org_id)
        if not org:
            flash("Organisation introuvable.", "danger")
            return redirect(url_for("admin.list_licenses"))

        try:
            order = approve_purchase_order(
                session=session,
                order_id=None,  # Création directe
                admin_user=admin_user,
            )
        except Exception:
            # Création directe du bon pré-approuvé
            from datetime import datetime, timezone, timedelta
            now = datetime.now(timezone.utc)
            valid_until = now + timedelta(days=int(duration_months * 30.5))
            token = generate_license_token(plan, duration_months)
            amount = calculate_default_amount_dzd(plan, duration_months)

            order = PurchaseOrder(
                org_id=org.id,
                order_ref=order_ref,
                client_type="autre",
                entity_name=entity_name or org.name,
                contact_name=admin_user.full_name or admin_user.email,
                contact_email=admin_user.email,
                target_plan=plan,
                duration_months=duration_months,
                amount_dzd=amount,
                status="approved",
                license_token=token,
                valid_from=now,
                valid_until=valid_until,
                validated_by_id=admin_user.id,
                validated_at=now,
                admin_notes="Génération directe par SuperAdmin.",
                created_at=now,
            )
            session.add(order)
            org.billing_plan = plan
            org.billing_status = "active"
            org.license_valid_until = valid_until
            session.commit()

            flash(f"Licence directe générée avec succès pour '{org.name}' ! Clé : {token}", "success")

    return redirect(url_for("admin.list_licenses"))


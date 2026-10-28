#!/usr/bin/env python3
"""
Module web_core.web_routes_admin : Console d'administration et validation des licences B2B / B2G.
Accessible exclusivement aux super-administrateurs de la plateforme HydroPilot SaaS.
Conforme à la Roadmap SaaS Phase 3.3 (D6 — Pivot Marché B2B/B2G Dinars Algériens).
"""

import io
import logging
import mimetypes
import secrets
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort, send_file, g
from sqlalchemy import select, desc, func

from core.database import get_db_session
from core.models import PurchaseOrder, Organization, User, Membership, Project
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
    """Visualise le document du Bon de Commande ou génère le PDF officiel de l'engagement."""
    with get_db_session() as session:
        order = session.get(PurchaseOrder, order_id)
        if not order:
            abort(404)

        doc_key = order.po_document_key

    try:
        storage = get_storage()
        data_bytes = None
        if doc_key:
            try:
                data_bytes = storage.get_bytes(doc_key)
            except Exception:
                data_bytes = None

        # Détection des fichiers vides, tronqués (< 1000 octets) ou mocks de test
        is_invalid_or_stub = False
        if not data_bytes or len(data_bytes) < 1000:
            is_invalid_or_stub = True
        elif not data_bytes.startswith(b"%PDF"):
            is_invalid_or_stub = True
        elif b"Fake scanned PO" in data_bytes:
            is_invalid_or_stub = True

        # Si le bon de commande a été rejeté, ou si le document stocké est un stub/vide,
        # générer à la volée le PDF officiel complet avec ReportLab (incluant motif officiel du rejet)
        if is_invalid_or_stub or order.status == "rejected":
            from core.proforma_generator import generate_purchase_order_pdf
            data_bytes = generate_purchase_order_pdf(order)

        filename = f"Bon_de_Commande_{order.order_ref}.pdf"
        return send_file(
            io.BytesIO(data_bytes),
            mimetype="application/pdf",
            as_attachment=False,
            download_name=filename,
        )
    except Exception as e:
        logger.warning("Erreur lors de la génération/récupération du document PO : %s (%s)", doc_key, e)
        abort(404)


@bp_admin.route("/proforma/generate", methods=["GET", "POST"])
@require_superadmin
def generate_admin_proforma():
    """Génération instantanée d'une Facture Proforma / Devis officiel par le SuperAdmin."""
    if request.method == "POST":
        org_id = request.form.get("org_id", "").strip()
        custom_org_name = request.form.get("custom_org_name", "").strip()
        contact_name = request.form.get("contact_name", "").strip()
        contact_email = request.form.get("contact_email", "").strip()
        target_plan = request.form.get("target_plan", "bet").strip().lower()
        duration_months = int(request.form.get("duration_months", 12))
        proforma_ref = request.form.get("proforma_ref", "").strip()
    else:
        org_id = request.args.get("org_id", "").strip()
        custom_org_name = request.args.get("custom_org_name", "").strip()
        contact_name = request.args.get("contact_name", "").strip()
        contact_email = request.args.get("contact_email", "").strip()
        target_plan = request.args.get("target_plan", "bet").strip().lower()
        duration_months = int(request.args.get("duration_months", 12))
        proforma_ref = request.args.get("proforma_ref", "").strip()

    org_name = custom_org_name
    if org_id:
        with get_db_session() as session:
            org = session.get(Organization, org_id)
            if org:
                org_name = org.name

    if not org_name:
        org_name = "Client / Organisme Souscripteur B2B"

    from core.proforma_generator import generate_proforma_pdf
    now = datetime.now()
    ref = proforma_ref or f"PROFORMA-{now.year}-{now.month:02d}-{now.strftime('%H%M%S')}"

    pdf_bytes = generate_proforma_pdf(
        org_name=org_name,
        contact_name=contact_name or "Direction Technique / Marchés",
        contact_email=contact_email or "contact@client.dz",
        plan=target_plan,
        duration_months=duration_months,
        proforma_ref=ref,
    )

    filename = f"Facture_Proforma_{ref}_{target_plan.upper()}.pdf"
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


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


@bp_admin.route("/subscribers", methods=["GET"])
@require_superadmin
def list_subscribers():
    """
    Tableau de bord SuperAdmin du parc d'abonnés et suivi des organisations clientes.
    Conforme à la Roadmap SaaS Phase 3.5 (Console Opérateur & Tableau de bord abonnés).
    """
    search_query = request.args.get("q", "").strip().lower()
    plan_filter = request.args.get("plan", "all").strip().lower()
    status_filter = request.args.get("status", "all").strip().lower()

    now = datetime.now(timezone.utc)

    with get_db_session() as session:
        # Récupération de toutes les organisations
        orgs = session.execute(
            select(Organization).order_by(desc(Organization.created_at))
        ).scalars().all()

        # Récupération de tous les membres pour joindre contacts et rôles
        memberships = session.execute(
            select(Membership).join(User)
        ).scalars().all()

        # Map org_id -> liste des membres et contact principal
        org_members = {}
        org_owners = {}
        for m in memberships:
            org_members.setdefault(m.org_id, []).append(m)
            if m.role in ("owner", "admin") and m.org_id not in org_owners:
                org_owners[m.org_id] = m.user

        # Récupération du nombre de projets actifs par organisation
        projects_counts = dict(
            session.execute(
                select(Project.org_id, func.count(Project.id))
                .where(Project.is_archived.is_(False))
                .group_by(Project.org_id)
            ).all()
        )

        # Statistiques globales
        all_orders = session.execute(select(PurchaseOrder)).scalars().all()
        total_dzd = sum(o.amount_dzd for o in all_orders if o.status == "approved")

        subscribers_data = []
        count_trial = 0
        count_paying = 0
        count_expired = 0

        for org in orgs:
            owner = org_owners.get(org.id)
            owner_email = owner.email if owner else (org.billing_email or "Non renseigné")
            owner_name = owner.full_name if (owner and owner.full_name) else owner_email

            plan = (org.billing_plan or "trial").lower()
            status = (org.billing_status or "trial").lower()

            # Calcul d'échéance et jours restants
            valid_until = org.license_valid_until
            if valid_until and valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)

            is_trial = status == "trial" or plan in ("trial", "demo", "essai")

            if is_trial:
                if valid_until:
                    delta = valid_until - now
                    days_remaining = max(0, delta.days)
                    is_expired = now > valid_until
                    exp_date = valid_until
                else:
                    c_at = org.created_at
                    if c_at and c_at.tzinfo is None:
                        c_at = c_at.replace(tzinfo=timezone.utc)
                    elapsed = (now - (c_at or now)).days
                    days_remaining = max(0, 14 - elapsed)
                    is_expired = days_remaining <= 0
                    exp_date = (c_at or now) + timedelta(days=14)
            elif valid_until:
                delta = valid_until - now
                days_remaining = max(0, delta.days)
                is_expired = now > valid_until
                exp_date = valid_until
            elif plan in ("education", "academique", "decouverte") and status == "active":
                days_remaining = 9999
                is_expired = False
                exp_date = None
            else:
                days_remaining = 0
                is_expired = True
                exp_date = None

            # Catégorisation pour compteurs
            if status == "suspended":
                effective_status = "suspended"
            elif is_expired:
                effective_status = "expired"
                count_expired += 1
            elif is_trial:
                effective_status = "trial"
                count_trial += 1
            elif status == "active":
                effective_status = "active"
                if plan in ("bet", "exploitation", "pro", "entreprise"):
                    count_paying += 1
            else:
                effective_status = status

            # Filtrage de la liste
            if plan_filter != "all" and plan != plan_filter:
                continue
            if status_filter != "all" and effective_status != status_filter:
                continue
            if search_query:
                q = search_query
                matches_org = q in (org.name or "").lower() or q in (org.slug or "").lower()
                matches_owner = q in owner_email.lower() or q in owner_name.lower()
                if not (matches_org or matches_owner):
                    continue

            subscribers_data.append({
                "org": org,
                "owner_email": owner_email,
                "owner_name": owner_name,
                "members_count": len(org_members.get(org.id, [])),
                "projects_count": projects_counts.get(org.id, 0),
                "plan": plan,
                "status": status,
                "effective_status": effective_status,
                "days_remaining": days_remaining,
                "is_expired": is_expired,
                "expiry_date": exp_date,
            })

    return render_template(
        "admin/subscribers.html",
        subscribers=subscribers_data,
        total_count=len(orgs),
        count_trial=count_trial,
        count_paying=count_paying,
        count_expired=count_expired,
        total_dzd=total_dzd,
        search_query=search_query,
        plan_filter=plan_filter,
        status_filter=status_filter,
    )


@bp_admin.route("/subscribers/<org_id>/extend-trial", methods=["POST"])
@require_superadmin
def extend_subscriber_trial(org_id):
    """Prolonge la période d'essai d'une organisation cliente de N jours (défaut: +14j)."""
    try:
        days = int(request.form.get("days", 14))
    except (TypeError, ValueError):
        days = 14

    now = datetime.now(timezone.utc)

    with get_db_session() as session:
        org = session.get(Organization, org_id)
        if not org:
            flash("Organisation introuvable.", "danger")
            return redirect(url_for("admin.list_subscribers"))

        current_expiry = org.license_valid_until
        if current_expiry:
            if current_expiry.tzinfo is None:
                current_expiry = current_expiry.replace(tzinfo=timezone.utc)
            base_date = max(now, current_expiry)
        else:
            c_at = org.created_at
            if c_at and c_at.tzinfo is None:
                c_at = c_at.replace(tzinfo=timezone.utc)
            initial_expiry = (c_at or now) + timedelta(days=14)
            base_date = max(now, initial_expiry)

        new_expiry = base_date + timedelta(days=days)
        org.license_valid_until = new_expiry
        org.billing_status = "trial"
        org.updated_at = now
        session.commit()

        flash(
            f"La période d'essai de « {org.name} » a été prolongée de {days} jours avec succès ! "
            f"Nouvelle date d'échéance : {new_expiry.strftime('%d/%m/%Y')}.",
            "success",
        )

    if _wants_json():
        return jsonify({"success": True, "org_id": org_id, "new_expiry": new_expiry.isoformat()})
    return redirect(url_for("admin.list_subscribers"))


@bp_admin.route("/subscribers/<org_id>/change-plan", methods=["POST"])
@require_superadmin
def change_subscriber_plan(org_id):
    """Modifie manuellement la formule et la durée de validité d'une organisation."""
    target_plan = request.form.get("plan", "bet").strip().lower()
    target_status = request.form.get("status", "active").strip().lower()
    try:
        duration_months = int(request.form.get("duration_months", 12))
    except (TypeError, ValueError):
        duration_months = 12

    now = datetime.now(timezone.utc)

    with get_db_session() as session:
        org = session.get(Organization, org_id)
        if not org:
            flash("Organisation introuvable.", "danger")
            return redirect(url_for("admin.list_subscribers"))

        org.billing_plan = target_plan
        org.billing_status = target_status

        if target_status == "active" and target_plan in ("bet", "exploitation", "pro", "entreprise"):
            org.license_valid_until = now + timedelta(days=int(duration_months * 30.5))
        elif target_status == "trial" or target_plan in ("trial", "demo", "essai"):
            org.license_valid_until = now + timedelta(days=14)
        elif target_plan in ("education", "academique", "decouverte"):
            org.license_valid_until = None

        org.updated_at = now
        session.commit()

        flash(
            f"Formule de « {org.name} » mise à jour vers {target_plan.upper()} (statut : {target_status}).",
            "success",
        )

    if _wants_json():
        return jsonify({"success": True, "org_id": org_id, "plan": target_plan})
    return redirect(url_for("admin.list_subscribers"))


@bp_admin.route("/subscribers/<org_id>/toggle-status", methods=["POST"])
@require_superadmin
def toggle_subscriber_status(org_id):
    """Bascule le statut d'une organisation (suspension / réactivation)."""
    now = datetime.now(timezone.utc)

    with get_db_session() as session:
        org = session.get(Organization, org_id)
        if not org:
            flash("Organisation introuvable.", "danger")
            return redirect(url_for("admin.list_subscribers"))

        if org.billing_status == "suspended":
            if org.billing_plan in ("trial", "demo", "essai"):
                org.billing_status = "trial"
            else:
                org.billing_status = "active"
            msg = f"L'organisation « {org.name} » a été réactivée avec succès ({org.billing_status})."
            cat = "success"
        else:
            org.billing_status = "suspended"
            msg = f"L'organisation « {org.name} » a été suspendue temporairement."
            cat = "warning"

        org.updated_at = now
        session.commit()
        flash(msg, cat)

    if _wants_json():
        return jsonify({"success": True, "org_id": org_id, "status": org.billing_status})
    return redirect(url_for("admin.list_subscribers"))


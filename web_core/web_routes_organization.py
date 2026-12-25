#!/usr/bin/env python3
"""
Module web_core.web_routes_organization : Gestion de l'organisation et des collaborateurs.
Conforme aux règles de gouvernance :
- Super Administrateur unique par organisation (Direction Générale / Chef BET)
- Administrateur délégué (exclusif Régies & Exploitation)
- Ingénieur hydraulique et Observateur
- Règle d'invisibilité stricte : 404 pour les utilisateurs simples ou formule Académique
"""

import logging
import secrets
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort, g
from sqlalchemy import select, func

from core.erreurs_publiques import detail_public
from core.licensing import duree_licence
from core.database import get_db_session
from core.models import User, Organization, Membership
from core.auth import hash_password
from core.auth_decorators import require_collaborators_access, _wants_json
from core.quotas import (
    check_members_count_quota,
    get_assignable_roles,
    get_plan_limits,
    normalize_plan_name,
)

logger = logging.getLogger(__name__)

bp_organization = Blueprint("organization", __name__, url_prefix="/organization")


@bp_organization.route("/collaborators", methods=["GET"])
@require_collaborators_access
def list_collaborators():
    """Affiche la liste des collaborateurs et le formulaire d'ajout selon les habilitations."""
    org = g.current_org
    actor_role = g.current_role
    plan_name = getattr(org, "billing_plan", "education")

    with get_db_session() as session:
        memberships = session.execute(
            select(Membership).where(Membership.org_id == org.id).order_by(Membership.created_at.asc())
        ).scalars().all()

        members_data = []
        for m in memberships:
            user = m.user
            members_data.append({
                "id": m.id,
                "user_id": user.id if user else None,
                "email": user.email if user else "Inconnu",
                "full_name": user.full_name if user else "",
                "role": m.role,
                "created_at": m.created_at,
                "is_super_admin": m.role in ("super_admin", "owner"),
                "is_admin": m.role == "admin",
            })

        plan_limits = get_plan_limits(plan_name)
        max_members = plan_limits.get("max_members")
        allowed_add, quota_msg = check_members_count_quota(session, org)
        assignable_roles = get_assignable_roles(actor_role, plan_name)

    return render_template(
        "organization/collaborators.html",
        org=org,
        actor_role=actor_role,
        members=members_data,
        assignable_roles=assignable_roles,
        allowed_add=allowed_add,
        quota_msg=quota_msg,
        max_members=max_members,
        current_members_count=len(members_data),
        is_actor_super_admin=actor_role in ("super_admin", "owner"),
    )


@bp_organization.route("/collaborators/add", methods=["POST"])
@require_collaborators_access
def add_collaborator():
    """Ajoute un nouveau collaborateur ou rattache un utilisateur existant."""
    org = g.current_org
    actor_role = g.current_role
    plan_name = getattr(org, "billing_plan", "education")

    email = request.form.get("email", "").strip().lower()
    full_name = request.form.get("full_name", "").strip()
    target_role = request.form.get("role", "engineer").strip().lower()

    if not email or "@" not in email:
        flash("Veuillez saisir une adresse email valide.", "warning")
        return redirect(url_for("organization.list_collaborators"))

    # Vérification que le rôle demandé est bien assignable par cet acteur
    assignable_roles = [r[0] for r in get_assignable_roles(actor_role, plan_name)]
    if target_role not in assignable_roles:
        logger.warning(
            "Tentative d'attribution illégale de rôle : actor=%s role=%s target_role=%s plan=%s",
            getattr(g.actor, "id", "none"),
            actor_role,
            target_role,
            plan_name,
        )
        flash("Vous n'avez pas l'autorisation d'attribuer ce niveau de privilège.", "danger")
        return redirect(url_for("organization.list_collaborators"))

    with get_db_session() as session:
        # Vérification du quota
        allowed_add, quota_err = check_members_count_quota(session, org)
        if not allowed_add:
            flash(quota_err, "danger")
            return redirect(url_for("organization.list_collaborators"))

        # Vérifier si l'utilisateur existe déjà
        user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        temp_password = None

        if not user:
            # Création du compte utilisateur avec mot de passe temporaire
            temp_password = secrets.token_urlsafe(10)
            user = User(
                email=email,
                password_hash=hash_password(temp_password),
                full_name=full_name or email.split("@")[0].title(),
            )
            session.add(user)
            session.flush()

        # Vérifier si l'adhésion existe déjà
        existing_m = session.execute(
            select(Membership).where(Membership.org_id == org.id, Membership.user_id == user.id)
        ).scalar_one_or_none()

        if existing_m:
            flash(f"L'utilisateur {email} fait déjà partie de cette organisation.", "info")
            return redirect(url_for("organization.list_collaborators"))

        # Création de l'adhésion
        membership = Membership(
            org_id=org.id,
            user_id=user.id,
            role=target_role,
        )
        session.add(membership)
        session.commit()

        if temp_password:
            flash(
                f"Collaborateur {email} ajouté avec succès (Rôle : {target_role}). "
                f"Mot de passe temporaire généré : {temp_password}",
                "success",
            )
        else:
            flash(f"Collaborateur {email} rattaché avec succès au rôle « {target_role} ».", "success")

    return redirect(url_for("organization.list_collaborators"))


@bp_organization.route("/collaborators/<membership_id>/role", methods=["POST"])
@require_collaborators_access
def update_collaborator_role(membership_id: str):
    """Modifie le rôle d'un collaborateur existant sous strict contrôle hiérarchique."""
    org = g.current_org
    actor_role = g.current_role
    plan_name = getattr(org, "billing_plan", "education")
    new_role = request.form.get("role", "").strip().lower()

    assignable_roles = [r[0] for r in get_assignable_roles(actor_role, plan_name)]
    if new_role not in assignable_roles:
        flash("Attribution de rôle non autorisée.", "danger")
        return redirect(url_for("organization.list_collaborators"))

    with get_db_session() as session:
        m = session.get(Membership, membership_id)
        if not m or m.org_id != org.id:
            abort(404)

        # Protection absolue du Super Administrateur
        if m.role in ("super_admin", "owner"):
            flash("Le Super Administrateur ne peut pas être modifié.", "warning")
            return redirect(url_for("organization.list_collaborators"))

        # Seul le Super Admin peut modifier un compte Administrateur
        if m.role == "admin" and actor_role not in ("super_admin", "owner"):
            flash("Seul le Super Administrateur est habilité à modifier un Administrateur.", "danger")
            return redirect(url_for("organization.list_collaborators"))

        m.role = new_role
        session.commit()
        flash("Rôle du collaborateur mis à jour avec succès.", "success")

    return redirect(url_for("organization.list_collaborators"))


@bp_organization.route("/collaborators/<membership_id>/remove", methods=["POST"])
@require_collaborators_access
def remove_collaborator(membership_id: str):
    """Retire un collaborateur de l'organisation."""
    org = g.current_org
    actor_role = g.current_role

    with get_db_session() as session:
        m = session.get(Membership, membership_id)
        if not m or m.org_id != org.id:
            abort(404)

        # Protection du Super Administrateur
        if m.role in ("super_admin", "owner"):
            flash("Le Super Administrateur ne peut pas être retiré de l'organisation.", "danger")
            return redirect(url_for("organization.list_collaborators"))

        # Un admin délégué ne peut pas révoquer un autre admin
        if m.role == "admin" and actor_role not in ("super_admin", "owner"):
            flash("Seul le Super Administrateur peut révoquer un compte Administrateur.", "danger")
            return redirect(url_for("organization.list_collaborators"))

        session.delete(m)
        session.commit()
        flash("Le collaborateur a été retiré de l'organisation. Ses projets restent conservés.", "info")

    return redirect(url_for("organization.list_collaborators"))


# =========================================================================
# GESTION DES LICENCES B2B / B2G & BONS DE COMMANDE (Phase 3.3)
# =========================================================================

@bp_organization.route("/license", methods=["GET"])
def view_license():
    """Affiche l'état de la licence, l'historique des bons de commande et les options de souscription."""
    from core.auth_decorators import require_auth
    return require_auth(view_license_impl)()


def view_license_impl():
    org = g.current_org
    actor_role = g.current_role

    from core.licensing import get_organization_license_summary, calculate_default_amount_dzd

    with get_db_session() as session:
        summary = get_organization_license_summary(session, org)
        bet_annual_dzd = calculate_default_amount_dzd("bet", 12)
        exploitation_annual_dzd = calculate_default_amount_dzd("exploitation", 12)

    return render_template(
        "organization/license.html",
        org=org,
        actor_role=actor_role,
        summary=summary,
        bet_annual_dzd=bet_annual_dzd,
        exploitation_annual_dzd=exploitation_annual_dzd,
        is_admin_or_owner=actor_role in ("super_admin", "owner", "admin"),
    )


@bp_organization.route("/license/purchase-order", methods=["POST"])
def submit_po():
    """Soumission d'un Bon de Commande / Engagement Administratif avec document justificatif."""
    from core.auth_decorators import require_auth
    return require_auth(submit_po_impl)()


def submit_po_impl():
    org = g.current_org
    actor_role = g.current_role

    if actor_role not in ("super_admin", "owner", "admin"):
        flash("Seuls les administrateurs de l'organisation peuvent soumettre un bon de commande.", "danger")
        return redirect(url_for("organization.view_license"))

    order_ref = request.form.get("order_ref", "").strip()
    client_type = request.form.get("client_type", "").strip().lower() or "bet"
    entity_name = request.form.get("entity_name", "").strip() or org.name
    contact_name = request.form.get("contact_name", "").strip() or getattr(g.actor, "full_name", "") or getattr(g.actor, "email", "")
    contact_email = request.form.get("contact_email", "").strip() or getattr(g.actor, "email", "")
    contact_phone = request.form.get("contact_phone", "").strip()
    target_plan = request.form.get("target_plan", "bet").strip().lower()
    duration_months = duree_licence(request.form.get("duration_months"))
    notes = request.form.get("notes", "").strip()

    if not order_ref:
        flash("Veuillez renseigner la référence officielle du bon de commande (ex: BC-2026-REGIE-014).", "warning")
        return redirect(url_for("organization.view_license"))

    # Traitement du fichier scanné (PDF, PNG, JPG)
    doc_bytes = None
    doc_filename = None
    file = request.files.get("document")
    if file and file.filename:
        doc_filename = file.filename
        doc_bytes = file.read()

    from core.licensing import submit_purchase_order

    with get_db_session() as session:
        try:
            order = submit_purchase_order(
                session=session,
                org_id=str(org.id),
                order_ref=order_ref,
                client_type=client_type,
                entity_name=entity_name,
                contact_name=contact_name or getattr(g.actor, "full_name", ""),
                contact_email=contact_email or getattr(g.actor, "email", ""),
                contact_phone=contact_phone,
                target_plan=target_plan,
                duration_months=duration_months,
                document_bytes=doc_bytes,
                document_filename=doc_filename,
                notes=notes,
            )
            flash(
                f"Votre Bon de Commande '{order.order_ref}' a été enregistré avec succès ! "
                "Notre service commercial va procéder à sa vérification sous 24 à 48 heures.",
                "success"
            )
        except ValueError as ve:
            flash(str(ve), "danger")
        except Exception as e:
            logger.exception("Échec soumission bon de commande : %s", e)
            flash(f"Erreur lors de l'enregistrement : {detail_public(e)}", "danger")

    return redirect(url_for("organization.view_license"))


@bp_organization.route("/license/proforma", methods=["GET", "POST"])
def download_proforma():
    """Génération instantanée d'une Facture Proforma officielle (PDF)."""
    from core.auth_decorators import require_auth
    return require_auth(download_proforma_impl)()


def download_proforma_impl():
    org = g.current_org
    actor = g.actor

    if request.method == "POST":
        target_plan = request.form.get("target_plan", "bet").strip().lower()
        duration_months = duree_licence(request.form.get("duration_months"))
    else:
        target_plan = request.args.get("target_plan", "bet").strip().lower()
        duration_months = duree_licence(request.args.get("duration_months"))

    from core.proforma_generator import generate_proforma_pdf
    from datetime import datetime

    now = datetime.now()
    ref = f"PROFORMA-{now.year}-{now.month:02d}-{now.strftime('%H%M')}"
    pdf_bytes = generate_proforma_pdf(
        org_name=org.name,
        contact_name=getattr(actor, "full_name", "") or getattr(actor, "email", ""),
        contact_email=getattr(actor, "email", ""),
        plan=target_plan,
        duration_months=duration_months,
        proforma_ref=ref,
    )

    from flask import send_file
    import io

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Facture_Proforma_{ref}_{target_plan.upper()}.pdf",
    )


@bp_organization.route("/license/activate-token", methods=["POST"])
def activate_token():
    """Activation d'une licence par jeton/clé officielle."""
    from core.auth_decorators import require_auth
    return require_auth(activate_token_impl)()


def activate_token_impl():
    org = g.current_org
    actor_role = g.current_role

    if actor_role not in ("super_admin", "owner", "admin"):
        flash("Seuls les administrateurs de l'organisation peuvent activer une clé de licence.", "danger")
        return redirect(url_for("organization.view_license"))

    token = request.form.get("license_token", "").strip().upper()
    if not token:
        flash("Veuillez saisir une clé de licence valide.", "warning")
        return redirect(url_for("organization.view_license"))

    from core.licensing import activate_license_by_token

    with get_db_session() as session:
        success, msg = activate_license_by_token(
            session=session,
            org_id=str(org.id),
            token_str=token,
            user=g.actor,
        )
        if success:
            flash(msg, "success")
        else:
            flash(msg, "danger")

    return redirect(url_for("organization.view_license"))


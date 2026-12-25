#!/usr/bin/env python3
"""
Module core.licensing : Gestion du cycle de vie des licences B2B / B2G et validation des bons de commande.
Conforme à la Roadmap SaaS Phase 3.3 (D6 — Pivot Marché B2B/B2G Dinars Algériens).
Adapté aux entreprises de gestion des eaux, régies communales, BET et conventions universitaires.
"""

from datetime import datetime, timezone, timedelta
import hashlib
import logging
import os
import secrets
from typing import Optional, Dict, Any, Tuple, List
from sqlalchemy import select, desc
from sqlalchemy.orm import Session
from werkzeug.utils import secure_filename

from core.models import Organization, PurchaseOrder, AuditLog, User
from core.quotas import normalize_plan_name, get_plan_limits
from core.storage import get_storage, ArtifactStore

logger = logging.getLogger("hydropilot.licensing")


DUREE_MAX_MOIS = 60
TAILLE_MAX_JUSTIFICATIF = 10 * 1024 * 1024
_SIGNATURES = ((b"%PDF-", "application/pdf"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"))


def duree_licence(valeur: Any, defaut: int = 12) -> int:
    """Durée en mois lue dans un formulaire : entière, de 1 à 60 mois ; valeur illisible : `defaut`."""
    try:
        return min(DUREE_MAX_MOIS, max(1, int(valeur)))
    except (TypeError, ValueError):
        return defaut


def type_justificatif(contenu: Optional[bytes]) -> Optional[str]:
    """Type d'un justificatif d'après son contenu, jamais d'après son nom ; None s'il n'est ni PDF, ni PNG, ni JPG."""
    return next((nom for signature, nom in _SIGNATURES if (contenu or b"").startswith(signature)), None)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Garantit qu'un datetime dispose du fuseau horaire UTC (utile notamment avec SQLite)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def generate_license_token(plan: str, duration_months: int = 12) -> str:
    """
    Génère une clé d'activation officielle et sécurisée.
    Format : HP-LIC-{PLAN}-{YEAR}-{RANDOM}
    Exemple : HP-LIC-BET-2026-A8F2K9M4
    """
    clean_plan = normalize_plan_name(plan).upper()
    year = datetime.now(timezone.utc).year
    rand_part = secrets.token_hex(4).upper()
    return f"HP-LIC-{clean_plan}-{year}-{rand_part}"


def calculate_default_amount_dzd(plan: str, duration_months: int = 12) -> float:
    """
    Calcule le montant indicatif en Dinars Algériens (DZD) selon la grille tarifaire officielle.
    - BET : 35 000 DZD / mois (remise 10% si convention >= 12 mois)
    - Exploitation : Sur devis conventionnel (tarif de référence 150 000 DZD / mois)
    - Education : Gratuit (0 DZD)
    """
    canonical = normalize_plan_name(plan)
    if canonical == "education":
        return 0.0
    elif canonical == "bet":
        monthly_rate = 35000.0
        total = monthly_rate * duration_months
        if duration_months >= 12:
            total *= 0.90  # 10% de remise annuelle engagement ferme
        return round(total, 2)
    elif canonical == "exploitation":
        monthly_rate = 150000.0
        return round(monthly_rate * duration_months, 2)
    return 0.0


def submit_purchase_order(
    session: Session,
    org_id: str,
    order_ref: str,
    client_type: str,
    entity_name: str,
    contact_name: str,
    contact_email: str,
    contact_phone: str,
    target_plan: str,
    duration_months: int = 12,
    amount_dzd: Optional[float] = None,
    document_bytes: Optional[bytes] = None,
    document_filename: Optional[str] = None,
    notes: Optional[str] = None,
) -> PurchaseOrder:
    """
    Crée un Bon de Commande / Engagement en attente de validation administrative.
    Stocke le document justificatif scanné dans ArtifactStore.
    """
    clean_plan = normalize_plan_name(target_plan)
    clean_ref = order_ref.strip().upper()
    duration_months = duree_licence(duration_months)
    if document_bytes:
        if type_justificatif(document_bytes) is None:
            raise ValueError("Le justificatif doit être un fichier PDF, PNG ou JPG.")
        if len(document_bytes) > TAILLE_MAX_JUSTIFICATIF:
            raise ValueError("Le justificatif dépasse 10 Mo : réduisez la résolution du scan.")

    # Vérification d'unicité de la référence de bon de commande
    existing = session.execute(
        select(PurchaseOrder).where(PurchaseOrder.order_ref == clean_ref)
    ).scalar_one_or_none()
    if existing:
        raise ValueError(f"La référence de bon de commande '{clean_ref}' existe déjà dans le système.")

    calculated_amount = amount_dzd if amount_dzd is not None else calculate_default_amount_dzd(clean_plan, duration_months)

    # Sauvegarde du document scanné dans ArtifactStore si fourni
    doc_key = None
    if document_bytes and document_filename:
        storage = get_storage()
        clean_filename = secure_filename(f"bc_{clean_ref}_{os.path.basename(document_filename)}")
        doc_key = ArtifactStore.build_key(org_id, "licences", clean_filename)
        storage.put_bytes(doc_key, document_bytes)
        logger.info("Justificatif bon de commande sauvegardé dans store : %s", doc_key)

    order = PurchaseOrder(
        org_id=org_id,
        order_ref=clean_ref,
        client_type=client_type,
        entity_name=entity_name.strip(),
        contact_name=contact_name.strip(),
        contact_email=contact_email.strip().lower(),
        contact_phone=contact_phone.strip(),
        target_plan=clean_plan,
        duration_months=max(1, int(duration_months)),
        amount_dzd=float(calculated_amount),
        status="pending",
        po_document_key=doc_key,
        admin_notes=notes or "",
        created_at=_utc_now(),
    )
    session.add(order)
    session.commit()

    logger.info(
        "Nouveau Bon de Commande soumis : ref=%s entité=%s plan=%s montant=%.2f DZD org=%s",
        clean_ref,
        entity_name,
        clean_plan,
        calculated_amount,
        org_id,
    )
    return order


def _send_license_approved_email_async(
    to_email: str,
    full_name: str,
    org_name: str,
    order_ref: str,
    plan_name: str,
    duration_months: int,
    license_token: str,
) -> None:
    """Envoie l'e-mail officiel avec la clé en tâche de fond non bloquante."""
    try:
        from core.mailer import send_license_approved_email
        send_license_approved_email(
            to_email=to_email,
            full_name=full_name,
            org_name=org_name,
            order_ref=order_ref,
            plan_name=plan_name,
            duration_months=duration_months,
            license_token=license_token,
        )
    except Exception as mail_err:
        logger.warning("Notification email de licence non envoyée (tâche de fond) : %s", mail_err)


def approve_purchase_order(
    session: Session,
    order_id: str,
    admin_user: User,
    notes: Optional[str] = None,
    override_duration_months: Optional[int] = None,
) -> PurchaseOrder:
    """
    Validation administrative d'un Bon de Commande (réservée SuperAdmin).
    Active immédiatement la licence de l'organisation et génère le certificat/clé.
    """
    order = session.get(PurchaseOrder, order_id)
    if not order:
        raise ValueError("Bon de commande introuvable.")

    if order.status == "approved":
        return order

    org = session.get(Organization, order.org_id)
    if not org:
        raise ValueError("Organisation cliente introuvable.")

    duration = override_duration_months or order.duration_months
    now = _utc_now()
    valid_until = now + timedelta(days=int(duration * 30.5))

    token = generate_license_token(order.target_plan, duration)

    order.status = "approved"
    order.duration_months = duration
    order.license_token = token
    order.valid_from = now
    order.valid_until = valid_until
    order.validated_by_id = admin_user.id
    order.validated_at = now
    order.activation_deadline = now + timedelta(days=30)
    order.activated_at = None
    if notes:
        order.admin_notes = f"{order.admin_notes or ''}\n[Validation {now.strftime('%Y-%m-%d %H:%M')}] {notes}".strip()

    # Mise à jour de l'organisation
    org.billing_plan = order.target_plan
    org.billing_status = "active"
    org.license_valid_until = valid_until
    org.updated_at = now

    # Traçabilité dans l'Audit Log
    audit = AuditLog(
        org_id=org.id,
        user_id=admin_user.id,
        action="license.purchase_order.approved",
        target_type="PurchaseOrder",
        target_id=order.id,
        details={
            "order_ref": order.order_ref,
            "target_plan": order.target_plan,
            "duration_months": duration,
            "valid_until": valid_until.isoformat(),
            "amount_dzd": order.amount_dzd,
            "token": token,
        },
        created_at=now,
    )
    session.add(audit)
    session.commit()

    # Expédition asynchrone non-bloquante de la clé par e-mail au client
    if order.contact_email:
        import threading
        email_thread = threading.Thread(
            target=_send_license_approved_email_async,
            args=(
                order.contact_email,
                order.contact_name,
                org.name,
                order.order_ref,
                order.target_plan,
                duration,
                token,
            ),
            daemon=True,
        )
        email_thread.start()

    logger.info(
        "Bon de Commande VALIDÉ : ref=%s org=%s plan=%s valide_jusquau=%s par=%s",
        order.order_ref,
        org.slug,
        org.billing_plan,
        valid_until.strftime("%Y-%m-%d"),
        admin_user.email,
    )
    return order


def reject_purchase_order(
    session: Session,
    order_id: str,
    admin_user: User,
    reason: str,
) -> PurchaseOrder:
    """Rejette un Bon de Commande avec motif explicatif."""
    order = session.get(PurchaseOrder, order_id)
    if not order:
        raise ValueError("Bon de commande introuvable.")

    now = _utc_now()
    order.status = "rejected"
    order.validated_by_id = admin_user.id
    order.validated_at = now
    order.admin_notes = f"{order.admin_notes or ''}\n[Rejet {now.strftime('%Y-%m-%d %H:%M')}] {reason}".strip()

    session.add(
        AuditLog(
            org_id=order.org_id,
            user_id=admin_user.id,
            action="license.purchase_order.rejected",
            target_type="PurchaseOrder",
            target_id=order.id,
            details={"order_ref": order.order_ref, "reason": reason},
            created_at=now,
        )
    )
    session.commit()
    logger.info("Bon de Commande REJETÉ : ref=%s motif=%s", order.order_ref, reason)
    return order


def activate_license_by_token(
    session: Session,
    org_id: str,
    token_str: str,
    user: Optional[User] = None,
) -> Tuple[bool, str]:
    """
    Active une licence directement via un jeton / clé de licence valide.
    """
    clean_token = token_str.strip().upper()
    order = session.execute(
        select(PurchaseOrder).where(PurchaseOrder.license_token == clean_token)
    ).scalar_one_or_none()

    now = _utc_now()
    # Une clé est émise pour une organisation : ailleurs, elle n'existe pas (ADR 0002).
    if not order or str(order.org_id) != str(org_id):
        return False, "Clé de licence invalide ou non reconnue."

    if order.status != "approved":
        return False, "Ce bon de commande n'a pas encore été validé par l'administration."

    order_valid_until = _ensure_utc(order.valid_until)
    if order_valid_until and order_valid_until < now and order.activated_at:
        return False, "Cette clé de licence a expiré."

    org = session.get(Organization, org_id)
    if not org:
        return False, "Organisation introuvable."

    # Déclenchement de l'activation : calcul de la validité réelle à partir de l'activation effective
    if order.activated_at is None:
        order.activated_at = now
        order.valid_from = now
        duration_days = int(order.duration_months * 30.5)
        valid_until = now + timedelta(days=duration_days)
        order.valid_until = valid_until
    else:
        valid_until = order.valid_until

    org.billing_plan = order.target_plan
    org.billing_status = "active"
    org.license_valid_until = valid_until
    org.updated_at = now

    session.add(
        AuditLog(
            org_id=org.id,
            user_id=user.id if user else None,
            action="license.token.activated",
            target_type="Organization",
            target_id=org.id,
            details={"token": clean_token, "plan": order.target_plan, "valid_until": order.valid_until.isoformat()},
            created_at=now,
        )
    )
    session.commit()

    return True, f"Licence activée avec succès jusqu'au {order.valid_until.strftime('%d/%m/%Y')} !"


def get_organization_license_summary(session: Session, org: Optional[Organization]) -> Dict[str, Any]:
    """
    Retourne la synthèse complète de la situation de licence d'une organisation :
    plan, statut, jours restants, date d'échéance, état d'alerte, historique des bons.
    """
    if not org:
        return {
            "plan_code": "education",
            "plan_name": "Académique et recherche",
            "billing_status": "active",
            "is_trial": False,
            "is_active": True,
            "is_expired": False,
            "days_remaining": 0,
            "valid_until": None,
            "orders": [],
        }

    now = _utc_now()
    plan_limits = get_plan_limits(org.billing_plan)
    billing_status = getattr(org, "billing_status", "trial")
    valid_until = getattr(org, "license_valid_until", None)

    is_trial = billing_status == "trial" or org.billing_plan in ("trial", "demo", "essai")
    is_expired = False
    days_remaining = 0

    if is_trial:
        if valid_until:
            if valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)
            delta = valid_until - now
            days_remaining = max(0, delta.days)
            is_expired = now > valid_until
            expiry_date = valid_until
        else:
            created_at = org.created_at or now
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            elapsed = (now - created_at).days
            days_remaining = max(0, 14 - elapsed)
            is_expired = days_remaining <= 0
            expiry_date = created_at + timedelta(days=14)
    elif valid_until:
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        delta = valid_until - now
        days_remaining = max(0, delta.days)
        is_expired = now > valid_until
        expiry_date = valid_until
    else:
        expiry_date = None
        days_remaining = 365

    # Historique des bons de commande
    orders = session.execute(
        select(PurchaseOrder).where(PurchaseOrder.org_id == org.id).order_by(desc(PurchaseOrder.created_at))
    ).scalars().all()

    # Bon de commande approuvé dont la clé est transmise mais pas encore activée
    pending_activation = next(
        (o for o in orders if o.status == "approved" and o.license_token and not o.activated_at),
        None
    )

    return {
        "plan_code": plan_limits.get("code", org.billing_plan),
        "plan_name": plan_limits.get("name", "Formule inconnue"),
        "billing_status": billing_status,
        "is_trial": is_trial,
        "is_active": (billing_status == "active" or (is_trial and not is_expired)),
        "is_expired": is_expired,
        "is_warning": (0 < days_remaining <= 30),
        "days_remaining": days_remaining,
        "valid_until": expiry_date,
        "valid_until_str": expiry_date.strftime("%d/%m/%Y") if expiry_date else "Illimitée",
        "orders": orders,
        "pending_activation_order": pending_activation,
    }


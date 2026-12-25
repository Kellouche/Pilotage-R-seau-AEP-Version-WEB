"""
Modèles de données SQLAlchemy 2.0 pour le multi-tenant et la persistance SaaS (Phase 1.1).

Entités :
1. Organization : Entreprise ou collectivité abonnée (tenant)
2. User : Utilisateur avec authentification sécurisée Argon2
3. Membership : Association User <-> Organization avec rôles RBAC (owner, admin, engineer, viewer)
4. ApiKey : Clé d'API d'organisation pour intégrations machine-to-machine
5. Project : Projet d'analyse de réseau AEP cloisonné par org_id
6. Scenario : Configuration de simulation (pressionMin, seuils, profil)
7. Simulation : Historique de calcul et KPIs synthétiques
8. Job : Tâche asynchrone (simulation, export, génération haute résolution)
9. AuditLog : Traçabilité des actions sensibles pour conformité
10. UsageCounter : Compteur d'usage pour quotas et facturation
"""

from datetime import datetime, timezone
import uuid
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _gen_uuid() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    """Retourne l'horodatage UTC actuel compatible Python 3.14+."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Classe de base déclarative SQLAlchemy 2.0 pour HydroPilot."""
    pass


class Organization(Base):
    """Organisation cliente (Tenant racine)."""
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    billing_plan: Mapped[str] = mapped_column(String(50), default="decouverte", nullable=False)  # decouverte, pro, entreprise
    billing_status: Mapped[str] = mapped_column(String(50), default="trial", nullable=False)  # trial, active, suspended, expired
    license_valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    org_type: Mapped[str] = mapped_column(String(50), default="bet", nullable=False)  # bet, exploitation, education
    billing_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    # Relations
    memberships: Mapped[List["Membership"]] = relationship("Membership", back_populates="organization", cascade="all, delete-orphan")
    projects: Mapped[List["Project"]] = relationship("Project", back_populates="organization", cascade="all, delete-orphan")
    api_keys: Mapped[List["ApiKey"]] = relationship("ApiKey", back_populates="organization", cascade="all, delete-orphan")
    jobs: Mapped[List["Job"]] = relationship("Job", back_populates="organization", cascade="all, delete-orphan")
    purchase_orders: Mapped[List["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="organization", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Organization {self.slug} (plan={self.billing_plan})>"


class User(Base):
    """Compte utilisateur applicatif."""
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="fr", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    # Relations
    # La première rejointe est l'organisation active par défaut : l'ordre doit être fixe.
    memberships: Mapped[List["Membership"]] = relationship("Membership", back_populates="user", cascade="all, delete-orphan",
                                                           order_by="(Membership.created_at, Membership.id)")

    # Propriétés Flask-Login
    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    def get_id(self) -> str:
        """Identité portée par la session : change avec le mot de passe, ce qui ferme les autres sessions."""
        from core.auth import empreinte_mot_de_passe
        return f"{self.id}|{empreinte_mot_de_passe(self.password_hash)}"

    def __repr__(self) -> str:
        return f"<User {self.email}>"


class Membership(Base):
    """Liaison Utilisateur <-> Organisation avec rôle RBAC."""
    __tablename__ = "memberships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="engineer", nullable=False)  # owner, admin, engineer, viewer
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="memberships")
    user: Mapped["User"] = relationship("User", back_populates="memberships")

    __table_args__ = (
        UniqueConstraint("org_id", "user_id", name="uq_membership_org_user"),
    )

    def __repr__(self) -> str:
        return f"<Membership user={self.user_id} org={self.org_id} role={self.role}>"


class ApiKey(Base):
    """Clé d'API d'organisation pour accès programmatique."""
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)  # ex: hp_live_a1b2...
    name: Mapped[str] = mapped_column(String(120), default="Default Key", nullable=False)
    scopes: Mapped[str] = mapped_column(String(255), default="read", nullable=False)  # read, write, admin
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="api_keys")


class Project(Base):
    """Projet d'analyse réseau AEP cloisonné par organisation."""
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_inp_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)  # Clé dans ArtifactStore
    nodes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pipes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tanks_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pumps_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="projects")
    scenarios: Mapped[List["Scenario"]] = relationship("Scenario", back_populates="project", cascade="all, delete-orphan")
    simulations: Mapped[List["Simulation"]] = relationship("Simulation", back_populates="project", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_project_org_slug"),
        Index("ix_project_org_archived", "org_id", "is_archived"),
    )

    def __repr__(self) -> str:
        return f"<Project {self.slug} (org={self.org_id})>"


class Scenario(Base):
    """Scénario ou variante de fonctionnement paramétrée."""
    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # mapping, seuils, profils
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    project: Mapped["Project"] = relationship("Project", back_populates="scenarios")

    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_scenario_project_name"),
    )


class Simulation(Base):
    """Résultat d'une simulation enregistrée."""
    __tablename__ = "simulations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    scenario_name: Mapped[str] = mapped_column(String(120), default="normal", nullable=False)
    variant_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="completed", nullable=False)  # running, completed, failed
    results_core_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)  # Clé ArtifactStore
    summary_kpis: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 23 KPIs de synthèse
    execution_time_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    project: Mapped["Project"] = relationship("Project", back_populates="simulations")

    __table_args__ = (
        Index("ix_simulation_project_created", "project_id", "created_at"),
    )


class Job(Base):
    """Tâche d'arrière-plan asynchrone (ex: simulation EPANET, export high-res)."""
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True, nullable=True)
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)  # simulation, high_res_export, audit_report
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)  # pending, running, completed, failed
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0 à 100%
    message: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_refs: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="jobs")


class AuditLog(Base):
    """Journal d'audit pour sécurité et conformité."""
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)  # project.create, simulation.run, user.login...
    target_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, index=True, nullable=False)


class UsageCounter(Base):
    """Compteurs d'utilisation mensuels pour gestion des quotas."""
    __tablename__ = "usage_counters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    metric: Mapped[str] = mapped_column(String(50), nullable=False)  # simulations_count, storage_bytes...
    value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("org_id", "period", "metric", name="uq_usage_counter_org_period_metric"),
    )


class PurchaseOrder(Base):
    """
    Bon de Commande / Engagement Administratif B2B & Marché Public (entreprises de gestion des eaux, régies communales, BET).
    Permet la validation manuelle ou semi-automatique des licences HydroPilot SaaS en Dinar Algérien (DZD).
    Conforme à la Roadmap SaaS Phase 3.3 (D6 — Pivot Marché B2B/B2G DZD).
    """
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False)
    order_ref: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)  # ex: "BC-2026-REGIE-0042"
    client_type: Mapped[str] = mapped_column(String(50), default="bet", nullable=False)  # regie, bet, universite, autre
    entity_name: Mapped[str] = mapped_column(String(150), nullable=False)  # ex: "Régie autonome des eaux - Direction Générale"
    contact_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    target_plan: Mapped[str] = mapped_column(String(50), default="bet", nullable=False)  # bet, exploitation, education
    duration_months: Mapped[int] = mapped_column(Integer, default=12, nullable=False)  # 6, 12, 24, 36 mois
    amount_dzd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # Montant en Dinars Algériens (DZD)
    status: Mapped[str] = mapped_column(String(50), default="pending", index=True, nullable=False)  # pending, approved, rejected, expired
    po_document_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)  # Clé ArtifactStore du bon de commande scanné
    license_token: Mapped[Optional[str]] = mapped_column(String(128), unique=True, index=True, nullable=True)  # Clé de licence générée (ex: HP-LIC-BET-...)
    valid_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validated_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    validated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    activation_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="purchase_orders")
    validator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[validated_by_id])

    __table_args__ = (
        Index("ix_purchase_order_org_status", "org_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<PurchaseOrder {self.order_ref} ({self.entity_name} - {self.target_plan} - {self.status})>"


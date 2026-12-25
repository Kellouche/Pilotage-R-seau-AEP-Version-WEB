"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Schéma au 25/12/2026. Copie figée du modèle : ne jamais la modifier, une évolution est une nouvelle migration.
        Base vide : toutes les tables sont créées. Base antérieure aux migrations : seul ce qui manque est ajouté.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def schema() -> sa.MetaData:
    m = sa.MetaData()
    sa.Table(
        "audit_log", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target_type", sa.String(50), nullable=True),
        sa.Column("target_id", sa.String(100), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_audit_log_created_at", "created_at"),
        sa.Index("ix_audit_log_org_id", "org_id"),
        sa.Index("ix_audit_log_user_id", "user_id"),
    )
    sa.Table(
        "organizations", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("billing_plan", sa.String(50), nullable=False, default="decouverte"),
        sa.Column("billing_status", sa.String(50), nullable=False, default="trial"),
        sa.Column("license_valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("org_type", sa.String(50), nullable=False, default="bet"),
        sa.Column("billing_email", sa.String(255), nullable=True),
        sa.Column("stripe_customer_id", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_organizations_slug", "slug", unique=True),
    )
    sa.Table(
        "users", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False, default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False, default=False),
        sa.Column("is_superadmin", sa.Boolean(), nullable=False, default=False),
        sa.Column("locale", sa.String(10), nullable=False, default="fr"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_users_email", "email", unique=True),
    )
    sa.Table(
        "api_keys", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key_hash", sa.String(255), nullable=False),
        sa.Column("prefix", sa.String(16), nullable=False),
        sa.Column("name", sa.String(120), nullable=False, default="Default Key"),
        sa.Column("scopes", sa.String(255), nullable=False, default="read"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_api_keys_key_hash", "key_hash", unique=True),
        sa.Index("ix_api_keys_org_id", "org_id"),
    )
    sa.Table(
        "memberships", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, default="engineer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "user_id", name="uq_membership_org_user"),
        sa.Index("ix_memberships_org_id", "org_id"),
        sa.Index("ix_memberships_user_id", "user_id"),
    )
    sa.Table(
        "projects", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_inp_key", sa.String(512), nullable=True),
        sa.Column("nodes_count", sa.Integer(), nullable=False, default=0),
        sa.Column("pipes_count", sa.Integer(), nullable=False, default=0),
        sa.Column("tanks_count", sa.Integer(), nullable=False, default=0),
        sa.Column("pumps_count", sa.Integer(), nullable=False, default=0),
        sa.Column("is_archived", sa.Boolean(), nullable=False, default=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "slug", name="uq_project_org_slug"),
        sa.Index("ix_project_org_archived", "org_id", "is_archived"),
        sa.Index("ix_projects_org_id", "org_id"),
    )
    sa.Table(
        "purchase_orders", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_ref", sa.String(100), nullable=False),
        sa.Column("client_type", sa.String(50), nullable=False, default="bet"),
        sa.Column("entity_name", sa.String(150), nullable=False),
        sa.Column("contact_name", sa.String(120), nullable=False, default=""),
        sa.Column("contact_email", sa.String(255), nullable=False, default=""),
        sa.Column("contact_phone", sa.String(50), nullable=False, default=""),
        sa.Column("target_plan", sa.String(50), nullable=False, default="bet"),
        sa.Column("duration_months", sa.Integer(), nullable=False, default=12),
        sa.Column("amount_dzd", sa.Float(), nullable=False, default=0.0),
        sa.Column("status", sa.String(50), nullable=False, default="pending"),
        sa.Column("po_document_key", sa.String(512), nullable=True),
        sa.Column("license_token", sa.String(128), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("validated_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activation_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_purchase_order_org_status", "org_id", "status"),
        sa.Index("ix_purchase_orders_license_token", "license_token", unique=True),
        sa.Index("ix_purchase_orders_order_ref", "order_ref", unique=True),
        sa.Index("ix_purchase_orders_org_id", "org_id"),
        sa.Index("ix_purchase_orders_status", "status"),
    )
    sa.Table(
        "usage_counters", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("metric", sa.String(50), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False, default=0),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "period", "metric", name="uq_usage_counter_org_period_metric"),
        sa.Index("ix_usage_counters_org_id", "org_id"),
    )
    sa.Table(
        "jobs", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, default="pending"),
        sa.Column("progress", sa.Integer(), nullable=False, default=0),
        sa.Column("message", sa.String(255), nullable=False, default=""),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("result_refs", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_jobs_org_id", "org_id"),
        sa.Index("ix_jobs_project_id", "project_id"),
    )
    sa.Table(
        "scenarios", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="uq_scenario_project_name"),
        sa.Index("ix_scenarios_project_id", "project_id"),
    )
    sa.Table(
        "simulations", m,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario_name", sa.String(120), nullable=False, default="normal"),
        sa.Column("variant_key", sa.String(120), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, default="completed"),
        sa.Column("results_core_key", sa.String(512), nullable=True),
        sa.Column("summary_kpis", sa.JSON(), nullable=False),
        sa.Column("execution_time_seconds", sa.Float(), nullable=False, default=0.0),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_simulation_project_created", "project_id", "created_at"),
        sa.Index("ix_simulations_project_id", "project_id"),
    )
    return m


def upgrade() -> None:
    base, m = op.get_bind(), schema()
    presentes = {t: {c["name"] for c in sa.inspect(base).get_columns(t)} for t in sa.inspect(base).get_table_names()}
    m.create_all(base, checkfirst=True)
    for table in m.sorted_tables:
        if table.name not in presentes:
            continue
        for colonne in table.columns:
            if colonne.name not in presentes[table.name]:
                op.add_column(table.name, _ajoutable(table.name, colonne))
        index = {i["name"] for i in sa.inspect(base).get_indexes(table.name)}
        for i in table.indexes:
            if i.name not in index:
                op.create_index(i.name, table.name, [c.name for c in i.columns], unique=i.unique)


def _ajoutable(table: str, colonne: sa.Column) -> sa.Column:
    """Colonne à ajouter à une table remplie : une colonne obligatoire reçoit sa valeur par défaut sur les lignes existantes."""
    if colonne.nullable:
        return sa.Column(colonne.name, colonne.type, nullable=True)
    if colonne.default is None:
        raise RuntimeError(f"Colonne obligatoire {table}.{colonne.name} absente et sans valeur par défaut : reprise à la main.")
    valeur = colonne.default.arg
    defaut = sa.sql.expression.true() if valeur is True else sa.sql.expression.false() if valeur is False else sa.text(repr(valeur))
    return sa.Column(colonne.name, colonne.type, nullable=False, server_default=defaut)


def downgrade() -> None:
    raise RuntimeError("Le schéma initial ne se retire pas : restaurer une sauvegarde (docs/16_RUNBOOK_PLATEFORME.md § 4).")

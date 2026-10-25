#!/usr/bin/env python3
"""
Script de migration one-shot : Importe les projets existants du disque (dossier projects/)
vers la base de données relationnelle multi-tenant HydroPilot SaaS.
Conforme à la Roadmap SaaS Phase 1.2 (ADR-0002 / ADR-0004).

Usage:
    py scripts/migrate_projects_to_db.py [--dry-run] [--org-slug SLUG] [--admin-email EMAIL]
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

# Ajouter la racine du dépôt au sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import select
from core.database import get_db_session, init_db
from core.models import Organization, User, Membership, Project
from core.auth import create_user_with_org
from core.inp_parser import parse_inp_file, find_inp_file

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger("hydropilot.migration")


def migrate_projects(
    dry_run: bool = False,
    org_slug: str = "default-org",
    org_name: str = "Organisation Principale",
    admin_email: str = "admin@hydropilot.local",
) -> int:
    """
    Exécute la migration des projets du répertoire projects/ vers la base de données.
    """
    projects_dir = REPO_ROOT / "projects"
    if not projects_dir.exists():
        logger.error("Le répertoire « %s » n'existe pas.", projects_dir)
        return 1

    project_folders = [
        p for p in sorted(projects_dir.iterdir())
        if p.is_dir() and not p.name.startswith(".") and not p.name.startswith("test_")
    ]

    logger.info("--- Migration des Projets vers la Base de Données SaaS ---")
    logger.info("Mode : %s", "SIMULATION (dry-run)" if dry_run else "RÉEL (écriture DB)")
    logger.info("Projets détectés sur disque (%d) : %s", len(project_folders), [p.name for p in project_folders])

    if dry_run:
        logger.info("[Dry-Run] Aucune modification ne sera appliquée à la base de données.")

    init_db()

    with get_db_session() as session:
        # 1. Résolution ou création de l'Organisation cible
        org = session.execute(
            select(Organization).where(Organization.slug == org_slug)
        ).scalar_one_or_none()

        admin_user = session.execute(
            select(User).where(User.email == admin_email)
        ).scalar_one_or_none()

        if not org:
            if not dry_run:
                admin_user, org, _ = create_user_with_org(
                    session=session,
                    email=admin_email,
                    password="TempAdminPassword2026!",
                    full_name="Administrateur HydroPilot",
                    org_name=org_name,
                    org_slug=org_slug,
                    role="owner",
                    billing_plan="entreprise",
                )
                logger.info("Organisation créée : %s (slug=%s)", org.name, org.slug)
            else:
                logger.info("[Dry-Run] Créerait l'organisation « %s » (slug: %s)", org_name, org_slug)
        else:
            logger.info("Organisation existante trouvée : %s (id=%s)", org.name, org.id)

        # 2. Migration de chaque projet
        migrated_count = 0
        skipped_count = 0

        for folder in project_folders:
            slug = folder.name
            project_name = slug.replace('_', ' ').replace('-', ' ').title()

            # Métadonnées réseau (.inp)
            inp_path = find_inp_file(slug)
            nodes_count = 0
            pipes_count = 0
            if inp_path and os.path.exists(inp_path):
                try:
                    nodes, links, coords = parse_inp_file(inp_path)
                    nodes_count = len(nodes)
                    pipes_count = len(links)
                except Exception as e:
                    logger.warning("Lecture .inp pour %s partielle: %s", slug, e)

            # Vérification d'existence en base
            existing_project = None
            if org:
                existing_project = session.execute(
                    select(Project).where(
                        (Project.org_id == org.id) & (Project.slug == slug)
                    )
                ).scalar_one_or_none()

            if existing_project:
                logger.info("  - Projet « %s » : déjà présent en base (id=%s). Ignoré.", slug, existing_project.id)
                skipped_count += 1
                continue

            if not dry_run:
                new_project = Project(
                    org_id=org.id,
                    slug=slug,
                    name=project_name,
                    source_inp_key=f"{org.id}/{slug}/data/{Path(inp_path).name}" if inp_path else None,
                    nodes_count=nodes_count,
                    pipes_count=pipes_count,
                    created_by_id=admin_user.id if admin_user else None,
                )
                session.add(new_project)
                logger.info("  ✓ Projet « %s » : créé en base (%d nœuds, %d conduites).", slug, nodes_count, pipes_count)
            else:
                logger.info("  [Dry-Run] Créerait le projet « %s » (%d nœuds, %d conduites).", slug, nodes_count, pipes_count)

            migrated_count += 1

        if not dry_run:
            session.commit()
            logger.info("Migration terminée avec succès : %d projets migrés, %d ignorés.", migrated_count, skipped_count)
        else:
            logger.info("Simulation terminée : %d projets à migrer, %d déjà existants.", migrated_count, skipped_count)

    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migration des projets HydroPilot vers la base multi-tenant.")
    parser.add_argument("--dry-run", action="store_true", help="Simule la migration sans écrire en base.")
    parser.add_argument("--org-slug", default="default-org", help="Slug de l'organisation de rattachement.")
    parser.add_argument("--org-name", default="Organisation Principale", help="Nom de l'organisation.")
    parser.add_argument("--admin-email", default="admin@hydropilot.local", help="Email de l'administrateur.")
    args = parser.parse_args()

    sys.exit(migrate_projects(
        dry_run=args.dry_run,
        org_slug=args.org_slug,
        org_name=args.org_name,
        admin_email=args.admin_email,
    ))

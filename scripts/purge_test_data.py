#!/usr/bin/env python3
"""
Script de purge des données de test et factices accumulées dans la base HydroPilot.
Préserve le SuperAdmin (kellouche@test-hydropilot.com) et le compte Dr Kellouche (kelloucheaeh@gmail.com / Université de Tlemcen).
"""

import os
import sys
from sqlalchemy import select, delete

# Ajouter la racine du projet au path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.database import get_db_session
from core.models import (
    User,
    Organization,
    Membership,
    PurchaseOrder,
    Project,
    Scenario,
    Simulation,
    AuditLog,
    UsageCounter,
    ApiKey,
    Job,
)

PRESERVED_EMAILS = {
    "kellouche@test-hydropilot.com",
    "kelloucheaeh@gmail.com",
    "admin@hydropilot.local",
}

PRESERVED_ORG_NAMES = {
    "Université de Tlemcen",
}

def purge_test_data():
    with get_db_session() as session:
        print("=== Début de la purge des données de test ===")

        # 1. Identifier les organisations à purger
        all_orgs = session.scalars(select(Organization)).all()
        orgs_to_delete = []
        for org in all_orgs:
            if org.name in PRESERVED_ORG_NAMES:
                continue
            name_lower = org.name.lower()
            slug_lower = (org.slug or "").lower()
            # Critères de détection des données de test / fictives
            if any(prefix in name_lower for prefix in [
                "régie test", "regie test", "bet test", "ade unité", "ade unite",
                "hydropilot core", "test org", "commune rurale", "bet hydraulique",
                "régie nationale", "organisation principale"
            ]) or any(char.isdigit() for char in name_lower.split()[-1:] if len(name_lower.split()[-1]) >= 8):
                orgs_to_delete.append(org)

        org_ids_to_delete = [o.id for o in orgs_to_delete]
        print(f"Organisations identifiées pour suppression : {len(org_ids_to_delete)}")

        if org_ids_to_delete:
            # Nettoyer les dépendances liées aux orgs
            session.execute(delete(PurchaseOrder).where(PurchaseOrder.org_id.in_(org_ids_to_delete)))
            session.execute(delete(UsageCounter).where(UsageCounter.org_id.in_(org_ids_to_delete)))
            session.execute(delete(ApiKey).where(ApiKey.org_id.in_(org_ids_to_delete)))
            session.execute(delete(Job).where(Job.org_id.in_(org_ids_to_delete)))
            session.execute(delete(Membership).where(Membership.org_id.in_(org_ids_to_delete)))

            # Supprimer les projets/scénarios des orgs
            projects = session.scalars(select(Project).where(Project.org_id.in_(org_ids_to_delete))).all()
            project_ids = [p.id for p in projects]
            if project_ids:
                scenarios = session.scalars(select(Scenario).where(Scenario.project_id.in_(project_ids))).all()
                scenario_ids = [s.id for s in scenarios]
                if scenario_ids:
                    session.execute(delete(Simulation).where(Simulation.scenario_id.in_(scenario_ids)))
                    session.execute(delete(Scenario).where(Scenario.id.in_(scenario_ids)))
                session.execute(delete(Project).where(Project.id.in_(project_ids)))

            # Supprimer les orgs
            session.execute(delete(Organization).where(Organization.id.in_(org_ids_to_delete)))

        # 2. Identifier les utilisateurs fictifs
        all_users = session.scalars(select(User)).all()
        users_to_delete = []
        for u in all_users:
            email = u.email.strip().lower()
            if email in PRESERVED_EMAILS:
                continue
            if "kellouche" in email:
                continue
            # Critères d'utilisateurs générés
            if any(email.startswith(prefix) for prefix in [
                "directeur_", "director_", "operator_", "superadmin_", "client_",
                "admin_1", "fill_", "dec@test", "pro@test", "ent@test", "test@"
            ]) or "ade.dz" in email or "regie.dz" in email or "hydropilot.internal" in email or "test.local" in email:
                users_to_delete.append(u)

        user_ids_to_delete = [u.id for u in users_to_delete]
        print(f"Utilisateurs identifiés pour suppression : {len(user_ids_to_delete)}")

        if user_ids_to_delete:
            session.execute(delete(Membership).where(Membership.user_id.in_(user_ids_to_delete)))
            session.execute(delete(AuditLog).where(AuditLog.user_id.in_(user_ids_to_delete)))
            session.execute(delete(User).where(User.id.in_(user_ids_to_delete)))

        session.commit()
        print("=== Purge terminée avec succès ! ===")

        # Afficher l'état final propre
        final_orgs = session.scalars(select(Organization)).all()
        final_users = session.scalars(select(User)).all()
        print(f"\nÉtat final de la base de données :")
        print(f"Organisations restantes ({len(final_orgs)}) :")
        for o in final_orgs:
            print(f"  * {o.name} (Plan: {o.billing_plan})")
        print(f"Utilisateurs restants ({len(final_users)}) :")
        for u in final_users:
            print(f"  * {u.email} ({u.full_name}, SuperAdmin={u.is_superadmin})")

if __name__ == "__main__":
    purge_test_data()

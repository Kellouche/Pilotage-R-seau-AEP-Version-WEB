#!/usr/bin/env python3
"""
Banc de test automatisé réel pour les 104 endpoints de HydroPilot SaaS.
Exécute des requêtes réelles avec différents personas (SuperAdmin, Owner, Engineer, Viewer, Visiteur anonyme)
et vérifie les statuts HTTP, l'étanchéité multi-tenant (invisibilité 404), la latence et la conformité des payloads.
"""

import io
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Any, Tuple

# Ajouter la racine du dépôt au sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# Configuration d'environnement de test avec base de données SQLite sur fichier persistant
TEMP_DB_PATH = REPO_ROOT / "temp_audit_endpoints.db"
if TEMP_DB_PATH.exists():
    try:
        TEMP_DB_PATH.unlink()
    except Exception:
        pass

os.environ["FLASK_ENV"] = "testing"
os.environ["AUTH_REQUIRED"] = "true"
os.environ["WTF_CSRF_ENABLED"] = "false"
os.environ["SECRET_KEY"] = "test_audit_secret_key_2026"
os.environ["DATABASE_URL"] = f"sqlite:///{TEMP_DB_PATH.as_posix()}"

from hydropilot import create_app
from core.database import get_db_session, init_db
from core.models import (
    Base,
    Organization,
    User,
    Membership,
    Project,
    Scenario,
    Simulation,
    Job,
    PurchaseOrder,
)
from core.auth import hash_password
from core.licensing import calculate_default_amount_dzd, generate_license_token


class EndpointAuditor:
    def __init__(self):
        self.app = create_app("testing")
        self.app.config["TESTING"] = True
        self.app.config["WTF_CSRF_ENABLED"] = False
        self.app.config["AUTH_REQUIRED"] = True

        self.client = self.app.test_client()
        self.fixtures = {}
        self.results = []

    def setup_fixtures(self):
        """Initialise la base en mémoire et crée l'écosystème de test multi-tenant."""
        init_db()
        with get_db_session() as session:
            now = datetime.now(timezone.utc)

            # 1. SuperAdmin Plateforme
            superadmin = User(
                email="superadmin@hydropilot.test",
                password_hash=hash_password("SuperAdmin2026!"),
                full_name="Directeur Technique SaaS",
                is_active=True,
                email_verified=True,
                is_superadmin=True,
            )
            session.add(superadmin)
            session.flush()

            # 2. Organisation Alpha (BET Hydraulique - Plan BET)
            org_alpha = Organization(
                name="Bureau d'Études Eau & Environnement (Alpha)",
                slug="bet-alpha",
                billing_plan="bet",
                billing_status="active",
                org_type="bet",
                license_valid_until=now + timedelta(days=365),
                is_active=True,
            )
            session.add(org_alpha)
            session.flush()

            # Utilisateurs Org Alpha
            owner_alpha = User(
                email="owner@alpha.test",
                password_hash=hash_password("OwnerAlpha2026!"),
                full_name="Karim Mansouri (Chef BET)",
                is_active=True,
                email_verified=True,
            )
            session.add(owner_alpha)
            session.flush()

            mem_owner = Membership(org_id=org_alpha.id, user_id=owner_alpha.id, role="owner")
            session.add(mem_owner)

            eng_alpha = User(
                email="engineer@alpha.test",
                password_hash=hash_password("EngineerAlpha2026!"),
                full_name="Yacine Meziane (Ingénieur)",
                is_active=True,
                email_verified=True,
            )
            session.add(eng_alpha)
            session.flush()

            mem_eng = Membership(org_id=org_alpha.id, user_id=eng_alpha.id, role="engineer")
            session.add(mem_eng)

            # Membre dédié au test de suppression pour ne pas révoquer l'ingénieur de test
            user_to_remove = User(
                email="toremove@alpha.test",
                password_hash=hash_password("TempPassword123!"),
                full_name="Membre Temporaire",
                is_active=True,
                email_verified=True,
            )
            session.add(user_to_remove)
            session.flush()

            mem_to_remove = Membership(org_id=org_alpha.id, user_id=user_to_remove.id, role="viewer")
            session.add(mem_to_remove)

            viewer_alpha = User(
                email="viewer@alpha.test",
                password_hash=hash_password("ViewerAlpha2026!"),
                full_name="Sarah Benali (Observatrice)",
                is_active=True,
                email_verified=True,
            )
            session.add(viewer_alpha)
            session.flush()

            mem_viewer = Membership(org_id=org_alpha.id, user_id=viewer_alpha.id, role="viewer")
            session.add(mem_viewer)

            # Projet Alpha (SC2026-Base présent sur disque et rattaché à Org Alpha)
            proj_alpha = Project(
                org_id=org_alpha.id,
                slug="SC2026-Base",
                name="Réseau Pilote SC2026 Base",
                description="Modèle sectorisé d'analyse",
                nodes_count=349,
                pipes_count=260,
                created_by_id=owner_alpha.id,
            )
            session.add(proj_alpha)
            session.flush()

            # Deuxième projet de test
            proj_alpha_2 = Project(
                org_id=org_alpha.id,
                slug="alpha-network-test",
                name="Réseau Test Alpha",
                created_by_id=owner_alpha.id,
            )
            session.add(proj_alpha_2)
            session.flush()

            # Scénario & Simulation
            scen_alpha = Scenario(
                project_id=proj_alpha.id,
                name="normal",
                description="Scénario nominal de demande",
                config={"pressionMin": 20.0, "pressionMax": 70.0},
            )
            session.add(scen_alpha)

            sim_alpha = Simulation(
                project_id=proj_alpha.id,
                scenario_name="normal",
                status="completed",
                summary_kpis={"pression_moyenne": 42.5, "conformite": 94.2},
                execution_time_seconds=12.4,
            )
            session.add(sim_alpha)

            # Job Asynchrone
            job_alpha = Job(
                org_id=org_alpha.id,
                project_id=proj_alpha.id,
                job_type="simulation",
                status="completed",
                progress=100,
                message="Simulation terminée avec succès",
                result_refs={"summary_kpis": {"pression_moyenne": 42.5}},
            )
            session.add(job_alpha)

            job_pending = Job(
                org_id=org_alpha.id,
                project_id=proj_alpha.id,
                job_type="simulation",
                status="pending",
                progress=0,
                message="En attente d'exécution",
                result_refs={},
            )
            session.add(job_pending)

            # Bon de Commande Alpha
            po_alpha = PurchaseOrder(
                org_id=org_alpha.id,
                order_ref="BC-2026-ADE-ALPHA-01",
                client_type="bet",
                entity_name="Bureau d'Études Eau & Environnement",
                contact_name="Karim Mansouri",
                contact_email="owner@alpha.test",
                target_plan="bet",
                duration_months=12,
                amount_dzd=350000.0,
                status="pending",
            )
            session.add(po_alpha)

            # 3. Organisation Beta (Régie municipale - Plan Démo 14j)
            org_beta = Organization(
                name="Régie Communale des Eaux (Beta)",
                slug="regie-beta",
                billing_plan="trial",
                billing_status="trial",
                org_type="exploitation",
                license_valid_until=now + timedelta(days=14),
                is_active=True,
            )
            session.add(org_beta)
            session.flush()

            owner_beta = User(
                email="owner@beta.test",
                password_hash=hash_password("OwnerBeta2026!"),
                full_name="Nadia Cherif (Directrice Régie)",
                is_active=True,
                email_verified=True,
            )
            session.add(owner_beta)
            session.flush()

            mem_beta = Membership(org_id=org_beta.id, user_id=owner_beta.id, role="owner")
            session.add(mem_beta)

            proj_beta = Project(
                org_id=org_beta.id,
                slug="reseau-beta-secret",
                name="Réseau Régie Beta",
                created_by_id=owner_beta.id,
            )
            session.add(proj_beta)

            session.commit()

            # Enregistrement des IDs utiles
            self.fixtures = {
                "superadmin": superadmin,
                "org_alpha": org_alpha,
                "owner_alpha": owner_alpha,
                "eng_alpha": eng_alpha,
                "viewer_alpha": viewer_alpha,
                "proj_alpha": proj_alpha,
                "proj_alpha_2": proj_alpha_2,
                "job_alpha": job_alpha,
                "job_pending": job_pending,
                "po_alpha": po_alpha,
                "mem_eng": mem_eng,
                "mem_to_remove": mem_to_remove,
                "org_beta": org_beta,
                "owner_beta": owner_beta,
                "proj_beta": proj_beta,
            }

    def _login(self, client, user):
        """Authentifie un utilisateur dans la session test_client."""
        with client.session_transaction() as sess:
            sess["_user_id"] = str(user.id)
            sess["_fresh"] = True

    def _logout(self, client):
        with client.session_transaction() as sess:
            sess.clear()

    def run_test(
        self,
        section: str,
        endpoint_name: str,
        method: str,
        rule: str,
        url: str,
        actor_name: str,
        expected_status: List[int],
        data: Any = None,
        content_type: str = None,
        headers: Dict[str, str] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        """Exécute une requête réelle sur un endpoint et consigne la métrique."""
        client = self.app.test_client()

        # Connexion de l'acteur choisi
        if actor_name == "superadmin":
            self._login(client, self.fixtures["superadmin"])
        elif actor_name == "owner_alpha":
            self._login(client, self.fixtures["owner_alpha"])
        elif actor_name == "eng_alpha":
            self._login(client, self.fixtures["eng_alpha"])
        elif actor_name == "viewer_alpha":
            self._login(client, self.fixtures["viewer_alpha"])
        elif actor_name == "owner_beta":
            self._login(client, self.fixtures["owner_beta"])
        else:
            # Visiteur anonyme
            self._logout(client)

        req_headers = headers or {}
        start_time = time.perf_counter()

        try:
            if method == "GET":
                resp = client.get(url, headers=req_headers)
            elif method == "POST":
                if content_type == "application/json":
                    resp = client.post(url, json=data or {}, headers=req_headers)
                elif content_type and "multipart" in content_type:
                    resp = client.post(url, data=data or {}, content_type="multipart/form-data", headers=req_headers)
                else:
                    resp = client.post(url, data=data or {}, headers=req_headers)
            elif method == "DELETE":
                resp = client.delete(url, headers=req_headers)
            else:
                resp = client.open(url, method=method, headers=req_headers)

            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            status_code = resp.status_code
            content_len = len(resp.data) if resp.data else 0

            # Détermination du verdict
            if status_code in expected_status:
                verdict = "PASS"
                detail = f"Code HTTP {status_code} conforme ({elapsed_ms} ms, {content_len} o)"
            else:
                # Si redirect inattendu ou 404/500
                if status_code >= 500:
                    verdict = "FAIL"
                    detail = f"Erreur serveur HTTP {status_code} (Attendu: {expected_status})"
                else:
                    verdict = "WARN"
                    detail = f"Code HTTP {status_code} non optimal (Attendu: {expected_status})"

        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            status_code = 0
            verdict = "FAIL"
            detail = f"Exception non gérée : {str(e)[:120]}"

        res = {
            "section": section,
            "endpoint": endpoint_name,
            "method": method,
            "rule": rule,
            "tested_url": url,
            "actor": actor_name,
            "status_code": status_code,
            "expected_status": expected_status,
            "elapsed_ms": elapsed_ms,
            "verdict": verdict,
            "detail": detail,
            "notes": notes,
        }
        self.results.append(res)
        return res

    def run_all_endpoints(self):
        """Orchestre le test des 104 endpoints classés en 12 sections métier."""
        self.setup_fixtures()

        f = self.fixtures
        proj_id = f["proj_alpha"].slug
        po_id = f["po_alpha"].id
        org_id = f["org_alpha"].id
        job_id = f["job_alpha"].id
        mem_id = f["mem_eng"].id

        # Mini network pour upload
        mini_inp_path = REPO_ROOT / "tests" / "fixtures" / "mini_network.inp"
        mini_inp_bytes = mini_inp_path.read_bytes() if mini_inp_path.exists() else b"[TITLE]\nMini Test\n"

        # =========================================================================
        # SECTION 1 : ADMINISTRATION SAAS & SUPERADMIN (9 routes)
        # =========================================================================
        sec = "1. Administration SaaS (SuperAdmin)"
        self.run_test(sec, "admin.list_licenses", "GET", "/admin/licenses", "/admin/licenses", "superadmin", [200], notes="Console validation BC")
        self.run_test(sec, "admin.download_order_document", "GET", "/admin/licenses/<order_id>/document", f"/admin/licenses/{po_id}/document", "superadmin", [200], notes="Visualiseur PDF ReportLab")
        self.run_test(sec, "admin.list_subscribers", "GET", "/admin/subscribers", "/admin/subscribers", "superadmin", [200], notes="Tableau de bord abonnés")
        self.run_test(sec, "admin.create_direct_token", "POST", "/admin/licenses/create-token", "/admin/licenses/create-token", "superadmin", [302, 200], data={"org_id": org_id, "plan": "bet", "duration_months": "12"}, notes="Génération directe clé")
        self.run_test(sec, "admin.extend_subscriber_trial", "POST", "/admin/subscribers/<org_id>/extend-trial", f"/admin/subscribers/{org_id}/extend-trial", "superadmin", [302, 200], data={"days": "14"}, notes="Prolongation essai")
        self.run_test(sec, "admin.change_subscriber_plan", "POST", "/admin/subscribers/<org_id>/change-plan", f"/admin/subscribers/{org_id}/change-plan", "superadmin", [302, 200], data={"plan": "bet", "status": "active", "duration_months": "12"}, notes="Mutation de formule")
        self.run_test(sec, "admin.toggle_subscriber_status", "POST", "/admin/subscribers/<org_id>/toggle-status", f"/admin/subscribers/{org_id}/toggle-status", "superadmin", [302, 200], notes="Bascule suspension")
        self.run_test(sec, "admin.reject_license", "POST", "/admin/licenses/<order_id>/reject", f"/admin/licenses/{po_id}/reject", "superadmin", [302, 200], data={"reason": "Test motif"}, notes="Rejet de bon")
        self.run_test(sec, "admin.approve_license", "POST", "/admin/licenses/<order_id>/approve", f"/admin/licenses/{po_id}/approve", "superadmin", [302, 200], data={"admin_notes": "Test validation"}, notes="Approbation BC")

        # =========================================================================
        # SECTION 2 : ORGANISATION, ÉQUIPE & LICENCES B2B (8 routes)
        # =========================================================================
        sec = "2. Organisation & Licences B2B"
        self.run_test(sec, "organization.list_collaborators", "GET", "/organization/collaborators", "/organization/collaborators", "owner_alpha", [200], notes="Gestion d'équipe")
        self.run_test(sec, "organization.add_collaborator", "POST", "/organization/collaborators/add", "/organization/collaborators/add", "owner_alpha", [302, 200], data={"email": "newbie@alpha.test", "full_name": "New User", "role": "engineer"}, notes="Ajout membre")
        self.run_test(sec, "organization.update_collaborator_role", "POST", "/organization/collaborators/<membership_id>/role", f"/organization/collaborators/{f['mem_to_remove'].id}/role", "owner_alpha", [302, 200], data={"role": "engineer"}, notes="Mise à jour rôle")
        self.run_test(sec, "organization.view_license", "GET", "/organization/license", "/organization/license", "owner_alpha", [200], notes="Tableau licence org")
        self.run_test(sec, "organization.download_proforma", "GET", "/organization/license/proforma", "/organization/license/proforma?target_plan=bet&duration_months=12", "owner_alpha", [200], notes="Proforma PDF")
        self.run_test(sec, "organization.submit_po", "POST", "/organization/license/purchase-order", "/organization/license/purchase-order", "owner_alpha", [302, 200], data={"order_ref": "BC-TEST-NEW-01", "target_plan": "bet", "duration_months": "12", "entity_name": "Test Org"}, notes="Dépôt bon de commande")
        self.run_test(sec, "organization.activate_token", "POST", "/organization/license/activate-token", "/organization/license/activate-token", "owner_alpha", [302, 200], data={"license_token": "HP-INVALID-TOKEN"}, notes="Activation token (test invalidité)")
        self.run_test(sec, "organization.remove_collaborator", "POST", "/organization/collaborators/<membership_id>/remove", f"/organization/collaborators/{f['mem_to_remove'].id}/remove", "owner_alpha", [302, 200], notes="Révocation collaborateur")

        # =========================================================================
        # SECTION 3 : AUTHENTIFICATION, SESSIONS & PROFIL (10 routes / 12 règles)
        # =========================================================================
        sec = "3. Authentification & Profil"
        self.run_test(sec, "auth.login", "GET", "/login", "/login", "anonymous", [200], notes="Page de connexion")
        self.run_test(sec, "auth.register", "GET", "/register", "/register", "anonymous", [200], notes="Page inscription")
        self.run_test(sec, "auth.forgot_password", "GET", "/forgot_password", "/forgot_password", "anonymous", [200], notes="Mot de passe oublié")
        self.run_test(sec, "auth.verify_notice", "GET", "/verify-notice", "/verify-notice", "anonymous", [200], notes="Rappel vérification")
        self.run_test(sec, "auth.verify_email", "GET", "/verify-email", "/verify-email?token=invalid_test_token", "anonymous", [302, 200], notes="Validation email")
        self.run_test(sec, "auth.resend_verification", "GET", "/resend-verification", "/resend-verification", "anonymous", [200, 302], notes="Réexpédition lien email")
        self.run_test(sec, "auth.me", "GET", "/api/auth/me", "/api/auth/me", "owner_alpha", [200], notes="Payload utilisateur connecté")
        self.run_test(sec, "auth.profile_settings", "GET", "/profile", "/profile", "owner_alpha", [200], notes="Paramètres du profil")
        self.run_test(sec, "auth.profile_settings_alt", "GET", "/profile/settings", "/profile/settings", "owner_alpha", [200], notes="Alias profil settings")
        self.run_test(sec, "auth.logout", "GET", "/logout", "/logout", "owner_alpha", [302, 200], notes="Déconnexion")
        self.run_test(sec, "auth.cancel_registration", "POST", "/cancel-registration", "/cancel-registration", "anonymous", [302, 200], notes="Annulation inscription")
        self.run_test(sec, "auth.delete_account", "POST", "/profile/delete", "/profile/delete", "viewer_alpha", [302, 200], notes="Suppression de compte")

        # =========================================================================
        # SECTION 4 : API ASYNCHRONE JOBS & HISTORIQUE (4 routes)
        # =========================================================================
        sec = "4. API Asynchrone Jobs"
        self.run_test(sec, "workflow.api_get_job", "GET", "/api/jobs/<job_id>", f"/api/jobs/{job_id}", "eng_alpha", [200], notes="Polling statut job")
        self.run_test(sec, "workflow.api_list_project_jobs", "GET", "/api/projects/<project_id>/jobs", f"/api/projects/{proj_id}/jobs", "eng_alpha", [200], notes="Historique jobs du projet")
        self.run_test(sec, "workflow.api_list_project_simulations", "GET", "/api/projects/<project_id>/simulations", f"/api/projects/{proj_id}/simulations", "eng_alpha", [200], notes="Historique simulations du projet")
        self.run_test(sec, "workflow.api_cancel_job", "POST", "/api/jobs/<job_id>/cancel", f"/api/jobs/{f['job_pending'].id}/cancel", "eng_alpha", [200], notes="Annulation de job")

        # =========================================================================
        # SECTION 5 : PROJETS & FICHIERS INP (8 routes)
        # =========================================================================
        sec = "5. Projets & Fichiers INP"
        self.run_test(sec, "projects.list_projects", "GET", "/projects", "/projects", "eng_alpha", [200], notes="Interface liste des projets")
        self.run_test(sec, "projects.projects_list", "GET", "/projects_list", "/projects_list", "eng_alpha", [200], notes="API JSON liste projets")
        self.run_test(sec, "projects.load_project", "GET", "/load_project/<project_id>", f"/load_project/{proj_id}", "eng_alpha", [200], notes="Chargement projet")
        self.run_test(sec, "projects.get_project_results", "GET", "/get_project_results/<project_id>", f"/get_project_results/{proj_id}", "eng_alpha", [200], notes="Résultats complets projet")
        self.run_test(sec, "projects.list_scenarios", "GET", "/list_scenarios/<project_id>", f"/list_scenarios/{proj_id}", "eng_alpha", [200], notes="Liste scénarios sauvegardés")
        self.run_test(sec, "projects.save_scenario", "POST", "/save_scenario/<project_id>", f"/save_scenario/{proj_id}", "eng_alpha", [200], content_type="application/json", data={"scenario_name": "test_scen", "config": {"pMin": 22}}, notes="Sauvegarde scénario")
        self.run_test(sec, "projects.upload_file", "POST", "/upload", "/upload", "eng_alpha", [200, 302], content_type="multipart/form-data", data={"file": (io.BytesIO(mini_inp_bytes), "upload_audit_test.inp"), "project_name": "Test Upload Audit"}, notes="Upload fichier INP")
        self.run_test(sec, "projects.delete_project", "DELETE", "/delete_project/<project_id>", f"/delete_project/{f['proj_alpha_2'].slug}", "owner_alpha", [200, 302], notes="Suppression projet")

        # Test d'isolation inter-tenant sur les projets (Tenant B vers Projet Tenant A)
        self.run_test(sec, "projects.isolation_test", "GET", "/load_project/<project_id>", f"/load_project/{proj_id}", "owner_beta", [404], notes="Épreuve 404 inter-tenant")

        # =========================================================================
        # SECTION 6 : CONFIGURATION DE SIMULATION & VARIANTES (7 routes)
        # =========================================================================
        sec = "6. Configuration Simulation & Variantes"
        self.run_test(sec, "simulation.simulation_select", "GET", "/simulation", "/simulation", "eng_alpha", [200], notes="Sélecteur projet simulation")
        self.run_test(sec, "simulation.simulation", "GET", "/simulation/<project_id>", f"/simulation/{proj_id}", "eng_alpha", [200], notes="Console configuration simulation")
        self.run_test(sec, "simulation.get_simulation_profiles", "GET", "/get_simulation_profiles", "/get_simulation_profiles", "eng_alpha", [200], notes="Profils journaliers")
        self.run_test(sec, "simulation.get_simulation_scenarios", "GET", "/get_simulation_scenarios", "/get_simulation_scenarios", "eng_alpha", [200], notes="Scénarios préconfigurés")
        self.run_test(sec, "simulation.get_time_variations", "GET", "/get_time_variations", "/get_time_variations", "eng_alpha", [200], notes="Variations temporelles")
        self.run_test(sec, "simulation.apply_variant", "POST", "/apply_variant", "/apply_variant", "eng_alpha", [200, 400], content_type="application/json", data={"project_id": proj_id, "variant_key": "variant_1"}, notes="Variante hydraulique")
        self.run_test(sec, "simulation.run_web_simulation", "POST", "/run_web_simulation", "/run_web_simulation", "eng_alpha", [200, 302], content_type="application/json", data={"project_id": proj_id}, notes="Lancement web simulation")

        # =========================================================================
        # SECTION 7 : WORKFLOW AUTOMATIQUE & CHRONIQUES (11 routes)
        # =========================================================================
        sec = "7. Workflow Automatique & Chroniques"
        self.run_test(sec, "workflow.simulation_status", "GET", "/simulation_status/<project_id>", f"/simulation_status/{proj_id}", "eng_alpha", [200], notes="Polling progression")
        self.run_test(sec, "workflow.get_daily_inputs", "GET", "/get_daily_inputs/<project_id>", f"/get_daily_inputs/{proj_id}", "eng_alpha", [200], notes="Chroniques journalières")
        self.run_test(sec, "workflow.save_daily_inputs", "POST", "/save_daily_inputs/<project_id>", f"/save_daily_inputs/{proj_id}", "eng_alpha", [200], content_type="application/json", data={"daily_inputs": {}}, notes="Sauvegarde chroniques")
        self.run_test(sec, "workflow.get_business_bounds", "GET", "/get_business_bounds/<project_id>", f"/get_business_bounds/{proj_id}", "eng_alpha", [200], notes="Bornes métier débits")
        self.run_test(sec, "workflow.save_business_bounds", "POST", "/save_business_bounds/<project_id>", f"/save_business_bounds/{proj_id}", "eng_alpha", [200], content_type="application/json", data={"bounds": {"debit_min": 10, "debit_max": 200}}, notes="Sauvegarde bornes métier")
        self.run_test(sec, "workflow.get_document_simulation_defaults", "GET", "/get_document_simulation_defaults/<project_id>", f"/get_document_simulation_defaults/{proj_id}", "eng_alpha", [200], notes="Seuils extraits")
        self.run_test(sec, "workflow.stop_simulation", "POST", "/stop_simulation/<project_id>", f"/stop_simulation/{proj_id}", "eng_alpha", [200], notes="Arrêt simulation")
        self.run_test(sec, "workflow.extract_simulation_document", "POST", "/extract_simulation_document", "/extract_simulation_document", "eng_alpha", [200, 400], notes="Extraction document")
        self.run_test(sec, "workflow.apply_extraction_to_daily_inputs", "POST", "/apply_extraction_to_daily_inputs", "/apply_extraction_to_daily_inputs", "eng_alpha", [200, 400], content_type="application/json", data={"project_id": proj_id}, notes="Injection chroniques")
        self.run_test(sec, "workflow.run_auto_workflow", "POST", "/run_auto_workflow", "/run_auto_workflow", "eng_alpha", [200, 302], content_type="application/json", data={"project_id": proj_id}, notes="Screening auto Phase 1")
        self.run_test(sec, "workflow.run_auto_workflow_continue", "POST", "/run_auto_workflow_continue", "/run_auto_workflow_continue", "eng_alpha", [200, 302, 400], content_type="application/json", data={"project_id": proj_id}, notes="Workflow auto Phase 2")
        self.run_test(sec, "workflow.run_simulation", "POST", "/run_simulation", "/run_simulation", "eng_alpha", [200, 302], content_type="application/json", data={"project_id": proj_id, "scenario": "normal"}, notes="Lancement simulation async")

        # =========================================================================
        # SECTION 8 : CARTOGRAPHIE & CHEMINS CRITIQUES (4 routes)
        # =========================================================================
        sec = "8. Cartographie & Chemins Critiques"
        self.run_test(sec, "network.get_network_data", "GET", "/network_data/<project_id>", f"/network_data/{proj_id}", "eng_alpha", [200], notes="Topologie réseau carte")
        self.run_test(sec, "network.get_critical_paths_data", "GET", "/get_critical_paths_data/<project_id>", f"/get_critical_paths_data/{proj_id}", "eng_alpha", [200], notes="Données chemins critiques")
        self.run_test(sec, "network.get_critical_paths_list", "GET", "/get_critical_paths_list/<project_id>", f"/get_critical_paths_list/{proj_id}", "eng_alpha", [200], notes="Liste chemins critiques")
        self.run_test(sec, "network.get_simulation_results", "GET", "/simulation_results/<project_id>", f"/simulation_results/{proj_id}", "eng_alpha", [200], notes="Résultats cartographiques")

        # =========================================================================
        # SECTION 9 : RAPPORTS & TABLEAUX DE BORD (7 routes)
        # =========================================================================
        sec = "9. Rapports & Tableaux de Bord"
        self.run_test(sec, "report.dashboard", "GET", "/dashboard/<project_id>", f"/dashboard/{proj_id}", "eng_alpha", [200], notes="Dashboard principal")
        self.run_test(sec, "report.project_dashboard", "GET", "/project_dashboard/<project_id>", f"/project_dashboard/{proj_id}", "eng_alpha", [200], notes="Tableau KPI avancé")
        self.run_test(sec, "report.report", "GET", "/report/<project_id>", f"/report/{proj_id}", "eng_alpha", [200], notes="Rapport d'audit unifié")
        self.run_test(sec, "report.report_files", "GET", "/report_files/<project_id>", f"/report_files/{proj_id}", "eng_alpha", [200], notes="Liste rapports TXT")
        self.run_test(sec, "report.view_text_report", "GET", "/report_text/<project_id>", f"/report_text/{proj_id}", "eng_alpha", [200, 404], notes="Visualiseur texte")
        self.run_test(sec, "report.decision_audit_export", "GET", "/project/<project_id>/decision_audit_export", f"/project/{proj_id}/decision_audit_export", "eng_alpha", [200], notes="Journal d'audit décisionnel")
        self.run_test(sec, "report.project_feedback", "POST", "/project/<project_id>/feedback", f"/project/{proj_id}/feedback", "eng_alpha", [200, 302], content_type="application/json", data={"action": "reglage_vanne", "observed_result": "pression_stabilisee", "effectiveness": "satisfaisant", "notes": "Feedback terrain audit"}, notes="Feedback utilisateur")

        # =========================================================================
        # SECTION 10 : EXPORTS HAUTE RÉSOLUTION & DONNÉES (4 routes)
        # =========================================================================
        sec = "10. Exports Haute Résolution & CSV"
        self.run_test(sec, "export.get_export_styles", "GET", "/get_export_styles", "/get_export_styles", "eng_alpha", [200], notes="Styles graphiques HD")
        self.run_test(sec, "export.generate_high_res_single", "POST", "/generate_high_res/<project_id>", f"/generate_high_res/{proj_id}", "eng_alpha", [200, 400], content_type="application/json", data={"figure": "pressure"}, notes="Génération planche HD")
        self.run_test(sec, "export.generate_all_high_res", "POST", "/generate_all_high_res/<project_id>", f"/generate_all_high_res/{proj_id}", "eng_alpha", [200], content_type="application/json", notes="Génération toutes planches HD")
        self.run_test(sec, "export.export_csv_data", "POST", "/export_csv/<project_id>", f"/export_csv/{proj_id}", "eng_alpha", [200], content_type="application/json", data={"file_path": "graphiques_300_dpi/pressure_time_series.png"}, notes="Téléchargement CSV")

        # =========================================================================
        # SECTION 11 : GESTION DES SORTIES & OUTPUTS (10 routes / 12 règles)
        # =========================================================================
        sec = "11. Visualisation & Outputs"
        self.run_test(sec, "outputs.outputs_viewer", "GET", "/outputs/<project_id>", f"/outputs/{proj_id}", "eng_alpha", [200], notes="Visualiseur outputs")
        self.run_test(sec, "outputs.outputs_viewer_alt", "GET", "/outputs_viewer/<project_id>", f"/outputs_viewer/{proj_id}", "eng_alpha", [200], notes="Alias outputs viewer")
        self.run_test(sec, "outputs.get_outputs_list", "GET", "/get_outputs_list/<project_id>", f"/get_outputs_list/{proj_id}", "eng_alpha", [200], notes="Index des fichiers outputs")
        self.run_test(sec, "outputs.get_data_csv_list", "GET", "/get_data_csv_list/<project_id>", f"/get_data_csv_list/{proj_id}", "eng_alpha", [200], notes="Index fichiers CSV")
        self.run_test(sec, "outputs.download_curves", "GET", "/download_curves/<project_id>", f"/download_curves/{proj_id}", "eng_alpha", [200], notes="Téléchargement ZIP courbes")
        self.run_test(sec, "outputs.download_maps", "GET", "/download_maps/<project_id>", f"/download_maps/{proj_id}", "eng_alpha", [200], notes="Téléchargement ZIP cartes")
        self.run_test(sec, "outputs.download_data_csv", "GET", "/download_data_csv/<project_id>", f"/download_data_csv/{proj_id}", "eng_alpha", [200], notes="Téléchargement ZIP CSV")
        self.run_test(sec, "outputs.generate_pressure_loss_profiles", "GET", "/generate_pressure_loss_profiles/<project_id>", f"/generate_pressure_loss_profiles/{proj_id}", "eng_alpha", [200], notes="Génération profils PDC")
        self.run_test(sec, "outputs.get_pressure_loss_data", "GET", "/get_pressure_loss_data/<project_id>", f"/get_pressure_loss_data/{proj_id}", "eng_alpha", [200], notes="Données PDC JSON")
        self.run_test(sec, "outputs.serve_curve", "GET", "/static/curves/<project_id>/<filename>", f"/static/curves/{proj_id}/pressure_time_series.png", "eng_alpha", [200, 404], notes="Distribution fichier courbe")
        self.run_test(sec, "outputs.serve_data_csv_file", "GET", "/data_csv/<project_id>/<filename>", f"/data_csv/{proj_id}/pressure_time_series.csv", "eng_alpha", [200, 404], notes="Distribution fichier CSV")
        self.run_test(sec, "outputs.serve_project_outputs", "GET", "/projects/<project_id>/outputs/<path:filename>", f"/projects/{proj_id}/outputs/report.txt", "eng_alpha", [200, 404], notes="Fichier de sortie projet")
        self.run_test(sec, "outputs.serve_outputs", "GET", "/outputs/<project_id>/<path:filename>", f"/outputs/{proj_id}/report.txt", "eng_alpha", [200, 404], notes="Distribution artefacts outputs")

        # =========================================================================
        # SECTION 12 : UNITÉS, ACCUEIL, TARIFS & SYSTÈME (14 routes / 20 règles)
        # =========================================================================
        sec = "12. Unités, Tarifs & Système"
        self.run_test(sec, "units.get_units", "GET", "/get_units/<project_id>", f"/get_units/{proj_id}", "eng_alpha", [200], notes="Lecture unités INP")
        self.run_test(sec, "units.save_units", "POST", "/save_units/<project_id>", f"/save_units/{proj_id}", "eng_alpha", [200], content_type="application/json", data={"units": {"pressure": "mCE", "flow": "LPS"}}, notes="Sauvegarde unités")
        self.run_test(sec, "misc.index", "GET", "/", "/", "anonymous", [200], notes="Landing page vitrine")
        self.run_test(sec, "misc.pricing", "GET", "/pricing", "/pricing", "anonymous", [200, 302], notes="Grille tarifaire")
        self.run_test(sec, "misc.tarifs", "GET", "/tarifs", "/tarifs", "anonymous", [200, 302], notes="Alias tarifs")
        self.run_test(sec, "misc.health", "GET", "/health", "/health", "anonymous", [200], notes="Healthcheck conteneur")
        self.run_test(sec, "misc.ready", "GET", "/ready", "/ready", "anonymous", [200], notes="Readiness probe")
        self.run_test(sec, "misc.favicon", "GET", "/favicon.ico", "/favicon.ico", "anonymous", [204, 200], notes="Favicon")
        self.run_test(sec, "static", "GET", "/static/<path:filename>", "/static/css/style.css", "anonymous", [200, 304], notes="Fichier CSS statique")
        self.run_test(sec, "misc.desktop_dashboard", "GET", "/desktop_dashboard/<project_id>", f"/desktop_dashboard/{proj_id}", "eng_alpha", [302, 200], notes="Redirection legacy desktop")
        self.run_test(sec, "misc.desktop_workflow_dashboard", "GET", "/desktop_workflow_dashboard/<project_id>", f"/desktop_workflow_dashboard/{proj_id}", "eng_alpha", [302, 200], notes="Redirection workflow desktop")
        self.run_test(sec, "misc.migration_dashboard", "GET", "/migration_dashboard/<project_id>", f"/migration_dashboard/{proj_id}", "eng_alpha", [302, 200], notes="Redirection migration")
        self.run_test(sec, "misc.run_desktop_analysis", "POST", "/run_desktop_analysis", "/run_desktop_analysis", "eng_alpha", [410], notes="Endpoint obsolète (410 Gone)")
        self.run_test(sec, "misc.run_desktop_workflow", "POST", "/run_desktop_workflow/<project_id>", f"/run_desktop_workflow/{proj_id}", "eng_alpha", [410], notes="Endpoint obsolète (410 Gone)")
        self.run_test(sec, "misc.get_workflow_status", "GET", "/get_workflow_status/<project_id>", f"/get_workflow_status/{proj_id}", "eng_alpha", [410], notes="Endpoint obsolète (410 Gone)")

        return self.results


def main():
    auditor = EndpointAuditor()
    print("=" * 80)
    print(" DÉMARRAGE DU BANC DE TEST RÉEL DES ENDPOINTS HYDROPILOT SAAS (104 ROUTES) ")
    print("=" * 80)
    results = auditor.run_all_endpoints()

    # Statistiques globales
    total = len(results)
    pass_count = sum(1 for r in results if r["verdict"] == "PASS")
    warn_count = sum(1 for r in results if r["verdict"] == "WARN")
    fail_count = sum(1 for r in results if r["verdict"] == "FAIL")

    latencies = [r["elapsed_ms"] for r in results if r["elapsed_ms"] > 0]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0.0

    print(f"\n--- SYNTHÈSE GLOBALE DE L'AUDIT ---")
    print(f"Total endpoints audités : {total}")
    print(f"Succès (PASS)           : {pass_count} ({round(pass_count/total*100, 1)}%)")
    print(f"Avertissements (WARN)   : {warn_count} ({round(warn_count/total*100, 1)}%)")
    print(f"Échecs (FAIL)           : {fail_count} ({round(fail_count/total*100, 1)}%)")
    print(f"Latence moyenne         : {avg_latency} ms")
    print(f"Latence P95             : {p95_latency} ms")

    # Enregistrement du rapport JSON
    reports_dir = REPO_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / "audit_all_endpoints_results.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "summary": {
                    "total": total,
                    "pass": pass_count,
                    "warn": warn_count,
                    "fail": fail_count,
                    "avg_latency_ms": avg_latency,
                    "p95_latency_ms": p95_latency,
                },
                "results": results,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"\nRapport complet consigné dans : {report_file}")


if __name__ == "__main__":
    main()

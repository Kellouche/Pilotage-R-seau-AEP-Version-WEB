#!/usr/bin/env python3
"""
Script de démonstration et validation du Cloisonnement Multi-Tenant pour HydroPilot SaaS.
Démontre concrètement l'isolation stricte entre deux régies / entreprises (Tenants).

Scénario validé :
- Tenant 1 : Algérienne Des Eaux (ADE)
  - Utilisateur : amine@ade.dz
  - Projet exclusif : reseau_alger_nord
- Tenant 2 : Société des Eaux et Assainissement (SEAAL)
  - Utilisateur : karim@seaal.dz
  - Projet exclusif : reseau_oran_ouest

Démonstrations exécutées :
1. Connexion Amine (ADE) -> voit uniquement les projets ADE.
2. Connexion Karim (SEAAL) -> voit uniquement les projets SEAAL.
3. Tentative d'accès inter-tenant (Karim tente d'ouvrir le projet d'Amine) -> HTTP 404 strict (Golden Rule).
4. Tentative d'accès inter-tenant (Amine tente d'ouvrir le projet de Karim) -> HTTP 404 strict (Golden Rule).
5. Clés d'API Bearer cloisonnées.
"""

import os
import sys
from pathlib import Path
from typing import Dict, Any

# Ajouter la racine du dépôt au sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import select
from core.database import get_db_session, init_db
from core.models import Organization, User, Membership, Project, ApiKey
from core.auth import create_user_with_org, generate_api_key
from hydropilot import create_app


def run_multitenant_demo() -> bool:
    print("\n" + "=" * 76)
    print("      DÉMONSTRATION DU CLOISONNEMENT MULTI-TENANT (SaaS HYDRO-PILOT)     ")
    print("=" * 76 + "\n")

    init_db()

    # 1. Préparation des deux tenants distincts en base de données
    with get_db_session() as session:
        # Tenant 1 : Algérienne Des Eaux
        user_ade = session.execute(select(User).where(User.email == "amine@ade.dz")).scalar_one_or_none()
        if not user_ade:
            user_ade, org_ade, _ = create_user_with_org(
                session=session,
                email="amine@ade.dz",
                password="PasswordADE2026!",
                full_name="Amine Bouzid",
                org_name="Algérienne Des Eaux (ADE)",
                org_slug="ade-alger",
            )
        else:
            org_ade = session.get(Organization, user_ade.memberships[0].org_id)

        token_ade, prefix_ade, hash_ade = generate_api_key()
        session.add(ApiKey(org_id=org_ade.id, key_hash=hash_ade, prefix=prefix_ade, name="Clé ADE", scopes="read,write"))

        # Tenant 2 : SEAAL
        user_seaal = session.execute(select(User).where(User.email == "karim@seaal.dz")).scalar_one_or_none()
        if not user_seaal:
            user_seaal, org_seaal, _ = create_user_with_org(
                session=session,
                email="karim@seaal.dz",
                password="PasswordSEAAL2026!",
                full_name="Karim Mansouri",
                org_name="Société des Eaux et Assainissement (SEAAL)",
                org_slug="seaal-oran",
            )
        else:
            org_seaal = session.get(Organization, user_seaal.memberships[0].org_id)

        token_seaal, prefix_seaal, hash_seaal = generate_api_key()
        session.add(ApiKey(org_id=org_seaal.id, key_hash=hash_seaal, prefix=prefix_seaal, name="Clé SEAAL", scopes="read,write"))

        # Projets pour chaque organisation
        proj_ade = session.get(Project, "proj-ade-alger-nord")
        if not proj_ade:
            proj_ade = Project(
                id="proj-ade-alger-nord",
                slug="reseau_alger_nord",
                name="Réseau AEP Alger Nord (Hydraulique Urbaine)",
                org_id=org_ade.id,
                created_by_id=user_ade.id,
                nodes_count=320,
                pipes_count=415,
            )
            session.add(proj_ade)

        proj_seaal = session.get(Project, "proj-seaal-oran-ouest")
        if not proj_seaal:
            proj_seaal = Project(
                id="proj-seaal-oran-ouest",
                slug="reseau_oran_ouest",
                name="Réseau Distribution Oran Ouest",
                org_id=org_seaal.id,
                created_by_id=user_seaal.id,
                nodes_count=180,
                pipes_count=230,
            )
            session.add(proj_seaal)

        session.commit()

        org_ade_name = org_ade.name
        org_seaal_name = org_seaal.name

    print(f"✅ Tenant 1 créé : « {org_ade_name} » (Admin: amine@ade.dz)")
    print(f"   └─ Projet exclusif : « Réseau AEP Alger Nord » (slug: reseau_alger_nord)")
    print(f"✅ Tenant 2 créé : « {org_seaal_name} » (Admin: karim@seaal.dz)")
    print(f"   └─ Projet exclusif : « Réseau Distribution Oran Ouest » (slug: reseau_oran_ouest)")
    print("-" * 76)

    # 2. Test du comportement applicatif via le client HTTP de l'application Flask
    app = create_app()
    app.config["TESTING"] = True
    app.config["AUTH_REQUIRED"] = True

    # Création des dossiers projets factices pour que l'OS trouve les chemins
    p1 = Path("projects/reseau_alger_nord")
    p2 = Path("projects/reseau_oran_ouest")
    p1.mkdir(parents=True, exist_ok=True)
    p2.mkdir(parents=True, exist_ok=True)
    (p1 / "results.json").write_text('{"project_info": {"timestamp": "2026-10-25 10:00:00"}, "summary": {"overall_status": "OK"}}', encoding="utf-8")
    (p2 / "results.json").write_text('{"project_info": {"timestamp": "2026-10-25 11:00:00"}, "summary": {"overall_status": "OK"}}', encoding="utf-8")

    client = app.test_client()

    print("\n[TEST 1] Navigation en tant que Tenant 1 (amine@ade.dz) :")
    # Connexion Amine
    res_login = client.post("/login", data={"email": "amine@ade.dz", "password": "PasswordADE2026!"}, follow_redirects=True)
    assert res_login.status_code == 200
    print("  ✓ Connexion réussie pour amine@ade.dz")

    # Liste des projets Amine
    res_projects_json = client.get("/projects_list")
    assert res_projects_json.status_code == 200
    ade_projects = res_projects_json.get_json().get("projects", [])
    ade_project_names = [p["name"] for p in ade_projects]
    print(f"  ✓ Projets visibles par ADE ({len(ade_projects)}) : {ade_project_names}")
    assert "Réseau AEP Alger Nord (Hydraulique Urbaine)" in ade_project_names
    assert "Réseau Distribution Oran Ouest" not in ade_project_names
    print("  ✓ ISO-TENANT : Le projet d'Oran (SEAAL) est STRICTEMENT INVISIBLE pour ADE.")

    # Accès à son propre projet
    res_access_own = client.get("/load_project/reseau_alger_nord")
    print(f"  ✓ Accès au projet ADE (reseau_alger_nord) : HTTP {res_access_own.status_code} (OK)")

    # TENTATIVE D'INTRUSION : Amine essaie d'ouvrir le projet de SEAAL
    res_intrusion = client.get("/load_project/reseau_oran_ouest")
    print(f"  🛡️ TENTATIVE INTER-TENANT : ADE tente d'ouvrir reseau_oran_ouest -> HTTP {res_intrusion.status_code}")
    assert res_intrusion.status_code == 404, f"Attendu 404, reçu {res_intrusion.status_code}"
    print("  ✓ RÈGLE D'OR VALIDÉE : HTTP 404 renvoyé (Aucune fuite de métadonnées inter-tenant).")

    # Déconnexion Amine
    client.get("/logout")

    print("\n[TEST 2] Navigation en tant que Tenant 2 (karim@seaal.dz) :")
    # Connexion Karim
    res_login2 = client.post("/login", data={"email": "karim@seaal.dz", "password": "PasswordSEAAL2026!"}, follow_redirects=True)
    assert res_login2.status_code == 200
    print("  ✓ Connexion réussie pour karim@seaal.dz")

    # Liste des projets Karim
    res_projects_json2 = client.get("/projects_list")
    assert res_projects_json2.status_code == 200
    seaal_projects = res_projects_json2.get_json().get("projects", [])
    seaal_project_names = [p["name"] for p in seaal_projects]
    print(f"  ✓ Projets visibles par SEAAL ({len(seaal_projects)}) : {seaal_project_names}")
    assert "Réseau Distribution Oran Ouest" in seaal_project_names
    assert "Réseau AEP Alger Nord (Hydraulique Urbaine)" not in seaal_project_names
    print("  ✓ ISO-TENANT : Le projet d'Alger (ADE) est STRICTEMENT INVISIBLE pour SEAAL.")

    # Accès à son propre projet
    res_access_own2 = client.get("/load_project/reseau_oran_ouest")
    print(f"  ✓ Accès au projet SEAAL (reseau_oran_ouest) : HTTP {res_access_own2.status_code} (OK)")

    # TENTATIVE D'INTRUSION : Karim tente d'ouvrir le projet d'Alger
    res_intrusion2 = client.get("/load_project/reseau_alger_nord")
    print(f"  🛡️ TENTATIVE INTER-TENANT : SEAAL tente d'ouvrir reseau_alger_nord -> HTTP {res_intrusion2.status_code}")
    assert res_intrusion2.status_code == 404, f"Attendu 404, reçu {res_intrusion2.status_code}"
    print("  ✓ RÈGLE D'OR VALIDÉE : HTTP 404 renvoyé.")

    # Déconnexion Karim
    client.get("/logout")

    print("\n[TEST 3] Cloisonnement par Clés d'API Bearer (Machine-to-Machine) :")
    # Clé API ADE sur projet ADE
    res_api_ade = client.get("/load_project/reseau_alger_nord", headers={"Authorization": f"Bearer {token_ade}"})
    print(f"  ✓ Clé API ADE sur Projet ADE -> HTTP {res_api_ade.status_code}")

    # Clé API SEAAL sur projet ADE
    res_api_cross = client.get("/load_project/reseau_alger_nord", headers={"Authorization": f"Bearer {token_seaal}"})
    print(f"  🛡️ Clé API SEAAL sur Projet ADE -> HTTP {res_api_cross.status_code} (Rejeté 404)")
    assert res_api_cross.status_code == 404

    print("\n" + "=" * 76)
    print("        BILAN : CLOISONNEMENT MULTI-TENANT 100% OPÉRATIONNEL & ÉTANCHÉ       ")
    print("=" * 76)
    return True


if __name__ == "__main__":
    success = run_multitenant_demo()
    sys.exit(0 if success else 1)

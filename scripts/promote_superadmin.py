#!/usr/bin/env python3
"""
Script utilitaire d'administration : Gestion des privilèges SuperAdmin de la plateforme SaaS HydroPilot.
Usage :
    python scripts/promote_superadmin.py <email>
    python scripts/promote_superadmin.py --list
"""

import sys
from pathlib import Path

# Ajouter la racine du projet au PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.database import get_db_session
from core.models import User


def promote_user(email: str, new_password: str = None):
    email = email.strip().lower()
    from core.auth import hash_password

    with get_db_session() as session:
        user = session.query(User).filter(User.email == email).first()
        if not user:
            print(f"[ERREUR] Aucun utilisateur trouvé avec l'email : {email}")
            return False

        user.is_superadmin = True
        if new_password:
            user.password_hash = hash_password(new_password)
            print(f"[SUCCÈS] Mot de passe mis à jour pour '{user.email}'.")

        session.commit()
        print(f"[SUCCÈS] L'utilisateur '{user.email}' (id={user.id}) est configuré comme SuperAdmin de la plateforme !")
        return True


def list_users():
    with get_db_session() as session:
        users = session.query(User).order_by(User.created_at.desc()).all()
        print("\n--- Liste des utilisateurs et statut SuperAdmin ---")
        for u in users:
            status = "SUPERADMIN (Plateforme)" if u.is_superadmin else "Utilisateur standard / Tenant"
            print(f"- {u.email:<35} | {status}")
        print("---------------------------------------------------\n")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("--list", "-l"):
        list_users()
        if len(sys.argv) < 2:
            print("Pour promouvoir un compte en SuperAdmin : python scripts/promote_superadmin.py <votre_email> [mot_de_passe]\n")
    else:
        new_pwd = sys.argv[2] if len(sys.argv) >= 3 else None
        promote_user(sys.argv[1], new_pwd)


"""
Module core.auth : Authentification, hachage Argon2 et gestion des clés API pour HydroPilot SaaS.
Conforme à ADR-0001 (Authentification & Isolation Multi-Tenant).
"""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import date
from typing import Optional, Tuple
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from sqlalchemy import select, delete, update
from sqlalchemy.orm import Session

from core.models import User, Organization, Membership, ApiKey, UsageCounter, Project

logger = logging.getLogger(__name__)

import os
import sys

_is_test = "pytest" in sys.modules or os.environ.get("TESTING") == "true" or os.environ.get("FLASK_ENV") == "testing"

# Hasher Argon2id configuré selon RFC 9106 (profil recommandé, économe et résilient)
_ph = PasswordHasher(
    time_cost=1 if _is_test else 2,
    memory_cost=2048 if _is_test else 19456,  # 2 Mio en test, 19 Mio en production
    parallelism=1,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hache un mot de passe en clair avec Argon2id."""
    if not password:
        raise ValueError("Le mot de passe ne peut pas être vide.")
    return _ph.hash(password)


_EMPREINTE_FACTICE = _ph.hash(secrets.token_urlsafe(16))


def verify_password(password_hash: str, password: str) -> bool:
    """Vérifie un mot de passe en clair contre son empreinte Argon2."""
    if not password_hash or not password:
        return False
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def empreinte_mot_de_passe(password_hash: str) -> str:
    """Empreinte courte du hash : sessions et liens de réinitialisation deviennent caducs dès que le mot de passe change."""
    return hashlib.sha256(str(password_hash or "").encode("utf-8")).hexdigest()[:16]


# Sessions ouvertes avant le 25/12/2026, sans empreinte : admises le temps que leur cookie de 30 jours expire.
SANS_EMPREINTE_JUSQU_AU = date(2027, 1, 31)


def session_valable(empreinte: str, password_hash: str) -> bool:
    """La session a-t-elle été ouverte avec le mot de passe actuel ?"""
    if not empreinte:
        return date.today() <= SANS_EMPREINTE_JUSQU_AU
    return hmac.compare_digest(empreinte, empreinte_mot_de_passe(password_hash))


def needs_rehash(password_hash: str) -> bool:
    """Indique si l'empreinte nécessite une mise à jour selon les paramètres actuels."""
    try:
        return _ph.check_needs_rehash(password_hash)
    except Exception:
        return True


def slugify(text: str) -> str:
    """Génère un slug URL-safe propre à partir d'un texte."""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_-]+', '-', text)
    slug = text.strip('-')
    return slug or f"org-{secrets.token_hex(4)}"


def is_academic_email(email: str) -> bool:
    """
    Vérifie si une adresse e-mail appartient à un domaine académique ou universitaire reconnu.
    Interdit formellement les adresses de messagerie grand public génériques pour l'offre éducation.
    """
    if not email or "@" not in email:
        return False
    domain = email.strip().lower().split("@")[1]

    # Domaines génériques grand public interdits formellement pour l'offre éducation
    generic_domains = (
        "gmail.com", "yahoo.com", "yahoo.fr", "hotmail.com", "hotmail.fr",
        "outlook.com", "outlook.fr", "live.com", "live.fr", "icloud.com",
        "proton.me", "protonmail.com", "yandex.com", "mail.ru", "gmx.com",
        "zoho.com", "aol.com", "free.fr", "orange.fr", "sfr.fr"
    )
    if domain in generic_domains:
        return False

    # Extensions académiques
    academic_extensions = (
        ".edu", ".edu.dz", ".ac.dz", ".univ.dz", ".ac.uk", ".edu.fr",
        ".ac.fr", ".edu.ma", ".edu.tn"
    )
    if any(domain.endswith(ext) for ext in academic_extensions):
        return True

    # Préfixes/Mots-clés universitaires dans le domaine (ex: univ-tlemcen.dz, usthb.dz)
    academic_keywords = (
        "univ-", "univ.", "ens-", "ens.", "esi-", "esi.", "polytech", "usthb", "enp-", "enp.",
        "cerist", "cder", "recherche", "algeria-edu"
    )
    return any(kw in domain for kw in academic_keywords)


def generate_api_key(prefix_label: str = "hp_live") -> Tuple[str, str, str]:
    """
    Génère une clé d'API sécurisée.

    Returns:
        Tuple (full_key, prefix, key_hash) :
        - full_key : clé complète secrète communiquée une seule fois (ex: hp_live_abcdef123...)
        - prefix : les premiers caractères affichables (ex: hp_live_abcd...)
        - key_hash : empreinte SHA-256 stockée en base de données.
    """
    token = secrets.token_urlsafe(32).replace('-', '').replace('_', '')[:32]
    full_key = f"{prefix_label}_{token}"
    prefix = full_key[:16]
    key_hash = hash_api_key(full_key)
    return full_key, prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    """Calcule l'empreinte SHA-256 d'une clé d'API pour stockage ou comparaison."""
    return hashlib.sha256(raw_key.strip().encode('utf-8')).hexdigest()


def create_user_with_org(
    session: Session,
    email: str,
    password: str,
    full_name: str = "",
    org_name: str = "",
    org_slug: Optional[str] = None,
    role: str = "owner",
    billing_plan: str = "decouverte",
    org_type: str = "bet",
    is_active: bool = True,
    email_verified: bool = True,
) -> Tuple[User, Organization, Membership]:
    """
    Crée atomiquement un nouvel utilisateur, son organisation de rattachement et son adhésion (Membership).

    Raises:
        ValueError si l'email existe déjà ou si les arguments sont invalides.
    """
    email_clean = email.strip().lower()
    if not email_clean or "@" not in email_clean:
        raise ValueError("Adresse email invalide.")

    # Vérification d'unicité email
    existing = session.execute(select(User).where(User.email == email_clean)).scalar_one_or_none()
    if existing:
        raise ValueError(f"Un compte existe déjà pour l'adresse {email_clean}.")

    # Nom d'organisation par défaut
    if not org_name:
        org_name = f"Workspace {full_name or email_clean.split('@')[0]}"

    slug_base = slugify(org_slug or org_name)
    slug_candidate = slug_base
    counter = 1
    while session.execute(select(Organization).where(Organization.slug == slug_candidate)).scalar_one_or_none():
        slug_candidate = f"{slug_base}-{counter}"
        counter += 1

    org = Organization(
        name=org_name,
        slug=slug_candidate,
        billing_plan=billing_plan,
        org_type=org_type or "bet",
    )
    session.add(org)
    session.flush()

    pwd_hash = hash_password(password)
    user = User(
        email=email_clean,
        password_hash=pwd_hash,
        full_name=full_name.strip(),
        is_active=is_active,
        email_verified=email_verified,
    )
    session.add(user)
    session.flush()

    membership = Membership(
        org_id=org.id,
        user_id=user.id,
        role=role,
    )
    session.add(membership)
    session.commit()

    logger.info("Utilisateur créé : id=%s email=%s org_id=%s slug=%s role=%s active=%s verified=%s", user.id, user.email, org.id, org.slug, role, is_active, email_verified)
    return user, org, membership


def check_user_credentials(session: Session, email: str, password: str) -> Tuple[Optional[User], str]:
    """
    Vérifie les identifiants d'un utilisateur.
    Retourne (user, status) où status vaut :
    - 'ok' : mot de passe valide et compte actif/vérifié
    - 'unverified' : mot de passe valide mais compte en attente de validation d'email
    - 'inactive' : compte désactivé
    - 'invalid' : e-mail inexistant ou mot de passe incorrect
    """
    email_clean = email.strip().lower()
    user = session.execute(
        select(User).where(User.email == email_clean)
    ).scalar_one_or_none()

    if not user:
        verify_password(_EMPREINTE_FACTICE, password or "-")   # même durée que pour un compte existant
        return None, "invalid"

    if not verify_password(user.password_hash, password):
        logger.warning("Échec d'authentification pour : %s", email_clean)
        return None, "invalid"

    # Vérification d'activation / e-mail
    if not getattr(user, "email_verified", True):
        logger.warning("Connexion refusée : compte en attente d'activation email : %s", email_clean)
        return user, "unverified"
    if not user.is_active:
        logger.warning("Connexion refusée : compte désactivé : %s", email_clean)
        return user, "inactive"

    if needs_rehash(user.password_hash):
        try:
            user.password_hash = hash_password(password)
            session.commit()
            logger.info("Mise à jour automatique de l'empreinte Argon2 pour : %s", email_clean)
        except Exception as e:
            logger.warning("Erreur lors de la mise à jour de l'empreinte Argon2 : %s", e)

    return user, "ok"


def authenticate_user(session: Session, email: str, password: str) -> Optional[User]:
    """
    Authentifie un utilisateur par email et mot de passe.
    Retourne l'objet User si valide et actif, sinon None.
    """
    user, status = check_user_credentials(session, email, password)
    return user if status == "ok" else None


def activate_user_account(session: Session, email: str) -> Optional[User]:
    """Active un utilisateur et valide son adresse email."""
    email_clean = email.strip().lower()
    user = session.execute(
        select(User).where(User.email == email_clean)
    ).scalar_one_or_none()
    if not user:
        return None
    user.email_verified = True
    user.is_active = True
    session.commit()
    logger.info("Compte utilisateur activé avec succès : %s (id=%s)", email_clean, user.id)
    return user


def authenticate_api_key(session: Session, raw_api_key: str) -> Optional[Tuple[ApiKey, Organization]]:
    """
    Authentifie une requête via clé API.
    Retourne le tuple (ApiKey, Organization) si valide, sinon None.
    """
    if not raw_api_key or not raw_api_key.startswith("hp_live_"):
        return None

    key_hash = hash_api_key(raw_api_key)
    api_key = session.execute(
        select(ApiKey).where(ApiKey.key_hash == key_hash)
    ).scalar_one_or_none()

    if not api_key:
        return None

    org = session.get(Organization, api_key.org_id)
    if not org or not org.is_active:
        return None

    return api_key, org


def delete_user_account(session: Session, user_id: str) -> bool:
    """
    Supprime définitivement un compte utilisateur, ses adhésions,
    et le cas échéant son organisation et ses projets s'il est le seul membre : fiches en base, puis,
    une fois la suppression validée, leurs fichiers (stockage des artefacts et dossiers locaux).
    """
    user = session.get(User, user_id)
    if not user:
        return False

    memberships = session.execute(
        select(Membership).where(Membership.user_id == user.id)
    ).scalars().all()
    a_effacer = []   # (organisation, identifiants de ses projets) dont l'utilisateur était le seul membre

    for m in memberships:
        org_id = m.org_id
        other_members = session.execute(
            select(Membership).where(Membership.org_id == org_id, Membership.user_id != user.id)
        ).scalars().all()

        if not other_members:
            org = session.get(Organization, org_id)
            if org:
                a_effacer.append((org_id, session.execute(
                    select(Project.slug).where(Project.org_id == org_id)).scalars().all()))
                session.execute(
                    delete(UsageCounter).where(UsageCounter.org_id == org_id)
                )
                session.delete(org)
        else:
            session.delete(m)

    session.execute(
        update(Project).where(Project.created_by_id == user.id).values(created_by_id=None)
    )

    session.delete(user)
    session.commit()
    if a_effacer:
        from core.donnees_personnelles import effacer_fichiers_organisation
        from core.storage import get_storage
        stockage = get_storage()
        for org_id, slugs in a_effacer:
            effacer_fichiers_organisation(stockage, org_id, slugs)
    logger.info("Compte utilisateur supprimé avec succès : id=%s", user_id)
    return True


def delete_unverified_registration(session: Session, email: str) -> bool:
    """
    Annule et supprime une inscription en attente de validation d'email,
    libérant immédiatement l'adresse email pour un nouvel essai.
    """
    email_clean = email.strip().lower()
    user = session.execute(
        select(User).where(User.email == email_clean)
    ).scalar_one_or_none()

    if not user:
        return False

    if user.email_verified:
        logger.warning("Tentative d'annulation d'inscription sur un compte déjà vérifié : %s", email_clean)
        return False

    return delete_user_account(session, user.id)


"""
Module de messagerie transactionnelle pour HydroPilot SaaS (core.mailer).

Gère :
1. La génération et vérification de jetons d'activation cryptographiques (itsdangerous, 24h).
2. L'envoi d'e-mails d'activation et de validation via SMTP standard (ou simulation dev/test).
3. La génération de templates e-mail responsive et soignés.
"""

import html
import logging
import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional, Tuple

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from core.adresse_site import adresse_site
from core.auth import empreinte_mot_de_passe

logger = logging.getLogger("hydropilot.mailer")

# Durée de validité par défaut d'un lien d'activation : 24 heures (86400 secondes)
ACTIVATION_TOKEN_MAX_AGE = 86400
EMAIL_SALT = "hydropilot-email-activation-salt"
# Lien de réinitialisation : 1 heure, sel distinct (un jeton d'activation ne vaut pas comme jeton de réinitialisation).
RESET_TOKEN_MAX_AGE = 3600
RESET_SALT = "hydropilot-password-reset-salt"

# Domaines réservés par les normes (RFC 2606 et RFC 6761) : ils n'existent jamais sur Internet.
# Aucun envoi réel n'est tenté vers eux, même avec un SMTP configuré ; l'envoi est consigné.
DOMAINES_RESERVES_TLD = ("test", "local", "example", "invalid", "localhost")
DOMAINES_RESERVES_EXACTS = ("example.com", "example.net", "example.org")
STATUT_DOMAINE_RESERVE = "domaine_reserve"


def est_domaine_reserve(email: str) -> bool:
    """Vrai si l'adresse appartient à un domaine réservé, qui ne peut recevoir aucun e-mail."""
    if not email or "@" not in email:
        return False
    domaine = email.strip().lower().rsplit("@", 1)[1].rstrip(".")
    if domaine in DOMAINES_RESERVES_EXACTS or any(domaine.endswith("." + d) for d in DOMAINES_RESERVES_EXACTS):
        return True
    return domaine.rsplit(".", 1)[-1] in DOMAINES_RESERVES_TLD


def _envoi_bloque_domaine_reserve(to_email: str, nature: str) -> bool:
    """Consigne et signale un envoi évité vers un domaine réservé."""
    if est_domaine_reserve(to_email):
        logger.warning("[EMAIL NON ENVOYÉ] %s vers un domaine réservé : %s", nature, to_email)
        return True
    return False


def _nom_affichable(nom: Optional[str]) -> str:
    """Nom saisi à l'inscription, par n'importe qui : jamais de lien dans un courriel envoyé en notre nom."""
    propre = " ".join(str(nom or "").split())[:80]
    return "Cher utilisateur" if not propre or "://" in propre or "www." in propre.lower() else propre


def _sans_serveur_courriel(serveur: Optional[str], utilisateur: Optional[str]) -> bool:
    """Vrai si aucun envoi n'est possible. MAIL_SANS_AUTHENTIFICATION=true pour un serveur interne sans compte."""
    sans_compte = os.environ.get("MAIL_SANS_AUTHENTIFICATION", "").strip().lower() in ("true", "1", "oui")
    return not serveur or not (utilisateur or sans_compte)


def envoi_possible() -> bool:
    """Vrai si un serveur de courriel est réglé."""
    return not _sans_serveur_courriel(os.environ.get("MAIL_SERVER") or os.environ.get("SMTP_HOST"),
                                      os.environ.get("MAIL_USERNAME") or os.environ.get("SMTP_USER"))


def _en_production() -> bool:
    from flask import current_app, has_app_context
    if has_app_context():
        return current_app.config.get("ENVIRONMENT") == "production"
    return (os.environ.get("ENVIRONMENT") or os.environ.get("FLASK_ENV") or "").lower() == "production"


def _consigner_sans_envoi(nature: str, to_email: str, detail: str) -> Tuple[bool, str]:
    """Sans serveur de courriel : contenu écrit dans le journal en local ; en production, échec déclaré sans rien révéler."""
    if _en_production():
        logger.error("[COURRIEL NON ENVOYÉ] %s : aucun serveur de courriel n'est configuré (MAIL_SERVER).", nature)
        return False, "non_configure"
    logger.info("[DEV/TEST EMAIL] %s | Destinataire: %s | %s", nature, to_email, detail)
    return True, "dev_logged"


def _get_serializer(secret_key: Optional[str] = None, salt: str = EMAIL_SALT) -> URLSafeTimedSerializer:
    key = secret_key
    if not key:
        try:
            from flask import current_app
            if current_app:
                key = current_app.config.get("SECRET_KEY")
        except Exception:
            pass
    if not key:
        key = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    return URLSafeTimedSerializer(secret_key=key, salt=salt)


def generate_activation_token(email: str, secret_key: Optional[str] = None) -> str:
    """Génère un jeton signé et horodaté pour l'activation d'un compte."""
    s = _get_serializer(secret_key)
    return s.dumps(email.strip().lower())


def verify_activation_token(token: str, secret_key: Optional[str] = None, max_age: int = ACTIVATION_TOKEN_MAX_AGE) -> Tuple[Optional[str], Optional[str]]:
    """
    Vérifie un jeton d'activation.

    Returns:
        (email, error_reason) :
        - Si valide : (email, None)
        - Si expiré : (None, "expired")
        - Si altéré / invalide : (None, "invalid")
    """
    s = _get_serializer(secret_key)
    try:
        email = s.loads(token, max_age=max_age)
        return str(email).strip().lower(), None
    except SignatureExpired:
        logger.warning("Tentative d'activation avec un jeton expiré.")
        return None, "expired"
    except (BadSignature, Exception) as e:
        logger.warning("Tentative d'activation avec un jeton invalide : %s", e)
        return None, "invalid"


def generate_password_reset_token(user_id: str, email: str, password_hash: str, secret_key: Optional[str] = None) -> str:
    """Jeton signé de réinitialisation : utilisateur, adresse et empreinte du mot de passe actuel."""
    s = _get_serializer(secret_key, RESET_SALT)
    return s.dumps({
        "uid": str(user_id),
        "email": str(email or "").strip().lower(),
        "pwd": empreinte_mot_de_passe(password_hash),
    })


def verify_password_reset_token(token: str, secret_key: Optional[str] = None, max_age: int = RESET_TOKEN_MAX_AGE) -> Tuple[Optional[dict], Optional[str]]:
    """
    Vérifie un jeton de réinitialisation.

    Returns:
        (charge, error_reason) :
        - Si valide : ({'uid', 'email', 'pwd'}, None)
        - Si expiré : (None, "expired")
        - Si altéré / invalide : (None, "invalid")
    """
    s = _get_serializer(secret_key, RESET_SALT)
    try:
        charge = s.loads(token, max_age=max_age)
    except SignatureExpired:
        logger.warning("Tentative de réinitialisation avec un lien expiré.")
        return None, "expired"
    except (BadSignature, Exception):
        logger.warning("Tentative de réinitialisation avec un jeton invalide.")
        return None, "invalid"
    if not isinstance(charge, dict) or not charge.get("uid") or not charge.get("pwd"):
        return None, "invalid"
    charge["email"] = str(charge.get("email") or "").strip().lower()
    return charge, None


def build_activation_email_content(full_name: str, activation_url: str, days_trial: int = 14) -> Tuple[str, str]:
    """Génère le texte brut et le HTML responsive pour l'e-mail d'activation."""
    greeting_name = _nom_affichable(full_name)
    nom_html = html.escape(greeting_name)

    text_content = f"""Bonjour {greeting_name},

Bienvenue sur HydroPilot, la plateforme SaaS d'optimisation et de pilotage hydraulique AEP.

Votre accès Démo ({days_trial} jours gratuits) a été pré-configuré. Pour activer votre compte et accéder à votre espace de travail, veuillez cliquer sur le lien suivant (valide 24 heures) :

{activation_url}

Si vous n'êtes pas à l'origine de cette inscription, veuillez simplement ignorer cet e-mail.

L'équipe HydroPilot
{adresse_site()}
"""

    html_content = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Activez votre compte HydroPilot</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #334155;">
    <table border="0" cellpadding="0" cellspacing="0" width="100%" style="background-color: #f1f5f9; padding: 40px 10px;">
        <tr>
            <td align="center">
                <table border="0" cellpadding="0" cellspacing="0" width="600" style="background-color: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05), 0 2px 4px -1px rgba(0,0,0,0.03);">
                    <!-- Header -->
                    <tr>
                        <td align="center" style="background: linear-gradient(135deg, #0284c7 0%, #0369a1 100%); padding: 32px 20px;">
                            <h1 style="color: #ffffff; margin: 0; font-size: 26px; font-weight: 700; letter-spacing: -0.5px;">HydroPilot</h1>
                            <p style="color: #e0f2fe; margin: 6px 0 0 0; font-size: 14px;">Pilotage des réseaux d'eau potable</p>
                        </td>
                    </tr>
                    <!-- Body -->
                    <tr>
                        <td style="padding: 36px 32px;">
                            <h2 style="color: #0f172a; margin: 0 0 16px 0; font-size: 20px; font-weight: 600;">Activez votre espace de travail</h2>
                            <p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.6; color: #475569;">
                                Bonjour <strong>{nom_html}</strong>,
                            </p>
                            <p style="margin: 0 0 24px 0; font-size: 15px; line-height: 1.6; color: #475569;">
                                Merci pour votre inscription sur HydroPilot. Votre <strong>Version Démo ({days_trial} jours d'essai gratuit)</strong> est prête. Veuillez confirmer votre adresse email pour déverrouiller l'accès complet au calcul hydraulique EPANET et à l'espace projets.
                            </p>
                            <table border="0" cellpadding="0" cellspacing="0" width="100%" style="margin: 28px 0;">
                                <tr>
                                    <td align="center">
                                        <a href="{activation_url}" target="_blank" style="background-color: #0284c7; color: #ffffff; text-decoration: none; padding: 14px 32px; border-radius: 8px; font-weight: 600; font-size: 15px; display: inline-block; box-shadow: 0 4px 10px rgba(2, 132, 199, 0.3);">
                                            Activer mon compte et mon accès démo
                                        </a>
                                    </td>
                                </tr>
                            </table>
                            <p style="margin: 0 0 12px 0; font-size: 13px; line-height: 1.5; color: #64748b;">
                                Si le bouton ci-dessus ne fonctionne pas, copiez et collez l'URL suivante dans votre navigateur (valide 24 heures) :
                            </p>
                            <p style="margin: 0 0 24px 0; font-size: 12px; word-break: break-all; color: #0284c7; background: #f8fafc; padding: 10px; border-radius: 6px; border: 1px solid #e2e8f0;">
                                {activation_url}
                            </p>
                            <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 24px 0;">
                            <p style="margin: 0; font-size: 12px; color: #94a3b8; line-height: 1.5;">
                                Vous recevez cet e-mail car cette adresse a été saisie lors d'une inscription sur HydroPilot. Si vous n'êtes pas à l'origine de cette demande, vous pouvez ignorer ce message en toute sécurité.
                            </p>
                        </td>
                    </tr>
                    <!-- Footer -->
                    <tr>
                        <td align="center" style="background-color: #f8fafc; padding: 16px 20px; border-top: 1px solid #e2e8f0;">
                            <p style="margin: 0; font-size: 12px; color: #94a3b8;">
                                © HydroPilot — Plateforme SaaS AEP. Tous droits réservés.
                            </p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""
    return text_content, html_content


def _envoyer_email(
    to_email: str,
    sujet: str,
    text_content: str,
    html_content: str,
    nature: str,
    lien: str,
) -> Tuple[bool, str]:
    """
    Envoi SMTP commun (activation, réinitialisation) ou consignation en mode dev/test.

    Returns:
        (success, status_info)
    """
    to_email = str(to_email or "").strip().lower()

    # Récupération de la configuration SMTP
    smtp_server = os.environ.get("MAIL_SERVER") or os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("MAIL_PORT") or os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("MAIL_USERNAME") or os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("MAIL_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    use_tls = os.environ.get("MAIL_USE_TLS", "true").lower() in ("true", "1", "yes")
    use_ssl = os.environ.get("MAIL_USE_SSL", "false").lower() in ("true", "1", "yes")
    default_sender = os.environ.get("MAIL_DEFAULT_SENDER", "HydroPilot SaaS <no-reply@hydropilot.local>")

    if _sans_serveur_courriel(smtp_server, smtp_user):
        return _consigner_sans_envoi(nature, to_email, f"Lien: {lien}")

    if not lien:
        logger.error("[COURRIEL NON ENVOYÉ] %s : l'adresse publique du site n'est pas réglée (ADRESSE_SITE).", nature)
        return False, "adresse_site_absente"

    if _envoi_bloque_domaine_reserve(to_email, nature):
        return True, STATUT_DOMAINE_RESERVE

    # Envoi SMTP réel
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = sujet
        msg["From"] = default_sender
        msg["To"] = to_email
        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        if use_ssl:
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=3) as server:
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_server, smtp_port, timeout=3) as server:
                if use_tls:
                    server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())

        logger.info("%s expédié avec succès à %s", nature, to_email)
        return True, "sent"
    except Exception as e:
        logger.error("Échec d'expédition SMTP (%s) à %s : %s", nature, to_email, e)
        return False, str(e)


def send_activation_email(
    to_email: str,
    full_name: str,
    activation_url: str,
    app_config=None,
) -> Tuple[bool, str]:
    """
    Envoie l'e-mail d'activation via SMTP, ou consigne l'action en mode dev/test.

    Returns:
        (success, status_info)
    """
    to_email = to_email.strip().lower()
    text_content, html_content = build_activation_email_content(full_name, activation_url)
    return _envoyer_email(
        to_email,
        "HydroPilot — Activez votre compte et votre accès Démo",
        text_content,
        html_content,
        "Activation de compte",
        activation_url,
    )


def build_password_reset_email_content(full_name: str, reset_url: str, validite_minutes: int = 60) -> Tuple[str, str]:
    """Texte brut et HTML de l'e-mail de réinitialisation du mot de passe."""
    greeting_name = _nom_affichable(full_name)
    nom_html = html.escape(greeting_name)
    text_content = f"""Bonjour {greeting_name},

Vous avez demandé la réinitialisation de votre mot de passe HydroPilot.

Choisissez un nouveau mot de passe en ouvrant ce lien (valable {validite_minutes} minutes, à usage unique) :
{reset_url}

Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de passe reste inchangé.

L'équipe HydroPilot
"""
    html_content = f"""<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#edf1f5;font-family:Segoe UI,Arial,sans-serif;color:#0b1c2e;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="100%" style="max-width:560px;background:#ffffff;border-radius:12px;padding:32px;">
<tr><td>
<h1 style="margin:0 0 16px;font-size:20px;">Réinitialisation de votre mot de passe</h1>
<p style="margin:0 0 12px;font-size:15px;line-height:1.5;">Bonjour {nom_html},</p>
<p style="margin:0 0 16px;font-size:15px;line-height:1.5;">Vous avez demandé un nouveau mot de passe pour votre compte HydroPilot.</p>
<p style="margin:0 0 24px;"><a href="{reset_url}" style="display:inline-block;padding:12px 20px;border-radius:8px;background:#0fa3b1;color:#ffffff;text-decoration:none;font-weight:600;">Choisir un nouveau mot de passe</a></p>
<p style="margin:0 0 8px;font-size:13px;color:#5d86aa;">Ce lien est valable {validite_minutes} minutes et ne peut servir qu'une fois.</p>
<p style="margin:0;font-size:13px;color:#5d86aa;">Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de passe reste inchangé.</p>
</td></tr></table>
</td></tr></table>
</body>
</html>"""
    return text_content, html_content


def send_password_reset_email(
    to_email: str,
    full_name: str,
    reset_url: str,
    app_config=None,
) -> Tuple[bool, str]:
    """
    Envoie le lien de réinitialisation du mot de passe ; même repli dev/test et mêmes
    garde-fous (domaines réservés) que l'e-mail d'activation.

    Returns:
        (success, status_info)
    """
    to_email = str(to_email or "").strip().lower()
    text_content, html_content = build_password_reset_email_content(full_name, reset_url)
    return _envoyer_email(
        to_email,
        "HydroPilot — Réinitialisation de votre mot de passe",
        text_content,
        html_content,
        "Réinitialisation de mot de passe",
        reset_url,
    )


def send_license_approved_email(
    to_email: str,
    full_name: str,
    org_name: str,
    order_ref: str,
    plan_name: str,
    duration_months: int,
    license_token: str,
    activation_url: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Envoie un e-mail officiel contenant la clé d'activation dès validation administrative d'un bon de commande.
    """
    to_email = to_email.strip().lower()
    subject = f"HydroPilot — Clé d'activation officielle de votre Licence ({order_ref})"
    default_sender = os.environ.get("MAIL_DEFAULT_SENDER", "HydroPilot SaaS <no-reply@hydropilot.local>")

    text_content = f"""Bonjour {full_name or 'Monsieur / Madame'},

Nous avons le plaisir de vous confirmer la validation de votre Bon de Commande / Engagement administratif {order_ref} pour l'organisation {org_name}.

Détails de votre souscription :
- Formule : {plan_name.upper()}
- Durée : {duration_months} mois
- Clé de Licence Officielle : {license_token}

Votre abonnement a été activé. Vous pouvez dès à présent utiliser votre espace HydroPilot, dans les limites de cette formule.

L'équipe HydroPilot
{adresse_site()}
"""

    html_content = f"""<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"></head>
<body style="font-family: Arial, sans-serif; background-color: #f8fafc; color: #1e293b; padding: 20px;">
    <div style="max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 10px; padding: 24px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border: 1px solid #e2e8f0;">
        <h2 style="color: #0284c7; margin-top: 0;">Validation de votre Licence HydroPilot</h2>
        <p>Bonjour <strong>{html.escape(full_name or 'Madame, Monsieur')}</strong>,</p>
        <p>Votre engagement administratif sous la référence <strong>{html.escape(str(order_ref))}</strong> pour l'organisation <strong>{html.escape(str(org_name))}</strong> a été validé avec succès par notre service commercial.</p>

        <div style="background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 16px; margin: 20px 0;">
            <p style="margin: 0 0 8px 0; color: #166534; font-size: 14px;"><strong>Clé d'Activation Officielle :</strong></p>
            <div style="font-family: monospace; font-size: 18px; font-weight: bold; color: #0f172a; letter-spacing: 1px;">{license_token}</div>
        </div>

        <p style="font-size: 14px; color: #475569;">
            <strong>Formule :</strong> {plan_name.upper()}<br>
            <strong>Durée :</strong> {duration_months} mois<br>
            <strong>Statut :</strong> <span style="color: #16a34a; font-weight: bold;">Actif</span>
        </p>

        <p style="font-size: 13px; color: #64748b; margin-top: 24px; border-top: 1px solid #e2e8f0; padding-top: 12px;">
            HydroPilot Solutions SAS — Service commercial et relations marchés
        </p>
    </div>
</body>
</html>
"""

    smtp_server = os.environ.get("MAIL_SERVER") or os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("MAIL_PORT") or os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("MAIL_USERNAME") or os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("MAIL_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    use_tls = os.environ.get("MAIL_USE_TLS", "true").lower() in ("true", "1", "yes")
    use_ssl = os.environ.get("MAIL_USE_SSL", "false").lower() in ("true", "1", "yes")

    if _sans_serveur_courriel(smtp_server, smtp_user):
        return _consigner_sans_envoi("Clé de licence", to_email, f"Clé Licence: {license_token} | Réf: {order_ref}")

    if _envoi_bloque_domaine_reserve(to_email, "Clé de licence"):
        return True, STATUT_DOMAINE_RESERVE

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = default_sender
        msg["To"] = to_email
        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        if use_ssl:
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=3) as server:
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_server, smtp_port, timeout=3) as server:
                if use_tls:
                    server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())

        logger.info("E-mail de licence expédié avec succès à %s", to_email)
        return True, "sent"
    except Exception as e:
        logger.error("Échec envoi e-mail de licence à %s : %s", to_email, e)
        return False, str(e)


def send_commercial_quote_email(
    to_email: str,
    full_name: str,
    org_name: str,
    doc_type: str,
    doc_ref: str,
    plan_name: str,
    duration_months: int,
    pdf_bytes: bytes,
    custom_subject: Optional[str] = None,
    custom_message: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Transmet un Devis ou une Facture Proforma officielle en PDF au client par e-mail.
    """
    to_email = to_email.strip().lower()
    clean_type = "Devis Estimatif" if "devis" in doc_type.lower() else "Facture Proforma"
    subject = custom_subject or f"HydroPilot Solutions — {clean_type} Officiel ({doc_ref})"
    default_sender = os.environ.get("MAIL_DEFAULT_SENDER", "HydroPilot Solutions <kelloucheaeh@gmail.com>")

    default_body = f"""Bonjour {full_name or 'Madame, Monsieur'},

Veuillez trouver ci-joint votre {clean_type} officiel n° {doc_ref} pour l'organisme {org_name}.

Détails de la proposition :
- Formule : {plan_name.upper()}
- Durée d'engagement : {duration_months} mois
- Validité de l'offre : 60 jours calendaires

Pour valider cette souscription et déverrouiller votre accès plateforme :
1. Renvoyer le document joint revêtu de votre signature / visa.
2. Ou transmettre votre Bon de Commande administratif correspondant.

Nous restons à votre entière disposition pour tout complément technique ou financier.

Bien cordialement,
Dr Abdelhakim KELLOUCHE
HydroPilot Solutions — Direction commerciale et relations marchés
contact@hydropilot.local
"""
    body_text = custom_message.strip() if custom_message and custom_message.strip() else default_body

    smtp_server = os.environ.get("MAIL_SERVER") or os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("MAIL_PORT") or os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("MAIL_USERNAME") or os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("MAIL_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    use_tls = os.environ.get("MAIL_USE_TLS", "true").lower() in ("true", "1", "yes")
    use_ssl = os.environ.get("MAIL_USE_SSL", "false").lower() in ("true", "1", "yes")

    if _sans_serveur_courriel(smtp_server, smtp_user):
        return _consigner_sans_envoi(clean_type, to_email, f"Réf: {doc_ref} | PDF: {len(pdf_bytes)} octets")

    if _envoi_bloque_domaine_reserve(to_email, clean_type):
        return True, STATUT_DOMAINE_RESERVE

    try:
        from email.mime.multipart import MIMEMultipart
        msg = MIMEMultipart()
        msg["Subject"] = subject
        msg["From"] = default_sender
        msg["To"] = to_email

        msg.attach(MIMEText(body_text, "plain", "utf-8"))

        pdf_attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
        filename = f"{clean_type.replace(' ', '_')}_{doc_ref}.pdf"
        pdf_attachment.add_header("Content-Disposition", "attachment", filename=filename)
        msg.attach(pdf_attachment)

        if use_ssl:
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=3) as server:
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_server, smtp_port, timeout=3) as server:
                if use_tls:
                    server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())

        logger.info("E-mail commercial (%s) avec PDF expédié à %s", clean_type, to_email)
        return True, "sent"
    except Exception as e:
        logger.error("Échec expédition e-mail commercial à %s : %s", to_email, e)
        return False, str(e)

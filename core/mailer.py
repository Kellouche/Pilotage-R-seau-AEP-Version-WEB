"""
Module de messagerie transactionnelle pour HydroPilot SaaS (core.mailer).

Gère :
1. La génération et vérification de jetons d'activation cryptographiques (itsdangerous, 24h).
2. L'envoi d'e-mails d'activation et de validation via SMTP standard (ou simulation dev/test).
3. La génération de templates e-mail responsive et soignés.
"""

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import logging
import os
import smtplib
from typing import Optional, Tuple

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

logger = logging.getLogger("hydropilot.mailer")

# Durée de validité par défaut d'un lien d'activation : 24 heures (86400 secondes)
ACTIVATION_TOKEN_MAX_AGE = 86400
EMAIL_SALT = "hydropilot-email-activation-salt"


def _get_serializer(secret_key: Optional[str] = None) -> URLSafeTimedSerializer:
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
    return URLSafeTimedSerializer(secret_key=key, salt=EMAIL_SALT)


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


def build_activation_email_content(full_name: str, activation_url: str, days_trial: int = 14) -> Tuple[str, str]:
    """Génère le texte brut et le HTML responsive pour l'e-mail d'activation."""
    greeting_name = full_name.strip() if full_name and full_name.strip() else "Cher utilisateur"
    
    text_content = f"""Bonjour {greeting_name},

Bienvenue sur HydroPilot, la plateforme SaaS d'optimisation et de pilotage hydraulique AEP.

Votre accès Démo ({days_trial} jours gratuits) a été pré-configuré. Pour activer votre compte et accéder à votre espace de travail, veuillez cliquer sur le lien suivant (valide 24 heures) :

{activation_url}

Si vous n'êtes pas à l'origine de cette inscription, veuillez simplement ignorer cet e-mail.

L'équipe HydroPilot
https://hydropilot.local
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
                            <p style="color: #e0f2fe; margin: 6px 0 0 0; font-size: 14px;">Optimisation & Pilotage des Réseaux d'Eau Potable</p>
                        </td>
                    </tr>
                    <!-- Body -->
                    <tr>
                        <td style="padding: 36px 32px;">
                            <h2 style="color: #0f172a; margin: 0 0 16px 0; font-size: 20px; font-weight: 600;">Activez votre espace de travail</h2>
                            <p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.6; color: #475569;">
                                Bonjour <strong>{greeting_name}</strong>,
                            </p>
                            <p style="margin: 0 0 24px 0; font-size: 15px; line-height: 1.6; color: #475569;">
                                Merci pour votre inscription sur HydroPilot. Votre <strong>Version Démo ({days_trial} jours d'essai gratuit)</strong> est prête. Veuillez confirmer votre adresse email pour déverrouiller l'accès complet au calcul hydraulique EPANET et à l'espace projets.
                            </p>
                            <table border="0" cellpadding="0" cellspacing="0" width="100%" style="margin: 28px 0;">
                                <tr>
                                    <td align="center">
                                        <a href="{activation_url}" target="_blank" style="background-color: #0284c7; color: #ffffff; text-decoration: none; padding: 14px 32px; border-radius: 8px; font-weight: 600; font-size: 15px; display: inline-block; box-shadow: 0 4px 10px rgba(2, 132, 199, 0.3);">
                                            Activer mon compte & mon accès Démo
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
    
    # Récupération de la configuration SMTP
    smtp_server = os.environ.get("MAIL_SERVER") or os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("MAIL_PORT") or os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("MAIL_USERNAME") or os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("MAIL_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    use_tls = os.environ.get("MAIL_USE_TLS", "true").lower() in ("true", "1", "yes")
    use_ssl = os.environ.get("MAIL_USE_SSL", "false").lower() in ("true", "1", "yes")
    default_sender = os.environ.get("MAIL_DEFAULT_SENDER", "HydroPilot SaaS <no-reply@hydropilot.local>")

    if not smtp_server or not smtp_user:
        # Mode développement / local sans serveur SMTP connecté
        logger.info(
            "[DEV/TEST EMAIL] Destinataire: %s | Lien d'activation: %s",
            to_email,
            activation_url,
        )
        return True, "dev_logged"

    # Envoi SMTP réel
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "HydroPilot — Activez votre compte et votre accès Démo"
        msg["From"] = default_sender
        msg["To"] = to_email

        part1 = MIMEText(text_content, "plain", "utf-8")
        part2 = MIMEText(html_content, "html", "utf-8")
        msg.attach(part1)
        msg.attach(part2)

        if use_ssl:
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=10) as server:
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_server, smtp_port, timeout=10) as server:
                if use_tls:
                    server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.sendmail(default_sender, [to_email], msg.as_string())

        logger.info("E-mail d'activation expédié avec succès à %s", to_email)
        return True, "sent"
    except Exception as e:
        logger.error("Échec d'expédition SMTP à %s : %s", to_email, e)
        return False, str(e)

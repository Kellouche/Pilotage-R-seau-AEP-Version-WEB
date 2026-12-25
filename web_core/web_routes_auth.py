#!/usr/bin/env python3
"""
Module web_core.web_routes_auth : Routes d'authentification Flask-Login pour HydroPilot SaaS.
Conforme à ADR-0001 (Authentification & Isolation Multi-Tenant).
"""

import hmac
import logging
import threading
import time

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import (
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy import select

from core.auth import (
    activate_user_account,
    check_user_credentials,
    create_user_with_org,
    delete_unverified_registration,
    delete_user_account,
    hash_password,
    is_academic_email,
    verify_password,
)
from core.database import get_db_session
from core.limite_tentatives import CONNEXION_COMPTE, CONNEXION_POSTE, COURRIELS
from core.adresse_site import lien_courriel
from core.mailer import (
    empreinte_mot_de_passe,
    generate_activation_token,
    generate_password_reset_token,
    send_activation_email,
    send_password_reset_email,
    verify_activation_token,
    verify_password_reset_token,
)
from core.models import Membership, Organization, User

logger = logging.getLogger(__name__)

bp_auth = Blueprint("auth", __name__)


def _jeton_visible() -> bool:
    """Lien d'activation affiché à l'écran : seulement en développement et en test, jamais sur un site en ligne."""
    cfg = current_app.config
    return bool(cfg.get("ENVIRONMENT") != "production"
                and (cfg.get("DEBUG") or cfg.get("TESTING") or cfg.get("ENVIRONMENT") in ("development", "dev", "testing", "test")))


def _annoncer_envoi(envoye: bool, message: str) -> None:
    if envoye:
        flash(message, "success")
    else:
        flash("L'e-mail d'activation n'a pas pu être envoyé. Demandez un nouvel envoi dans quelques minutes ; si le problème persiste, contactez le support.", "warning")


def is_safe_url(target: str) -> bool:
    """Vrai pour un chemin de ce site (« /projets ») seulement.

    Les navigateurs lisent « ///site », « /\\site » ou « http:///site » comme une adresse extérieure, alors que urlparse
    n'y voit aucun hôte : on n'accepte donc qu'une barre, suivie d'autre chose qu'une barre, sans caractère invisible.
    """
    return bool(target) and target.startswith("/") and target[1:2] not in ("/", "\\") and target.isprintable()


@bp_auth.route("/login", methods=["GET", "POST"])
def login():
    """Formulaire et action de connexion utilisateur."""
    if current_user.is_authenticated:
        return redirect(url_for("projects.list_projects"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        if not email or not password:
            flash("Veuillez saisir votre adresse email et votre mot de passe.", "warning")
            return render_template("auth/login.html", email=email), 400

        poste = f"{email}|{request.remote_addr}"
        attente = max(CONNEXION_POSTE.attente(poste), CONNEXION_COMPTE.attente(email))
        if attente:
            minutes = -(-attente // 60)
            flash(f"Trop de tentatives de connexion. Réessayez dans {minutes} minute{'s' if minutes > 1 else ''}, ou réinitialisez votre mot de passe.", "danger")
            return render_template("auth/login.html", email=email), 429, {"Retry-After": str(attente)}

        with get_db_session() as session:
            user, status = check_user_credentials(session, email, password)
            if status == "invalid":
                CONNEXION_POSTE.noter(poste)
                CONNEXION_COMPTE.noter(email)
            else:
                CONNEXION_POSTE.effacer(poste)
            if status == "unverified":
                flash(
                    "Votre compte n'est pas encore activé. Veuillez cliquer sur le lien reçu par e-mail ou demander un nouvel envoi ci-dessous.",
                    "warning"
                )
                return render_template("auth/login.html", email=email, unverified_email=email), 403

            if status == "inactive":
                flash("Ce compte est désactivé. Contactez l'administrateur de votre organisation ou le support.", "warning")
                return render_template("auth/login.html", email=email), 403

            if status != "ok" or not user:
                flash("Adresse email ou mot de passe incorrect.", "danger")
                return render_template("auth/login.html", email=email), 401

            login_user(user, remember=remember)
            flash(f"Ravi de vous revoir, {user.full_name or user.email} !", "success")

            next_url = request.args.get("next")
            if next_url and is_safe_url(next_url):
                return redirect(next_url)

            # Redirection intelligente : l'Éditeur atterrit sur son back-office Abonnés
            if user.is_superadmin:
                return redirect(url_for("admin.cockpit"))

            return redirect(url_for("projects.list_projects"))

    return render_template("auth/login.html")


@bp_auth.route("/register", methods=["GET", "POST"])
def register():
    """Création de compte utilisateur et de son espace de travail (Organisation)."""
    if current_user.is_authenticated:
        return redirect(url_for("projects.list_projects"))

    from core.quotas import normalize_plan_name
    raw_plan = request.form.get("plan") or request.args.get("plan")
    selected_plan = normalize_plan_name(raw_plan) if raw_plan else "trial"

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        org_name = request.form.get("org_name", "").strip()
        org_type = request.form.get("org_type", "bet").strip().lower()
        phone = request.form.get("phone", "").strip()
        academic_status = request.form.get("academic_status", "").strip()
        dept_or_service = request.form.get("dept_or_service", "").strip()
        rc_number = request.form.get("rc_number", "").strip()

        # Enrichissement contextuel du profil selon la formule
        if selected_plan == "education":
            org_type = "education"
            if academic_status and academic_status not in full_name:
                full_name = f"{full_name} ({academic_status})"
            if not org_name:
                org_name = "Établissement universitaire"
        elif selected_plan in ("bet", "pro"):
            org_type = "bet"
            if not org_name:
                org_name = "Bureau d'études"
        elif selected_plan in ("exploitation", "entreprise"):
            org_type = "exploitation"
            if dept_or_service and dept_or_service not in org_name:
                org_name = f"{org_name} - {dept_or_service}" if org_name else dept_or_service
            if not org_name:
                org_name = "Régie d'exploitation AEP"
        else:
            if org_type not in ("bet", "exploitation", "education"):
                org_type = "bet"

        password = request.form.get("password", "")
        password_confirm = request.form.get("password_confirm", "")

        # Validations basiques
        if not email or not password:
            flash("L'adresse email et le mot de passe sont obligatoires.", "warning")
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_org_type=org_type, selected_plan=selected_plan, phone=phone, academic_status=academic_status, dept_or_service=dept_or_service, rc_number=rc_number), 400

        if len(password) < 8:
            flash("Le mot de passe doit comporter au moins 8 caractères.", "warning")
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_org_type=org_type, selected_plan=selected_plan, phone=phone, academic_status=academic_status, dept_or_service=dept_or_service, rc_number=rc_number), 400

        if password != password_confirm:
            flash("Les deux mots de passe ne correspondent pas.", "danger")
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_org_type=org_type, selected_plan=selected_plan, phone=phone, academic_status=academic_status, dept_or_service=dept_or_service, rc_number=rc_number), 400

        if selected_plan == "education" and not is_academic_email(email):
            flash(
                "L'offre Éducation et recherche est strictement réservée aux étudiants, chercheurs et enseignants universitaires munis d'une adresse email institutionnelle (ex : @univ-*.dz, @*.edu, @*.ac.*). Pour une utilisation générale, veuillez vous inscrire avec la Version démo.",
                "warning",
            )
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_org_type=org_type, selected_plan=selected_plan, phone=phone, academic_status=academic_status, dept_or_service=dept_or_service, rc_number=rc_number), 400

        try:
            with get_db_session() as session:
                user, org, _ = create_user_with_org(
                    session=session,
                    email=email,
                    password=password,
                    full_name=full_name,
                    org_name=org_name,
                    billing_plan=selected_plan,
                    org_type=org_type,
                    is_active=False,
                    email_verified=False,
                )

                token = generate_activation_token(user.email, secret_key=current_app.config.get("SECRET_KEY"))
                activation_url = lien_courriel("auth.verify_email", token=token)

                envoye, _ = send_activation_email(
                    to_email=user.email,
                    full_name=user.full_name,
                    activation_url=activation_url,
                )

                _annoncer_envoi(envoye, f"Votre compte pour « {org.name} » a été pré-configuré. Veuillez confirmer votre adresse e-mail.")
                dev_tok = token if _jeton_visible() else None
                return redirect(url_for("auth.verify_notice", email=user.email, dev_token=dev_tok))
        except ValueError as ve:
            flash(str(ve), "danger")
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_plan=selected_plan), 400
        except Exception as e:
            logger.exception("Erreur lors de l'enregistrement de l'utilisateur : %s", e)
            flash("Une erreur inattendue est survenue lors de l'inscription.", "danger")
            return render_template("auth/register.html", full_name=full_name, email=email, org_name=org_name, selected_plan=selected_plan), 500

    return render_template("auth/register.html", selected_plan=selected_plan)


@bp_auth.route("/verify-notice")
def verify_notice():
    """Page d'information invitant l'utilisateur à vérifier sa boîte mail."""
    email = request.args.get("email", "").strip()
    dev_token = ""
    if _jeton_visible():
        dev_token = request.args.get("dev_token", "").strip()
        if not dev_token and email:
            dev_token = generate_activation_token(email, secret_key=current_app.config.get("SECRET_KEY"))
    return render_template("auth/verify_notice.html", email=email, dev_token=dev_token)


@bp_auth.route("/verify-email")
def verify_email():
    """Valide l'adresse e-mail et active le compte utilisateur via le jeton signé."""
    token = request.args.get("token", "").strip()
    if not token:
        flash("Aucun jeton d'activation fourni.", "danger")
        return redirect(url_for("auth.login"))

    email, error_reason = verify_activation_token(token, secret_key=current_app.config.get("SECRET_KEY"))
    if error_reason == "expired":
        flash("Votre lien d'activation a expiré (validité 24 heures). Veuillez demander un nouvel envoi.", "warning")
        return redirect(url_for("auth.resend_verification"))
    if error_reason or not email:
        flash("Lien d'activation invalide ou corrompu.", "danger")
        return redirect(url_for("auth.login"))

    with get_db_session() as session:
        # Le lien active un compte en attente ; il n'ouvre pas de session ensuite et ne réactive pas un compte désactivé.
        connu = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if connu and connu.email_verified:
            flash("Cette adresse est déjà confirmée. Vous pouvez vous connecter.", "info")
            return redirect(url_for("auth.login"))
        user = activate_user_account(session, email)
        if not user:
            flash("Compte utilisateur introuvable pour cette adresse.", "danger")
            return redirect(url_for("auth.login"))

        login_user(user)
        flash(
            "Félicitations ! Votre adresse e-mail a été validée avec succès et votre produit est activé (Accès Démo 14 jours).",
            "success",
        )
        return redirect(url_for("projects.list_projects"))


@bp_auth.route("/resend-verification", methods=["GET", "POST"])
def resend_verification():
    """Permet de réexpédier un e-mail d'activation en cas de perte ou d'expiration."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not email or "@" not in email:
            flash("Veuillez saisir une adresse e-mail valide.", "warning")
            return render_template("auth/resend_verification.html", email=email), 400

        if COURRIELS.attente(f"activation|{email}"):
            flash("Trop de demandes pour cette adresse. Réessayez dans une heure, et vérifiez vos courriers indésirables.", "warning")
            return render_template("auth/resend_verification.html", email=email), 429
        COURRIELS.noter(f"activation|{email}")

        with get_db_session() as session:
            user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if user and user.email_verified:
                flash("Votre adresse est déjà confirmée. Vous pouvez vous connecter directement.", "info")
                return redirect(url_for("auth.login"))

            if user:
                token = generate_activation_token(user.email, secret_key=current_app.config.get("SECRET_KEY"))
                activation_url = lien_courriel("auth.verify_email", token=token)
                envoye, _ = send_activation_email(user.email, user.full_name, activation_url)
                dev_tok = token if _jeton_visible() else None
                _annoncer_envoi(envoye, f"Un nouvel e-mail de validation vient d'être envoyé à {email}.")
                return redirect(url_for("auth.verify_notice", email=email, dev_token=dev_tok))

            # Sécurité anti-énumération
            flash("Si cette adresse correspond à un compte en attente d'activation, l'e-mail a été envoyé.", "info")
            return redirect(url_for("auth.login"))

    email_arg = request.args.get("email", "").strip()
    return render_template("auth/resend_verification.html", email=email_arg)


@bp_auth.route("/cancel-registration", methods=["POST"])
def cancel_registration():
    """Annulation d'une inscription en attente et libération immédiate de l'adresse email."""
    email = request.form.get("email", "").strip().lower()
    if not email:
        flash("Adresse e-mail requise pour annuler l'inscription.", "warning")
        return redirect(url_for("auth.register"))

    with get_db_session() as session:
        success = delete_unverified_registration(session, email)

    if success:
        flash(f"L'inscription pour {email} a été annulée avec succès. L'adresse e-mail est à nouveau disponible.", "info")
    else:
        flash("Aucune inscription en attente d'activation n'a été trouvée pour cette adresse.", "warning")

    return redirect(url_for("auth.register"))


@bp_auth.route("/logout", methods=["GET", "POST"])
def logout():
    """Déconnexion de l'utilisateur."""
    if current_user.is_authenticated:
        logout_user()
        flash("Vous avez été déconnecté avec succès.", "info")
    return redirect(url_for("auth.login"))


MESSAGE_DEMANDE_RESET = "Si cette adresse est enregistrée, les instructions de réinitialisation vous ont été envoyées."


def _envoyer_sans_attendre(adresse: str, nom: str, lien: str) -> None:
    """Le lien part en arrière-plan : attendre le serveur de courriel pour les seuls comptes existants les révélerait."""
    app = current_app._get_current_object()

    def envoi():
        with app.app_context():
            try:
                envoye, statut = send_password_reset_email(adresse, nom, lien)
                if not envoye:
                    logger.warning("Échec de l'envoi du lien de réinitialisation (statut : %s)", statut)
            except Exception as e:
                logger.error("Erreur lors de l'envoi du lien de réinitialisation : %s", e)

    fil = threading.Thread(target=envoi, daemon=True)
    fil.start()
    if app.testing:
        fil.join()


@bp_auth.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():
    """Demande de réinitialisation de mot de passe.

    Même réponse que l'adresse existe ou non (pas d'énumération des comptes). Un lien signé,
    valable une heure et lié au mot de passe actuel, n'est envoyé qu'aux comptes actifs.
    """
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        # Garde simple contre les demandes en rafale depuis la même session.
        maintenant = time.time()
        derniere = session.get("reset_demande", 0)
        if not isinstance(derniere, (int, float)) or maintenant - derniere >= 60:
            session["reset_demande"] = maintenant
            if email and "@" in email and not COURRIELS.attente(f"mot-de-passe|{email}"):
                COURRIELS.noter(f"mot-de-passe|{email}")
                try:
                    with get_db_session() as db:
                        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
                        if user and user.is_active:
                            token = generate_password_reset_token(user.id, user.email, user.password_hash)
                            lien = lien_courriel("auth.reset_password", token=token)
                            _envoyer_sans_attendre(user.email, user.full_name or "", lien)
                except Exception as e:
                    logger.error("Erreur lors de la demande de réinitialisation : %s", e)
        flash(MESSAGE_DEMANDE_RESET, "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html")


def _utilisateur_du_lien(db, token: str):
    """Utilisateur si le lien est valide, non expiré, actif et lié au mot de passe actuel."""
    charge, _ = verify_password_reset_token(token)
    if not charge:
        return None
    user = db.get(User, charge["uid"])
    if (not user or not user.is_active
            or str(user.email or "").strip().lower() != charge["email"]
            or not hmac.compare_digest(empreinte_mot_de_passe(user.password_hash), str(charge["pwd"]))):
        return None
    return user


def _page_reset(token: str, code: int = 200):
    """Page de nouveau mot de passe : jeton gardé hors des referrers et du cache."""
    reponse = make_response(render_template("auth/reset_password.html", token=token), code)
    reponse.headers["Referrer-Policy"] = "no-referrer"
    reponse.headers["Cache-Control"] = "no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    return reponse


@bp_auth.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):
    """Nouveau mot de passe par lien signé : expirant et à usage unique de fait."""
    if request.method == "POST":
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirm", "")
        if len(password) < 8:
            flash("Le mot de passe doit comporter au moins 8 caractères.", "warning")
            return _page_reset(token, 400)
        if password != confirmation:
            flash("Les deux mots de passe ne correspondent pas.", "danger")
            return _page_reset(token, 400)
        with get_db_session() as db:
            user = _utilisateur_du_lien(db, token)
            if not user:
                flash("Ce lien de réinitialisation est invalide ou a expiré. Demandez-en un nouveau.", "warning")
                return redirect(url_for("auth.forgot_password"))
            if verify_password(user.password_hash, password):
                flash("Choisissez un mot de passe différent de l'ancien.", "warning")
                return _page_reset(token, 400)
            user.password_hash = hash_password(password)
        logger.info("Mot de passe réinitialisé par lien signé.")
        flash("Votre mot de passe a été réinitialisé. Vous pouvez vous connecter.", "success")
        return redirect(url_for("auth.login"))
    with get_db_session() as db:
        if not _utilisateur_du_lien(db, token):
            flash("Ce lien de réinitialisation est invalide ou a expiré. Demandez-en un nouveau.", "warning")
            return redirect(url_for("auth.forgot_password"))
    return _page_reset(token)


@bp_auth.route("/profile", methods=["GET", "POST"])
@bp_auth.route("/profile/settings", methods=["GET", "POST"])
@login_required
def profile_settings():
    """Gestion du profil utilisateur et modification du nom de l'organisation (correction d'erreurs de saisie)."""
    from core.auth import hash_password
    from core.auth_decorators import has_sufficient_role, resolve_actor
    from core.models import User
    from core.quotas import get_trial_status

    actor, org, role = resolve_actor()
    if not actor:
        return redirect(url_for("auth.login"))

    user_id = current_user.id

    with get_db_session() as session:
        user = session.get(User, user_id)
        current_org = session.get(Organization, org.id) if org else None

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            org_name = request.form.get("org_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            password_confirm = request.form.get("password_confirm", "")

            # Adresse de connexion ou mot de passe : le mot de passe actuel est redemandé, une session volée ne suffit pas.
            if (password or email != user.email) and not verify_password(user.password_hash, request.form.get("current_password", "")):
                flash("Saisissez votre mot de passe actuel pour changer l'adresse de connexion ou le mot de passe.", "danger")
                return redirect(url_for("auth.profile_settings"))

            # 1. Validation de l'email
            nouvelle_adresse = None
            if not email or "@" not in email:
                flash("Veuillez saisir une adresse email valide.", "danger")
                return redirect(url_for("auth.profile_settings"))

            if email != user.email:
                from core.changement_adresse import adresse_prise
                if adresse_prise(session, email, user.id):
                    flash(f"L'adresse email {email} est déjà utilisée par un autre compte.", "danger")
                    return redirect(url_for("auth.profile_settings"))
                nouvelle_adresse = email   # ne remplace l'ancienne qu'une fois confirmée par le lien

            # 2. Mise à jour du nom complet
            if full_name:
                user.full_name = full_name

            # 3. Mise à jour du nom d'organisation (permet de corriger les fautes de frappe comme 'universoté')
            if current_org and org_name and org_name != current_org.name:
                if not has_sufficient_role(role or "", "admin"):
                    session.rollback()
                    flash("Seul un administrateur de l'organisation peut la renommer.", "danger")
                    return redirect(url_for("auth.profile_settings"))
                current_org.name = org_name

            # 4. Changement de mot de passe (optionnel)
            if password:
                if len(password) < 8:
                    session.rollback()
                    flash("Le nouveau mot de passe doit comporter au moins 8 caractères.", "danger")
                    return redirect(url_for("auth.profile_settings"))
                if password != password_confirm:
                    session.rollback()
                    flash("La confirmation du mot de passe ne correspond pas.", "danger")
                    return redirect(url_for("auth.profile_settings"))
                user.password_hash = hash_password(password)

            session.commit()
            if password:
                # Les autres sessions se ferment (l'empreinte a changé) ; celle-ci est rouverte.
                login_user(user, remember=bool(request.cookies.get("remember_token")))
            if getattr(user, "is_superadmin", False):
                flash("Vos identifiants Super-Administrateur ont été mis à jour avec succès !", "success")
            else:
                flash("Vos informations et le nom de votre organisation ont été mis à jour avec succès !", "success")
            if nouvelle_adresse:
                from web_core.web_routes_adresse import demander_changement
                demander_changement(user, nouvelle_adresse)
            return redirect(url_for("auth.profile_settings"))

        # GET: afficher le template
        is_super = getattr(user, "is_superadmin", False)
        trial_status = get_trial_status(current_org) if not is_super else {"is_trial": False, "days_remaining": 0, "is_expired": False, "total_days": 0}
        return render_template(
            "auth/profile.html",
            user=user,
            org=current_org if not is_super else None,
            role=role if not is_super else "superadmin",
            trial_status=trial_status
        )


@bp_auth.route("/profile/export", methods=["GET"])
@login_required
def export_personal_data():
    """Téléchargement des données personnelles de l'utilisateur connecté (droit à la portabilité)."""
    import json
    from flask import Response
    from core.donnees_personnelles import exporter_donnees
    with get_db_session() as session:
        donnees = exporter_donnees(session, current_user.id)
    return Response(
        json.dumps(donnees, ensure_ascii=False, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": 'attachment; filename="hydropilot_mes_donnees.json"',
                 "Cache-Control": "no-store"},
    )


@bp_auth.route("/profile/delete", methods=["POST"])
@login_required
def delete_account():
    """Suppression définitive du compte utilisateur et désinscription."""
    password = request.form.get("password", "")
    confirmation_text = request.form.get("confirmation_text", "").strip()

    if confirmation_text != "SUPPRIMER":
        flash("Veuillez saisir le mot « SUPPRIMER » pour confirmer la clôture de votre compte.", "danger")
        return redirect(url_for("auth.profile_settings"))

    user_id = current_user.id
    with get_db_session() as session:
        user = session.get(User, user_id)
        if not user:
            logout_user()
            return redirect(url_for("auth.login"))

        if not verify_password(user.password_hash, password):
            flash("Mot de passe incorrect. La clôture du compte a été annulée.", "danger")
            return redirect(url_for("auth.profile_settings"))

        user_email = user.email
        logout_user()
        delete_user_account(session, user_id)

    flash(f"Votre compte ({user_email}) et l'ensemble de vos données associées ont été définitivement supprimés.", "info")
    return redirect(url_for("auth.register"))


@bp_auth.route("/api/auth/me", methods=["GET"])
@login_required
def me():
    """Profil utilisateur connecté au format JSON."""
    from sqlalchemy.orm import selectinload
    with get_db_session() as session:
        user_id = current_user.id
        user = session.execute(
            select(User)
            .options(selectinload(User.memberships).selectinload(Membership.organization))
            .where(User.id == user_id)
        ).scalar_one_or_none()
        if not user:
            return jsonify({"error": "Utilisateur non trouvé"}), 404

        memberships_data = []
        for m in user.memberships:
            memberships_data.append({
                "org_id": m.org_id,
                "org_name": m.organization.name if m.organization else "",
                "org_slug": m.organization.slug if m.organization else "",
                "role": m.role,
                "billing_plan": m.organization.billing_plan if m.organization else "decouverte",
            })

        return jsonify({
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "locale": user.locale,
            "is_superadmin": user.is_superadmin,
            "memberships": memberships_data,
        })

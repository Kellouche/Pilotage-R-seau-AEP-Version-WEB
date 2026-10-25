# ADR 0001 — Authentification du MVP avec Flask-Login et Argon2

- **Décision feuille de route :** D1
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

HydroPilot ne possède actuellement ni authentification ni gestion de session. La transformation en SaaS exige une identification fiable des utilisateurs, sans introduire inutilement une dépendance externe dès le MVP.

## Décision

Pour le MVP, l'authentification repose sur **Flask-Login**, avec des mots de passe hachés par **Argon2** via `argon2-cffi`. Les sessions servent l'interface web ; des clés API hashées par organisation permettent les accès machine.

La mise en œuvre comprend la vérification d'email, la réinitialisation par jeton à usage unique, la rotation de session à la connexion et des cookies `Secure`, `HttpOnly` et `SameSite=Lax`. Une migration vers OIDC/SSO reste possible pour les clients Entreprise.

## Alternatives écartées

- **Keycloak auto-hébergé :** adapté au SSO, mais trop lourd à exploiter pour le MVP.
- **Auth0 ou Clerk :** mise en route rapide, mais dépendance commerciale et externalisation prématurée de l'identité.
- **Hachage maison ou algorithme historique :** refusé pour des raisons de sécurité.

## Conséquences

- Aucun service d'identité externe n'est requis au lancement.
- L'équipe conserve la responsabilité de la sécurité des comptes, des jetons et des sessions.
- Les contrôles d'accès devront utiliser l'utilisateur authentifié et son organisation active, jamais un identifiant fourni librement par le client.
- Une évolution OIDC pourra être étudiée en phase 7 sans remettre en cause le moteur métier.

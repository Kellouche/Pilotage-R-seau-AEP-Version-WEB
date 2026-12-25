# syntax=docker/dockerfile:1
# Dockerfile multi-stage pour HydroPilot SaaS
# Conforme à la Roadmap SaaS Phase 4.1 (Conteneurisation uniforme web + workers)

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    FLASK_APP=hydropilot

# 1. Dépendances système requises par EPANET (libgomp1), WeasyPrint (pango/cairo), et PostgreSQL
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    libffi-dev \
    curl \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 2. Installation des dépendances Python
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt gunicorn

# 3. Création d'un utilisateur non-root pour la sécurité
RUN useradd -m -u 1000 -s /bin/bash appuser && \
    mkdir -p /app/uploads /app/projects /sauvegardes && \
    chown -R appuser:appuser /app /sauvegardes

# 4. Copie du code applicatif
COPY --chown=appuser:appuser . .

USER appuser

# 5. Démonstrations calculées ici par EPANET : résultats et figures du même calcul, sans fichier volumineux dans Git
RUN DATABASE_URL=sqlite:////tmp/construction.db python -m scripts.preparer_demonstrations && rm -f /tmp/construction.db

EXPOSE 5000

# Healthcheck HTTP vers l'endpoint dédié
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1

# Commande par défaut (serveur web Gunicorn adapté aux plateformes cloud et conteneurs)
CMD ["sh", "-c", "exec gunicorn \"hydropilot:create_app('production')\" --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 2 --timeout 120 --access-logfile - --error-logfile -"]


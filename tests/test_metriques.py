"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Métriques métier minimales (core/metriques.py, GET /admin/metrics) : comptes par état, fenêtre de
        30 jours, durée médiane mesurée, valeurs non mesurables omises, accès réservé au super-administrateur.
"""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.app_config import SECRETS_PUBLIES
from core.metriques import format_prometheus, mesurer
from core.models import Base, Job, Organization

MAINTENANT = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def session():
    moteur = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(moteur)
    with sessionmaker(bind=moteur)() as s:
        org = Organization(name="Régie autonome des eaux", slug="regie-metriques")
        s.add(org)
        s.flush()
        s.org_id = org.id
        yield s


def _travail(session, statut, age_j, duree_s=None, type_="simulation"):
    debut = MAINTENANT - timedelta(days=age_j)
    session.add(Job(org_id=session.org_id, job_type=type_, status=statut, created_at=debut,
                    updated_at=debut + timedelta(seconds=duree_s or 0)))
    session.commit()


class FauxStockage:
    def __init__(self, cles=None, panne=False):
        self.cles, self.panne = cles or [], panne

    def list_keys(self, prefixe=""):
        if self.panne:
            raise OSError("stockage injoignable")
        return self.cles


def test_comptes_fenetre_et_mediane(session):
    for duree in (30, 50, 90):
        _travail(session, "completed", age_j=1, duree_s=duree)
    _travail(session, "completed", age_j=40, duree_s=999)   # hors fenêtre : ni compte 30 j ni médiane
    _travail(session, "failed", age_j=2)
    _travail(session, "completed", age_j=1, duree_s=5, type_="high_res_export")   # pas une simulation
    mesures = mesurer(session, FauxStockage(["a", "b", "c"]), maintenant=MAINTENANT)
    assert mesures["par_etat"] == {"completed": 4, "failed": 1}
    assert mesures["par_etat_30j"] == {"completed": 3, "failed": 1}
    assert mesures["duree_mediane_s"] == 50 and mesures["abouties_mesurees"] == 3
    assert mesures["artefacts"] == 3

    texte = format_prometheus(mesures)
    assert 'hydropilot_simulations_total{etat="completed"} 4' in texte
    assert 'hydropilot_simulations_30j_total{etat="failed"} 1' in texte
    assert "hydropilot_simulation_duree_mediane_secondes 50.0" in texte
    assert "hydropilot_artefacts_stockes 3" in texte
    assert texte.endswith("\n")


def test_plus_longue_attente_dans_la_file(session):
    assert mesurer(session, maintenant=MAINTENANT)["attente_max_s"] == 0
    _travail(session, "pending", age_j=1 / 24)
    _travail(session, "pending", age_j=0.5 / 24, type_="comparaison")
    _travail(session, "running", age_j=5)
    mesures = mesurer(session, maintenant=MAINTENANT)
    assert mesures["attente_max_s"] == 3600
    assert "\nhydropilot_attente_calcul_max_secondes 3600\n" in format_prometheus(mesures)


def test_rien_de_mesurable_rien_d_invente(session):
    _travail(session, "failed", age_j=1)
    mesures = mesurer(session, FauxStockage(panne=True), maintenant=MAINTENANT)
    texte = format_prometheus(mesures)
    assert "duree_mediane" not in texte and "artefacts" not in texte
    assert 'hydropilot_simulations_total{etat="failed"} 1' in texte


def test_route_reservee_au_super_administrateur(connecter):
    from app import app
    from core.database import get_db_session
    from core.models import User
    client = connecter(app)   # propriétaire d'une organisation, pas super-administrateur
    refus = client.get("/admin/metrics")
    assert refus.status_code in (302, 403, 404) and b"hydropilot_" not in refus.data

    with get_db_session() as s:
        s.query(User).filter_by(email="essai0@regie-eaux.dz").one().is_superadmin = True
        s.commit()
    reponse = client.get("/admin/metrics")
    assert reponse.status_code == 200
    assert reponse.content_type.startswith("text/plain; version=0.0.4")
    assert "# TYPE hydropilot_simulations_total gauge" in reponse.get_data(as_text=True)


def test_disque_et_base_mesures_ou_omis(session, tmp_path):
    texte = format_prometheus(mesurer(session, maintenant=MAINTENANT, dossier_travail=str(tmp_path)))
    valeurs = {ligne.split()[0]: float(ligne.split()[1]) for ligne in texte.splitlines() if not ligne.startswith("#")}
    assert 0 < valeurs["hydropilot_disque_libre_octets"] <= valeurs["hydropilot_disque_total_octets"]
    assert valeurs["hydropilot_base_octets"] > 0
    assert "disque" not in format_prometheus(mesurer(session, maintenant=MAINTENANT, dossier_travail=str(tmp_path / "absent")))


def test_composition_docker_sans_stockage_public_et_journaux_limites():
    composition = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text(encoding="utf-8")
    assert "mc anonymous set none" in composition and "anonymous set download" not in composition
    # Aucun secret écrit, et seul le site écoute hors de la machine.
    assert not [s for s in SECRETS_PUBLIES if s in composition]
    for secret in ("SECRET_KEY", "POSTGRES_PASSWORD", "MINIO_PASSWORD"):
        assert composition.count("${DOCKER_" + secret + ":?") >= 2, secret
    ports = re.findall(r'^\s+- "([\d.:]+)"', composition, re.M)
    assert [p for p in ports if not p.startswith("127.0.0.1:")] == ["5000:5000"] and len(ports) == 7
    blocs = re.split(r"^  (?=[\w-]+:$)", composition.split("\nservices:\n")[1].split("\nvolumes:\n")[0], flags=re.M)[1:]
    assert len(blocs) == 8 and [b.split(":")[0] for b in blocs if "logging: *journaux" not in b] == []
    # Modèles et résultats : même volume pour le site, le worker et la sauvegarde.
    assert {b.split(":")[0] for b in blocs if "projets:/app/projects" in b} == {"web", "worker", "sauvegarde"}


def test_age_de_la_derniere_sauvegarde(session, tmp_path, monkeypatch):
    monkeypatch.delenv("SAUVEGARDE_DOSSIER", raising=False)
    assert "sauvegarde" not in format_prometheus(mesurer(session))
    monkeypatch.setenv("SAUVEGARDE_DOSSIER", str(tmp_path))
    assert "sauvegarde" not in format_prometheus(mesurer(session))   # aucune sauvegarde : rien n'est inventé
    dossier = tmp_path / (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d_%H%M%S")
    dossier.mkdir()
    (dossier / "manifeste.json").write_text("{}", encoding="utf-8")
    age = re.search(r"^hydropilot_derniere_sauvegarde_age_secondes ([\d.]+)$", format_prometheus(mesurer(session)), re.M)
    assert 3 * 3600 <= float(age.group(1)) < 3 * 3600 + 60

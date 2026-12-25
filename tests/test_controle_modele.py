"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Un modèle qu'EPANET refuse n'est ni importé ni calculé, et la raison est dite ; un modèle qu'EPANET accepte l'est toujours,
        quels que soient son encodage et l'écriture de ses titres de section.
"""

import io
import json
import os

import pytest

from core.auth import create_user_with_org
from core.controle_modele import ModeleRefuse, message_refus, normaliser_modele, refus_epanet
from core.database import get_db_session, init_db
from core.inp_parser import parse_inp_file
from hydropilot import create_app

COMPTE, MOT_DE_PASSE = "import@regie-eaux.test", "Essai-2026-solide!"
MODELE = """[TITLE]
Réseau de l'été
[JUNCTIONS]
 J1 100 5
 J2 95 4
[RESERVOIRS]
 Réservoir 150
[PIPES]
 P1 Réservoir J1 1000 100 100 0 Open
 P2 J1 J2 500 80 100 0 Open
[OPTIONS]
 Units LPS
 Headloss H-W
[TIMES]
 Duration 2:00
[COORDINATES]
 J1 0 0
 J2 10 0
 Réservoir 0 10
[END]
"""
FAUTIFS = {
    "noeud_manquant": (MODELE.replace(" J2 95 4\n", ""), "nœud inconnu : J2"),
    "diametre_negatif": (MODELE.replace("500 80", "500 -80"), "nombre illisible ou interdit : -80"),
    "longueur_en_lettres": (MODELE.replace("500 80", "abc 80"), "nombre illisible ou interdit : abc"),
    "identifiant_double": (MODELE.replace(" J2 95 4\n", " J2 95 4\n J2 90 4\n"), "identifiant utilisé deux fois : J2"),
    "virgule_decimale": (MODELE.replace(" J1 100 5", " J1 100,5 5"), "nombre illisible ou interdit : 100,5"),
    "titre_mal_ecrit": (MODELE.replace("[PIPES]", "[PIPE]"), "titre de section inconnu : [PIPE] ; écrivez [PIPES]"),
    "sans_source": (MODELE.replace(" Réservoir 150\n", "").replace(" P1 Réservoir J1 1000 100 100 0 Open\n", ""), "ni réservoir ni bâche"),
}


@pytest.fixture
def client(monkeypatch, tmp_path):
    (tmp_path / "projects").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'import.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    application = create_app("testing")
    init_db()
    with get_db_session() as session:
        create_user_with_org(session=session, email=COMPTE, password=MOT_DE_PASSE, full_name="Ingénieur", org_name="Régie import",
                             billing_plan="exploitation")
    navigateur = application.test_client()
    navigateur.post("/login", data={"email": COMPTE, "password": MOT_DE_PASSE})
    return navigateur


def _importer(client, contenu: bytes):
    return client.post("/upload", data={"file": (io.BytesIO(contenu), "reseau.inp"), "project_name": "Essai"},
                       content_type="multipart/form-data")


@pytest.mark.parametrize("cas", FAUTIFS)
def test_modele_fautif_refuse_a_l_import_avec_la_raison(client, cas):
    modele, raison = FAUTIFS[cas]
    reponse = _importer(client, modele.encode("utf-8"))
    assert reponse.status_code in (400, 422), reponse.get_json()
    assert "EPANET refuse ce modèle" in reponse.get_json()["error"] and raison in reponse.get_json()["error"]
    assert not os.listdir("projects"), "aucun projet ne doit rester après un refus"


@pytest.mark.parametrize("encodage", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_modele_sain_importe_quel_que_soit_l_encodage(client, encodage):
    """L'EPANET classique de Windows écrit les accents en cp1252 : l'import était refusé."""
    reponse = _importer(client, MODELE.replace("\n", "\r\n").encode(encodage))
    assert reponse.status_code == 200, reponse.get_json()
    assert (reponse.get_json()["nodes_count"], reponse.get_json()["links_count"]) == (3, 2)
    projet = os.path.join("projects", reponse.get_json()["project_id"])
    profil = json.dumps(json.load(open(os.path.join(projet, "config", "network_profile.json"), encoding="utf-8")), ensure_ascii=False)
    assert "R?servoir" not in profil and "Rservoir" not in profil


@pytest.mark.parametrize("contenu", [b"", b"bonjour\n", b"PK\x03\x04\x00\x00" + bytes(range(256)) * 9])
def test_fichier_qui_n_est_pas_un_modele(client, contenu):
    reponse = _importer(client, contenu)
    assert reponse.status_code == 400
    assert "Fichier, Exporter, Réseau" in reponse.get_json()["error"]


def test_titres_de_section_ecrits_autrement(tmp_path):
    """EPANET lit « [Junctions] » ou « [pipes] ;texte » : nos lecteurs n'y voyaient aucun nœud."""
    ecrit = MODELE.replace("[JUNCTIONS]", "[Junctions]").replace("[PIPES]", "  [pipes]  ;conduites")
    fichier = tmp_path / "m.inp"
    fichier.write_text(ecrit, encoding="utf-8")
    assert refus_epanet(fichier) == []
    normaliser_modele(fichier)
    assert fichier.read_text(encoding="utf-8") == MODELE
    noeuds, conduites, _ = parse_inp_file(str(fichier))
    assert (len(noeuds), len(conduites)) == (3, 2)


def test_modele_deja_propre_inchange_a_l_octet(tmp_path):
    contenu = (MODELE + "[VSD_PUMPS]\n P9 1\n").replace("\n", "\r\n").encode("utf-8")
    fichier = tmp_path / "m.inp"
    fichier.write_bytes(contenu)
    normaliser_modele(fichier)
    assert fichier.read_bytes() == contenu


def test_section_inconnue_n_est_pas_un_refus(tmp_path):
    fichier = tmp_path / "m.inp"
    fichier.write_text(MODELE.replace("[END]", "[VSD_PUMPS]\n P9 1\n[END]"), encoding="utf-8")
    assert refus_epanet(fichier) == []


def test_un_projet_existant_fautif_n_est_plus_calcule_sur_un_autre_reseau(tmp_path):
    """EPyT retirait la conduite fautive et calculait le reste : J1 passait de 24,5 à 41,4 m sans avertissement."""
    from core.epanet_interface import charger_reseau
    fichier = tmp_path / "m.inp"
    fichier.write_text(FAUTIFS["noeud_manquant"][0], encoding="utf-8")
    with pytest.raises(ModeleRefuse, match="nœud inconnu : J2"):
        charger_reseau(str(fichier))
    fichier.write_text(MODELE, encoding="utf-8")
    reseau = charger_reseau(str(fichier))
    try:
        assert list(reseau.getNodeNameID()) == ["J1", "J2", "Réservoir"]
    finally:
        reseau.unload()


def test_message_court_quand_les_erreurs_sont_nombreuses():
    texte = message_refus([f"raison {i}" for i in range(12)])
    assert "raison 4" in texte and "raison 5" not in texte and texte.endswith("… et 7 autres.")


def test_corriger_les_unites_d_un_modele_fautif_dit_pourquoi_c_est_impossible(client):
    from core.correction_unites import CorrectionImpossible
    from web_core.web_routes_qualite import _verifier_par_epanet
    with client.application.app_context(), pytest.raises(CorrectionImpossible, match="nœud inconnu : J2"):
        _verifier_par_epanet(FAUTIFS["noeud_manquant"][0].encode("utf-8"))

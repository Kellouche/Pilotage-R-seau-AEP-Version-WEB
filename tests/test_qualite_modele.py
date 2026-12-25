"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Qualité du modèle (core/qualite_modele.py et /modele/<projet>) : classes tirées des valeurs du
        fichier, constats sur les unités sans jamais juger un diamètre, matériau jamais deviné, page
        cloisonnée par organisation, fichier d'origine jamais modifié.
"""

from pathlib import Path

import pytest

from core.qualite_modele import CLASSES_MAX, analyser, classer, materiau
from tests.test_route_network_data import _entetes, client_reseau  # noqa: F401 (fixture)
from web_core import web_routes_qualite

RACINE = Path(__file__).resolve().parents[1]


def _modele(tmp_path, unite="CMH", formule="H-W", longueur=100.0, diametres=(40,), rugosite=130.0, pas=100.0, fin=";"):
    """Conduites en ligne, espacées de `pas` sur le plan."""
    n = 10
    conduites = "\n".join(f" P{i} N{i} N{i + 1} {longueur} {diametres[i % len(diametres)]} {rugosite} 0 Open {fin}" for i in range(n))
    noeuds = "\n".join(f" N{i} 10" for i in range(1, n + 1))
    points = "\n".join(f" N{i} {i * pas} 50" for i in range(n + 1))
    chemin = tmp_path / "modele.inp"
    chemin.write_text(f"[JUNCTIONS]\n{noeuds}\n[RESERVOIRS]\n N0 100\n[PIPES]\n{conduites}\n[OPTIONS]\n Units {unite}\n"
                      f" Headloss {formule}\n[COORDINATES]\n{points}\n[END]\n", encoding="utf-8")
    return chemin


def _codes(analyse, niveau="verifier"):
    return [c["code"] for c in analyse["constats"] if c["niveau"] == niveau]


def test_petits_diametres_jamais_signales(tmp_path):
    analyse = analyser(_modele(tmp_path, diametres=(20, 25, 32, 40)))
    assert _codes(analyse) == []
    assert _codes(analyse, "ok") == ["unites_coherentes"]


@pytest.mark.parametrize("reglages,attendu", [
    ({"longueur": 328.08}, "longueurs_pieds"),
    ({"unite": "GPM", "longueur": 30.48, "diametres": (6, 8)}, "longueurs_metres"),
    ({"diametres": (4, 6, 8)}, "diametres_pouces"),
    ({"diametres": (0.1, 0.15)}, "diametres_metres"),
    ({"unite": "GPM", "diametres": (100, 150)}, "diametres_millimetres"),
    ({"rugosite": 0.1}, "rugosite_formule"),
    ({"formule": "D-W", "rugosite": 130}, "rugosite_formule"),
    ({"diametres": (0, 100)}, "diametre_nulle"),
])
def test_contradiction_signalee(tmp_path, reglages, attendu):
    assert _codes(analyser(_modele(tmp_path, **reglages))) == [attendu]


@pytest.mark.parametrize("reglages", [
    {"unite": "GPM", "diametres": (4, 6, 8)},              # modèle américain ordinaire
    {"unite": "CFS", "diametres": (60, 132, 180, 204)},    # grands tunnels, en pouces
    {"formule": "D-W", "rugosite": 0.1},
    {"formule": "C-M", "rugosite": 0.012},
    {"longueur": 737},                                     # plan qui n'est pas à l'échelle
])
def test_modele_coherent_sans_alerte(tmp_path, reglages):
    assert _codes(analyser(_modele(tmp_path, **reglages))) == []


def test_plan_hors_echelle_dit_tel_quel(tmp_path):
    texte = analyser(_modele(tmp_path, longueur=737))["constats"][0]["texte"]
    assert "n'est pas à l'échelle" in texte


def test_rugosite_unique_est_une_information(tmp_path):
    assert "rugosite_unique" in _codes(analyser(_modele(tmp_path)), "info")


def test_modele_americain_affiche_en_metrique(tmp_path):
    conduite = analyser(_modele(tmp_path, unite="GPM", longueur=100, diametres=(4,)))["conduites"][0]
    assert conduite["diametre_mm"] == pytest.approx(101.6)
    assert conduite["longueur_m"] == pytest.approx(30.48)


def test_classes_completes_et_bornees():
    valeurs = [float(v) for v in range(1, 500)] + [None]
    classes, rangs = classer(valeurs, "m")
    assert 2 <= len(classes) <= CLASSES_MAX
    assert rangs[-1] is None and set(rangs[:-1]) == set(range(len(classes)))
    assert rangs[:-1] == sorted(rangs[:-1])


def test_diametres_voisins_regroupes_par_valeur():
    classes, _ = classer([50.0] * 40 + [100.0] * 30 + [150.0] * 30 + [200.0] * 20 + [250.0] * 20 + [300.0] * 20 + [400.0, 500.0], "mm")
    assert [c["libelle"] for c in classes][-1] == "400 à 500 mm"
    assert len(classes) == CLASSES_MAX


def test_totaux_des_themes_egaux_au_modele(tmp_path):
    analyse = analyser(RACINE / "projects" / "SC2026-Base" / "data" / "SC2026-Base.inp")
    assert analyse["nombre"] == len(analyse["conduites"]) > 0
    for theme in analyse["themes"]:
        assert sum(c["nombre"] for c in theme["classes"]) == analyse["nombre"]
        assert sum(c["lineaire_m"] for c in theme["classes"]) == pytest.approx(analyse["lineaire_m"])
        assert len(theme["rangs"]) == analyse["nombre"]


@pytest.mark.parametrize("texte,attendu", [
    ("Conduite PEHD DN 110", "PEHD"), ("fonte ductile", "Fonte"), ("PE100", "PEHD"), ("béton", "Béton"),
    ("", None), ("Rue de la Paix", None), ("ACCES NORD", None), ("raccord PVC sur acier", None),
])
def test_materiau_lu_jamais_devine(texte, attendu):
    assert materiau(texte) == attendu


def test_route_cloisonnee_et_modele_intact(client_reseau, monkeypatch, tmp_path):  # noqa: F811
    client, cles = client_reseau
    inp = _modele(tmp_path, longueur=328.08)
    avant = inp.read_bytes()
    monkeypatch.setattr(web_routes_qualite, "find_inp_file", lambda projet: str(inp) if projet == "reseau-a" else None)

    donnees = client.get("/modele/reseau-a/qualite", headers=_entetes(cles["a"])).get_json()
    assert donnees["success"] and [t["cle"] for t in donnees["themes"]] == ["diametre", "longueur", "rugosite", "materiau"]
    seuls = client.get("/modele/reseau-a/qualite?constats=1", headers=_entetes(cles["a"])).get_json()
    assert set(seuls) == {"success", "constats"}
    for chemin in ("/modele/reseau-a", "/modele/reseau-a/qualite"):
        assert client.get(chemin, headers=_entetes(cles["b"])).status_code == 404
    assert client.get("/modele/reseau-b/qualite", headers=_entetes(cles["b"])).status_code == 404
    page = client.get("/modele/reseau-a", headers=_entetes(cles["a"]))
    assert page.status_code == 200 and "Qualité du modèle" in page.get_data(as_text=True)
    assert inp.read_bytes() == avant

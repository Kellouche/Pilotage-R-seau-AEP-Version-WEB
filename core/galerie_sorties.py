"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-26
Objet : Galerie des sorties graphiques — classement des figures produites par le calcul.
        Titres français et thèmes dans l'ordre de lecture unique (pressions, vitesses, chemins
        critiques, interventions, annexes), doublons repérés par empreinte, figures écartées (méthode défectueuse,
        en attente de correction : roadmap phase 6c) et vignettes WebP mises en cache.
        Aucun calcul hydraulique ici : seulement la lecture des fichiers existants.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import re
import tempfile
from pathlib import Path
from typing import Callable, Iterable

from PIL import Image

EXTENSIONS_IMAGES = (".png", ".jpg", ".jpeg")
LARGEUR_VIGNETTE = 640

# Ordre de lecture unique (galerie, note et page de résultats) : ce qu'on observe, par grandeur,
# puis pourquoi, que faire, et les pièces à consulter au besoin.
THEMES = (
    ("pressions", "Pressions"),
    ("vitesses", "Vitesses"),
    ("chemins", "Chemins critiques"),
    ("interventions", "Interventions"),
    ("annexes", "Annexes"),
)
# Une figure plus ancienne que la plus récente de plus de cet écart vient d'un calcul antérieur
# (les sorties ne sont pas vidées entre deux simulations).
ECART_CALCUL_ANTERIEUR_S = 3600

# [motif du nom de fichier, thème, titre, sous-titre ({0} = source captée par le motif)]
# Les identifiants de source peuvent contenir des tirets (R-1) : les motifs les acceptent.
REGLES = (
    (r"carte_heures_sous_seuil", "pressions", "Heures sous la pression minimale", "nombre d'heures où chaque nœud manque de pression"),
    (r"non_conformites", "pressions", "Non-conformités de pression", "situation actuelle sur la période simulée"),
    (r"pressions_enveloppe", "pressions", "Pressions horaires", "enveloppe : 10e-90e centile, médiane, maximum"),
    (r"pression_noeud_defavorable", "pressions", "Nœud le plus défavorable", "pression horaire du nœud de plus basse pression"),
    (r"vitesses_carte_classes", "vitesses", "Classes de vitesse de pointe", "vitesse maximale de chaque conduite"),
    (r"vitesses_enveloppe", "vitesses", "Vitesses horaires", "enveloppe : 10e-90e centile, médiane, maximum"),
    (r"vitesses_lineaire_classes", "vitesses", "Répartition du linéaire", "par classe de vitesse de pointe"),
    (r"branches_critiques_.*_source_(.+?)$", "chemins", "Chemins critiques", "source {0} seule, les autres fermées"),
    (r"branches_critiques_", "chemins", "Chemins critiques", "toutes les sources ensemble"),
    (r"carte_profils_chute_pression_(.+)$", "chemins", "Chute de pression le long des chemins", "source {0}"),
    (r"ligne_piezometrique", "chemins", "Ligne piézométrique", "charge et terrain le long du trajet de l'eau"),
    (r"profil_pdc_profils_chute_pression_ensemble_(.+)$", "chemins", "Profil de perte de charge", "source {0}, sources ensemble"),
    (r"profil_pdc_profils_chute_pression_source_(.+?)_\1$", "chemins", "Profil de perte de charge", "source {0} seule"),
    (r"profil_pdc_ensemble_(.+)$", "chemins", "Profil de perte de charge", "source {0}, sources ensemble"),
    (r"profil_pdc_source_(.+)$", "chemins", "Profil de perte de charge", "source {0} seule"),
    (r"recommandations", "interventions", "Carte des interventions", "lieux, actions, ordre et effet calculé"),
)

# Figures retirées de la galerie : la méthode qui les produit est à corriger (roadmap phase 6c).
# Les fichiers restent dans le dossier du projet ; ils ne sont simplement plus présentés.
ECARTEES = (
    (r"equilibre_zones_pression_vitesse", "Équilibre pression et vitesse",
     "valeurs fictives : la figure n'est pas tracée à partir du calcul"),
    (r"carte_comparatif_pression_distance", "Pression selon la distance à la source",
     "pressions manquantes remplacées par le seuil et chemin tracé à vol d'oiseau"),
    (r"croisement_temporel_spatial", "Croisement temporel et spatial",
     "étiquettes superposées, figure illisible"),
    (r"scatter_pression_vitesse", "Pression et vitesse de tous les nœuds",
     "aucune décision d'exploitation ne s'en déduit"),
    (r"schema_reseau_initial", "Schéma initial du réseau",
     "remplacé par le plan interactif de la page de résultats"),
    (r"pressure_time_series", "Pressions horaires des jonctions les plus basses",
     "doublon de « Pressions horaires » et du nœud le plus défavorable ; 12 courbes indiscernables"),
    (r"velocity_time_series", "Vitesses horaires des conduites les plus rapides",
     "doublon de « Vitesses horaires » ; 12 courbes indiscernables"),
)

_RANG_THEME = {cle: i for i, (cle, _) in enumerate(THEMES)}
_DOSSIER_CACHE = Path(tempfile.gettempdir()) / "hydropilot" / "vignettes"
_MEMO_EMPREINTES: dict[tuple, tuple[str, tuple[int, int]]] = {}


def est_image(chemin: str) -> bool:
    return chemin.lower().endswith(EXTENSIONS_IMAGES)


def chemin_sur(chemin: str) -> bool:
    """Chemin relatif au dossier outputs, sans remontée ni lecteur."""
    morceaux = chemin.replace("\\", "/").split("/")
    return bool(chemin) and not chemin.startswith(("/", "\\")) and ":" not in chemin and ".." not in morceaux


def decrire(chemin: str) -> dict:
    """Titre, sous-titre et thème d'une figure d'après son nom ; « ecartee » si retirée."""
    nom = Path(chemin).stem
    for motif, titre, raison in ECARTEES:
        if re.search(motif, nom):
            return {"ecartee": True, "titre": titre, "raison": raison}
    for rang, (motif, theme, titre, sous) in enumerate(REGLES):
        trouve = re.search(motif, nom)
        if trouve:
            source = trouve.group(1) if trouve.groups() else ""
            return {"ecartee": False, "theme": theme, "titre": titre, "sous": sous.format(source), "rang": rang}
    libelle = nom.replace("_", " ").strip()
    return {"ecartee": False, "theme": "annexes", "titre": libelle[:1].upper() + libelle[1:], "sous": "", "rang": len(REGLES)}


# Courbes et carte des interventions que la page dessine elle-même avec le dernier calcul : toujours proposées, sans fichier image.
COURBES_DE_LA_PAGE = ("pressions_enveloppe.png", "pression_noeud_defavorable.png", "vitesses_enveloppe.png",
                      "vitesses_lineaire_classes.png", "ligne_piezometrique_chemin_critique.png", "recommandations.png")
# La page y montre plus que l'image du calcul : trois répartitions au lieu d'une.
SOUS_TITRES_DE_LA_PAGE = {"vitesses_lineaire_classes.png": "par vitesse, diamètre et rugosité"}


def courbes_de_la_page() -> list[dict]:
    """Titre, thème et rang des courbes toujours proposées ; la page les affiche si le calcul a des séries horaires."""
    courbes = [{"chemin": nom, **decrire(nom)} for nom in COURBES_DE_LA_PAGE]
    for courbe in courbes:
        courbe["sous"] = SOUS_TITRES_DE_LA_PAGE.get(courbe["chemin"], courbe["sous"])
    return courbes


def empreinte_et_dimensions(octets: bytes) -> tuple[str, tuple[int, int]]:
    with Image.open(io.BytesIO(octets)) as image:
        dimensions = image.size
    return hashlib.sha1(octets).hexdigest(), dimensions


def empreinte_memorisee(cle: tuple, lire: Callable[[], bytes]) -> tuple[str, tuple[int, int]]:
    """Empreinte et dimensions, mémorisées par (projet, chemin, taille, date) pour ne relire que les fichiers changés."""
    if cle not in _MEMO_EMPREINTES:
        _MEMO_EMPREINTES[cle] = empreinte_et_dimensions(lire())
    return _MEMO_EMPREINTES[cle]


def vignette(octets: bytes, largeur: int = LARGEUR_VIGNETTE) -> bytes:
    """Vignette WebP de la largeur demandée, mise en cache par empreinte du contenu."""
    cle = hashlib.sha1(octets).hexdigest()
    fichier = _DOSSIER_CACHE / f"{cle}_{largeur}.webp"
    if fichier.exists():
        return fichier.read_bytes()
    with Image.open(io.BytesIO(octets)) as image:
        image = image.convert("RGB")
        image.thumbnail((largeur, largeur * 4), Image.Resampling.LANCZOS)
        tampon = io.BytesIO()
        image.save(tampon, format="WEBP", quality=82, method=4)
    donnees = tampon.getvalue()
    try:
        _DOSSIER_CACHE.mkdir(parents=True, exist_ok=True)
        fichier.write_bytes(donnees)
    except OSError:
        pass   # cache facultatif : la vignette est renvoyée même si l'écriture échoue
    return donnees


def classer(images: Iterable[dict]) -> dict:
    """
    images : [{chemin, taille, empreinte, dimensions, date}] (chemins relatifs au dossier outputs,
    date = horodatage du fichier ou None). Retourne {figures, doublons, ecartees, themes} ;
    figures triées par thème puis par règle ; celles d'un calcul antérieur regroupées à la fin.
    """
    images = list(images)
    dates = [i["date"] for i in images if i.get("date")]
    plus_recente = max(dates) if dates else None
    vues: dict[str, str] = {}
    figures, doublons, ecartees = [], [], []
    for image in sorted(images, key=lambda i: i["chemin"]):
        description = decrire(image["chemin"])
        if description["ecartee"]:
            ecartees.append({"chemin": image["chemin"], "titre": description["titre"], "raison": description["raison"]})
            continue
        if image["empreinte"] in vues:
            doublons.append({"chemin": image["chemin"], "identique_a": vues[image["empreinte"]]})
            continue
        vues[image["empreinte"]] = image["chemin"]
        if plus_recente and image.get("date") and image["date"] < plus_recente - ECART_CALCUL_ANTERIEUR_S:
            jour = dt.datetime.fromtimestamp(image["date"]).strftime("%d/%m/%Y")
            description["theme"] = "annexes"
            description["sous"] = ", ".join(x for x in (description["sous"], f"calcul du {jour}") if x)
        figures.append({**image, **description})
    figures.sort(key=lambda f: (_RANG_THEME.get(f["theme"], len(THEMES)), f["rang"], f["chemin"]))
    presents = {f["theme"] for f in figures}
    return {
        "figures": figures,
        "doublons": doublons,
        "ecartees": ecartees,
        "themes": [{"cle": cle, "libelle": libelle} for cle, libelle in THEMES if cle in presents],
        "courbes": courbes_de_la_page(),
        "libelles_themes": [{"cle": cle, "libelle": libelle} for cle, libelle in THEMES],
    }

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Contrôle d'un modèle .inp avant de s'en servir. EPANET dit s'il l'accepte et, sinon, à quelle ligne ; le fichier déposé
        est ramené à une seule écriture (UTF-8, titres de section en majuscules), sans changer une seule valeur.
"""

import hashlib
import re
import tempfile
from pathlib import Path

LIGNES_CITEES = 5
SECTIONS = {
    'TITLE', 'JUNCTIONS', 'RESERVOIRS', 'TANKS', 'PIPES', 'PUMPS', 'VALVES', 'CONTROLS', 'RULES', 'DEMANDS', 'SOURCES', 'EMITTERS',
    'PATTERNS', 'CURVES', 'QUALITY', 'STATUS', 'ROUGHNESS', 'ENERGY', 'REACTIONS', 'MIXING', 'REPORT', 'TIMES', 'OPTIONS',
    'COORDINATES', 'VERTICES', 'LABELS', 'BACKDROP', 'TAGS', 'END', 'LEAKAGE',
}
_SECTION_INCONNUE = '299'   # « [VSD_PUMPS] » : EPANET la saute et lit le reste
# Erreurs de saisie d'EPANET 2.2 et 2.3 (manuel, annexe B).
_CAUSES = {
    201: "ligne incomplète ou mal écrite", 202: "nombre illisible ou interdit : {mot}", 203: "nœud inconnu : {mot}",
    204: "conduite, pompe ou vanne inconnue : {mot}", 205: "profil horaire inconnu : {mot}", 206: "courbe inconnue : {mot}",
    207: "commande appliquée à un clapet anti-retour", 208: "limites de pression interdites", 209: "valeur interdite pour le nœud : {mot}",
    211: "valeur interdite pour la conduite, la pompe ou la vanne : {mot}", 213: "valeur interdite pour l'option : {mot}",
    214: "ligne trop longue", 215: "identifiant utilisé deux fois : {mot}", 216: "pompe inconnue : {mot}",
    217: "données d'énergie de pompe interdites", 219: "vanne reliée directement à un réservoir",
    220: "vannes incompatibles reliées entre elles", 222: "élément relié au même nœud à ses deux bouts",
    223: "le réseau n'a pas assez de nœuds", 224: "le réseau n'a ni réservoir ni bâche", 225: "niveaux de réservoir incohérents : {mot}",
    226: "pompe sans courbe ni puissance : {mot}", 227: "courbe de pompe inutilisable : {mot}",
    230: "les abscisses de la courbe ne sont pas croissantes : {mot}", 233: "nœud relié à rien : {mot}",
    250: "nœud ou élément mal désigné", 252: "identifiant trop long (31 caractères au plus) ou interdit : {mot}",
}
_ERREUR = re.compile(r'Error (\d{3}):\s*(.*)')


_ACCEPTES: set[bytes] = set()   # modèles déjà acceptés dans ce processus


class ModeleRefuse(ValueError):
    """EPANET refuse ce modèle ; le message dit pourquoi, ligne à l'appui."""


def normaliser_modele(chemin) -> None:
    """Réécrit le fichier en UTF-8 avec les titres de section d'EPANET, seulement si c'est nécessaire.

    L'EPANET classique de Windows écrit les accents dans le jeu de caractères du poste (« Réservoir ») et accepte
    « [Pipes] » : les lecteurs du logiciel n'attendent que l'UTF-8 et les majuscules.
    """
    fichier = Path(chemin)
    brut = fichier.read_bytes()
    if brut[:2] in (b'\xff\xfe', b'\xfe\xff'):
        texte = brut.decode('utf-16')
    elif b'\x00' in brut:
        raise ModeleRefuse("Ce fichier n'est pas un modèle EPANET au format texte. Dans EPANET, utilisez Fichier, Exporter, Réseau.")
    else:
        try:
            texte = brut.decode('utf-8-sig')
        except UnicodeDecodeError:
            texte = brut.decode('cp1252', errors='replace')

    texte = re.sub(r'(?m)^[ \t]*\[(\w+)\][ \t]*(?:;[^\r\n]*)?(?=\r?$)',
                   lambda m: f"[{m[1].upper()}]" if m[1].upper() in SECTIONS else m[0], texte)
    propre = texte.encode('utf-8')
    if propre != brut:
        fichier.write_bytes(propre)


def refus_epanet(chemin, pret_au_calcul: bool = True) -> list[str]:
    """Raisons pour lesquelles EPANET refuse ce modèle ; liste vide s'il l'accepte.

    `pret_au_calcul` : vérifie aussi que le réseau a une source et que ses nœuds sont reliés.
    """
    from epyt.src.epanet_cffi_compat import ffi
    from epyt.src.epanetapi import epanetapi
    biblio, adresse = epanetapi()._lib, ffi.new('EN_Project *')   # projet à part : un réseau déjà ouvert n'est pas touché
    with tempfile.TemporaryDirectory(prefix='hp_controle_', ignore_cleanup_errors=True) as dossier:
        rapport = Path(dossier) / 'rapport.txt'
        biblio.EN_createproject(adresse)
        projet = adresse[0]
        try:
            code = biblio.EN_open(projet, str(chemin).encode(), str(rapport).encode(), b'')
            if code < 100 and pret_au_calcul:   # réseau sans source ou nœud isolé : EPANET ne le voit qu'en préparant le calcul
                code = biblio.EN_openH(projet)
                biblio.EN_closeH(projet)
            biblio.EN_close(projet)
        finally:
            biblio.EN_deleteproject(projet)
        if code < 100:
            return []
        lignes = rapport.read_text(encoding='utf-8', errors='replace').splitlines() if rapport.exists() else []
    raisons = []
    for i, ligne in enumerate(lignes):
        trouve = _ERREUR.search(ligne)
        if not trouve or trouve[1] == '200':
            continue
        section = re.search(r'\[(\w+)\]', trouve[2])
        if trouve[1] == _SECTION_INCONNUE:   # « [PIPE] » : faute de frappe, tout son contenu serait perdu
            voisine = next((s for s in sorted(SECTIONS) if section and s[:4] == section[1][:4].upper()), None)
            if voisine:
                raisons.append(f"titre de section inconnu : [{section[1]}] ; écrivez [{voisine}]")
            continue
        suite = lignes[i + 1].strip() if section and i + 1 < len(lignes) and not _ERREUR.search(lignes[i + 1]) else ''
        raisons.append(_raison(int(trouve[1]), trouve[2], section[1] if section else '', suite))
    if not raisons and code != 200:
        raisons.append(_CAUSES.get(code, f"erreur EPANET {code}").replace(' : {mot}', ''))
    return raisons


def _raison(code: int, texte: str, section: str, ligne: str) -> str:
    """« [PIPES], ligne « P2 J1 J2 500 80 » : nœud inconnu : J2 »."""
    mot = re.sub(r'^.*?(?:node|link|pattern|curve|value|label|name|pump|tank|option|property|property value)\s+(\S+)(?:\s+(?:in|has)\b.*)?$',
                 r'\1', texte.split(' in [')[0].strip(' :')) if ' ' in texte else ''
    cause = _CAUSES.get(code, texte.strip(' :')).replace(' : {mot}', f" : {mot}" if mot and ' ' not in mot else '')
    cite = ' '.join(ligne.split())[:90]
    lieu = f"[{section}], ligne « {cite} » : " if section and cite else ''
    return f"{lieu}{cause}"


def exiger_modele_accepte(chemin) -> None:
    """Lève ModeleRefuse si EPANET ne lit pas tout le fichier.

    EPyT rouvre un modèle fautif en sautant les lignes refusées ou en leur donnant une valeur par défaut (un diamètre de
    10 mm) : le calcul se faisait alors sur un autre réseau, sans que rien ne le dise.
    """
    empreinte = hashlib.sha256(Path(chemin).read_bytes()).digest()
    if empreinte in _ACCEPTES:
        return
    raisons = refus_epanet(chemin, pret_au_calcul=False)
    if raisons:
        raise ModeleRefuse(message_refus(raisons))
    _ACCEPTES.add(empreinte)


def message_refus(raisons: list[str]) -> str:
    """Texte à montrer : les premières raisons, puis le nombre de celles qui restent."""
    reste = len(raisons) - LIGNES_CITEES
    suite = [f"… et {reste} autre{'s' if reste > 1 else ''}."] if reste > 0 else []
    return "\n".join(["EPANET refuse ce modèle. Corrigez-le dans EPANET, puis importez-le de nouveau."] + raisons[:LIGNES_CITEES] + suite)

"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-26
Objet : Routes de la galerie des sorties graphiques (Blueprint) :
        - GET /galerie/<projet>/figures            : figures classées (thèmes, titres, doublons,
                                                     figures écartées) et documents du calcul ;
        - GET /galerie/<projet>/vignette/<chemin>  : vignette WebP d'une figure ;
        - GET /galerie/<projet>/plans              : données des cartes interactives (profils de
                                                     chute de pression par source, réseau futur
                                                     proposé, seuils, heure de pointe de la
                                                     demande lue dans le .inp) lues dans les
                                                     sorties du calcul, sans rien recalculer.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
        Lecture dans l'ArtifactStore de l'organisation, repli sur le dossier local du projet.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import tempfile
from pathlib import Path

from flask import Blueprint, Response, abort, g, jsonify

from core.auth_decorators import require_project_access
from core.galerie_sorties import chemin_sur, classer, empreinte_et_dimensions, empreinte_memorisee, est_image, vignette
from core.inp_parser import parse_inp_file
from core.modele_inp import modele_du_calcul
from core.project_manager_saas import get_project_manager_saas

logger = logging.getLogger(__name__)

bp_galerie = Blueprint('galerie', __name__)

DOSSIERS_DOCUMENTS = ('rapports', 'logs')


def _org_id() -> str | None:
    org = getattr(g, 'current_org', None)
    return str(org.id) if org is not None and getattr(org, 'id', None) else None


def _fichiers_artifactstore(project_id: str) -> list[dict]:
    org_id = _org_id()
    if not org_id:
        return []
    gestionnaire = get_project_manager_saas()
    try:
        cles = gestionnaire.list_project_artifacts(org_id=org_id, project_id=project_id, prefix='outputs/')
    except Exception as erreur:   # stockage indisponible : repli sur le dossier local
        logger.warning("Listage ArtifactStore échoué (%s) : %s", project_id, erreur)
        return []
    fichiers = []
    for cle in cles:
        chemin = cle[len('outputs/'):] if cle.startswith('outputs/') else cle
        if chemin_sur(chemin):
            fichiers.append({
                'chemin': chemin, 'taille': 0, 'cle': None, 'date': None,
                'lire': (lambda c=chemin: gestionnaire.get_project_artifact(org_id, project_id, f'outputs/{c}') or b''),
            })
    return fichiers


def _fichiers_locaux(project_id: str) -> list[dict]:
    racine = Path('projects') / project_id / 'outputs'
    if not racine.is_dir():
        return []
    fichiers = []
    for fichier in racine.rglob('*'):
        if not fichier.is_file():
            continue
        etat = fichier.stat()
        chemin = fichier.relative_to(racine).as_posix()
        fichiers.append({
            'chemin': chemin, 'taille': etat.st_size, 'date': etat.st_mtime,
            'cle': (project_id, chemin, etat.st_size, etat.st_mtime_ns),
            'lire': fichier.read_bytes,
        })
    return fichiers


def _fichiers(project_id: str) -> list[dict]:
    return _fichiers_artifactstore(project_id) or _fichiers_locaux(project_id)


@bp_galerie.route('/galerie/<project_id>/figures')
@require_project_access(min_role='viewer')
def figures(project_id):
    """Figures du calcul classées pour la galerie, et documents texte du dossier des sorties."""
    fichiers = _fichiers(project_id)
    if not fichiers and not (Path('projects') / project_id).is_dir():
        return jsonify({'error': f"Projet « {project_id} » introuvable."}), 404

    images, documents = [], []
    for f in fichiers:
        if est_image(f['chemin']):
            try:
                if f['cle']:
                    empreinte, dimensions = empreinte_memorisee(f['cle'], f['lire'])
                    taille = f['taille']
                else:
                    octets = f['lire']()
                    empreinte, dimensions = empreinte_et_dimensions(octets)
                    taille = len(octets)
            except Exception as erreur:   # image illisible : ignorée plutôt que de casser la galerie
                logger.warning("Figure illisible %s/%s : %s", project_id, f['chemin'], erreur)
                continue
            images.append({
                'chemin': f['chemin'], 'taille': taille, 'empreinte': empreinte, 'dimensions': list(dimensions), 'date': f['date'],
                'url': f'/outputs/{project_id}/{f["chemin"]}',
                'vignette': f'/galerie/{project_id}/vignette/{f["chemin"]}',
            })
        elif f['chemin'].split('/')[0] in DOSSIERS_DOCUMENTS:
            documents.append({'chemin': f['chemin'], 'taille': f['taille'], 'url': f'/outputs/{project_id}/{f["chemin"]}'})

    resultat = classer(images)
    resultat['documents'] = sorted(documents, key=lambda d: d['chemin'])
    return jsonify(resultat)


@bp_galerie.route('/galerie/<project_id>/vignette/<path:chemin>')
@require_project_access(min_role='viewer')
def vignette_figure(project_id, chemin):
    """Vignette WebP (640 px de large) d'une figure du dossier des sorties."""
    if not chemin_sur(chemin) or not est_image(chemin):
        abort(404)
    fichier = next((f for f in _fichiers(project_id) if f['chemin'] == chemin), None)
    if fichier is None:
        abort(404)
    try:
        donnees = vignette(fichier['lire']())
    except Exception as erreur:
        logger.warning("Vignette impossible %s/%s : %s", project_id, chemin, erreur)
        abort(404)
    reponse = Response(donnees, mimetype='image/webp')
    reponse.headers['Cache-Control'] = 'private, max-age=3600'
    return reponse


# ---------------------------------------------------------------------------
# Cartes interactives : données déjà écrites par le calcul, jamais recalculées
# ---------------------------------------------------------------------------

PREFIXE_PROFILS = 'courbes/pression_vitesse/profils_chute_pression_'
CHEMIN_BILAN_EPANET = 'courbes/pression_vitesse/profils_bilan_epanet.json'


def _charger_resultats(project_id: str) -> dict:
    """Résultats du projet (ArtifactStore de l'organisation, repli sur le dossier local)."""
    org_id = _org_id()
    if org_id:
        try:
            from core.results_manager_saas import get_results_manager_saas
            return get_results_manager_saas().load_results(org_id=org_id, project_id=project_id, load_export=True)
        except Exception as erreur:
            logger.info("Résultats absents de l'ArtifactStore (%s) : repli local", erreur)
    from core.results_manager import ResultsNotFoundError, load_results
    try:
        return load_results(Path('projects') / project_id, load_export=True)
    except ResultsNotFoundError:
        return {}


def _bilan_epanet(project_id: str) -> dict:
    """Avertissements EPANET par scénario de chemins ({} si le calcul est antérieur à leur conservation)."""
    for fichier in _fichiers(project_id):
        if fichier['chemin'] == CHEMIN_BILAN_EPANET:
            try:
                bilan = json.loads(fichier['lire']().decode('utf-8-sig'))
                return bilan if isinstance(bilan, dict) else {}
            except Exception as erreur:
                logger.warning("Bilan EPANET illisible %s : %s", project_id, erreur)
    return {}


def _profils_chute_pression(project_id: str) -> list[dict]:
    """Profils de chute de pression par source, groupés par (scénario, source, cible)."""
    profils = []
    fichiers = sorted(
        (f for f in _fichiers(project_id)
         if f['chemin'].startswith(PREFIXE_PROFILS) and f['chemin'].endswith('.csv')),
        key=lambda f: f['chemin'],
    )
    for fichier in fichiers:
        try:
            texte = fichier['lire']().decode('utf-8-sig')
        except Exception as erreur:
            logger.warning("Profil illisible %s/%s : %s", project_id, fichier['chemin'], erreur)
            continue
        groupes: dict[tuple, dict] = {}
        for ligne in csv.DictReader(io.StringIO(texte)):
            cle = (ligne.get('scenario', ''), ligne.get('source', ''), ligne.get('cible', ''))
            groupe = groupes.setdefault(cle, {
                'fichier': Path(fichier['chemin']).name,
                'scenario': cle[0], 'source': cle[1], 'cible': cle[2], 'heure_h': _dixieme(ligne.get('heure_h')), 'points': [],
            })
            groupe['points'].append({
                'noeud': ligne.get('noeud', ''),
                'segment': ligne.get('segment', ''),
                'distance_km': _dixieme(ligne.get('distance_km')),
                'pression_m': _dixieme(ligne.get('pression_m')),
                'chute_m': _dixieme(ligne.get('chute_pression_m')),
            })
        profils.extend(groupes.values())
    return profils


def _dixieme(valeur):
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _resoudre_inp_projet(project_id: str, chemin) -> Path | None:
    """Chemin d'un .inp confiné au dossier du projet ; None s'il en sort ou n'existe pas."""
    if not chemin:
        return None
    racine = (Path('projects') / project_id).resolve()
    brut = Path(str(chemin))
    candidats = [brut] if brut.is_absolute() else [brut, Path('projects') / project_id / brut]
    for candidat in candidats:
        try:
            resolu = candidat.resolve()
        except OSError:
            continue
        if (resolu == racine or racine in resolu.parents) and resolu.is_file():
            return resolu
    return None


def _lire_inp_artifact(project_id: str, nom: str) -> bytes | None:
    """Contenu d'un .inp du projet dans l'ArtifactStore (outputs/reseaux_futurs/ puis data/), par son nom."""
    org_id = _org_id()
    if not org_id:
        return None
    gestionnaire = get_project_manager_saas()
    for prefixe in ('outputs/reseaux_futurs/', 'data/'):
        try:
            cles = gestionnaire.list_project_artifacts(org_id=org_id, project_id=project_id, prefix=prefixe)
        except Exception:
            continue
        for cle in cles:
            if Path(cle).name == nom:
                return gestionnaire.get_project_artifact(org_id, project_id, cle)
    return None


def _nombre_de_regles(inp: Path) -> int:
    """Règles réellement écrites dans le modèle : une manœuvre annoncée sans règle n'a pas été simulée."""
    dans_regles, nombre = False, 0
    for ligne in inp.read_text(encoding='utf-8', errors='replace').splitlines():
        mot = ligne.split()[0].upper() if ligne.split() else ''
        if mot == '[END]':     # EPANET s'arrête là : des variantes anciennes portent leurs règles après cette ligne
            break
        if mot.startswith('['):
            dans_regles = mot == '[RULES]'
        elif dans_regles and mot == 'RULE':
            nombre += 1
    return nombre


def _reseau_futur(project_id: str, resultats: dict) -> dict | None:
    """Géométrie du réseau futur proposé et nombre de règles de son modèle, ou None si le .inp est inaccessible."""
    desktop = dict(resultats.get('desktop_result') or {})
    chemin = desktop.get('future_inp')
    if not chemin:
        return None

    geometrie = regles = None
    inp = _resoudre_inp_projet(project_id, chemin)
    if inp is not None:
        geometrie, regles = parse_inp_file(inp), _nombre_de_regles(inp)
    else:
        octets = _lire_inp_artifact(project_id, Path(str(chemin)).name)
        if octets:
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.inp', delete=False) as tmp:
                tmp.write(octets)
                chemin_temporaire = Path(tmp.name)
            try:
                geometrie, regles = parse_inp_file(chemin_temporaire), _nombre_de_regles(chemin_temporaire)
            finally:
                chemin_temporaire.unlink(missing_ok=True)
    if geometrie is None:
        return None

    nodes, links, coordinates = geometrie
    variante = None
    variantes = resultats.get('future_variants') or desktop.get('future_variants') or []
    retenue = ((desktop.get('kpis') or {}).get('comparatif_futur') or {}).get('selected_variant')
    for item in sorted((v for v in variantes if isinstance(v, dict)), key=lambda v: v.get('label') != retenue)[:1]:
        variante = {cle: item.get(cle) for cle in ('key', 'label', 'score', 'pressure_kpi', 'velocity_kpi')}
    return {'variante': variante, 'regles': regles, 'nodes': nodes, 'links': links, 'coordinates': coordinates}


def _pointe(project_id: str, resultats: dict) -> dict | None:
    """Heure de pointe de la demande (débit total maximal), lue dans le .inp du calcul ; None sinon."""
    chemin = (resultats.get('project_info') or {}).get('inp_path')
    inp = _resoudre_inp_projet(project_id, chemin)
    if inp is None:
        return None
    # Même modèle que les résultats : scénario et profil de demande changent la pointe.
    inp = modele_du_calcul(Path('projects') / project_id) or inp
    from core.figures_vitesses import pointe_demande
    try:
        heure, debit = pointe_demande(inp)
    except Exception:
        logger.warning("Heure de pointe illisible pour %s", project_id, exc_info=True)
        return None
    if heure is None:
        return None
    return {'heure': float(heure), 'debit': None if debit is None else float(debit)}


@bp_galerie.route('/galerie/<project_id>/plans')
@require_project_access(min_role='viewer')
def plans(project_id):
    """Données des cartes interactives : profils par source, réseau futur et seuils du calcul."""
    if getattr(g, 'project', None) is None and not (Path('projects') / project_id).is_dir():
        return jsonify({'error': f"Projet « {project_id} » introuvable."}), 404
    resultats = _charger_resultats(project_id)
    params = dict(resultats.get('params_used') or {})
    return jsonify({
        'seuils': {
            'pression_min': params.get('seuil'),
            'pression_max': params.get('seuil_max'),
            'vitesse_min': params.get('seuil_vitesse_min'),
            'vitesse_max': params.get('seuil_vitesse_max'),
        },
        'profils_chute_pression': _profils_chute_pression(project_id),
        'bilan_epanet': _bilan_epanet(project_id),
        'reseau_futur': _reseau_futur(project_id, resultats),
        'pointe': _pointe(project_id, resultats),
    })

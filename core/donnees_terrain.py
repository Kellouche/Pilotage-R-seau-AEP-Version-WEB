"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Données terrain d'un projet : lecture, validation, enregistrement et import. Chaque
        élément reçoit la grandeur qu'EPANET sait lui comparer (ADR 0010) : une pression à un
        nœud, un débit dans une conduite, un débit entrant à une source. La consommation mesurée
        d'un gros consommateur est la seule donnée de débit imposée à un nœud. Aucune valeur
        n'est complétée ni inventée.
"""

import csv
import io
import json
import math
import re
from datetime import datetime
from pathlib import Path

PRESSION, DEBIT_CONDUITE, DEBIT_ENTRANT = 'pression', 'debit', 'debit_entrant'
GRANDEUR_PAR_TYPE = {'noeud': PRESSION, 'conduite': DEBIT_CONDUITE, 'source': DEBIT_ENTRANT}
REPARTITIONS = ('constante', 'profil')
QUALITES_VALIDES = {'ok', 'valide', 'validé', 'admis', 'approved'}
M3H_PAR_LS = 3.6
MAX_LIGNES_IMPORT = 20000

_FICHIERS = {
    PRESSION: ('pressure_timeseries.csv', 'pression_bar'),   # nom de colonne historique ; valeurs en m
    DEBIT_ENTRANT: ('inlet_flow_timeseries.csv', 'debit_m3_h'),
    DEBIT_CONDUITE: ('debit_conduites.csv', 'debit_m3_h'),
}


class DonneesInvalides(ValueError):
    """Saisie refusée : erreurs = [{element, date_heure, message}]."""

    def __init__(self, erreurs):
        self.erreurs = erreurs
        super().__init__(erreurs[0]['message'] if erreurs else 'Données invalides.')


def dossier_terrain(projet) -> Path:
    return Path(projet) / 'inputs' / 'daily'


def inp_du_projet(projet):
    """Fichier .inp utilisé par le calcul (même règle que le lancement), ou None."""
    candidats = sorted((Path(projet) / 'data').glob('*.inp'))
    return candidats[0] if candidats else None


def sections_inp(inp_path) -> dict:
    """Lignes utiles (sans commentaire) de chaque section, découpées en mots."""
    sections, courante = {}, None
    for ligne in Path(inp_path).read_text(encoding='utf-8', errors='ignore').splitlines():
        texte = ligne.split(';', 1)[0].strip()
        if not texte:
            continue
        if texte.startswith('['):
            courante = texte.strip('[]').upper()
            sections.setdefault(courante, [])
        elif courante is not None:
            sections[courante].append(texte.split())
    return sections


def types_elements(inp_path) -> dict:
    """{identifiant: ('noeud' | 'source' | 'conduite', ...)} ; EPANET admet un nœud et une conduite homonymes."""
    s = sections_inp(inp_path)
    types = {}
    for section, genre in (('JUNCTIONS', 'noeud'), ('RESERVOIRS', 'source'), ('TANKS', 'source'),
                           ('PIPES', 'conduite'), ('PUMPS', 'conduite'), ('VALVES', 'conduite')):
        for mots in s.get(section, []):
            types[mots[0]] = types.get(mots[0], ()) + (genre,)
    return types


def nombre(valeur):
    """Nombre fini (virgule ou point décimal), sinon None."""
    if isinstance(valeur, bool) or valeur is None:
        return None
    try:
        x = float(str(valeur).strip().replace('\u202f', '').replace(' ', '').replace(',', '.'))
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def horodatage(valeur):
    """Date et heure normalisées « AAAA-MM-JJ HH:MM:SS », ou None."""
    if isinstance(valeur, datetime):
        return valeur.strftime('%Y-%m-%d %H:%M:%S')
    texte = str(valeur or '').strip().replace('T', ' ')
    for modele in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M'):
        try:
            return datetime.strptime(texte, modele).strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            continue
    return None


def valider_mesures(lignes, types) -> tuple:
    """(mesures, erreurs). Une mesure = {element, grandeur, date_heure, valeur} ; m ou l/s."""
    mesures, erreurs, vues = [], [], set()
    for i, ligne in enumerate(lignes or []):
        ligne = ligne if isinstance(ligne, dict) else {}
        element = str(ligne.get('element') or '').strip()
        quand, valeur = horodatage(ligne.get('date_heure')), nombre(ligne.get('valeur'))
        genres = types.get(element, ())
        demandee = str(ligne.get('grandeur') or '').strip().lower()
        if demandee:
            genres = tuple(g for g in genres if GRANDEUR_PAR_TYPE[g] == demandee)
        genre = genres[0] if len(genres) == 1 else None
        message = None
        if not types.get(element):
            message = f'« {element or "élément vide"} » n\'existe pas dans le modèle.'
        elif len(genres) > 1:
            message = f'{element} désigne un nœud et une conduite : précisez la grandeur (pression ou debit).'
        elif genre is None:
            message = f'{element} : grandeur sans rapport avec cet élément.'
        elif quand is None:
            message = f'{element} : date et heure attendues.'
        elif valeur is None:
            message = f'{element} : valeur numérique attendue.'
        elif genre == 'noeud' and valeur < 0:
            message = f'{element} : une pression relevée ne peut pas être négative.'
        elif (genre, element, quand) in vues:
            message = f'{element} : deux relevés à la même heure.'
        if message:
            erreurs.append({'ligne': ligne.get('ligne', i + 1), 'element': element,
                            'grandeur': GRANDEUR_PAR_TYPE.get(genre, ''), 'date_heure': str(ligne.get('date_heure') or ''), 'message': message})
            continue
        vues.add((genre, element, quand))
        mesures.append({'element': element, 'grandeur': GRANDEUR_PAR_TYPE[genre], 'date_heure': quand, 'valeur': valeur})
    mesures.sort(key=lambda m: (m['element'], m['grandeur'], m['date_heure']))
    return mesures, erreurs


def valider_consommateurs(lignes, types) -> tuple:
    """(consommateurs, erreurs) : consommation moyenne mesurée (l/s) d'un nœud et sa répartition."""
    sortie, erreurs, vus = [], [], set()
    for ligne in lignes or []:
        ligne = ligne if isinstance(ligne, dict) else {}
        noeud, debit = str(ligne.get('noeud') or '').strip(), nombre(ligne.get('debit_ls'))
        repartition = str(ligne.get('repartition') or 'constante')
        message = None
        if 'noeud' not in types.get(noeud, ()):
            message = f'« {noeud or "élément vide"} » n\'est pas un nœud de consommation du modèle.'
        elif noeud in vus:
            message = f'{noeud} : gros consommateur déclaré deux fois.'
        elif debit is None or debit <= 0:
            message = f'{noeud} : consommation moyenne positive attendue.'
        elif repartition not in REPARTITIONS:
            message = f'{noeud} : répartition inconnue.'
        if message:
            erreurs.append({'element': noeud, 'champ': 'consommateur', 'message': message})
            continue
        vus.add(noeud)
        sortie.append({'noeud': noeud, 'debit_ls': debit, 'repartition': repartition})
    return sortie, erreurs


def valider_profil(valeurs) -> tuple:
    """(24 facteurs ou liste vide, erreurs)."""
    if not valeurs:
        return [], []
    nombres = [nombre(v) for v in valeurs]
    if len(nombres) != 24 or any(v is None or v < 0 for v in nombres) or not sum(v or 0 for v in nombres):
        return [], [{'element': '', 'champ': 'profil', 'message': 'Profil horaire : 24 facteurs positifs attendus.'}]
    return nombres, []


def valider(corps, types) -> dict:
    """Données propres prêtes à enregistrer ; DonneesInvalides si une seule ligne est fausse."""
    corps = corps if isinstance(corps, dict) else {}
    mesures, erreurs = valider_mesures(corps.get('mesures'), types)
    consommateurs, erreurs_c = valider_consommateurs(corps.get('consommateurs'), types)
    profil, erreurs_p = valider_profil(corps.get('profil'))
    erreurs += erreurs_c + erreurs_p
    if erreurs:
        raise DonneesInvalides(erreurs)
    return {'mesures': mesures, 'consommateurs': consommateurs, 'profil': profil, 'caler': corps.get('caler') is True}


def _ecrire(chemin, texte):
    provisoire = chemin.with_name(chemin.name + '.tmp')
    provisoire.write_text(texte, encoding='utf-8')
    provisoire.replace(chemin)


def enregistrer(projet, donnees):
    """Écrit des données déjà validées par valider()."""
    dossier = dossier_terrain(projet)
    dossier.mkdir(parents=True, exist_ok=True)
    for grandeur, (nom, colonne) in _FICHIERS.items():
        lignes = [f'date_heure;point_id;{colonne};source;qualite']
        facteur = 1.0 if grandeur == PRESSION else M3H_PAR_LS
        lignes += [f"{m['date_heure']};{m['element']};{m['valeur'] * facteur:.4f};manual_entry;ok"
                   for m in donnees['mesures'] if m['grandeur'] == grandeur]
        _ecrire(dossier / nom, '\n'.join(lignes) + '\n')
    chemin_profil = dossier / 'hourly_demand_pattern.csv'
    if donnees['profil']:
        _ecrire(chemin_profil, '\n'.join(['hour;multiplier;source;qualite'] + [
            f'{h:02d};{v:.4f};manual_entry;manuel' for h, v in enumerate(donnees['profil'])]) + '\n')
    elif chemin_profil.exists():
        chemin_profil.unlink()
    _ecrire(dossier / 'reglages_terrain.json', json.dumps({
        'version': 1, 'caler': donnees['caler'], 'profil_personnalise': bool(donnees['profil']),
        'consommateurs': donnees['consommateurs'],
    }, ensure_ascii=False, indent=2))


def reglages(projet) -> dict:
    """Réglages qui entrent dans le calcul ; sans fichier, rien ne modifie le modèle."""
    defaut = {'caler': False, 'profil_personnalise': False, 'consommateurs': []}
    try:
        lu = json.loads((dossier_terrain(projet) / 'reglages_terrain.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defaut
    if not isinstance(lu, dict):
        return defaut
    return {'caler': lu.get('caler') is True, 'profil_personnalise': lu.get('profil_personnalise') is True,
            'consommateurs': [c for c in (lu.get('consommateurs') or []) if isinstance(c, dict)]}


def lire_profil(projet) -> list:
    try:
        with (dossier_terrain(projet) / 'hourly_demand_pattern.csv').open(encoding='utf-8-sig', newline='') as f:
            valeurs = [ligne.get('multiplier') for ligne in csv.DictReader(f, delimiter=';')]
    except OSError:
        return []
    profil, erreurs = valider_profil(valeurs)
    return [] if erreurs else profil


def lire(projet, types) -> dict:
    """Données enregistrées ; « ignorees » : anciennes lignes sans grandeur comparable."""
    mesures, ignorees = [], []
    for grandeur, (nom, colonne) in _FICHIERS.items():
        try:
            with (dossier_terrain(projet) / nom).open(encoding='utf-8-sig', newline='') as f:
                lignes = list(csv.DictReader(f, delimiter=';'))
        except OSError:
            continue
        for ligne in lignes:
            if str(ligne.get('qualite') or '').strip().lower() not in QUALITES_VALIDES:
                continue
            element, valeur = str(ligne.get('point_id') or '').strip(), nombre(ligne.get(colonne))
            quand = horodatage(ligne.get('date_heure'))
            automatique = ligne.get('source') == 'document_extraction_auto'
            if automatique or valeur is None or quand is None or grandeur not in {GRANDEUR_PAR_TYPE[g] for g in types.get(element, ())}:
                ignorees.append({'element': element, 'grandeur': grandeur})
                continue
            mesures.append({'element': element, 'grandeur': grandeur, 'date_heure': quand,
                            'valeur': round(valeur if grandeur == PRESSION else valeur / M3H_PAR_LS, 4)})
    r = reglages(projet)
    return {'mesures': mesures, 'ignorees': ignorees, 'consommateurs': r['consommateurs'], 'caler': r['caler'],
            'profil': lire_profil(projet) if r['profil_personnalise'] else []}


# ---------- Import de fichier ----------
_ENTETES = {
    'element': ('element', 'élément', 'point', 'point_id', 'noeud', 'nœud', 'conduite', 'id'),
    'date_heure': ('date_heure', 'date et heure', 'date', 'horodatage'),
    'heure': ('heure',),
    'grandeur': ('grandeur', 'type'),
    'valeur': ('valeur', 'mesure', 'pression', 'debit', 'débit'),
}


def _colonne(entete):
    nom = re.sub(r'\s*\(.*\)$', '', str(entete or '').strip().lower())
    return next((cle for cle, noms in _ENTETES.items() if nom in noms), None)


def _lignes_fichier(nom, contenu):
    if nom.lower().endswith('.xlsx'):
        from openpyxl import load_workbook
        try:
            classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError('Classeur Excel illisible.') from exc
        try:
            return [list(ligne) for ligne in classeur.worksheets[0].iter_rows(values_only=True, max_row=MAX_LIGNES_IMPORT + 2)]
        finally:
            classeur.close()
    if not nom.lower().endswith(('.csv', '.txt')):
        raise ValueError('Format attendu : CSV ou Excel (.xlsx).')
    try:
        texte = contenu.decode('utf-8-sig')
    except UnicodeDecodeError:
        texte = contenu.decode('cp1252', errors='replace')
    premiere = texte.split('\n', 1)[0]
    separateur = max((';', '\t', ','), key=premiere.count)
    return list(csv.reader(io.StringIO(texte), delimiter=separateur))


def importer(nom, contenu, types) -> dict:
    """Relevés lus dans un fichier « élément ; date_heure ; valeur » ; rien n'est enregistré."""
    brutes = _lignes_fichier(nom, contenu)
    if not brutes:
        raise ValueError('Fichier vide.')
    if len(brutes) > MAX_LIGNES_IMPORT + 1:
        raise ValueError(f'Fichier trop long : {MAX_LIGNES_IMPORT} relevés au maximum.')
    colonnes = {}
    for i, entete in enumerate(brutes[0]):
        cle = _colonne(entete)
        if cle and cle not in colonnes:
            colonnes[cle] = i
    if not {'element', 'date_heure', 'valeur'} <= set(colonnes):
        raise ValueError('Première ligne attendue : element ; date_heure ; valeur.')

    def cellule(ligne, cle):
        i = colonnes.get(cle)
        return ligne[i] if i is not None and i < len(ligne) else None

    lignes = []
    for numero, ligne in enumerate(brutes[1:], start=2):
        if not any(str(c if c is not None else '').strip() for c in ligne):
            continue
        quand = cellule(ligne, 'date_heure')
        if 'heure' in colonnes:
            jour = quand.strftime('%Y-%m-%d') if isinstance(quand, datetime) else str(quand or '').strip()
            quand = f"{jour} {str(cellule(ligne, 'heure') or '').strip()}"
        lignes.append({'ligne': numero, 'element': cellule(ligne, 'element'), 'date_heure': quand,
                       'valeur': cellule(ligne, 'valeur'), 'grandeur': cellule(ligne, 'grandeur')})
    mesures, erreurs = valider_mesures(lignes, types)
    return {'mesures': mesures, 'erreurs': erreurs, 'lues': len(lignes)}

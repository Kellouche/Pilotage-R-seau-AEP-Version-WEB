#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Essai du jalon de la phase 2 « une simulation de 7 jours sur un gros réseau ne dégrade pas le temps
        de réponse du serveur web ». Mesure le temps de réponse de trois adresses d'un serveur déjà lancé,
        au repos puis pendant une simulation réelle (EPANET) de la durée demandée, et compare les médianes
        et le 95e centile. Aucun calcul hydraulique ici : la simulation est celle de l'application.

Usage : ESSAI_COURRIEL=… ESSAI_MOT_DE_PASSE=… .venv/Scripts/python scripts/essai_temps_reponse.py \
            --serveur http://127.0.0.1:5057 --projet <id> [--duree 168]
"""

import argparse
import os
import statistics
import sys
import threading
import time

import requests

ADRESSES = ['/health', '/projects', '/simulation_status/{projet}']
PAS_S = 0.5
LENT_MS = 500.0


def mesurer(session, serveur, projet, arret, releves):
    while not arret.is_set():
        for modele in ADRESSES:
            adresse = modele.format(projet=projet)
            debut = time.perf_counter()
            try:
                code = session.get(serveur + adresse, timeout=30).status_code
            except requests.RequestException:
                code = 0
            releves.setdefault(modele, []).append(((time.perf_counter() - debut) * 1000, code, debut))
        time.sleep(PAS_S)


def bilan(releves):
    lignes = {}
    for modele, valeurs in releves.items():
        durees = sorted(v for v, _, _ in valeurs)
        erreurs = sum(1 for _, code, _ in valeurs if code != 200)
        p95 = durees[max(0, int(len(durees) * 0.95) - 1)]
        lignes[modele] = (len(durees), statistics.median(durees), p95, max(durees), erreurs)
    return lignes


def main() -> int:
    options = argparse.ArgumentParser()
    options.add_argument('--serveur', default='http://127.0.0.1:5057')
    options.add_argument('--projet', required=True)
    options.add_argument('--duree', type=int, default=168)
    options.add_argument('--repos-s', type=float, default=30.0)
    args = options.parse_args()

    session = requests.Session()
    connexion = session.post(args.serveur + '/login', allow_redirects=False, data={
        'email': os.environ['ESSAI_COURRIEL'], 'password': os.environ['ESSAI_MOT_DE_PASSE']})
    if connexion.status_code != 302:
        print('connexion refusée :', connexion.status_code)
        return 2

    repos, arret = {}, threading.Event()
    fil = threading.Thread(target=mesurer, args=(session, args.serveur, args.projet, arret, repos))
    fil.start()
    time.sleep(args.repos_s)
    arret.set()
    fil.join()

    lancement = session.post(args.serveur + '/run_simulation',
                             json={'project_id': args.projet, 'config': {'duration': args.duree}})
    print('lancement :', lancement.status_code, lancement.text[:200])
    if lancement.status_code != 200:
        return 2
    debut = time.monotonic()
    calcul, arret = {}, threading.Event()
    # Le fil de mesure partage la connexion de l'utilisateur, comme un deuxième onglet.
    fil = threading.Thread(target=mesurer, args=(session, args.serveur, args.projet, arret, calcul))
    fil.start()
    etat, etapes, origine = {}, [], time.perf_counter()
    while True:
        etat = session.get(args.serveur + f'/simulation_status/{args.projet}', timeout=30).json()
        if not etapes or etapes[-1][1] != etat.get('message'):
            etapes.append((time.perf_counter() - origine, etat.get('message'), etat.get('progress')))
        if etat.get('status') not in ('running', 'pending'):
            break
        time.sleep(1)
    arret.set()
    fil.join()
    print(f"simulation : {etat.get('status')} en {time.monotonic() - debut:.0f} s — {etat.get('message', '')[:120]}")

    a, b = bilan(repos), bilan(calcul)
    print(f"{'adresse':32} {'repos : médiane / p95 (ms)':>28} {'pendant le calcul':>26} {'erreurs':>8}")
    for modele in ADRESSES:
        n1, m1, p1, _, e1 = a[modele]
        n2, m2, p2, x2, e2 = b[modele]
        print(f"{modele:32} {m1:12.0f} / {p1:6.0f} ({n1:3d}) {m2:12.0f} / {p2:6.0f} ({n2:4d}) {e1 + e2:8d}   max {x2:.0f}")
    lentes = sorted((t - origine, modele, ms) for modele, valeurs in calcul.items()
                    for ms, _, t in valeurs if ms >= LENT_MS)
    for instant, modele, ms in lentes:
        etape = next((e for e in reversed(etapes) if e[0] <= instant), (0, '?', 0))
        print(f"lente : {modele} {ms:.0f} ms à t+{instant:.1f} s, pendant « {etape[1]} » ({etape[2]} %)")
    return 0 if etat.get('status') == 'completed' else 1


if __name__ == '__main__':
    sys.exit(main())

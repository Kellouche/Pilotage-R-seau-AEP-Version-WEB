"""
Exécuteur parallèle de variantes de simulation.

Lance les simulations de variantes en utilisant des threads/processus
pour paralléliser les appels EPANET (qui ne sont pas thread-safe,
chaque variante utilise son propre fichier INP).
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import traceback


def run_single_variant(variant, inp_base_path, simulation_fn, **sim_kwargs):
    """
    Exécute la simulation pour une variante unique.

    Args:
        variant: dict variante du coordinateur (avec key, label, design)
        inp_base_path: chemin INP de base
        simulation_fn: fonction de simulation (ex: build_future_inp + run_dialogue)
        **sim_kwargs: arguments supplémentaires pour simulation_fn

    Returns:
        dict avec key, label, result, error, elapsed_s
    """
    import time
    t0 = time.time()
    try:
        result = simulation_fn(
            variant=variant,
            inp_base_path=inp_base_path,
            **sim_kwargs,
        )
        elapsed = time.time() - t0
        return {
            "key": variant["key"],
            "label": variant["label"],
            "result": result,
            "error": None,
            "elapsed_s": round(elapsed, 2),
        }
    except Exception as e:
        elapsed = time.time() - t0
        return {
            "key": variant["key"],
            "label": variant["label"],
            "result": None,
            "error": f"{type(e).__name__}: {e}",
            "elapsed_s": round(elapsed, 2),
        }


def run_variants_parallel(variants, inp_base_path, simulation_fn,
                          max_workers=3, timeout_s=300, **sim_kwargs):
    """
    Exécute toutes les variantes en parallèle.

    Args:
        variants: liste de dicts variantes du coordinateur
        inp_base_path: chemin INP de base
        simulation_fn: fonction de simulation à appeler pour chaque variante
        max_workers: nombre max de threads parallèles
        timeout_s: timeout par variante en secondes
        **sim_kwargs: arguments supplémentaires passés à simulation_fn

    Returns:
        liste de dicts résultats (même ordre que variants si possible)
    """
    if not variants:
        return []

    results = []
    with ThreadPoolExecutor(max_workers=min(max_workers, len(variants))) as executor:
        futures = {
            executor.submit(
                run_single_variant, v, inp_base_path, simulation_fn, **sim_kwargs
            ): v
            for v in variants
        }
        for future in as_completed(futures, timeout=timeout_s * len(variants)):
            try:
                result = future.result(timeout=timeout_s)
                results.append(result)
            except Exception as e:
                v = futures[future]
                results.append({
                    "key": v["key"],
                    "label": v["label"],
                    "result": None,
                    "error": f"Timeout/error: {e}",
                    "elapsed_s": float(timeout_s),
                })

    # Trier par ordre de variante pour cohérence
    key_order = {v["key"]: i for i, v in enumerate(variants)}
    results.sort(key=lambda r: key_order.get(r["key"], 999))
    return results


def select_best_variant(variant_results, score_fn=None):
    """
    Sélectionne la meilleure variante parmi les résultats.

    Args:
        variant_results: liste de dicts résultats de run_variants_parallel
        score_fn: fonction (result) -> float (plus bas = mieux). Par défaut utilise "score".

    Returns:
        dict résultat de la meilleure variante, ou None si aucun succès.
    """
    successful = [r for r in variant_results if r.get("result") is not None]
    if not successful:
        return None

    if score_fn is None:
        def score_fn(r):
            res = r.get("result", {})
            if isinstance(res, dict):
                return float(res.get("score", 1e9))
            return 1e9

    return min(successful, key=score_fn)


def parallel_report(variant_results):
    """Rapport textuel des résultats parallèles."""
    lines = []
    for r in variant_results:
        status = "OK" if r.get("result") is not None else f"ERREUR: {r.get('error', '?')}"
        lines.append(f"  {r['label']}: {status} ({r.get('elapsed_s', '?')}s)")
    return "\n".join(lines)

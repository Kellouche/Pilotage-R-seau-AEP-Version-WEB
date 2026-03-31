"""Tests pour core/parallel_variant_runner.py."""
import pytest
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.parallel_variant_runner import (
    run_single_variant,
    run_variants_parallel,
    select_best_variant,
    parallel_report,
)


def _mock_simulation_fn(variant, inp_base_path, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    design = variant.get("design", {})
    mult = design.get("demand_multiplier", 1.0)
    score = 100.0 * mult
    return {"score": score, "key": variant["key"]}


def _failing_simulation_fn(variant, inp_base_path):
    raise RuntimeError(f"Simulation failed for {variant['key']}")


class TestRunSingleVariant:
    def test_success(self):
        variant = {"key": "test", "label": "Test", "design": {"demand_multiplier": 0.9}}
        result = run_single_variant(variant, "/fake/inp", _mock_simulation_fn)
        assert result["key"] == "test"
        assert result["result"] is not None
        assert result["error"] is None
        assert result["elapsed_s"] >= 0

    def test_failure(self):
        variant = {"key": "fail", "label": "Fail", "design": {}}
        result = run_single_variant(variant, "/fake/inp", _failing_simulation_fn)
        assert result["result"] is None
        assert "RuntimeError" in result["error"]


class TestRunVariantsParallel:
    def test_empty(self):
        results = run_variants_parallel([], "/fake", _mock_simulation_fn)
        assert results == []

    def test_single_variant(self):
        variants = [{"key": "v1", "label": "V1", "design": {"demand_multiplier": 0.9}}]
        results = run_variants_parallel(variants, "/fake", _mock_simulation_fn, max_workers=1)
        assert len(results) == 1
        assert results[0]["key"] == "v1"

    def test_multiple_variants(self):
        variants = [
            {"key": f"v{i}", "label": f"V{i}", "design": {"demand_multiplier": 0.9 - i * 0.1}}
            for i in range(3)
        ]
        results = run_variants_parallel(variants, "/fake", _mock_simulation_fn, max_workers=3)
        assert len(results) == 3
        keys = [r["key"] for r in results]
        assert "v0" in keys and "v1" in keys and "v2" in keys

    def test_mixed_success_failure(self):
        def _conditional_fn(variant, inp_base_path, **kw):
            if variant["key"] == "fail":
                raise RuntimeError("forced failure")
            return _mock_simulation_fn(variant, inp_base_path, **kw)

        variants = [
            {"key": "ok", "label": "OK", "design": {"demand_multiplier": 0.9}},
            {"key": "fail", "label": "Fail", "design": {}},
        ]
        results = run_variants_parallel(variants, "/fake", _conditional_fn, max_workers=2)
        assert len(results) == 2
        ok = [r for r in results if r["key"] == "ok"][0]
        fail = [r for r in results if r["key"] == "fail"][0]
        assert ok["result"] is not None
        assert fail["result"] is None
        assert "forced failure" in fail["error"]

    def test_results_ordered(self):
        variants = [
            {"key": "v2", "label": "V2", "design": {"demand_multiplier": 0.7}},
            {"key": "v0", "label": "V0", "design": {"demand_multiplier": 0.9}},
            {"key": "v1", "label": "V1", "design": {"demand_multiplier": 0.8}},
        ]
        results = run_variants_parallel(variants, "/fake", _mock_simulation_fn, max_workers=3)
        keys = [r["key"] for r in results]
        assert keys == ["v2", "v0", "v1"]


class TestSelectBestVariant:
    def test_selects_lowest_score(self):
        results = [
            {"key": "a", "label": "A", "result": {"score": 80.0}},
            {"key": "b", "label": "B", "result": {"score": 50.0}},
            {"key": "c", "label": "C", "result": {"score": 70.0}},
        ]
        best = select_best_variant(results)
        assert best["key"] == "b"

    def test_skips_failures(self):
        results = [
            {"key": "a", "label": "A", "result": None, "error": "fail"},
            {"key": "b", "label": "B", "result": {"score": 50.0}},
        ]
        best = select_best_variant(results)
        assert best["key"] == "b"

    def test_all_failed(self):
        results = [
            {"key": "a", "label": "A", "result": None},
            {"key": "b", "label": "B", "result": None},
        ]
        assert select_best_variant(results) is None


class TestParallelReport:
    def test_report(self):
        results = [
            {"key": "a", "label": "V1", "result": {"score": 50}, "elapsed_s": 1.5},
            {"key": "b", "label": "V2", "result": None, "error": "Timeout", "elapsed_s": 300},
        ]
        report = parallel_report(results)
        assert "OK" in report
        assert "ERREUR" in report
        assert "1.5" in report

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from groundline import service
from groundline.adapters.base import ModelResponse
from groundline.analysis.report import Pair, discordance, grouped_pair_stats, mcnemar_exact, pair_stats
from groundline.service import (
    changed_pixels,
    diff_overlay,
    evaluate_item,
    load_showcase,
    make_spec,
    run_pipeline,
)


@pytest.fixture(scope="module")
def certified_run() -> service.PipelineRun:
    run = run_pipeline(make_spec("Q1_REACH", 0, 1))
    assert run.certified
    return run


def test_pipeline_returns_a_minimal_certified_pair(certified_run: service.PipelineRun) -> None:
    assert certified_run.base is not None and certified_run.twin is not None
    assert certified_run.twin.twin_of == certified_run.base.item_id
    assert certified_run.base.question.text == certified_run.twin.question.text
    assert certified_run.base.question.answer != certified_run.twin.question.answer
    assert 0 < changed_pixels(certified_run.images["base"], certified_run.images["twin"]) < 2000
    assert {"base", "twin", "diff", "base_idbuf", "twin_idbuf"} <= set(certified_run.images)


def test_pipeline_reports_rejection_with_all_checks() -> None:
    run = run_pipeline(make_spec("Q5_COUNT_INLETS", 0, 7))
    assert not run.certified and run.rejection is not None
    assert run.rejection["code"] == "NECESSITY_UNTESTED"
    assert set(run.rejection["checks"]) == {"unique", "sufficient", "necessary", "sensitive"}


@pytest.mark.parametrize(
    ("qtype", "bin_id", "seed"),
    [("Q9_UNKNOWN", 0, 1), ("Q1_REACH", 9, 1), ("Q1_REACH", 0, -1), ("Q1_REACH", 0, 10**9)],
)
def test_make_spec_rejects_out_of_range_input(qtype: str, bin_id: int, seed: int) -> None:
    with pytest.raises(ValueError):
        make_spec(qtype, bin_id, seed)  # type: ignore[arg-type]


def test_diff_overlay_requires_same_size(certified_run: service.PipelineRun) -> None:
    assert diff_overlay(certified_run.images["base"], certified_run.images["base"]).startswith(b"\x89PNG")
    small = io.BytesIO()
    Image.new("L", (10, 10), 255).save(small, format="PNG")
    with pytest.raises(ValueError):
        diff_overlay(certified_run.images["base"], small.getvalue())


def test_evaluate_item_only_calls_allowlisted_providers(
    certified_run: service.PipelineRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert certified_run.base is not None
    calls: list[str] = []
    expected = "yes" if certified_run.base.question.answer else "no"

    def fake(
        base_url: str, api_key: str, model: str, prompt: str, png: bytes, params: object, attempts: int = 8
    ) -> ModelResponse:
        assert attempts == 1  # interactive calls never sit in a retry loop
        calls.append(base_url)
        return ModelResponse(text=f"thinking\nANSWER: {expected}")

    monkeypatch.setattr(service, "call_openai_compat", fake)
    with pytest.raises(ValueError, match="allowlisted"):
        evaluate_item(certified_run.base, b"", "https://evil.example", "m", "k")
    with pytest.raises(ValueError):
        evaluate_item(certified_run.base, b"", "groq", "m", " ")
    result = evaluate_item(certified_run.base, certified_run.images["base"], "groq", "m", "k")
    assert result.correct and not result.parse_failed
    assert calls == [service.PROVIDERS["groq"].base_url]


def test_pair_stats_counts_only_measured_pairs(certified_run: service.PipelineRun) -> None:
    base, twin = certified_run.base, certified_run.twin
    assert base is not None and twin is not None
    pairs = [Pair("r", base, twin)]
    yes_no = ("yes", "no") if base.question.answer else ("no", "yes")
    rows = [
        {"item_id": base.item_id, "model": "m", "measured": True, "correct": True, "response": f"ANSWER: {yes_no[0]}"},
        {"item_id": twin.item_id, "model": "m", "measured": True, "correct": False, "response": f"ANSWER: {yes_no[0]}"},
    ]
    stats = pair_stats(rows, pairs)
    assert (stats.measured_pairs, stats.both_correct, stats.flipped, stats.correct_items) == (1, 0, 0, 1)
    assert pair_stats([{**rows[0], "measured": False}, rows[1]], pairs).measured_pairs == 0
    flipped = [rows[0], {**rows[1], "correct": True, "response": f"ANSWER: {yes_no[1]}"}]
    assert pair_stats(flipped, pairs).flipped == 1 and pair_stats(flipped, pairs).pair_accuracy == 1.0
    with pytest.raises(ValueError, match="single model"):
        pair_stats([rows[0], {**rows[1], "model": "other"}], pairs)
    assert list(grouped_pair_stats(rows, pairs, lambda p: p.base.question.qtype)) == ["Q1_REACH"]
    d = discordance(rows, pairs)
    assert (d.pairs, d.only_first, d.only_second) == (1, 1, 0) and d.p_value == 1.0


def test_pair_stats_never_matches_rows_from_another_run(certified_run: service.PipelineRun) -> None:
    """Item ids repeat across runs; a run-tagged row must only score the pair from its own run."""
    base, twin = certified_run.base, certified_run.twin
    assert base is not None and twin is not None
    pairs = [Pair("final", base, twin), Pair("sweep", base, twin)]  # same ids, two runs
    rows = [
        {"run": "final", "item_id": i.item_id, "model": "m", "measured": True, "correct": True, "response": ""}
        for i in (base, twin)
    ]
    stats = pair_stats(rows, pairs)
    assert (stats.measured_pairs, stats.measured_items) == (1, 2)
    assert pair_stats(rows, pairs[1:]).measured_pairs == 0
    assert discordance(rows, pairs).pairs == 1
    with pytest.raises(ValueError, match="mix"):
        pair_stats([rows[0], {k: v for k, v in rows[1].items() if k != "run"}], pairs)


def test_mcnemar_exact_matches_binomial_tail() -> None:
    assert mcnemar_exact(0, 0) is None
    assert mcnemar_exact(0, 6) == pytest.approx(2 / 64)
    assert mcnemar_exact(3, 3) == 1.0


def test_missing_showcase_is_reported_unavailable(tmp_path: Path) -> None:
    assert not load_showcase(tmp_path).available


def test_load_showcase_reads_runs_pairs_and_rejects(tmp_path: Path) -> None:
    from groundline.cli import main
    from groundline.io.config import REPO

    run = tmp_path / "mini"
    grid = str(REPO / "configs" / "grid_q1_pilot.yaml")
    assert main(["generate", "--grid", grid, "--n", "3", "--seed", "101", "--out", str(run)]) == 0
    assert main(["certify", "--in", str(run), "--no-blind"]) == 0
    summary = {"generator_version": "x", "runs": [{"dir": "mini", "grid": "g", "seed": 101, "label": "Mini"}]}
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    show = load_showcase(tmp_path)
    assert show.available and [r.label for r in show.runs] == ["Mini"]
    assert sum(show.candidates.values()) == 3
    assert sum(show.certified.values()) == len(show.pairs) == len(show.pairs_in("mini", "Q1_REACH"))
    assert sum(show.certified.values()) + sum(show.reject_reasons.values()) == 3
    for pair in show.pairs:
        assert show.image(pair.twin, pair.run).startswith(b"\x89PNG")


def test_export_writes_certified_pairs_with_checksums(tmp_path: Path) -> None:
    import hashlib
    import zipfile

    from groundline.cli import main
    from groundline.io.config import REPO
    from groundline.io.export import dataset_zip

    run = tmp_path / "mini"
    grid = str(REPO / "configs" / "grid_q1_pilot.yaml")
    assert main(["generate", "--grid", grid, "--n", "3", "--seed", "101", "--out", str(run)]) == 0
    assert main(["certify", "--in", str(run), "--no-blind"]) == 0
    out = tmp_path / "ds"
    assert main(["export", "--in", str(run), "--out", str(out)]) == 0
    rows = [json.loads(line) for line in (out / "data.jsonl").read_text().splitlines()]
    assert rows and len(rows) % 2 == 0
    assert {r["role"] for r in rows} == {"base", "twin"}
    for pair_id in {r["pair_id"] for r in rows}:
        base, twin = sorted((r for r in rows if r["pair_id"] == pair_id), key=lambda r: r["role"])
        assert base["question"] == twin["question"] and base["answer"] != twin["answer"]
        assert all(base["certificate"].values())
    train = [json.loads(line) for line in (out / "train_llava.jsonl").read_text().splitlines()]
    assert [r["id"] for r in train] == [r["id"] for r in rows]
    for r, tr in zip(rows, train, strict=True):
        human, gpt = tr["conversations"]
        assert human["value"] == "<image>\n" + r["question"] and tr["image"] == r["image"]
        a = r["answer"]
        expected = ("yes" if a else "no") if isinstance(a, bool) else ", ".join(a) if isinstance(a, list) else str(a)
        assert gpt["value"] == expected
    from groundline.io.export import dataset_rows

    assert dataset_rows([run]) == rows
    for line in (out / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    with zipfile.ZipFile(io.BytesIO(dataset_zip([run]))) as z:
        assert z.read("groundline-dataset/data.jsonl") == (out / "data.jsonl").read_bytes()


def test_label_audit_separates_flaws_from_untested() -> None:
    from collections import Counter

    show = service.Showcase(available=True)
    show.candidates = Counter({("r", "Q1_REACH", 0): 10, ("other", "Q1_REACH", 0): 5})
    show.certified = Counter({("r", "Q1_REACH", 0): 4})
    show.reject_reasons = Counter(
        {("r", "Q1_REACH", "NONUNIQUE"): 1, ("r", "Q1_REACH", "OCCLUDED"): 2, ("r", "Q1_REACH", "LOW_CONTRAST"): 1,
         ("r", "Q1_REACH", "NECESSITY_UNTESTED"): 3, ("r", "Q1_REACH", "TWIN_NOFLIP"): 2,
         ("other", "Q1_REACH", "BLIND_LEAK"): 9}
    )  # fmt: skip
    audit = service.label_audit(show, "r")
    assert (audit.candidates, audit.certified, audit.untested, audit.other) == (10, 4, 3, 0)
    assert audit.flawed["Answer not unique"] == 1
    assert audit.flawed["Evidence not visible at the model's resolution"] == 3
    assert audit.flawed_total == 4 and audit.no_twin == 2  # a missing twin is not a label flaw
    assert service.label_audit(show).flawed["Answerable without the image"] == 9


def test_provider_is_detected_from_the_key_prefix() -> None:
    assert service.detect_provider("gsk_abc") == "groq"
    assert service.detect_provider(" sk-or-v1-abc ") == "openrouter"  # before plain sk-
    assert service.detect_provider("sk-proj-abc") == "openai"
    assert service.detect_provider("AIzaSyabc") == "google"
    assert service.detect_provider("xyz") is None
    assert all(p in service.PROVIDERS for _, p in service.KEY_PREFIXES)


def test_vision_models_filters_the_providers_list(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    seen: list[str] = []

    class FakeOpenAI:
        def __init__(self, base_url: str, api_key: str, timeout: float, max_retries: int) -> None:
            seen.append(base_url)
            assert max_retries == 0
            ids = ["whisper-large-v3", "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "meta-llama/llama-4-scout"]
            self.models = types.SimpleNamespace(list=lambda: [types.SimpleNamespace(id=i, model_extra={}) for i in ids])

    import openai

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    assert service.vision_models("groq", "gsk_x") == ["qwen/qwen3.8-27b", "meta-llama/llama-4-scout"]
    assert seen == [service.PROVIDERS["groq"].base_url]
    with pytest.raises(ValueError, match="allowlisted"):
        service.vision_models("https://evil.example", "k")

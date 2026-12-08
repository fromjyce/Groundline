"""Blind (necessity) sampler: family grouping, cache reuse, and cache-only replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from groundline import cli
from groundline.adapters.base import ModelResponse
from groundline.core.schemas import Question

CONFIG: dict[str, Any] = {
    "defaults": {"provider": "openai_compat"},
    "models": [{"name": "a", "model": "m-a", "family": "fam-a"}],
    "text_models": [{"name": "b", "model": "m-b", "family": "fam-b"}],
    "blind": {"samples": 3, "models": ["a", "b"], "params": {"temperature": 0.8}},
}
QUESTION = Question(
    qtype="Q5_COUNT_INLETS",
    text="How many lines enter V-201?",
    answer_type="int",
    answer=2,
    evidence=("v",),
    program="count_in(V-201)",
)


def test_blind_source_needs_two_families(tmp_path: Path) -> None:
    one = {**CONFIG, "blind": {**CONFIG["blind"], "models": ["a"]}}
    assert cli.blind_source(one, tmp_path) is None


def test_replay_never_calls_a_model_and_ignores_partial_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake(model: dict[str, Any], defaults: dict[str, Any], prompt: str, image: bytes) -> ModelResponse:
        calls.append(str(model["model"]))
        return ModelResponse(text="ANSWER: 3")

    monkeypatch.setattr(cli, "invoke_model", fake)
    replay = cli.blind_source(CONFIG, tmp_path, replay=True)
    assert replay is not None and replay(QUESTION) == {} and calls == []

    live = cli.blind_source(CONFIG, tmp_path)
    assert live is not None
    assert live(QUESTION) == {"fam-a/a": ["ANSWER: 3"] * 3, "fam-b/b": ["ANSWER: 3"] * 3}
    assert calls == ["m-a"] * 3 + ["m-b"] * 3
    assert replay(QUESTION) == live(QUESTION) and len(calls) == 6  # second pass served from cache

    for path in sorted(tmp_path.rglob("*"))[-1:]:
        if path.is_file():
            path.unlink()  # one missing sample: that family contributes nothing in replay
    assert len(replay(QUESTION)) == 1


def test_necessity_scores_every_model_and_counts_families() -> None:
    from groundline.certify.necessity import check_necessity

    right, wrong = ["ANSWER: 2."] * 3, ["ANSWER: 5"] * 3
    # two models of one family: the second one's leak must not be dropped
    assert check_necessity(QUESTION, {"fam-a/x": wrong, "fam-a/y": right, "fam-b/z": wrong}).code == "BLIND_LEAK"
    assert check_necessity(QUESTION, {"fam-a/x": wrong, "fam-a/y": wrong}).code == "NECESSITY_UNTESTED"
    assert check_necessity(QUESTION, {"fam-a/x": wrong, "fam-b/z": wrong}).passed


def test_interleave_pairs_round_robins_cells_and_keeps_twins_adjacent() -> None:
    from types import SimpleNamespace

    def item(item_id: str, qtype: str, bin_id: int, twin_of: str | None = None) -> Any:
        return SimpleNamespace(item_id=item_id, twin_of=twin_of, bin=bin_id, question=SimpleNamespace(qtype=qtype))

    items = [
        item("a1", "Q1", 0),
        item("a1-tw", "Q1", 0, "a1"),
        item("a2", "Q1", 0),
        item("a2-tw", "Q1", 0, "a2"),
        item("b1", "Q2", 0),
        item("b1-tw", "Q2", 0, "b1"),
        item("lonely", "Q3", 1),
    ]
    order = [i.item_id for i in cli.interleave_pairs(items)]
    assert order == ["a1", "a1-tw", "b1", "b1-tw", "a2", "a2-tw", "lonely"]

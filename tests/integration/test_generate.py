"""Acceptance A1: generate is deterministic (byte-identical files and hashes on rerun)."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from groundline.cli import main
from groundline.core.errors import NoCandidate
from groundline.core.schemas import ProcessGraph
from groundline.families.pid.family import FAMILIES, PidFamily
from groundline.families.pid.questions import Program
from groundline.generate import Generated, Rejected, Spec, generate_one, plan
from groundline.io.config import REPO, load_bins
from groundline.io.store import load_candidates, write_generated, write_rejected


def _files(run: Path) -> dict[str, bytes]:
    return {str(p.relative_to(run)): p.read_bytes() for p in sorted(run.rglob("*")) if p.is_file()}


def test_generate_is_byte_identical(tmp_path: Path) -> None:
    grid = str(REPO / "configs" / "grid_pilot.yaml")
    for name in ("a", "b"):
        assert main(["generate", "--n", "12", "--grid", grid, "--seed", "3", "--out", str(tmp_path / name)]) == 0
    fa, fb = _files(tmp_path / "a"), _files(tmp_path / "b")
    assert fa.keys() == fb.keys() and fa == fb
    cands = load_candidates(tmp_path / "a")
    assert len(cands) + len(list((tmp_path / "a").glob("rejects/*.json"))) == 12
    assert len({c.item_hash for c in cands}) == len(cands)
    for c in cands:
        assert (tmp_path / "a" / c.image_path).exists() and max(c.render_px) == 1536
    manifest = json.loads((tmp_path / "a" / "manifest.json").read_text())
    assert manifest["n"] == 12 and manifest["seed"] == 3
    assert main(["generate", "--n", "12", "--grid", grid, "--seed", "4", "--out", str(tmp_path / "c")]) == 0
    assert _files(tmp_path / "c") != fa


def test_plan_round_robin() -> None:
    bins = load_bins()
    specs = plan("pid", ["Q5_COUNT_INLETS", "Q1_REACH"], {0: bins[0], 1: bins[1]}, 6, 1, 1536)
    assert [(s.qtype, s.bin, s.index) for s in specs] == [
        ("Q1_REACH", 0, 0), ("Q1_REACH", 1, 0), ("Q5_COUNT_INLETS", 0, 0), ("Q5_COUNT_INLETS", 1, 0),
        ("Q1_REACH", 0, 1), ("Q1_REACH", 1, 1)]  # fmt: skip
    assert specs[0].item_id == "pid-Q1-b0-000"


class _NoQuestions(PidFamily):
    def questions(self) -> Sequence[Program]:
        def never(*_: object) -> object:
            raise NoCandidate("forced")

        return [replace(p, compile=never) for p in super().questions()]  # type: ignore[arg-type]


def test_reject_records_every_attempt() -> None:
    s = Spec("pid", "Q1_REACH", 0, 0, 1, load_bins()[0], 1536)
    r = generate_one(_NoQuestions(), s)
    assert isinstance(r, Rejected) and r.code == "NO_CANDIDATE" and len(r.attempts) == 12


def test_generation_results_replace_stale_candidate_or_rejection(tmp_path: Path) -> None:
    result = generate_one(PidFamily(), Spec("pid", "Q1_REACH", 0, 0, 1, load_bins()[0], 1536))
    assert isinstance(result, Generated)
    write_generated(tmp_path, result)

    rejection = Rejected(item_id=result.candidate.item_id, code="NO_CANDIDATE", attempts=())
    write_rejected(tmp_path, rejection)
    assert load_candidates(tmp_path) == []

    write_generated(tmp_path, result)
    assert len(load_candidates(tmp_path)) == 1
    assert not (tmp_path / "rejects" / f"{result.candidate.item_id}.json").exists()


def test_cli_other_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = tmp_path / "r"
    grid = str(REPO / "configs" / "grid_main.yaml")
    assert main(["generate", "--n", "2", "--grid", grid, "--out", str(run)]) == 0
    assert "skipped:" not in capsys.readouterr().err
    assert main(["viewer", "--run", str(run)]) == 0
    html = (run / "index.html").read_text()
    assert html.count('class="task-card"') == len(load_candidates(run))
    assert "Task explorer" in html and "ID buffer" in html
    assert "https://" not in html
    log = tmp_path / "manual_log.jsonl"
    assert main(["log-manual", "--item", "x2", "--item", "x1", "--what", "w", "--why", "y", "--who", "me",
                 "--log", str(log)]) == 0  # fmt: skip
    rec = json.loads(log.read_text())
    assert rec["items"] == ["x1", "x2"] and rec["who"] == "me"
    with pytest.raises(ValueError, match="no candidates found"):
        main(["certify", "--in", "x"])
    with pytest.raises(ValueError, match="no certified items found"):
        main(["inject-defects", "--in", "x"])
    assert "pid" in FAMILIES


def test_unimplemented_protocol_methods() -> None:
    fam = PidFamily()
    assert isinstance(fam.mutations("Q1_REACH"), tuple)
    assert fam.reconstruct(np.asarray([], dtype=np.uint32), []) == ProcessGraph(nodes=(), edges=())

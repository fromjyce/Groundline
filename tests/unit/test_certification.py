from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from openai import RateLimitError
from PIL import Image

from groundline.adapters.base import ModelResponse
from groundline.certify.certificate import certify_candidate
from groundline.certify.defects import geometry_detection, inject_defect
from groundline.certify.pixelgraph import reconstruct
from groundline.certify.sufficiency import check_sufficiency
from groundline.certify.uniqueness import check_unique
from groundline.cli import main
from groundline.core.errors import RouteFail
from groundline.core.schemas import Edge, Node, ProcessGraph, Question
from groundline.families.pid.answers import answer_question
from groundline.families.pid.family import PidFamily
from groundline.families.pid.mutations import q5_drop_feed, q7_repoint
from groundline.generate import Generated, Spec, generate_one
from groundline.io.config import load_bins
from groundline.io.store import load_items, write_generated, write_rejection
from groundline.render.idbuffer import decode, encode_array_png


@pytest.fixture
def generated_q1() -> Generated:
    result = generate_one(
        PidFamily(),
        Spec("pid", "Q1_REACH", 0, 0, 1, load_bins()[0], 1536),
    )
    assert isinstance(result, Generated)
    return result


def test_certification_writes_only_a_passing_base_and_twin(tmp_path: Path, generated_q1: Generated) -> None:
    write_generated(tmp_path, generated_q1)
    write_rejection(tmp_path, generated_q1.candidate.item_id, "OLD_REJECTION", "certify")

    item = certify_candidate(generated_q1.candidate, tmp_path)

    assert item is not None and item.certificate.passed
    assert not (tmp_path / "rejects" / f"{item.item_id}.json").exists()
    items = load_items(tmp_path)
    assert len(items) == 2
    twin = next(stored for stored in items if stored.twin_of == item.item_id)
    assert twin.question.text == item.question.text
    assert twin.question.answer is not item.question.answer
    assert twin.certificate.passed
    for stored in items:
        assert (tmp_path / stored.image_path).is_file()
        assert (tmp_path / stored.idbuf_path).is_file()

    scores_dir = tmp_path / "eval"
    assert (
        main(
            [
                "eval",
                "--items",
                str(tmp_path / "items"),
                "--cache",
                str(tmp_path / "cache"),
                "--out",
                str(scores_dir),
                "--replay",
            ]
        )
        == 0
    )
    records = json.loads((scores_dir / "scores.json").read_text())
    assert len(records) == 2
    assert all(record["measured"] is False for record in records)
    assert all(record["parse_failed"] is None for record in records)
    assert main(["report", "--run", str(scores_dir)]) == 0
    (metrics,) = json.loads((scores_dir / "metrics.json").read_text())["models"].values()
    assert metrics["accuracy"] is None
    assert metrics["accuracy_wilson_95"] is None
    assert metrics["parse_failures"] == 0
    assert metrics["parse_failure_rate"] is None
    assert main(["viewer", "--run", str(tmp_path)]) == 0
    html = (tmp_path / "index.html").read_text()
    assert html.count('class="task-card"') == 2
    assert "Certified artifacts" in html
    assert "NOT MEASURED" in html
    assert "Image sensitivity: <b>NOT MEASURED</b>" in html
    assert "Pair score: <b>NOT SCOREABLE</b>" in html
    assert "Paired results: NOT MEASURED (0/1)" in html


def test_bin_four_q1_certifies_with_compact_cell_rendering(tmp_path: Path) -> None:
    result = generate_one(
        PidFamily(),
        Spec("pid", "Q1_REACH", 4, 0, 101, load_bins()[4], 1536),
    )
    assert isinstance(result, Generated)
    write_generated(tmp_path, result)

    item = certify_candidate(result.candidate, tmp_path)

    assert item is not None
    assert item.bin == 4
    assert any(stored.twin_of == item.item_id for stored in load_items(tmp_path))


@pytest.mark.parametrize(("bin_id", "seed"), [(0, 1), (4, 101)])
def test_q1_twin_is_a_minimal_pair(tmp_path: Path, bin_id: int, seed: int) -> None:
    """SPEC §7.4: the twin keeps every placement and route; only the toggled valve glyph changes."""
    result = generate_one(PidFamily(), Spec("pid", "Q1_REACH", bin_id, 0, seed, load_bins()[bin_id], 1536))
    assert isinstance(result, Generated)
    write_generated(tmp_path, result)
    item = certify_candidate(result.candidate, tmp_path)
    assert item is not None
    twin = next(stored for stored in load_items(tmp_path) if stored.twin_of == item.item_id)
    assert twin.layout == item.layout
    changed = [(a, b) for a, b in zip(item.graph.nodes, twin.graph.nodes, strict=True) if a != b]
    assert len(changed) == 1 and changed[0][0].state != changed[0][1].state
    assert {e.id for e in twin.graph.edges} == {e.id for e in item.graph.edges}
    assert (tmp_path / item.idbuf_path).read_bytes() == (tmp_path / twin.idbuf_path).read_bytes()
    base_px = np.asarray(Image.open(tmp_path / item.image_path).convert("L"), dtype=np.int16)
    twin_px = np.asarray(Image.open(tmp_path / twin.image_path).convert("L"), dtype=np.int16)
    diff = np.abs(base_px - twin_px) > 40
    assert diff.any()
    ys, xs = diff.nonzero()
    assert xs.max() - xs.min() < 40 and ys.max() - ys.min() < 40  # one valve glyph, nothing else


def test_viewer_compares_base_twin_predictions_and_baseline(tmp_path: Path, generated_q1: Generated) -> None:
    write_generated(tmp_path, generated_q1)
    assert certify_candidate(generated_q1.candidate, tmp_path) is not None
    items = load_items(tmp_path)
    base = next(item for item in items if item.twin_of is None)
    twin = next(item for item in items if item.twin_of == base.item_id)

    visual_scores = [
        {
            "item_id": item.item_id,
            "model": "pilot-model",
            "baseline": "b0",
            "measured": True,
            "correct": item.question.answer is False,
            "parse_failed": False,
            "response": "ANSWER: no",
        }
        for item in (base, twin)
    ]
    visual_path = tmp_path / "eval_b0" / "scores.json"
    visual_path.parent.mkdir()
    visual_path.write_text(json.dumps(visual_scores))
    blind_scores = [
        {
            "item_id": item.item_id,
            "model": "pilot-model",
            "baseline": "b1",
            "measured": True,
            "correct": item.question.answer is False,
            "parse_failed": False,
            "response": "ANSWER: no",
        }
        for item in (base, twin)
    ]
    baseline_path = tmp_path / "baseline-scores.json"
    baseline_path.write_text(json.dumps(blind_scores))

    assert (
        main(
            [
                "viewer",
                "--run",
                str(tmp_path),
                "--scores",
                str(visual_path),
                "--baseline-scores",
                str(baseline_path),
            ]
        )
        == 0
    )
    html = (tmp_path / "index.html").read_text()
    assert "pilot-model" in html
    assert "B0 · n=2" in html
    assert "B1 · n=2" in html
    assert "Wilson 95% CI" in html
    assert "Image sensitivity: <b>FAIL</b>" in html
    assert "Pair score: <b>not both correct</b>" in html
    assert "paired: measured 1/1" in html
    assert html.count("Reference: <strong>") == 2
    assert html.count("Model: <strong>") == 2
    assert "Reference: <strong>No</strong>" in html
    assert "Model: <strong>No</strong> · Incorrect" in html
    assert "Model: <strong>No</strong> · Correct" in html
    assert html.count("B1 text-only: <strong>") == 2


def test_eval_records_unparseable_live_response_as_parse_failure(
    tmp_path: Path,
    generated_q1: Generated,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_generated(tmp_path, generated_q1)
    assert certify_candidate(generated_q1.candidate, tmp_path) is not None
    monkeypatch.setattr("groundline.cli.invoke_model", lambda *args, **kwargs: ModelResponse(text="truncated"))

    assert (
        main(
            [
                "eval",
                "--items",
                str(tmp_path / "items"),
                "--cache",
                str(tmp_path / "cache"),
                "--out",
                str(tmp_path / "eval"),
            ]
        )
        == 0
    )
    records = json.loads((tmp_path / "eval" / "scores.json").read_text())
    assert len(records) == 2
    assert all(record["measured"] is True for record in records)
    assert all(record["parse_failed"] is True for record in records)
    assert all(record["correct"] is False for record in records)
    assert main(["report", "--run", str(tmp_path / "eval")]) == 0
    (metrics,) = json.loads((tmp_path / "eval" / "metrics.json").read_text())["models"].values()
    assert metrics["accuracy"] == 0.0
    assert metrics["parse_failures"] == 2
    assert metrics["parse_failure_rate"] == 1.0
    report = (tmp_path / "eval" / "report.html").read_text()
    assert "measured 2; accuracy 0.000; parse failures 2" in report
    assert "No measured model responses are present" not in report


def test_eval_writes_remaining_rows_as_unmeasured_after_provider_rate_limit(
    tmp_path: Path,
    generated_q1: Generated,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_generated(tmp_path, generated_q1)
    assert certify_candidate(generated_q1.candidate, tmp_path) is not None

    def rate_limited(*args: object, **kwargs: object) -> ModelResponse:
        error = RateLimitError.__new__(RateLimitError)
        Exception.__init__(error, "provider quota reached")
        raise error

    monkeypatch.setattr("groundline.cli.invoke_model", rate_limited)
    assert (
        main(
            [
                "eval",
                "--items",
                str(tmp_path / "items"),
                "--cache",
                str(tmp_path / "cache"),
                "--out",
                str(tmp_path / "eval"),
            ]
        )
        == 2
    )
    output = capsys.readouterr()
    assert "rate limit reached" in output.err
    records = json.loads((tmp_path / "eval" / "scores.json").read_text())
    assert len(records) == 2
    assert all(record["measured"] is False for record in records)
    assert all(record["parse_failed"] is None for record in records)


def test_certification_rejects_missing_candidate_image(tmp_path: Path, generated_q1: Generated) -> None:
    write_generated(tmp_path, generated_q1)
    assert certify_candidate(generated_q1.candidate, tmp_path) is not None
    assert len(load_items(tmp_path)) == 2
    missing_image = generated_q1.candidate.model_copy(update={"image_path": "missing/image.png"})

    assert certify_candidate(missing_image, tmp_path) is None
    assert load_items(tmp_path) == []
    rejection = tmp_path / "rejects" / f"{missing_image.item_id}.json"
    assert '"OCCLUDED"' in rejection.read_text()
    assert main(["viewer", "--run", str(tmp_path)]) == 0
    assert "OCCLUDED" in (tmp_path / "index.html").read_text()


def test_twin_layout_failure_rejects_candidate_without_aborting(
    tmp_path: Path,
    generated_q1: Generated,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_generated(tmp_path, generated_q1)

    def fail_layout(*args: object, **kwargs: object) -> None:
        raise RouteFail("forced twin layout failure")

    monkeypatch.setattr("groundline.certify.certificate.twin_layout", fail_layout)
    assert certify_candidate(generated_q1.candidate, tmp_path) is None
    assert load_items(tmp_path) == []


def test_sufficiency_detects_deleted_evidence_pixels(generated_q1: Generated) -> None:
    family = PidFamily()
    candidate = generated_q1.candidate
    scene = family.scene(candidate.graph, candidate.layout, max(candidate.render_px))
    assert check_sufficiency(
        scene,
        generated_q1.idbuf,
        candidate.question.evidence,
        candidate.graph,
        candidate.question,
    ).passed

    evidence_ref = candidate.question.evidence[0]
    target = next(element for element in scene.elements if element.ref == evidence_ref)
    damaged = inject_defect(decode(generated_q1.idbuf), target.id, "delete")
    result = check_sufficiency(
        scene,
        encode_array_png(damaged),
        candidate.question.evidence,
        candidate.graph,
        candidate.question,
    )
    assert not result.passed
    assert result.code in {"OCCLUDED", "TINY_ELEMENT"}


def test_geometry_defect_self_test_rerenders_and_records_results(
    tmp_path: Path,
    generated_q1: Generated,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_generated(tmp_path, generated_q1)
    item = certify_candidate(generated_q1.candidate, tmp_path)
    assert item is not None
    scene = PidFamily().scene(item.graph, item.layout, max(item.render_px))
    baseline = check_sufficiency(scene, generated_q1.idbuf, item.question.evidence, item.graph, item.question)
    assert baseline.passed

    detected, reason, expected_reason = geometry_detection(
        scene, item.graph, item.question, item.question.evidence, "merge"
    )
    assert detected
    assert reason.startswith("SEP_FAIL:")
    assert expected_reason

    assert main(["inject-defects", "--in", str(tmp_path), "--n", "1"]) == 0
    output = capsys.readouterr().out
    assert "merge: 1/1 rejected" in output
    assert "expected-check matches" in output
    report = json.loads((tmp_path / "defect_self_test.json").read_text())
    assert report["summary"]["merge"]["detected"] == 1
    assert report["summary"]["merge"]["missed"] == 0
    assert report["records"]["merge"][0]["expected_reason_detected"] is True
    assert report["records"]["merge"][0]["reason"].startswith("SEP_FAIL:")
    assert report["summary"]["delete"]["not_applicable"] == 1


def test_signal_dashes_reach_their_pixel_reconstructed_ports() -> None:
    result = generate_one(PidFamily(), Spec("pid", "Q1_REACH", 1, 0, 7, load_bins()[1], 1536))
    assert isinstance(result, Generated)
    scene = PidFamily().scene(
        result.candidate.graph,
        result.candidate.layout,
        max(result.candidate.render_px),
    )
    graph = reconstruct(decode(result.idbuf), scene.elements)
    reconstructed_edges = {edge.ref: set(edge.endpoints) for edge in graph.edges}
    for edge in result.candidate.graph.edges:
        if edge.kind == "signal":
            assert reconstructed_edges[edge.id] == {edge.u, edge.v}


def test_solver_answers_cover_supported_question_programs() -> None:
    graph = ProcessGraph(
        nodes=(
            Node(id="n1", kind="source", tag="IN-100"),
            Node(id="n2", kind="instrument", tag="PT-200"),
            Node(id="n3", kind="valve_gate", tag="XV-300", state="open"),
            Node(id="n4", kind="sink", tag="OUT-500"),
        ),
        edges=(
            Edge(id="e1", u="n1", v="n2", kind="process"),
            Edge(id="e2", u="n2", v="n3", kind="process"),
            Edge(id="e3", u="n3", v="n4", kind="process"),
        ),
    )
    cases = (
        ("Q1_REACH", "bool", "reach(IN-100,OUT-500)", True),
        ("Q2_ISOLATE", "tag_set", "isolate(OUT-500)", ("XV-300",)),
        ("Q3_UPSTREAM_INSTR", "tag", "first_upstream(OUT-500,PT)", "PT-200"),
        ("Q5_COUNT_INLETS", "int", "count_in(OUT-500)", 1),
        ("Q6_PATH", "tag_seq", "path(IN-100,OUT-500)", ("IN-100", "PT-200", "XV-300", "OUT-500")),
    )
    for qtype, answer_type, program, expected in cases:
        question = Question(
            qtype=qtype,  # type: ignore[arg-type]
            text="Read the P&ID.",
            answer_type=answer_type,  # type: ignore[arg-type]
            answer=expected,
            evidence=("n1", "n4"),
            program=program,
        )
        assert answer_question(graph, question) == expected

    tee_graph = ProcessGraph(
        nodes=(
            Node(id="a", kind="source", tag="IN-1"),
            Node(id="t", kind="tee", tag="TEE-1"),
            Node(id="b", kind="sink", tag="OUT-1"),
        ),
        edges=(
            Edge(id="p1", u="a", v="t", kind="process"),
            Edge(id="p2", u="t", v="b", kind="process"),
        ),
    )
    connected = Question(
        qtype="Q4_CONNECTED_AT",
        text="Are the lines connected?",
        answer_type="bool",
        answer=True,
        evidence=("p1", "p2", "t"),
        program="connected(out(IN-1),in(OUT-1))",
    )
    assert answer_question(tee_graph, connected) is True

    control_graph = ProcessGraph(
        nodes=(
            Node(id="c", kind="controller", tag="PIC-10"),
            Node(id="v", kind="valve_control", tag="CV-10", state="open"),
        ),
        edges=(Edge(id="sig", u="c", v="v", kind="signal"),),
    )
    actuates = Question(
        qtype="Q7_ACTUATES",
        text="Which valve is controlled?",
        answer_type="tag",
        answer="CV-10",
        evidence=("c", "sig", "v"),
        program="actuates(PIC-10)",
    )
    assert answer_question(control_graph, actuates) == "CV-10"
    assert check_unique(connected.model_copy(update={"answer": False}), tee_graph).code == "NONUNIQUE"


def test_q5_and_q7_mutations_flip_answers() -> None:
    q5_graph = ProcessGraph(
        nodes=(
            Node(id="s1", kind="source", tag="IN-1"),
            Node(id="s2", kind="source", tag="IN-2"),
            Node(id="tank", kind="tank", tag="TK-1"),
            Node(id="v2", kind="valve_gate", tag="XV-2", state="open"),
        ),
        edges=(
            Edge(id="in1", u="s1", v="tank", kind="process"),
            Edge(id="in2", u="s2", v="v2", kind="process"),
            Edge(id="in3", u="v2", v="tank", kind="process"),
        ),
    )
    count_question = Question(
        qtype="Q5_COUNT_INLETS",
        text="How many inlets?",
        answer_type="int",
        answer=2,
        evidence=("tank", "in1", "in3"),
        program="count_in(TK-1)",
    )
    q5_twin = q5_drop_feed(q5_graph, count_question)
    assert answer_question(q5_twin, count_question) == 1
    assert {n.id for n in q5_twin.nodes} == {"s1", "tank"}  # the whole feed line (source + valve) is erased

    q7_graph = ProcessGraph(
        nodes=(
            Node(id="c", kind="controller", tag="PIC-1"),
            Node(id="v1", kind="valve_control", tag="CV-1", state="open"),
            Node(id="v2", kind="valve_control", tag="CV-2", state="open"),
        ),
        edges=(Edge(id="sig", u="c", v="v1", kind="signal"),),
    )
    control_question = Question(
        qtype="Q7_ACTUATES",
        text="Which valve is actuated?",
        answer_type="tag",
        answer="CV-1",
        evidence=("c", "sig", "v1"),
        program="actuates(PIC-1)",
    )
    q7_twin = q7_repoint(q7_graph, control_question)
    assert answer_question(q7_twin, control_question) == "CV-2"


def test_cropped_solo_mask_matches_idbuffer_raster(generated_q1: Generated) -> None:
    """The fast per-element mask must be pixel-identical to rasterising the element alone in the ID buffer."""
    from groundline.certify.sufficiency import _solo
    from groundline.core.schemas import Scene
    from groundline.render.idbuffer import idbuf_png

    candidate = generated_q1.candidate
    scene = PidFamily().scene(candidate.graph, candidate.layout, max(candidate.render_px))
    for element in scene.elements[:: max(1, len(scene.elements) // 25)]:
        alone = Scene(width_px=scene.width_px, height_px=scene.height_px, elements=(element,),
                      geometry={element.id: scene.geometry[element.id]})  # fmt: skip
        reference = decode(idbuf_png(alone)) == element.id
        solo = _solo(scene, element)
        full = np.zeros_like(reference)
        full[solo.y0 : solo.y1, solo.x0 : solo.x1] = solo.mask
        assert np.array_equal(full, reference), element

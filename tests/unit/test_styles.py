"""Seeded drawing styles: deterministic, inherited by the twin, and audited by the certificate."""

from __future__ import annotations

import pytest

from groundline.certify.defects import geometry_detection
from groundline.families.pid.family import PidFamily
from groundline.generate import Generated, generate_one
from groundline.render.raster import render_visual
from groundline.service import PipelineRun, changed_pixels, make_spec, run_pipeline


@pytest.fixture(scope="module")
def styled_pair() -> PipelineRun:
    for seed in range(1, 12):
        run = run_pipeline(make_spec("Q1_REACH", 0, seed, 0, styled=True))
        if run.certified:
            return run
    pytest.fail("no certified styled Q1 pair in seeds 1–11")


def test_styled_generation_is_deterministic_and_differs_from_reference() -> None:
    a = generate_one(PidFamily(), make_spec("Q1_REACH", 1, 3, 0, styled=True))
    b = generate_one(PidFamily(), make_spec("Q1_REACH", 1, 3, 0, styled=True))
    ref = generate_one(PidFamily(), make_spec("Q1_REACH", 1, 3, 0))
    assert isinstance(a, Generated) and isinstance(b, Generated) and isinstance(ref, Generated)
    assert a.png == b.png and a.candidate.layout.style == b.candidate.layout.style
    assert ref.candidate.layout.style is None and a.candidate.layout.style is not None
    assert a.png != ref.png
    assert ref.candidate.config_hash != a.candidate.config_hash


def test_twin_inherits_style_and_stays_a_minimal_pair(styled_pair: PipelineRun) -> None:
    base, twin = styled_pair.base, styled_pair.twin
    assert base is not None and twin is not None
    assert base.layout.style is not None and twin.layout.style == base.layout.style
    assert 0 < changed_pixels(styled_pair.images["base"], styled_pair.images["twin"]) < 2500
    assert base.certificate.thresholds["min_contrast"] > 0


def test_washout_is_rejected_and_controls_pass_on_a_styled_sheet(styled_pair: PipelineRun) -> None:
    base = styled_pair.base
    assert base is not None
    scene = PidFamily().scene(base.graph, base.layout, max(base.render_px))
    assert render_visual(scene) == styled_pair.images["base"]
    rejected, reason, expected = geometry_detection(scene, base.graph, base.question, base.question.evidence, "washout")
    assert rejected and expected and reason.startswith("LOW_CONTRAST")
    for control in ("control_rerender", "control_shift"):
        rejected, reason, _ = geometry_detection(scene, base.graph, base.question, base.question.evidence, control)
        assert not rejected, reason

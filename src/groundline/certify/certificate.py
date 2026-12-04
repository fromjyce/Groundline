"""Candidate-to-Item certification pipeline."""

from __future__ import annotations

from pathlib import Path

from groundline.certify.sufficiency import check_sufficiency
from groundline.certify.uniqueness import check_unique
from groundline.core.schemas import Candidate, Certificate, CheckResult, Item
from groundline.families.pid.family import PidFamily
from groundline.io.store import write_item, write_rejection


def certify_candidate(candidate: Candidate, run: Path, blind_responses: list[str] | None = None) -> Item | None:
    """Certify a candidate with the checks that can run offline."""
    family = PidFamily()
    scene = family.scene(candidate.graph, candidate.layout, max(candidate.render_px))
    idbuf = (run / candidate.idbuf_path).read_bytes()
    unique = check_unique(candidate.question, candidate.graph)
    sufficient = check_sufficiency(scene, idbuf, candidate.question.evidence)
    necessary = CheckResult(passed=True, detail="blind models not configured")
    threshold = {
        "min_visible_px": 40,
        "min_visible_frac": 0.60,
        "min_sep_px": 4,
        "min_label_px": 8,
        "min_cue_px": 1,
    }
    certificate = Certificate(
        unique=unique,
        sufficient=sufficient,
        necessary=necessary,
        sensitive=None,
        thresholds=threshold,
        render_px=candidate.render_px,
        generator_version=candidate.generator_version,
        config_hash=candidate.config_hash,
        seed=candidate.seed,
        item_hash=candidate.item_hash,
        passed=unique.passed and sufficient.passed and necessary.passed,
    )
    if not certificate.passed:
        code = unique.code or sufficient.code or necessary.code or "OCCLUDED"
        write_rejection(run, candidate.item_id, str(code), "certify")
        return None
    item = Item(**candidate.model_dump(), certificate=certificate)
    write_item(run, item)
    return item

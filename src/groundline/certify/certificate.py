"""Candidate-to-Item certification pipeline."""

from __future__ import annotations

import re
from pathlib import Path

from groundline.certify.necessity import check_necessity
from groundline.certify.sensitivity import check_sensitive
from groundline.certify.sufficiency import check_sufficiency
from groundline.certify.uniqueness import check_unique
from groundline.core.errors import RouteFail
from groundline.core.hashing import item_hash
from groundline.core.rng import make_rng
from groundline.core.schemas import Candidate, Certificate, CheckResult, Item
from groundline.families.pid.answers import answer_question
from groundline.families.pid.family import PidFamily
from groundline.families.pid.mutations import mutations_for
from groundline.io.store import write_item, write_rejection
from groundline.render.idbuffer import idbuf_png
from groundline.render.raster import render_visual


def certify_candidate(
    candidate: Candidate,
    run: Path,
    blind_responses: dict[str, list[str]] | None = None,
) -> Item | None:
    """Write a base item and twin only after every required check passes."""
    _invalidate_previous_certificate(run, candidate.item_id)
    family = PidFamily()
    scene = family.scene(candidate.graph, candidate.layout, max(candidate.render_px))
    idbuf_path = run / candidate.idbuf_path
    image_path = run / candidate.image_path
    if not image_path.exists() or not idbuf_path.exists():
        write_rejection(run, candidate.item_id, "OCCLUDED", "certify")
        return None
    idbuf = idbuf_path.read_bytes()
    unique = check_unique(candidate.question, candidate.graph)
    sufficient = check_sufficiency(scene, idbuf, candidate.question.evidence, candidate.graph, candidate.question)
    twin = _make_twin(candidate, family)
    sensitive = (
        check_sensitive(candidate.graph, twin.graph, candidate.question.answer, twin.question.answer)
        if twin is not None
        else CheckResult(passed=False, code="TWIN_NOFLIP", detail="no answer-flipping mutation available")
    )
    necessary = (
        CheckResult(passed=True, detail="identical text and opposite twin answer")
        if sensitive.passed and candidate.question.answer_type == "bool"
        else check_necessity(candidate.question, blind_responses or {})
    )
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
        sensitive=sensitive,
        thresholds=threshold,
        render_px=candidate.render_px,
        generator_version=candidate.generator_version,
        config_hash=candidate.config_hash,
        seed=candidate.seed,
        item_hash=candidate.item_hash,
        passed=unique.passed and sufficient.passed and necessary.passed and sensitive.passed,
    )
    if not certificate.passed:
        code = unique.code or sufficient.code or necessary.code or sensitive.code or "OCCLUDED"
        write_rejection(run, candidate.item_id, str(code), "certify")
        return None
    assert twin is not None
    twin_scene = family.scene(twin.graph, twin.layout, max(candidate.render_px))
    twin_png = render_visual(twin_scene)
    twin_idbuf = idbuf_png(twin_scene)
    twin_unique = check_unique(twin.question, twin.graph)
    twin_sufficient = check_sufficiency(
        twin_scene,
        twin_idbuf,
        twin.question.evidence,
        twin.graph,
        twin.question,
    )
    twin_necessary = (
        necessary if candidate.question.answer_type == "bool" else check_necessity(twin.question, blind_responses or {})
    )
    if not twin_unique.passed or not twin_sufficient.passed or not twin_necessary.passed:
        code = twin_unique.code or twin_sufficient.code or twin_necessary.code or "ROUNDTRIP_MISMATCH"
        write_rejection(run, candidate.item_id, str(code), "certify_twin")
        return None

    item = _store_certified(run, candidate, certificate, twin, twin_png, twin_idbuf, twin_unique, twin_sufficient,
                            twin_necessary)  # fmt: skip
    return item


def _invalidate_previous_certificate(run: Path, item_id: str) -> None:
    for stored_id in (item_id, f"{item_id}-tw"):
        certificate_path = run / "items" / stored_id / "item.json"
        if certificate_path.is_file():
            certificate_path.unlink()
    (run / "rejects" / f"{item_id}.json").unlink(missing_ok=True)


def _make_twin(candidate: Candidate, family: PidFamily) -> Candidate | None:
    for mutation in mutations_for(candidate.question.qtype)[:5]:
        graph = mutation(candidate.graph, candidate.question)
        if graph == candidate.graph:
            continue
        try:
            answer = answer_question(graph, candidate.question)
        except (ValueError, StopIteration):
            continue
        if answer == candidate.question.answer:
            continue
        added_evidence = set(candidate.question.evidence)
        edge_ids = set(candidate.graph.edge_by_id) ^ set(graph.edge_by_id)
        for edge_id in edge_ids:
            edge = graph.edge_by_id.get(edge_id) or candidate.graph.edge_by_id[edge_id]
            added_evidence.update((edge_id, edge.u, edge.v))
        question = candidate.question.model_copy(update={"answer": answer, "evidence": tuple(sorted(added_evidence))})
        try:
            layout = family.layout(
                graph,
                make_rng(candidate.seed, candidate.item_id, "twin-layout"),
                candidate.difficulty,
            )
        except RouteFail:
            continue
        return candidate.model_copy(
            update={
                "item_id": f"{candidate.item_id}-tw",
                "graph": graph,
                "layout": layout,
                "question": question,
                "image_path": f"items/{candidate.item_id}-tw/image.png",
                "idbuf_path": f"items/{candidate.item_id}-tw/idbuf.png",
                "twin_of": candidate.item_id,
            }
        )
    return None


def _store_certified(
    run: Path,
    candidate: Candidate,
    certificate: Certificate,
    twin: Candidate,
    twin_png: bytes,
    twin_idbuf: bytes,
    twin_unique: CheckResult,
    twin_sufficient: CheckResult,
    twin_necessary: CheckResult,
) -> Item | None:
    base = candidate.model_copy(
        update={
            "image_path": f"items/{candidate.item_id}/image.png",
            "idbuf_path": f"items/{candidate.item_id}/idbuf.png",
        }
    )
    item = Item(**base.model_dump(), certificate=certificate)
    index = re.search(r"-(\d+)$", candidate.item_id)
    if index is None:
        raise ValueError(f"cannot derive deterministic item index from {candidate.item_id}")
    config = {
        "family": candidate.family,
        "qtype": candidate.question.qtype,
        "bin": candidate.bin,
        "index": int(index.group(1)),
        "difficulty": candidate.difficulty.model_dump(),
        "long_side": max(candidate.render_px),
    }
    twin_hash = item_hash(
        candidate.generator_version,
        config,
        candidate.seed,
        twin_png,
    )
    twin_certificate = Certificate(
        unique=twin_unique,
        sufficient=twin_sufficient,
        necessary=twin_necessary,
        sensitive=CheckResult(passed=True),
        thresholds=certificate.thresholds,
        render_px=candidate.render_px,
        generator_version=candidate.generator_version,
        config_hash=candidate.config_hash,
        seed=candidate.seed,
        item_hash=twin_hash,
        passed=True,
    )
    stored_twin = twin.model_copy(update={"item_hash": twin_hash})
    twin_item = Item(**stored_twin.model_dump(), certificate=twin_certificate)
    image = run / candidate.image_path
    idbuf = run / candidate.idbuf_path
    if not image.exists() or not idbuf.exists():
        write_rejection(run, candidate.item_id, "OCCLUDED", "certify")
        return None
    base_dir = run / "items" / candidate.item_id
    twin_dir = run / "items" / twin.item_id
    base_dir.mkdir(parents=True, exist_ok=True)
    twin_dir.mkdir(parents=True, exist_ok=True)
    (base_dir / "image.png").write_bytes(image.read_bytes())
    (base_dir / "idbuf.png").write_bytes(idbuf.read_bytes())
    (twin_dir / "image.png").write_bytes(twin_png)
    (twin_dir / "idbuf.png").write_bytes(twin_idbuf)
    write_item(run, item)
    write_item(run, twin_item)
    return item

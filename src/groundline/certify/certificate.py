"""Candidate-to-Item certification pipeline."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from groundline.certify.necessity import check_necessity
from groundline.certify.sensitivity import check_sensitive
from groundline.certify.sufficiency import (
    MIN_CNR,
    MIN_CONTRAST,
    MIN_CONTRAST_KEPT,
    MIN_CUE_PX,
    MIN_ELEMENT_PX,
    check_sufficiency,
)
from groundline.certify.uniqueness import check_unique
from groundline.core.errors import GroundlineError, RouteFail
from groundline.core.hashing import item_hash
from groundline.core.schemas import Candidate, Certificate, CheckResult, Item, Layout, ProcessGraph, Question
from groundline.families.pid.answers import answer_question
from groundline.families.pid.family import PidFamily
from groundline.families.pid.layout import join_layout, twin_layout
from groundline.families.pid.mutations import mutations_for, q4_join_at_crossing
from groundline.io.store import write_item, write_rejection
from groundline.render.idbuffer import idbuf_png
from groundline.render.raster import render_visual

BlindSource = Callable[[Question], Mapping[str, Sequence[str]]]


def certify_candidate(
    candidate: Candidate,
    run: Path,
    blind: BlindSource | Mapping[str, Sequence[str]] | None = None,
) -> Item | None:
    """Write a base item and twin only after every required check passes.

    `blind` supplies text-only samples per model family for non-boolean necessity (SPEC §7.3). A callable
    is invoked only for candidates that already passed uniqueness, sufficiency and sensitivity, so
    blind-model budget is spent on survivors only."""
    _invalidate_previous_certificate(run, candidate.item_id)
    family = PidFamily()
    scene = family.scene(candidate.graph, candidate.layout, max(candidate.render_px))
    idbuf_path = run / candidate.idbuf_path
    image_path = run / candidate.image_path
    if not image_path.exists() or not idbuf_path.exists():
        write_rejection(run, candidate.item_id, "OCCLUDED", "certify", "candidate image or ID buffer file is missing")
        return None
    idbuf = idbuf_path.read_bytes()
    unique = check_unique(candidate.question, candidate.graph)
    sufficient = check_sufficiency(scene, idbuf, candidate.question.evidence, candidate.graph, candidate.question,
                                   image_path.read_bytes())  # fmt: skip
    twin = _make_twin(candidate, family)
    if candidate.layout.mirrored:
        # Q8 convention pair: the partner is the same graph drawn left→right, so the answer is meant to
        # stay the same; what is measured is whether drawing direction changes model accuracy.
        sensitive = CheckResult(passed=True, detail="convention pair: identical graph and answer, drawing mirrored")
    elif twin is not None:
        sensitive = check_sensitive(candidate.graph, twin.graph, candidate.question.answer, twin.question.answer)
    else:
        sensitive = CheckResult(passed=False, code="TWIN_NOFLIP", detail="no answer-flipping, layout-preserving edit")
    blind_responses: Mapping[str, Sequence[str]] = {}
    if candidate.question.answer_type == "bool":
        # Boolean necessity is by construction: twins share the text with opposite answers, so a
        # text-only reader scores 0 pairs. Without a valid twin that argument does not hold.
        necessary = (
            CheckResult(passed=True, detail="identical text and opposite twin answer")
            if sensitive.passed
            else CheckResult(passed=False, code=sensitive.code, detail=f"needs a flipping twin: {sensitive.detail}")
        )
    elif not (unique.passed and sufficient.passed and sensitive.passed):
        necessary = CheckResult(passed=False, code="NECESSITY_UNTESTED", detail="not run: an earlier check failed")
    else:
        blind_responses = blind(candidate.question) if callable(blind) else (blind or {})
        necessary = check_necessity(candidate.question, blind_responses)
    threshold = {
        "min_visible_px": MIN_ELEMENT_PX,
        "min_visible_frac": 0.60,
        "min_sep_px": 4,
        "min_label_px": 8,
        "min_cue_px": MIN_CUE_PX,
    }
    if candidate.layout.style is not None:
        threshold |= {"min_contrast": MIN_CONTRAST, "min_contrast_kept": MIN_CONTRAST_KEPT, "min_cnr": MIN_CNR}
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
        checks = {"unique": unique, "sufficient": sufficient, "sensitive": sensitive, "necessary": necessary}
        failed = next(c for c in checks.values() if not c.passed)
        write_rejection(run, candidate.item_id, str(failed.code or "OCCLUDED"), "certify", failed.detail, checks)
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
        twin_png,
    )
    # The twin's text is identical, so the same blind samples are scored against the twin's answer.
    twin_necessary = (
        necessary if candidate.question.answer_type == "bool" else check_necessity(twin.question, blind_responses)
    )
    if not twin_unique.passed or not twin_sufficient.passed or not twin_necessary.passed:
        checks = {"unique": twin_unique, "sufficient": twin_sufficient, "necessary": twin_necessary}
        failed = next(c for c in checks.values() if not c.passed)
        write_rejection(
            run, candidate.item_id, str(failed.code or "ROUNDTRIP_MISMATCH"), "certify_twin", failed.detail, checks
        )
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
    if candidate.layout.mirrored:
        return _partner(candidate, candidate.graph, candidate.layout.model_copy(update={"mirrored": False}),
                        candidate.question)  # fmt: skip
    if candidate.question.qtype == "Q4_CONNECTED_AT":
        return _junction_twin(candidate)
    for mutation in mutations_for(candidate.question.qtype)[:5]:
        graph = mutation(candidate.graph, candidate.question)
        if graph == candidate.graph:
            continue
        try:
            answer = answer_question(graph, candidate.question)
        except (GroundlineError, ValueError, StopIteration):  # e.g. NonUnique: the mutation made it ambiguous
            continue
        if answer == candidate.question.answer:
            continue
        question = candidate.question.model_copy(update={"answer": answer, "evidence": _evidence_for(candidate, graph)})
        try:
            # Minimal pair: keep the base placement (and, for state-only edits, the whole layout).
            layout = twin_layout(candidate.graph, candidate.layout, graph, candidate.difficulty)
        except RouteFail:
            continue
        return _partner(candidate, graph, layout, question)
    return None


def _evidence_for(candidate: Candidate, graph: ProcessGraph) -> tuple[str, ...]:
    """Base evidence plus every element the edit touched: it must be visible for the flip to be readable."""
    evidence = set(candidate.question.evidence)
    for edge_id in set(candidate.graph.edge_by_id) ^ set(graph.edge_by_id):
        edge = graph.edge_by_id.get(edge_id) or candidate.graph.edge_by_id[edge_id]
        evidence.update((edge_id, edge.u, edge.v))
    evidence.update(n.id for n in graph.nodes if candidate.graph.by_id.get(n.id) != n)
    return tuple(sorted(evidence))


def _junction_twin(candidate: Candidate) -> Candidate | None:
    """Q4: crossing (jump) → junction (dot) at the same cell, all routes kept (SPEC §8)."""
    joined = q4_join_at_crossing(candidate.graph, candidate.question, candidate.layout)
    if joined is None:
        return None
    graph, cell = joined
    tee = next(n.id for n in graph.nodes if n.id not in candidate.graph.by_id)
    crossing = next(x for x in candidate.layout.crossings if x.at == cell)
    splits = {}
    for edge_id in crossing.edges:
        halves = sorted(e.id for e in graph.edges if e.id in (edge_id, f"{edge_id}j"))
        into = next(h for h in halves if graph.edge_by_id[h].v == tee)
        splits[edge_id] = (into, next(h for h in halves if h != into))
    try:
        layout = join_layout(candidate.layout, tee, cell, splits)
    except RouteFail:
        return None
    question = candidate.question.model_copy(update={"answer": True, "evidence": _evidence_for(candidate, graph)})
    return _partner(candidate, graph, layout, question)


def _partner(candidate: Candidate, graph: ProcessGraph, layout: Layout, question: Question) -> Candidate:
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
        write_rejection(run, candidate.item_id, "OCCLUDED", "certify", "candidate image or ID buffer file is missing")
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

"""SPEC §8: every twin mutation flips the solver answer and keeps the drawing a minimal pair."""

from __future__ import annotations

import pytest

from groundline.certify.certificate import _junction_twin, _make_twin
from groundline.core.errors import GroundlineError
from groundline.core.schemas import QType
from groundline.families.pid.answers import answer_question
from groundline.families.pid.family import PidFamily
from groundline.families.pid.layout import route_overlap, twin_layout
from groundline.families.pid.mutations import mutations_for
from groundline.generate import Generated, Spec, generate_one
from groundline.io.config import load_bins

QTYPES: list[QType] = ["Q1_REACH", "Q2_ISOLATE", "Q3_UPSTREAM_INSTR", "Q5_COUNT_INLETS", "Q6_PATH", "Q7_ACTUATES"]


@pytest.mark.parametrize("qtype", QTYPES)
def test_mutation_flips_answer_and_preserves_placement(qtype: QType) -> None:
    flipped = 0
    for seed, bin_id, index in ((s, b, i) for s in range(1, 5) for b in (1, 3) for i in (0, 1)):
        spec = Spec("pid", qtype, bin_id, index, seed, load_bins()[bin_id], 1536)
        result = generate_one(PidFamily(), spec)
        if not isinstance(result, Generated):
            continue
        cand = result.candidate
        for mutation in mutations_for(qtype):
            twin = mutation(cand.graph, cand.question)
            if twin == cand.graph:
                continue
            assert answer_question(twin, cand.question) != cand.question.answer
            try:
                layout = twin_layout(cand.graph, cand.layout, twin, cand.difficulty)
            except GroundlineError:
                continue  # rejected rather than re-laid-out: allowed, the certifier then drops the item
            base_pos = {p.node_id: (p.x, p.y, p.w, p.h) for p in cand.layout.placed}
            assert all(base_pos[p.node_id] == (p.x, p.y, p.w, p.h) for p in layout.placed)
            assert route_overlap(cand.layout, layout) >= 0.9
            flipped += 1
    assert flipped > 0, f"{qtype}: no case produced a drawable flipping twin"


def _generated(qtype: QType, seed: int, bin_id: int, index: int) -> Generated | None:
    result = generate_one(PidFamily(), Spec("pid", qtype, bin_id, index, seed, load_bins()[bin_id], 1536))
    return result if isinstance(result, Generated) else None


def test_q4_junction_twin_only_replaces_the_jump_with_a_dot() -> None:
    joined = 0
    for seed, bin_id, index in ((s, b, i) for s in range(1, 4) for b in (0, 2, 4) for i in (1, 3)):
        gen = _generated("Q4_CONNECTED_AT", seed, bin_id, index)
        if gen is None:
            continue
        twin = _junction_twin(gen.candidate)
        if twin is None:
            continue
        base, layout = gen.candidate, twin.layout
        assert base.question.answer is False and twin.question.answer is True
        assert answer_question(twin.graph, twin.question) is True
        # placements unchanged, one tee added at the former crossing, which is gone
        assert {p.node_id: p for p in base.layout.placed}.items() <= {p.node_id: p for p in layout.placed}.items()
        (tee,) = {p.node_id for p in layout.placed} - {p.node_id for p in base.layout.placed}
        cell = (layout.placed_by_id[tee].x, layout.placed_by_id[tee].y)
        assert cell in {x.at for x in base.layout.crossings} and cell not in {x.at for x in layout.crossings}
        # every base pipe cell is still drawn (split routes keep their exact cells)
        base_cells = {c for r in base.layout.routes for c in r.points} - {cell}
        assert base_cells == {c for r in layout.routes for c in r.points}
        assert all(e.id in layout.route_by_id for e in twin.graph.edges if e.kind == "process")
        joined += 1
    assert joined >= 3


def test_q8_convention_pair_is_the_same_graph_mirrored() -> None:
    gen = _generated("Q8_CONVENTION", 1, 1, 0)
    assert gen is not None and gen.candidate.layout.mirrored
    twin = _make_twin(gen.candidate, PidFamily())
    assert twin is not None
    assert twin.graph == gen.candidate.graph and twin.question.answer == gen.candidate.question.answer
    assert not twin.layout.mirrored
    assert twin.layout.model_copy(update={"mirrored": True}) == gen.candidate.layout
    base_scene = PidFamily().scene(gen.candidate.graph, gen.candidate.layout, 1536)
    twin_scene = PidFamily().scene(twin.graph, twin.layout, 1536)
    assert (base_scene.width_px, base_scene.height_px) == (twin_scene.width_px, twin_scene.height_px)
    assert sorted((e.ref, e.role) for e in base_scene.elements) == sorted((e.ref, e.role) for e in twin_scene.elements)

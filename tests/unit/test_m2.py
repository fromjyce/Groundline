from __future__ import annotations

from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from groundline.analysis.metrics import accuracy, by_qtype, wilson
from groundline.certify.defects import inject_defect, summarize
from groundline.certify.necessity import check_necessity
from groundline.certify.pixelgraph import reconstruct
from groundline.certify.sensitivity import check_sensitive, try_mutations
from groundline.certify.uniqueness import check_unique
from groundline.core.schemas import Edge, Element, Node, ProcessGraph, Question
from groundline.eval.cache import cache_get, cache_put, call_key
from groundline.eval.parse import parse_answer
from groundline.eval.prompts import format_answer, text_prompt, visual_prompt
from groundline.eval.score import exact_match, set_f1
from groundline.families.pid.answers import answer_question
from groundline.families.pid.mutations import q1_toggle, q5_drop_feed, q7_repoint


def simple_graph() -> ProcessGraph:
    nodes = (
        Node(id="n1", kind="source", tag="IN-100"),
        Node(id="n2", kind="valve_gate", tag="XV-300", state="open"),
        Node(id="n3", kind="sink", tag="OUT-500"),
    )
    edges = (
        Edge(id="e1", u="n1", v="n2", kind="process"),
        Edge(id="e2", u="n2", v="n3", kind="process"),
    )
    return ProcessGraph(nodes=nodes, edges=edges)


def item_graph(question: Question) -> object:
    from groundline.core.schemas import Candidate, DifficultyVector, Layout

    graph = simple_graph()
    difficulty = DifficultyVector(
        n_units=1,
        n_sources=1,
        n_sinks=1,
        p_bypass=0.0,
        n_instruments=0,
        n_feeds=0,
        n_drains=0,
        n_recycles=0,
        n_loops=0,
        min_gap_cells=1,
        sweeps=1,
    )
    layout = Layout(cols=10, rows=10, placed=(), routes=(), crossings=())
    return Candidate(
        item_id="test",
        family="pid",
        difficulty=difficulty,
        bin=0,
        graph=graph,
        layout=layout,
        question=question,
        image_path="image.png",
        idbuf_path="idbuf.png",
        render_px=(10, 10),
        generator_version="0.1.0",
        config_hash="x",
        seed=1,
        item_hash="y",
    )


def test_uniqueness_and_necessity() -> None:
    graph = simple_graph()
    question = Question(
        qtype="Q1_REACH",
        text="Can fluid move?",
        answer_type="bool",
        answer=True,
        evidence=("n1", "n2", "n3"),
        program="reach(IN-100,OUT-500)",
    )
    assert check_unique(question, graph).passed
    assert answer_question(graph, question) is True
    assert check_necessity(
        question,
        {"provider_a": ["ANSWER: no"] * 3, "provider_b": ["ANSWER: no"] * 3},
    ).passed
    leaked = check_necessity(
        question,
        {"provider_a": ["ANSWER: yes"] * 3, "provider_b": ["ANSWER: no"] * 3},
    )
    assert not leaked.passed and leaked.code == "BLIND_LEAK"
    untested = check_necessity(question, {"provider_a": ["ANSWER: no"] * 3})
    assert not untested.passed and untested.code == "NECESSITY_UNTESTED"

    tag_question = question.model_copy(update={"qtype": "Q3_UPSTREAM_INSTR", "answer_type": "tag", "answer": "PT-123"})
    assert check_necessity(
        tag_question,
        {"provider_a": ["ANSWER: PT-456"] * 3, "provider_b": ["ANSWER: PT-456"] * 3},
    ).passed


def test_sensitivity_mutations_and_defects(tmp_path) -> None:
    graph = simple_graph()
    question = Question(
        qtype="Q1_REACH",
        text="Can fluid move?",
        answer_type="bool",
        answer=True,
        evidence=("n1", "n2", "n3"),
        program="reach(IN-100,OUT-500)",
    )
    twin = q1_toggle(graph, question)
    assert twin.nodes[1].state == "closed"
    assert not check_sensitive(graph, twin, True, True).passed
    assert check_sensitive(graph, twin, True, False).passed
    assert try_mutations(graph, question, [q1_toggle], lambda g, q: g.nodes[1].state == "open") is not None
    assert q5_drop_feed(graph, question) == graph  # not a count question: no edit
    assert q7_repoint(graph, question) == graph

    ids: NDArray[np.uint32] = np.ones((5, 5), dtype=np.uint32)
    ids[2, 2] = 7
    for defect in ("occlude", "shrink", "delete", "label_overlap"):
        assert inject_defect(ids, 7, defect, paired_id=1).shape == ids.shape
    assert inject_defect(ids, 7, "merge", paired_id=1).shape == ids.shape
    assert summarize({"merge": True, "delete": True}) == {"delete": 1.0, "merge": 1.0}


def test_reconstruct_and_metrics(tmp_path) -> None:
    ids = np.ones((3, 3), dtype=np.uint32)
    result = reconstruct(ids, [])
    assert result.nodes == () and result.edges == ()
    ids = np.zeros((3, 7), dtype=np.uint32)
    ids[1, 0] = 1
    ids[1, 1:6] = 2
    ids[1, 6] = 3
    roles = [
        Element(id=1, ref="n1", role="node", variant="source"),
        Element(id=2, ref="e1", role="pipe"),
        Element(id=3, ref="n2", role="node", variant="sink"),
    ]
    pixel_graph = reconstruct(ids, roles)
    assert {node.ref for node in pixel_graph.nodes} == {"n1", "n2"}
    assert pixel_graph.edges[0].endpoints == ("n1", "n2")
    assert wilson(1, 2)[0] >= 0.0
    assert wilson(0, 0) is None
    records = [
        {"measured": True, "correct": True, "qtype": "Q1_REACH"},
        {"measured": False, "correct": False, "qtype": "Q1_REACH"},
    ]
    assert accuracy(records)[0] == 1.0
    assert by_qtype(records)["Q1_REACH"] == 1.0

    cache = tmp_path / "cache"
    key = call_key("provider", "model", "prompt", b"png", {"temperature": 0})
    assert cache_get(cache, key) is None
    cache_put(cache, key, "response")
    assert cache_get(cache, key) == "response"


def test_parse_prompt_and_score() -> None:
    question = Question(
        qtype="Q1_REACH",
        text="Can fluid move?",
        answer_type="bool",
        answer=True,
        evidence=("n1",),
        program="reach(IN-100,OUT-500)",
    )
    item = item_graph(question)
    assert isinstance(item, object)
    assert parse_answer("ANSWER: yes", item) is True  # type: ignore[arg-type]
    assert exact_match(item, "ANSWER: yes")  # type: ignore[arg-type]
    assert visual_prompt(question).endswith("Return only one line, with no explanation: ANSWER: yes|no")
    assert "ANSWER:" in text_prompt(question)
    assert format_answer(question) == "yes|no"
    for text in ("ANSWER: Yes.", "**ANSWER:** yes", "> ANSWER: `yes`", "ANSWER: yes  "):
        assert parse_answer(text, item) is True, text  # type: ignore[arg-type]
    assert parse_answer("ANSWER:\nyes", item) is None  # type: ignore[arg-type]  # never reads the next line
    int_item = item_graph(question.model_copy(update={"answer_type": "int", "answer": 4}))
    assert parse_answer("ANSWER: 4.", int_item) == 4  # type: ignore[arg-type]
    assert parse_answer("ANSWER: 4 inlets", int_item) == 4  # type: ignore[arg-type]
    assert parse_answer("ANSWER: 4 or 5", int_item) is None  # type: ignore[arg-type]
    seq_item = item_graph(question.model_copy(update={"answer_type": "tag_seq", "answer": ("IN-100", "XV-300")}))
    assert parse_answer("ANSWER: IN-100 → XV-300", seq_item) == ("IN-100", "XV-300")  # type: ignore[arg-type]

    tag_question = question.model_copy(update={"answer_type": "tag_set", "answer": ("XV-300", "XV-301")})
    tag_item = item_graph(tag_question)
    assert set_f1(tag_item, "ANSWER: XV-300, XV-301") == 0.0  # type: ignore[arg-type]


def test_cache_put_is_atomic_and_leaves_no_temp_files(tmp_path: Path) -> None:
    cache_put(tmp_path, "k", '{"text": "ANSWER: yes"}')
    cache_put(tmp_path, "k", '{"text": "ANSWER: no"}')
    assert cache_get(tmp_path, "k") == '{"text": "ANSWER: no"}'
    assert [p.name for p in tmp_path.iterdir()] == ["k.json"]

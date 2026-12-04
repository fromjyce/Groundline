"""P&ID topology grammar (SPEC §4). Plausible process topology, not a simulator.

Invariants of `sample` output (tested): weakly connected; every node other than sources and
controllers has ≥1 upstream process edge; every controller has exactly one input and one output
signal edge; visible tags unique; nodes/edges sorted by id. Instruments are in-line process nodes.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from groundline.core.rng import pick
from groundline.core.schemas import DifficultyVector, Edge, Node, NodeKind, ProcessGraph

TAG_BASE: dict[NodeKind, tuple[str, int]] = {
    "tank": ("T", 100), "pump": ("P", 100), "heat_exchanger": ("E", 200), "vessel": ("V", 200),
    "valve_gate": ("XV", 300), "valve_globe": ("XV", 300), "valve_control": ("CV", 300),
    "valve_check": ("NRV", 300), "source": ("IN", 400), "sink": ("OUT", 500),
}  # fmt: skip
INSTRUMENT_LETTERS = ("P", "F", "T", "L")


@dataclass(frozen=True)
class Hints:
    """Generator requests the question compiler needs to be satisfiable.
    inlets: some vessel/tank must have exactly this many process inlets."""

    inlets: int | None = None


class _Builder:
    def __init__(self, rng: np.random.Generator) -> None:
        self.rng = rng
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.used: set[str] = set()

    def _number(self, prefix: str, base: int, span: int) -> str:
        for _ in range(10_000):
            tag = f"{prefix}-{base + int(self.rng.integers(0, span)):03d}"
            if tag not in self.used:
                self.used.add(tag)
                return tag
        raise RuntimeError(f"tag space exhausted for {prefix}")  # pragma: no cover

    def add(self, kind: NodeKind, tag: str | None = None, state: str | None = None) -> str:
        nid = f"n{len(self.nodes):03d}"
        if tag is None:
            tag = nid if kind == "tee" else self._number(*TAG_BASE[kind], 100)
        self.nodes[nid] = Node.model_validate({"id": nid, "kind": kind, "tag": tag, "state": state})
        return nid

    def instrument(self, letter: str) -> str:
        return self.add("instrument", tag=self._number(f"{letter}T", 100, 900))

    def valve(self, closable_only: bool = False) -> str:
        r = self.rng.random()
        if r < 0.15 and not closable_only:
            return self.add("valve_check")
        kind: NodeKind = "valve_globe" if r > 0.85 else "valve_gate"
        return self.add(kind, state="open" if self.rng.random() < 0.7 else "closed")

    def edge(self, u: str, v: str, kind: str = "process") -> None:
        self.edges.append(Edge.model_validate({"id": f"e{len(self.edges):03d}", "u": u, "v": v, "kind": kind}))

    def chain(self, cur: str, seq: list[str]) -> str:
        for n in seq:
            self.edge(cur, n)
            cur = n
        return cur

    def split(self, i: int, mid: str) -> None:
        """Replace process edge i (u→v) by u→mid→v, keeping its id on u→mid."""
        e = self.edges[i]
        self.edges[i] = e.model_copy(update={"v": mid})
        self.edge(mid, e.v)

    def kind(self, n: str) -> NodeKind:
        return self.nodes[n].kind

    def preds(self, n: str) -> list[str]:
        return [e.u for e in self.edges if e.v == n and e.kind == "process"]

    def succs(self, n: str) -> list[str]:
        return [e.v for e in self.edges if e.u == n and e.kind == "process"]

    def graph(self, d: DifficultyVector) -> ProcessGraph:
        meta = {k: int(v) for k, v in d.model_dump().items() if isinstance(v, int)}
        return ProcessGraph(nodes=tuple(sorted(self.nodes.values(), key=lambda n: n.id)),
                            edges=tuple(sorted(self.edges, key=lambda e: e.id)), meta=meta)  # fmt: skip


def _stage(b: _Builder, cur: str, kind: NodeKind, p_bypass: float) -> str:
    unit = b.add(kind)
    p_iso = 0.8 if kind == "pump" else 0.3
    pre = [b.valve()] if b.rng.random() < p_iso else []
    post = [b.valve()] if b.rng.random() < p_iso else []
    if b.kind(cur) == "tee":
        cur = b.chain(cur, [b.valve()])
    if b.rng.random() < p_bypass:
        split, merge = b.add("tee"), b.add("tee")
        b.edge(cur, split)
        b.chain(split, [*pre, unit, *post, merge])
        b.chain(split, [b.valve(), merge])
        return merge
    return b.chain(cur, [*pre, unit, *post])


def _main_train(b: _Builder, d: DifficultyVector) -> list[str]:
    """source(s) → stages → sink(s). Returns the unit nodes in train order."""
    srcs = [b.add("source") for _ in range(d.n_sources)]
    if len(srcs) == 1:
        cur = b.chain(srcs[0], [b.valve()])
    else:
        cur = b.add("tee")
        for s in srcs:
            b.chain(s, [b.valve(), cur])
    pool: list[NodeKind] = ["heat_exchanger", "vessel", "tank", "pump"]
    kinds: list[NodeKind] = ["pump", *(pick(b.rng, pool) for _ in range(d.n_units - 1))]
    if not any(k in ("vessel", "tank") for k in kinds):
        kinds[-1] = "vessel"
    units = []
    for kind in kinds:
        cur = _stage(b, cur, kind, d.p_bypass)
        units.append(next(n for n in reversed(b.nodes) if b.kind(n) == kind))
    if b.kind(cur) == "tee":
        cur = b.chain(cur, [b.valve()])
    if d.n_sinks == 1:
        b.chain(cur, [b.valve(), b.add("sink")])
    else:
        t = b.add("tee")
        b.edge(cur, t)
        for _ in range(d.n_sinks):
            b.chain(t, [b.valve(), b.add("sink")])
    return units


def _recycle(b: _Builder, units: list[str], avoid: str | None) -> None:
    """Tee off after a late unit and feed back into an earlier in-line edge through a new tee."""
    late = [u for u in units[len(units) // 2 :] if len(b.succs(u)) == 1]
    order = {u: k for k, u in enumerate(units)}
    if not late:
        return
    src = pick(b.rng, late)
    i_out = next(i for i, e in enumerate(b.edges) if e.u == src and e.kind == "process")
    early = [
        i for i, e in enumerate(b.edges)
        if e.kind == "process" and "tee" not in (b.kind(e.u), b.kind(e.v)) and e.v != avoid
        and b.kind(e.u) != "source" and order.get(e.v, order.get(e.u, len(units))) < order[src]
    ]  # fmt: skip
    if not early:
        return
    i_in = pick(b.rng, early)
    t_out, t_in = b.add("tee"), b.add("tee")
    b.split(i_out, t_out)
    b.split(i_in, t_in)
    b.chain(t_out, [b.valve(), t_in])


def _instruments(b: _Builder, n: int) -> None:
    letters = ["P", "P", "T", "T"][:n] + [pick(b.rng, INSTRUMENT_LETTERS) for _ in range(max(0, n - 4))]
    b.rng.shuffle(letters)
    for letter in letters:
        cand = [
            i for i, e in enumerate(b.edges)
            if e.kind == "process" and "instrument" not in (b.kind(e.u), b.kind(e.v))
        ]  # fmt: skip
        b.split(pick(b.rng, cand), b.instrument(letter))


def _control_loops(b: _Builder, n: int) -> None:
    """controller reads one instrument and actuates one control valve via signal edges."""
    for _ in range(n):
        instr = [i for i in b.nodes if b.kind(i) == "instrument" and not _has_signal(b, i)]
        if not instr:
            return
        sensor = pick(b.rng, instr)
        gates = [v for v in b.nodes if b.kind(v) == "valve_gate"]
        if gates:
            cv = pick(b.rng, gates)
            b.used.discard(b.nodes[cv].tag)
            b.nodes[cv] = Node(id=cv, kind="valve_control", tag=b._number("CV", 300, 100), state="open")
        else:  # pragma: no cover - every bin has gate valves in practice
            cand = [i for i, e in enumerate(b.edges) if e.kind == "process"]
            cv = b.add("valve_control", state="open")
            b.split(pick(b.rng, cand), cv)
        letter = b.nodes[sensor].tag[0]
        ctrl = b.add("controller", tag=b._number(f"{letter}IC", 100, 900))
        b.edge(sensor, ctrl, "signal")
        b.edge(ctrl, cv, "signal")
    # Q7 requires at least two control valves on a sheet.  Add a second control
    # valve for control-loop bins even when the process line has only one gate.
    if n:
        control_valves = [v for v in b.nodes if b.kind(v) == "valve_control"]
        if len(control_valves) < 2:
            gate = next((v for v in b.nodes if b.kind(v) == "valve_gate"), None)
            if gate is not None:
                cv = gate
                b.used.discard(b.nodes[cv].tag)
                b.nodes[cv] = Node(
                    id=cv,
                    kind="valve_control",
                    tag=b._number("CV", 300, 100),
                    state="open",
                )
            else:
                cand = [i for i, e in enumerate(b.edges) if e.kind == "process"]
                if cand:
                    cv = b.add("valve_control", state="open")
                    b.split(pick(b.rng, cand), cv)


def _has_signal(b: _Builder, n: str) -> bool:
    return any(e.kind == "signal" and n in (e.u, e.v) for e in b.edges)


def sample(rng: np.random.Generator, d: DifficultyVector, hints: Hints = Hints()) -> ProcessGraph:
    b = _Builder(rng)
    units = _main_train(b, d)
    target = None
    if hints.inlets is not None:
        vessels = [u for u in units if b.kind(u) in ("vessel", "tank") and len(b.preds(u)) <= hints.inlets]
        if vessels:
            target = pick(rng, vessels)
            for _ in range(hints.inlets - len(b.preds(target))):
                b.chain(b.add("source"), [b.valve(), target])
    others = [u for u in units if b.kind(u) in ("vessel", "tank") and u != target]
    for _ in range(d.n_feeds if others else 0):
        b.chain(b.add("source"), [b.valve(), pick(rng, others)])
    drainable = [u for u in units if b.kind(u) in ("vessel", "tank")]
    for _ in range(d.n_drains):
        b.chain(pick(rng, drainable), [b.valve(), b.add("sink")])
    for _ in range(d.n_recycles):
        _recycle(b, units, avoid=target)
    _instruments(b, d.n_instruments)
    _control_loops(b, d.n_loops)
    return b.graph(d)

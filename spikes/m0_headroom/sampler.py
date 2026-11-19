"""M0 spike: P&ID-like process graph sampler. Throwaway; not the engine.

All randomness comes from the numpy Generator passed in. Node ids are assigned in creation order,
so output is deterministic for a given seed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# tag prefix and numeric base per kind (numeric part sampled, not sequential — SPEC §4)
TAG_BASE = {
    "tank": ("T", 100), "pump": ("P", 100), "heat_exchanger": ("E", 200), "vessel": ("V", 200),
    "valve": ("XV", 300), "check": ("NRV", 300), "source": ("IN", 400), "sink": ("OUT", 500),
}
INSTR_KINDS = ("PT", "FT", "TT", "LT")

LEVELS: dict[int, dict] = {
    1: dict(n_sources=1, n_sinks=1, n_stages=3, p_bypass=0.25, n_instr=4, n_feeds=0, n_drains=0,
            n_recycles=0, sweeps=2, cross_pen=20, bend_pen=4),
    2: dict(n_sources=2, n_sinks=2, n_stages=5, p_bypass=0.4, n_instr=7, n_feeds=1, n_drains=1,
            n_recycles=1, sweeps=1, cross_pen=8, bend_pen=3),
    3: dict(n_sources=3, n_sinks=2, n_stages=7, p_bypass=0.5, n_instr=10, n_feeds=2, n_drains=2,
            n_recycles=2, sweeps=0, cross_pen=3, bend_pen=2),
}


@dataclass
class Node:
    id: str
    kind: str  # source sink tank pump heat_exchanger vessel valve check instrument tee
    tag: str
    state: str | None = None  # valves only: open | closed
    ikind: str | None = None  # instruments only: PT FT TT LT


@dataclass
class Graph:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)  # (eid, u, v), flow u -> v

    def succ(self, n: str) -> list[str]:
        return [v for _, u, v in self.edges if u == n]

    def pred(self, n: str) -> list[str]:
        return [u for _, u, v in self.edges if v == n]

    def tags(self) -> list[str]:
        return sorted(n.tag for n in self.nodes.values() if n.kind != "tee")


class Builder:
    def __init__(self, rng: np.random.Generator) -> None:
        self.rng = rng
        self.g = Graph()
        self._used: set[str] = set()
        self._eid = 0

    def _tag(self, prefix: str, base: int) -> str:
        while True:
            t = f"{prefix}-{base + int(self.rng.integers(0, 100)):03d}"
            if t not in self._used:
                self._used.add(t)
                return t

    def add(self, kind: str, **kw) -> str:
        nid = f"n{len(self.g.nodes):03d}"
        if kind == "tee":
            tag = nid
        elif kind == "instrument":
            tag = self._tag(kw["ikind"], int(self.rng.integers(1, 9)) * 100)
        else:
            tag = self._tag(*TAG_BASE[kind])
        self.g.nodes[nid] = Node(nid, kind, tag, **kw)
        return nid

    def valve(self) -> str:
        if self.rng.random() < 0.15:
            return self.add("check")
        return self.add("valve", state="open" if self.rng.random() < 0.7 else "closed")

    def edge(self, u: str, v: str) -> str:
        eid = f"e{self._eid:03d}"
        self._eid += 1
        self.g.edges.append((eid, u, v))
        return eid

    def chain(self, cur: str, seq: list[str]) -> str:
        for n in seq:
            self.edge(cur, n)
            cur = n
        return cur

    def split_edge(self, i: int, mid: str) -> None:
        eid, u, v = self.g.edges[i]
        self.g.edges[i] = (eid, u, mid)
        self.edge(mid, v)

    def is_tee(self, n: str) -> bool:
        return self.g.nodes[n].kind == "tee"


def _main_train(b: Builder, cfg: dict) -> list[str]:
    """Build source(s) -> stages -> sink(s). Returns unit node ids in train order."""
    rng = b.rng
    srcs = [b.add("source") for _ in range(cfg["n_sources"])]
    if len(srcs) == 1:
        cur = b.chain(srcs[0], [b.valve()])
    else:
        cur = b.add("tee")
        for s in srcs:
            b.chain(s, [b.valve(), cur])
    kinds = ["pump"] + [str(k) for k in rng.choice(
        ["heat_exchanger", "vessel", "tank", "pump"], cfg["n_stages"] - 1)]
    if not any(k in ("vessel", "tank") for k in kinds):
        kinds[-1] = "vessel"
    units = []
    for kind in kinds:
        u = b.add(kind)
        units.append(u)
        p_iso = 0.8 if kind == "pump" else 0.3
        pre = [b.valve()] if rng.random() < p_iso else []
        post = [b.valve()] if rng.random() < p_iso else []
        if b.is_tee(cur):
            cur = b.chain(cur, [b.valve()])
        if rng.random() < cfg["p_bypass"]:
            split, merge = b.add("tee"), b.add("tee")
            b.edge(cur, split)
            b.chain(split, pre + [u] + post + [merge])
            b.chain(split, [b.valve(), merge])
            cur = merge
        else:
            cur = b.chain(cur, pre + [u] + post)
    if cfg["n_sinks"] == 1:
        b.chain(cur, [b.valve(), b.add("sink")])
    else:
        if b.is_tee(cur):
            cur = b.chain(cur, [b.valve()])
        t = b.add("tee")
        b.edge(cur, t)
        for _ in range(cfg["n_sinks"]):
            b.chain(t, [b.valve(), b.add("sink")])
    return units


def _add_recycle(b: Builder, units: list[str], avoid: str) -> None:
    """Tee off after a late unit and feed back into an earlier non-tee edge via a new tee."""
    g, rng = b.g, b.rng
    late = [u for u in units[len(units) // 2:] if len(g.succ(u)) == 1]
    if not late:
        return
    src = late[int(rng.integers(len(late)))]
    i_out = next(i for i, (_, u, _) in enumerate(g.edges) if u == src)
    order = {u: k for k, u in enumerate(units)}
    early = [i for i, (_, u, v) in enumerate(g.edges)
             if not b.is_tee(u) and not b.is_tee(v) and v != avoid
             and order.get(v, order.get(u, 99)) < order[src] and g.nodes[u].kind != "source"]
    if not early:
        return
    i_in = early[int(rng.integers(len(early)))]
    t_out, t_in = b.add("tee"), b.add("tee")
    b.split_edge(i_out, t_out)
    b.split_edge(i_in, t_in)
    b.chain(t_out, [b.valve(), t_in])


def sample_graph(rng: np.random.Generator, level: int, q5_k: int) -> tuple[Graph, str]:
    """Returns (graph, q5_target) where q5_target has exactly q5_k process inlets."""
    cfg = LEVELS[level]
    b = Builder(rng)
    units = _main_train(b, cfg)
    g = b.g
    vessels = [u for u in units if g.nodes[u].kind in ("vessel", "tank") and len(g.pred(u)) <= q5_k]
    target = vessels[int(rng.integers(len(vessels)))]
    for _ in range(q5_k - len(g.pred(target))):
        b.chain(b.add("source"), [b.valve(), target])
    others = [u for u in units if g.nodes[u].kind in ("vessel", "tank", "heat_exchanger") and u != target]
    for _ in range(cfg["n_feeds"]):
        if others and g.nodes[(t := others[int(rng.integers(len(others)))])].kind != "heat_exchanger":
            b.chain(b.add("source"), [b.valve(), t])
    drainable = [u for u in units if g.nodes[u].kind in ("vessel", "tank")]
    for _ in range(cfg["n_drains"]):
        d = drainable[int(rng.integers(len(drainable)))]
        b.chain(d, [b.valve(), b.add("sink")])
    for _ in range(cfg["n_recycles"]):
        _add_recycle(b, units, avoid=target)
    _add_instruments(b, cfg["n_instr"])
    assert len(g.pred(target)) == q5_k
    return g, target


def _add_instruments(b: Builder, n: int) -> None:
    rng, g = b.rng, b.g
    kinds = ["PT", "PT", "TT", "TT"] + [str(k) for k in rng.choice(INSTR_KINDS, max(0, n - 4))]
    rng.shuffle(kinds)
    for k in kinds[:n]:
        cand = [i for i, (_, u, v) in enumerate(g.edges)
                if g.nodes[u].kind != "instrument" and g.nodes[v].kind != "instrument"]
        b.split_edge(cand[int(rng.integers(len(cand)))], b.add("instrument", ikind=k))

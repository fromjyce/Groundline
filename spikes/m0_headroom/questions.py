"""M0 spike: question programs Q1, Q3, Q4, Q5 with graph-solver answers. No model in this path."""

from __future__ import annotations

from collections import deque

import numpy as np

from sampler import Graph

EQUIPMENT = ("source", "sink", "tank", "pump", "heat_exchanger", "vessel")
IKIND_NAME = {"PT": "pressure transmitter (PT)", "FT": "flow transmitter (FT)",
              "TT": "temperature transmitter (TT)", "LT": "level transmitter (LT)"}


class NoQuestion(Exception):
    pass


def reach(g: Graph, a: str, b: str, respect_valves: bool = True) -> bool:
    """Directed BFS along flow; closed gate valves cannot be entered."""
    blocked = {n for n, nd in g.nodes.items() if respect_valves and nd.state == "closed"}
    seen, q = {a}, deque([a])
    while q:
        x = q.popleft()
        if x == b:
            return True
        for y in g.succ(x):
            if y not in seen and y not in blocked:
                seen.add(y)
                q.append(y)
    return False


def first_upstream(g: Graph, x: str, ikind: str) -> str | None:
    """Walk upstream from x while the path is unbranched (exactly one inlet). Return the first
    instrument of ikind on that single chain; None if a merge or source is hit first."""
    cur = x
    for _ in range(len(g.nodes)):
        p = g.pred(cur)
        if len(p) != 1:
            return None
        cur = p[0]
        nd = g.nodes[cur]
        if nd.kind == "instrument" and nd.ikind == ikind:
            return cur
        if nd.kind == "tee":
            return None
    return None


def tee_connected(g: Graph, e1: tuple[str, str, str], e2: tuple[str, str, str]) -> bool:
    """Are two pipes joined through tees only (junction dots)?"""
    start = {e1[1], e1[2]} - {n for n in (e1[1], e1[2]) if g.nodes[n].kind != "tee"}
    seen, q = set(start), deque(start)
    while q:
        t = q.popleft()
        for eid, u, v in g.edges:
            if t in (u, v):
                if eid == e2[0]:
                    return True
                o = v if u == t else u
                if g.nodes[o].kind == "tee" and o not in seen:
                    seen.add(o)
                    q.append(o)
    return False


def _pick(rng: np.random.Generator, xs: list):
    if not xs:
        raise NoQuestion
    return xs[int(rng.integers(len(xs)))]


def q1(g: Graph, rng: np.random.Generator, want: bool) -> dict:
    eq = [n for n in g.nodes if g.nodes[n].kind in EQUIPMENT]
    cands = []
    for a in eq:
        for b in eq:
            if a == b or b in g.succ(a) or not reach(g, a, b, respect_valves=False):
                continue
            if reach(g, a, b) == want:
                cands.append((a, b))
    a, b = _pick(rng, cands)
    ta, tb = g.nodes[a].tag, g.nodes[b].tag
    tmpl = [f"With the valves in the positions shown, can fluid flow from {ta} to {tb} following the flow arrows?",
            f"Following the flow arrows and the valve states as drawn, is there an open flow path from {ta} to {tb}?"]
    return dict(qtype="Q1", answer_type="bool", answer="yes" if want else "no",
                program=f"reach({ta},{tb})", text=_pick(rng, tmpl))


def q3(g: Graph, rng: np.random.Generator) -> dict:
    cands = []
    for x in g.nodes:
        if g.nodes[x].kind not in EQUIPMENT or g.nodes[x].kind == "source":
            continue
        for k in sorted({nd.ikind for nd in g.nodes.values() if nd.ikind}):
            if sum(nd.ikind == k for nd in g.nodes.values()) < 2:
                continue
            ans = first_upstream(g, x, k)
            if ans is not None:
                cands.append((x, k, ans))
    x, k, ans = _pick(rng, cands)
    tx = g.nodes[x].tag
    tmpl = [f"Tracing the pipe upstream from {tx} (against the flow arrows), which {IKIND_NAME[k]} is reached first?",
            f"Which {IKIND_NAME[k]} is the first one encountered when following the line upstream from {tx}?"]
    return dict(qtype="Q3", answer_type="tag", answer=g.nodes[ans].tag,
                program=f"first_upstream({tx},{k})", text=_pick(rng, tmpl))


def q4(g: Graph, crossings: list[tuple[str, str]], rng: np.random.Generator, want: bool) -> dict:
    """want=True: line out of A meets line into B at a junction dot. want=False: their routes cross
    with a jump (not connected). A has one outlet, B one inlet, neither is a tee."""
    def ok_from(e):
        return g.nodes[e[1]].kind != "tee" and len(g.succ(e[1])) == 1

    def ok_into(e):
        return g.nodes[e[2]].kind != "tee" and len(g.pred(e[2])) == 1

    emap = {e[0]: e for e in g.edges}
    cands = []
    if want:
        for t in g.nodes:
            if g.nodes[t].kind != "tee":
                continue
            ins = [e for e in g.edges if e[2] == t and ok_from(e)]
            outs = [e for e in g.edges if e[1] == t and ok_into(e)]
            cands += [(i, o) for i in ins for o in outs]
    else:
        for c1, c2 in crossings:
            for e1, e2 in ((emap[c1], emap[c2]), (emap[c2], emap[c1])):
                if ok_from(e1) and ok_into(e2) and not tee_connected(g, e1, e2) and e1[1] != e2[2]:
                    cands.append((e1, e2))
    e1, e2 = _pick(rng, sorted(set(cands)))
    ta, tb = g.nodes[e1[1]].tag, g.nodes[e2[2]].tag
    tmpl = [f"Is the line leaving {ta} connected to the line entering {tb}?",
            f"Are the pipe coming out of {ta} and the pipe going into {tb} joined to each other?"]
    return dict(qtype="Q4", answer_type="bool", answer="yes" if want else "no",
                program=f"connected(out({ta}),in({tb}))", text=_pick(rng, tmpl))


def q5(g: Graph, target: str, rng: np.random.Generator) -> dict:
    t = g.nodes[target].tag
    n = len(g.pred(target))
    tmpl = [f"How many separate process lines enter {t}?",
            f"Count the incoming process pipes connected to {t}. How many are there?"]
    return dict(qtype="Q5", answer_type="int", answer=str(n), program=f"count_in({t})",
                text=_pick(rng, tmpl))

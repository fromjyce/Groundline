"""Graph solvers for question programs (SPEC §6). Pure functions over ProcessGraph.

Flow semantics (SPEC §6 Q1): process pipes carry flow either way, except that a check valve passes
flow only in its drawn direction; a closed valve cannot be entered. "Upstream" (Q3) and paths (Q6)
follow the drawn flow direction (edge u → v). Signal edges are never part of a flow path.
"""

from __future__ import annotations

import itertools
from collections import deque
from collections.abc import Iterable

from groundline.core.errors import NonUnique
from groundline.core.schemas import CLOSABLE_KINDS, Edge, ProcessGraph


def _flow_steps(g: ProcessGraph, x: str) -> Iterable[str]:
    """Neighbours reachable in one step from x. Backward traversal of any edge that touches a check
    valve is forbidden (that is the reverse direction through the check valve)."""
    for e in g.out_edges(x):
        yield e.v
    for e in g.in_edges(x):
        if "valve_check" not in (g.by_id[e.u].kind, g.by_id[e.v].kind):
            yield e.u


def _flow_steps_rev(g: ProcessGraph, y: str) -> Iterable[str]:
    """Nodes x with y in _flow_steps(g, x)."""
    for e in g.in_edges(y):
        yield e.u
    for e in g.out_edges(y):
        if "valve_check" not in (g.by_id[e.u].kind, g.by_id[e.v].kind):
            yield e.v


def reach(g: ProcessGraph, a: str, b: str, closed: frozenset[str] | None = None) -> bool:
    """Q1. BFS from a to b; nodes in `closed` (default: valves drawn closed) cannot be entered."""
    if closed is None:
        closed = frozenset(n.id for n in g.nodes if n.state == "closed")
    seen, q = {a}, deque([a])
    while q:
        x = q.popleft()
        if x == b:
            return True
        for y in _flow_steps(g, x):
            if y not in seen and y not in closed:
                seen.add(y)
                q.append(y)
    return False


def reach_path(g: ProcessGraph, a: str, b: str) -> tuple[str, ...]:
    """Evidence for Q1: nodes on some a→b route (open valves only), or on every structural route
    when blocked. Returns the BFS-tree path if reachable, else all nodes reachable ignoring states."""
    closed = frozenset(n.id for n in g.nodes if n.state == "closed")
    parent: dict[str, str] = {}
    seen, q = {a}, deque([a])
    while q:
        x = q.popleft()
        for y in _flow_steps(g, x):
            if y not in seen and y not in closed:
                seen.add(y)
                parent[y] = x
                q.append(y)
    if b in seen:
        path = [b]
        while path[-1] != a:
            path.append(parent[path[-1]])
        return tuple(reversed(path))
    return tuple(sorted(seen | (closed & _structural(g, a, b))))


def _structural(g: ProcessGraph, a: str, b: str) -> set[str]:
    """Nodes that lie on some a→b walk when all valves are open."""
    fwd = _reachable(g, a, frozenset())
    rev = {n.id for n in g.nodes if reach(g, n.id, b, frozenset())}
    return fwd & rev


def _reachable(g: ProcessGraph, a: str, closed: frozenset[str]) -> set[str]:
    seen, q = {a}, deque([a])
    while q:
        for y in _flow_steps(g, q.popleft()):
            if y not in seen and y not in closed:
                seen.add(y)
                q.append(y)
    return seen


# ---------- Q2 isolation ----------


def _steps(g: ProcessGraph) -> list[tuple[str, str]]:
    """The one-step flow relation used by Q1 and Q2, as (from, to) node pairs, sorted."""
    return sorted({(x, y) for n in g.nodes for x, y in ((n.id, y) for y in _flow_steps(g, n.id))})


def fed(g: ProcessGraph, x: str, cut: frozenset[str] = frozenset()) -> bool:
    """Can any source reach x (Q1 flow rule) when the valves in `cut` are closed?
    Drawn valve states are ignored: isolation asks what to close, not what is closed now."""
    return any(x in _reachable(g, n.id, cut) for n in g.nodes if n.kind == "source" and n.id not in cut)


def cut_candidates(g: ProcessGraph, x: str) -> list[str]:
    """Closable valves on some source→x walk: the only valves whose closure can matter."""
    down = set().union(*(_reachable(g, n.id, frozenset()) for n in g.nodes if n.kind == "source"))
    up = _co_reachable(g, x)
    return sorted(n for n in up & down if n != x and g.by_id[n].kind in CLOSABLE_KINDS)


def _co_reachable(g: ProcessGraph, x: str) -> set[str]:
    """Nodes from which x is reachable under the step relation."""
    seen, q = {x}, deque([x])
    while q:
        for y in _flow_steps_rev(g, q.popleft()):
            if y not in seen:
                seen.add(y)
                q.append(y)
    return seen


def min_cut_size(g: ProcessGraph, x: str, closed: frozenset[str] = frozenset()) -> int | None:
    """Max-flow on the node-split network of the Q1 step relation: closable valve v is v_in→v_out
    with capacity 1, every other node and every step has capacity ∞; a super-source feeds all
    sources; the sink is x_in. None when x is not fed or cannot be isolated (flow = ∞)."""
    if g.by_id[x].kind == "source" or not fed(g, x, closed):
        return None
    inf = len(g.nodes) + 1
    cand = set(cut_candidates(g, x))
    cap: dict[tuple[str, str], int] = {}
    for n in g.nodes:
        if n.id not in closed:
            cap[(f"{n.id}>", f"{n.id}<")] = 1 if n.id in cand else inf
        if n.kind == "source":
            cap[("S", f"{n.id}>")] = inf
    for u, v in _steps(g):
        cap[(f"{u}<", f"{v}>")] = inf
    flow = _max_flow(cap, "S", f"{x}>", limit=inf)
    return None if flow >= inf else flow


def _max_flow(cap: dict[tuple[str, str], int], s: str, t: str, limit: int) -> int:
    """Edmonds–Karp. Stops early once flow reaches `limit`."""
    res = dict(cap)
    adj: dict[str, set[str]] = {}
    for a, b in cap:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
        res.setdefault((b, a), 0)
    flow = 0
    while flow < limit:
        parent = {s: s}
        q = deque([s])
        while q and t not in parent:
            a = q.popleft()
            for b in sorted(adj.get(a, ())):
                if b not in parent and res[(a, b)] > 0:
                    parent[b] = a
                    q.append(b)
        if t not in parent:
            break
        path = [t]
        while path[-1] != s:
            path.append(parent[path[-1]])
        push = min(res[(parent[b], b)] for b in path[:-1])
        for b in path[:-1]:
            res[(parent[b], b)] -= push
            res[(b, parent[b])] += push
        flow += push
    return flow


def min_cuts(g: ProcessGraph, x: str, max_size: int = 4) -> list[tuple[str, ...]]:
    """All minimum valve cuts isolating x from every source (SPEC §7.1), each sorted, list sorted.
    Empty if x cannot be isolated or the minimum exceeds max_size."""
    k = min_cut_size(g, x)
    if k is None or k == 0 or k > max_size:
        return []
    # v lies in some minimum cut iff closing v lowers the max-flow by exactly one (exact pruning)
    cand = [v for v in cut_candidates(g, x) if (min_cut_size(g, x, frozenset([v])) or 0) == k - 1]
    return [c for c in itertools.combinations(cand, k) if not fed(g, x, frozenset(c))]


def isolate(g: ProcessGraph, x: str) -> tuple[str, ...] | None:
    """Q2. The unique minimum valve set (node ids); NonUnique if several; None if none."""
    cuts = min_cuts(g, x)
    if len(cuts) > 1:
        raise NonUnique(f"isolate({x}): {len(cuts)} minimum cuts")
    return cuts[0] if cuts else None


# ---------- Q3 upstream instrument ----------
def first_upstream(g: ProcessGraph, x: str, letter: str) -> str | None:
    """Q3. Walk upstream (against drawn flow) from x; return the nearest instrument whose tag starts
    with f"{letter}T". Unique only if it shields every other upstream candidate: with it removed, no
    other candidate is upstream of x. Otherwise NonUnique (the 'first' would depend on the branch)."""

    def is_cand(n: str) -> bool:
        nd = g.by_id[n]
        return nd.kind == "instrument" and nd.tag.startswith(f"{letter}T-") and n != x

    depth = {x: 0}
    q = deque([x])
    while q:
        y = q.popleft()
        for e in g.in_edges(y):
            if e.u not in depth:
                depth[e.u] = depth[y] + 1
                q.append(e.u)
    cands = sorted((d, n) for n, d in depth.items() if is_cand(n))
    if not cands:
        return None
    best = cands[0][1]
    shielded = _ancestors_avoiding(g, x, best)
    if any(is_cand(n) for n in shielded):
        raise NonUnique(f"first_upstream({x},{letter}T): not unique")
    return best


def _ancestors_avoiding(g: ProcessGraph, a: str, block: str) -> set[str]:
    seen, q = {a}, deque([a])
    while q:
        for e in g.in_edges(q.popleft()):
            if e.u not in seen and e.u != block:
                seen.add(e.u)
                q.append(e.u)
    return seen


# ---------- Q4 / Q5 / Q6 / Q7 ----------
def tee_connected(g: ProcessGraph, e1: Edge, e2: Edge) -> bool:
    """Q4. Are two pipes joined through junction tees only?"""
    tees = {n.id for n in g.nodes if n.kind == "tee"}
    start = {e1.u, e1.v} & tees
    seen, q = set(start), deque(start)
    while q:
        t = q.popleft()
        for e in g.process_edges():
            if t not in (e.u, e.v):
                continue
            if e.id == e2.id:
                return True
            o = e.v if e.u == t else e.u
            if o in tees and o not in seen:
                seen.add(o)
                q.append(o)
    return False


def count_in(g: ProcessGraph, v: str) -> int:
    """Q5. Number of process lines entering v."""
    return len(g.in_edges(v))


def unique_path(g: ProcessGraph, a: str, b: str) -> tuple[str, ...] | None:
    """Q6. The unique simple directed a→b path (node ids, tees included); None if no path,
    NonUnique if more than one. Valve states are ignored (this is topology)."""
    found: list[tuple[str, ...]] = []

    def dfs(path: list[str], on: set[str]) -> None:
        if len(found) > 1:
            return
        x = path[-1]
        if x == b:
            found.append(tuple(path))
            return
        for e in g.out_edges(x):
            if e.v not in on:
                on.add(e.v)
                path.append(e.v)
                dfs(path, on)
                path.pop()
                on.discard(e.v)

    dfs([a], {a})
    if len(found) > 1:
        raise NonUnique(f"path({a},{b}): more than one simple path")
    return found[0] if found else None


def actuates(g: ProcessGraph, ctrl: str) -> str | None:
    """Q7. The control valve a controller drives through its output signal edge."""
    outs = g.out_edges(ctrl, "signal")
    return outs[0].v if len(outs) == 1 else None


def between(g: ProcessGraph, a: str, b: str) -> set[str]:
    """Nodes on some directed a→b walk along drawn flow (a and b included if connected)."""
    fwd = _walk(g, a, forward=True)
    back = _walk(g, b, forward=False)
    return fwd & back


def _walk(g: ProcessGraph, a: str, forward: bool) -> set[str]:
    seen, q = {a}, deque([a])
    while q:
        x = q.popleft()
        for y in [e.v for e in g.out_edges(x)] if forward else [e.u for e in g.in_edges(x)]:
            if y not in seen:
                seen.add(y)
                q.append(y)
    return seen

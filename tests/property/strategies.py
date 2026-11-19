"""Random small ProcessGraphs (≤ 10 nodes) for brute-force comparisons. Not grammar-shaped on purpose."""

from hypothesis import strategies as st

from groundline.core.schemas import Edge, Node, ProcessGraph

KINDS = [
    "source",
    "source",
    "tee",
    "valve_gate",
    "valve_gate",
    "valve_check",
    "pump",
    "vessel",
    "instrument",
    "instrument",
    "valve_control",
    "sink",
]


@st.composite
def small_graphs(draw: st.DrawFn, max_nodes: int = 10) -> ProcessGraph:
    n = draw(st.integers(2, max_nodes))
    nodes = []
    for i in range(n):
        k = draw(st.sampled_from(KINDS))
        state = draw(st.sampled_from(["open", "closed"])) if k in ("valve_gate", "valve_control") else None
        tag = f"{draw(st.sampled_from('PT'))}T-{100 + i}" if k == "instrument" else f"X-{i:03d}"
        nodes.append(Node.model_validate({"id": f"n{i}", "kind": k, "tag": tag, "state": state}))
    pairs = draw(
        st.lists(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1)), max_size=2 * n, unique=True)
    )
    edges = [
        Edge(id=f"e{j:02d}", u=f"n{a}", v=f"n{b}", kind="process")
        for j, (a, b) in enumerate((a, b) for a, b in pairs if a != b)
    ]
    return ProcessGraph(nodes=tuple(nodes), edges=tuple(edges))

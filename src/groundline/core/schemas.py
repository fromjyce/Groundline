"""Frozen pydantic v2 models for every artifact that crosses a module boundary (SPEC §3).

Coordinate conventions: grid cells are (x, y) = (column, row); pixel primitives are (x, y) floats with
the origin at the top-left. Tuples are used instead of lists so models stay hashable and immutable.
"""

from __future__ import annotations

from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

NodeKind = Literal[
    "source", "sink", "tank", "pump", "heat_exchanger", "vessel",
    "valve_gate", "valve_globe", "valve_check", "valve_control",
    "instrument", "controller", "tee",
]  # fmt: skip
VALVE_KINDS: tuple[NodeKind, ...] = ("valve_gate", "valve_globe", "valve_check", "valve_control")
CLOSABLE_KINDS: tuple[NodeKind, ...] = ("valve_gate", "valve_globe", "valve_control")
EQUIPMENT_KINDS: tuple[NodeKind, ...] = ("source", "sink", "tank", "pump", "heat_exchanger", "vessel")

QType = Literal[
    "Q1_REACH", "Q2_ISOLATE", "Q3_UPSTREAM_INSTR", "Q4_CONNECTED_AT",
    "Q5_COUNT_INLETS", "Q6_PATH", "Q7_ACTUATES", "Q8_CONVENTION",
]  # fmt: skip
AnswerType = Literal["bool", "int", "tag", "tag_set", "tag_seq"]
AnswerValue = bool | int | str | tuple[str, ...]
Role = Literal["node", "pipe", "signal", "arrow", "jump", "dot", "label", "legend"]
Fill = Literal["ink", "paper", "none"]
Cell = tuple[int, int]
Point = tuple[float, float]


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------- graph ----------
class Node(Frozen):
    id: str
    kind: NodeKind
    tag: str
    state: Literal["open", "closed"] | None = None


class Edge(Frozen):
    id: str
    u: str
    v: str
    kind: Literal["process", "signal"]
    directed: bool = True


class ProcessGraph(Frozen):
    """Invariant: node ids and edge ids unique; nodes and edges sorted by id."""

    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]
    meta: dict[str, int] = Field(default_factory=dict)

    @cached_property
    def by_id(self) -> dict[str, Node]:
        return {n.id: n for n in self.nodes}

    @cached_property
    def by_tag(self) -> dict[str, Node]:
        return {n.tag: n for n in self.nodes if n.kind != "tee"}

    @cached_property
    def edge_by_id(self) -> dict[str, Edge]:
        return {e.id: e for e in self.edges}

    def process_edges(self) -> tuple[Edge, ...]:
        return tuple(e for e in self.edges if e.kind == "process")

    def signal_edges(self) -> tuple[Edge, ...]:
        return tuple(e for e in self.edges if e.kind == "signal")

    @cached_property
    def _adj(self) -> dict[tuple[str, str, str], tuple[Edge, ...]]:
        """(node, kind, 'out'|'in') -> incident edges in id order."""
        adj: dict[tuple[str, str, str], list[Edge]] = {}
        for e in self.edges:
            adj.setdefault((e.u, e.kind, "out"), []).append(e)
            adj.setdefault((e.v, e.kind, "in"), []).append(e)
        return {k: tuple(v) for k, v in adj.items()}

    def out_edges(self, n: str, kind: str = "process") -> tuple[Edge, ...]:
        return self._adj.get((n, kind, "out"), ())

    def in_edges(self, n: str, kind: str = "process") -> tuple[Edge, ...]:
        return self._adj.get((n, kind, "in"), ())

    def tags(self) -> tuple[str, ...]:
        return tuple(sorted(self.by_tag))


# ---------- layout ----------
class Placed(Frozen):
    """Node block on the grid: top-left cell (x, y), size (w, h) in cells.
    ports: name -> grid cell just outside the block where a route starts/ends."""

    node_id: str
    x: int
    y: int
    w: int
    h: int
    ports: dict[str, Cell] = Field(default_factory=dict)


class Route(Frozen):
    """Every grid cell the route occupies, in order; consecutive cells are 4-neighbours."""

    edge_id: str
    points: tuple[Cell, ...]
    start_port: str
    end_port: str


class Crossing(Frozen):
    """edges = (hopping edge, passing edge). The hopping edge is drawn with a jump arc."""

    at: Cell
    edges: tuple[str, str]
    style: Literal["jump", "junction"]


class Layout(Frozen):
    cols: int
    rows: int
    placed: tuple[Placed, ...]
    routes: tuple[Route, ...]
    crossings: tuple[Crossing, ...]

    @cached_property
    def placed_by_id(self) -> dict[str, Placed]:
        return {p.node_id: p for p in self.placed}

    @cached_property
    def route_by_id(self) -> dict[str, Route]:
        return {r.edge_id: r for r in self.routes}


# ---------- scene ----------
class Polyline(Frozen):
    kind: Literal["polyline"] = "polyline"
    points: tuple[Point, ...]
    width: float


class Polygon(Frozen):
    kind: Literal["polygon"] = "polygon"
    points: tuple[Point, ...]
    fill: Fill
    width: float


class Circle(Frozen):
    kind: Literal["circle"] = "circle"
    cx: float
    cy: float
    r: float
    fill: Fill
    width: float


class Rect(Frozen):
    kind: Literal["rect"] = "rect"
    x0: float
    y0: float
    x1: float
    y1: float
    radius: float = 0.0
    fill: Fill
    width: float


class Arc(Frozen):
    """Angles in degrees, clockwise from +x (screen coordinates), drawn from start to end."""

    kind: Literal["arc"] = "arc"
    cx: float
    cy: float
    r: float
    start: float
    end: float
    width: float


class Text(Frozen):
    kind: Literal["text"] = "text"
    x: float
    y: float
    size: float
    text: str
    anchor: Literal["start", "middle"] = "middle"
    bold: bool = False


Primitive = Annotated[Polyline | Polygon | Circle | Rect | Arc | Text, Field(discriminator="kind")]


class Element(Frozen):
    """id > 0 (0 is background in the ID buffer). ref = node or edge id. variant = role sub-type,
    e.g. a valve's 'open'/'closed' glyph, read by the pixel-only reconstruction (M2)."""

    id: int
    ref: str
    role: Role
    variant: str | None = None
    tag: str | None = None


class Scene(Frozen):
    """Pixel geometry at the exact size sent to the model. Elements are listed in z-order."""

    width_px: int
    height_px: int
    elements: tuple[Element, ...]
    geometry: dict[int, tuple[Primitive, ...]]


# ---------- questions & items ----------
class Question(Frozen):
    qtype: QType
    text: str
    answer_type: AnswerType
    answer: AnswerValue
    evidence: tuple[str, ...]
    program: str


class DifficultyVector(Frozen):
    n_units: int
    n_sources: int
    n_sinks: int
    p_bypass: float
    n_instruments: int
    n_feeds: int
    n_drains: int
    n_recycles: int
    n_loops: int
    min_gap_cells: int
    sweeps: int


class Candidate(Frozen):
    """A generated, not-yet-certified item. Written to candidates/, never to items/."""

    item_id: str
    family: str
    difficulty: DifficultyVector
    bin: int
    graph: ProcessGraph
    layout: Layout
    question: Question
    image_path: str
    idbuf_path: str
    render_px: tuple[int, int]
    generator_version: str
    config_hash: str
    seed: int
    item_hash: str
    twin_of: str | None = None


class CheckResult(Frozen):
    passed: bool
    code: str | None = None
    detail: str = ""


class Certificate(Frozen):
    unique: CheckResult
    sufficient: CheckResult
    necessary: CheckResult
    sensitive: CheckResult | None
    thresholds: dict[str, float]
    render_px: tuple[int, int]
    generator_version: str
    config_hash: str
    seed: int
    item_hash: str
    passed: bool


class Item(Candidate):
    certificate: Certificate

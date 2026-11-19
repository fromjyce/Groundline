"""P&ID symbol footprints (cells) and glyph primitives. Labels live inside the footprint so routes
can never run over them."""

from __future__ import annotations

from groundline.core.schemas import ProcessGraph
from groundline.layout.grid import BlockSpec


def block_spec(g: ProcessGraph, n: str) -> BlockSpec:
    kind = g.by_id[n].kind
    ports = max(len(g.in_edges(n)), len(g.out_edges(n)), 1)
    if kind == "tee":
        return BlockSpec(1, 1, point=True)
    if kind in ("source", "sink"):
        return BlockSpec(5, 1, (0,), (0,))
    if kind in ("valve_gate", "valve_globe", "valve_check"):
        return BlockSpec(3, 2, (1,), (1,))  # row 0 label, row 1 glyph
    if kind == "valve_control":
        return BlockSpec(3, 3, (1,), (1,), sig_cols=(1,))  # row 0 actuator, 1 glyph, 2 label
    if kind == "instrument":
        return BlockSpec(3, 4, (3,), (3,), sig_cols=(1,))  # rows 0-2 bubble, row 3 pipe
    if kind == "controller":
        return BlockSpec(3, 3, sig_cols=(0, 2))
    if kind in ("pump", "heat_exchanger"):
        return BlockSpec(4, 4, (2,), (2,))  # row 0 label, rows 1-3 glyph
    rows = tuple(2 + 2 * i for i in range(max(ports, 2)))  # vessel / tank: row 0 label
    return BlockSpec(4, 2 + 2 * max(ports, 2), rows, rows)

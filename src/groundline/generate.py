"""Pure generation pipeline: (family, qtype, bin, index, seed) → candidate bytes, or a reject.

No disk or network here; cli.py writes results through io/store.py. Every random draw comes from
make_rng(seed, family, qtype, bin, index, attempt, stream), so output depends only on the inputs.
"""

from __future__ import annotations

from dataclasses import dataclass

from groundline import GENERATOR_VERSION
from groundline.core.errors import GroundlineError, ReasonCode, RouteFail
from groundline.core.hashing import config_hash, item_hash
from groundline.core.rng import make_rng
from groundline.core.schemas import Candidate, DifficultyVector, Layout, ProcessGraph, QType
from groundline.families.base import Family
from groundline.render.idbuffer import idbuf_png
from groundline.render.raster import render_visual
from groundline.render.svg import to_svg

ATTEMPTS = 12  # graph resamples per item
LAYOUT_TRIES = 3  # SPEC §5: retry routing with a new seed offset, max 3


@dataclass(frozen=True)
class Spec:
    family: str
    qtype: QType
    bin: int
    index: int
    seed: int
    difficulty: DifficultyVector
    long_side: int

    @property
    def item_id(self) -> str:
        return f"{self.family}-{self.qtype.split('_')[0]}-b{self.bin}-{self.index:03d}"

    def config(self) -> dict[str, object]:
        return {"family": self.family, "qtype": self.qtype, "bin": self.bin, "index": self.index,
                "difficulty": self.difficulty.model_dump(), "long_side": self.long_side}  # fmt: skip


@dataclass(frozen=True)
class Generated:
    candidate: Candidate
    png: bytes
    idbuf: bytes
    svg: str


@dataclass(frozen=True)
class Rejected:
    item_id: str
    code: ReasonCode
    attempts: tuple[str, ...]  # reason code per attempt, in order


def _layout(fam: Family, g: ProcessGraph, s: Spec, attempt: int) -> Layout:
    for k in range(LAYOUT_TRIES):
        try:
            return fam.layout(
                g, make_rng(s.seed, s.family, s.qtype, s.bin, s.index, attempt, "layout", k), s.difficulty
            )
        except RouteFail:
            continue
    raise RouteFail(f"{s.item_id} attempt {attempt}")


def generate_one(fam: Family, s: Spec) -> Generated | Rejected:
    prog = next(p for p in fam.questions() if p.qtype == s.qtype)
    want = prog.want_for(s.index)
    reasons: list[str] = []
    for attempt in range(ATTEMPTS):
        rng = make_rng(s.seed, s.family, s.qtype, s.bin, s.index, attempt, "graph")
        g = fam.sample(rng, s.difficulty, prog.hints(want))
        try:
            L = _layout(fam, g, s, attempt)
            q = prog.compile(g, L, make_rng(s.seed, s.family, s.qtype, s.bin, s.index, attempt, "question"), want)
        except GroundlineError as e:
            reasons.append(e.code)
            continue
        scene = fam.scene(g, L, s.long_side)
        png = render_visual(scene)
        cand = Candidate(
            item_id=s.item_id, family=s.family, difficulty=s.difficulty, bin=s.bin, graph=g, layout=L,
            question=q, image_path=f"candidates/{s.item_id}/image.png",
            idbuf_path=f"candidates/{s.item_id}/idbuf.png", render_px=(scene.width_px, scene.height_px),
            generator_version=GENERATOR_VERSION, config_hash=config_hash(s.config()), seed=s.seed,
            item_hash=item_hash(GENERATOR_VERSION, s.config(), s.seed, png),
        )  # fmt: skip
        return Generated(candidate=cand, png=png, idbuf=idbuf_png(scene), svg=to_svg(scene))
    last: ReasonCode = reasons[-1]  # type: ignore[assignment]
    return Rejected(item_id=s.item_id, code=last, attempts=tuple(reasons))


def plan(family: str, qtypes: list[QType], bins: dict[int, DifficultyVector], n: int, seed: int,
         long_side: int) -> list[Spec]:  # fmt: skip
    """Deal n items round-robin over (qtype, bin) cells, in sorted cell order."""
    cells = [(q, b) for q in sorted(qtypes) for b in sorted(bins)]
    out = []
    for k in range(n):
        q, b = cells[k % len(cells)]
        out.append(Spec(family, q, b, k // len(cells), seed, bins[b], long_side))
    return out

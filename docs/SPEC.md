# SPEC.md — Groundline v1

Status: authoritative build spec. Section numbers are referenced from CLAUDE.md and from tests.

---

## 1. One-paragraph definition

Groundline samples a typed process graph with state (valve open/closed, flow direction), lays it out
on an orthogonal grid, renders it twice (a visual PNG and a flat-colour ID buffer from the same
geometry), compiles typed questions whose answers come from graph solvers, and ships an item only if
it passes a certificate: **unique** answer, **sufficient** (answer re-derived from a graph rebuilt from
ID-buffer pixels matches, and every evidence element clears visibility thresholds), **necessary**
(text-only blind models do not beat chance), and **sensitive** (a minimal-pair twin with one state
edit provably flips the answer and is itself certified). An evaluation harness scores models with
exact match on typed answers and reports accuracy-vs-difficulty curves, pair consistency, and the
perception gap.

## 2. Repository layout

```
groundline/
  CLAUDE.md  SPEC.md  README.md  Makefile  pyproject.toml  uv.lock  .env.example  .gitignore
  configs/   grid_main.yaml  grid_pilot.yaml  models.yaml  render.yaml  families/pid.yaml
  src/groundline/
    core/        rng.py  hashing.py  schemas.py  errors.py
    families/
      base.py            # Family protocol (§9)
      pid/  grammar.py  symbols.py  questions.py  mutations.py  legend.py
      transit/  (Tier 2, same protocol)
    graph/       solvers.py  enumerate.py
    layout/      grid.py  router.py  crossings.py
    render/      geometry.py  svg.py  idbuffer.py  raster.py
    certify/     uniqueness.py  sufficiency.py  necessity.py  sensitivity.py  certificate.py  defects.py
    eval/        prompts.py  parse.py  score.py  cache.py
    adapters/    base.py  openai_compat.py  anthropic.py  google.py
    analysis/    metrics.py  curves.py  report.py  templates/report.html.j2
    io/          store.py  manual_log.py
    cli.py
  tests/  unit/  property/  golden/  integration/
  viewer/  app.py            # Streamlit (Tier 2)
  spikes/  m0_headroom/      # throwaway, deleted or archived after M0
  docs/  DECISIONS.md  LIMITATIONS.md  plans/  findings.md
  runs/  (gitignored except runs/final/ and runs/sample/)
```

## 3. Core schemas (pydantic v2, frozen)

```python
NodeKind = Literal["source","sink","tank","pump","heat_exchanger","vessel",
                   "valve_gate","valve_globe","valve_check","valve_control",
                   "instrument","controller","tee"]
class Node(BaseModel):    id: str; kind: NodeKind; tag: str; state: Literal["open","closed"] | None
class Edge(BaseModel):    id: str; u: str; v: str; kind: Literal["process","signal"]; directed: bool = True
class ProcessGraph(BaseModel): nodes: tuple[Node,...]; edges: tuple[Edge,...]; meta: dict[str,int]
class Placed(BaseModel):  node_id: str; x: int; y: int; w: int; h: int; ports: dict[str, tuple[int,int]]
class Route(BaseModel):   edge_id: str; points: tuple[tuple[int,int],...]  # grid coords, orthogonal
class Crossing(BaseModel): at: tuple[int,int]; edges: tuple[str,str]; style: Literal["jump","junction"]
class Layout(BaseModel):  placed: tuple[Placed,...]; routes: tuple[Route,...]; crossings: tuple[Crossing,...]
class Element(BaseModel): id: int; ref: str; role: Literal["node","pipe","signal","arrow","jump","dot","label","legend"]
class Scene(BaseModel):   width_px: int; height_px: int; elements: tuple[Element,...]; geometry: dict[int, Primitive]
class Question(BaseModel): qtype: QType; text: str; answer_type: AnswerType; answer: AnswerValue
                           evidence: tuple[str,...]   # node/edge ids the answer depends on
                           program: str               # canonical program string, e.g. "reach(T-101,E-201)"
class Certificate(BaseModel):
    unique: CheckResult; sufficient: CheckResult; necessary: CheckResult; sensitive: CheckResult | None
    thresholds: dict[str, float]; render_px: tuple[int,int]; generator_version: str
    config_hash: str; seed: int; item_hash: str; passed: bool
class Item(BaseModel): item_id: str; family: str; difficulty: DifficultyVector; bin: int
                       graph: ProcessGraph; layout: Layout; question: Question
                       image_path: str; idbuf_path: str; certificate: Certificate; twin_of: str | None
```

`AnswerType = Literal["bool","int","tag","tag_set","tag_seq"]`. `AnswerValue` is the matching Python
type; tag_set stored sorted; tag_seq ordered.

`item_hash = sha256(generator_version ‖ canonical_json(config) ‖ seed ‖ png_bytes)`.

## 4. P&ID grammar (families/pid/grammar.py)

Goal: plausible process topology, not a simulator. Rules, all parameterised by difficulty:

- 1–3 `source` nodes (left side by convention), 1–2 `sink` nodes (right side).
- A main train: `source → [valve] → pump → [valve] → (heat_exchanger | vessel)* → [valve] → sink`.
- Branches: with p(branch) per stage, add a parallel bypass around a pump or exchanger, each branch
  carrying ≥ 1 valve. Bypasses are what make isolation (Q2) non-trivial.
- Every pump has an upstream and downstream isolation valve with p = 0.8 (realistic convention; the
  remaining 0.2 create harder Q2 instances).
- Instruments (`PT`, `FT`, `TT`, `LT`) attach to process edges; tags `<letter>T-<3 digits>` unique.
- Control loops: `controller (FIC/PIC/LIC)` reads one instrument and actuates one `valve_control`
  via `signal` edges (dashed).
- Check valves: directed; block reverse flow in solvers.
- Valve state: open with p = 0.7; closed valves are on paths ~50% of the time when Q1 is sampled
  (controlled by the question compiler, §6, to balance answers).
- Tags: equipment `T-1xx`, `P-1xx`, `E-2xx`, `V-2xx`, valves `XV-3xx` (gate/globe), `CV-3xx`
  (control), `NRV-3xx` (check). Unique per sheet; numeric part sampled, not sequential (blocks
  "count from tag numbers" shortcuts).
- Distractors (difficulty knob): extra short process lines and instruments not on any queried path.

Invariant tests: graph is weakly connected; every non-source has ≥1 upstream process edge; every
controller has exactly one input and one output signal edge; tags unique.

## 5. Layout and routing

- Grid with cell size `c` px (default 16 at final resolution). Nodes occupy rectangular cell blocks
  with named ports on block edges.
- Placement: layered left→right by longest path from sources (Sugiyama-lite: layer assignment,
  barycentre ordering, 2 sweeps). Q8 "reversed convention" flips x at render time, not in the graph.
- Routing: A* on the grid per edge, cost = length + 4·bend + 20·crossing + ∞ on occupied cells;
  route process edges first (longest first), signal edges last. After each route, mark its cells
  plus a **clearance halo** of `min_gap_cells` (difficulty knob) as occupied for parallel runs.
- Crossings: where two routes cross orthogonally → `Crossing(style="jump")` by default; with
  probability `p_junction` a crossing between two edges that are actually connected in the graph is
  realised as a `tee` node with a junction dot instead. Never place a junction dot where edges are not
  connected; never place a jump where they are.
- Failure: if any edge cannot be routed → raise `ROUTE_FAIL`; caller retries with new seed offset
  (max 3), then records reject.

Property tests: no two distinct routes share a cell except at declared crossings; every route is
orthogonal and connects the declared ports; halo respected.

## 6. Questions (families/pid/questions.py)

Each question type is a program over the graph with a solver, an answer type, an evidence set, 2–3
phrasings, and a list of valid twin mutations (§8). Solvers live in `graph/solvers.py` and are tested
against brute force on graphs ≤ 10 nodes.

| QType | Program | Solver | Answer | Balance rule |
|---|---|---|---|---|
| Q1_REACH | reach(a,b) under valve states | BFS on process edges, closed valves and reverse check valves removed | bool | 50/50 by choosing (a,b) |
| Q2_ISOLATE | isolate(x) | Minimum valve set whose closure disconnects x from all sources. Model: node-split every non-valve as uncuttable (∞), valves capacity 1, min vertex cut via max-flow. Then **enumerate all minimum cuts** (§7.1); keep only if exactly one | tag_set | set size 1–4 |
| Q3_UPSTREAM_INSTR | first_upstream(x, kind=PT) | Reverse BFS along flow from x; first instrument of kind | tag | target must have ≥2 instruments of that kind on the sheet |
| Q4_CONNECTED_AT | connected(line_from_a, line_into_b) | Graph adjacency through tees only | bool | 50/50; question must reference a pair whose routes cross |
| Q5_COUNT_INLETS | count_in(v) | in-degree over process edges | int | values 1–5, uniform |
| Q6_PATH | path(a,b) | unique simple path (reject if >1) | tag_seq | length 3–12 |
| Q7_ACTUATES | actuates(ctrl) | follow signal edge to valve | tag | ≥2 control valves on sheet |
| Q8_CONVENTION | Q3 or Q6 rendered right→left | same | same | paired with conventional render |

Prompt contract (every question): legend is drawn on the sheet; the question text names tags exactly
as drawn; it ends with the answer-format instruction (§10.1). Phrasing is sampled from 2–3 templates
per type; phrasing is never claimed as variation.

Evidence set: the node and edge ids the solver touched on the answer-determining path(s). Used by
the sufficiency check to decide which elements must be visible.

## 7. Certificate (certify/)

Order: uniqueness → sufficiency → necessity → sensitivity. First failure rejects with reason code.

### 7.1 Uniqueness
- bool/int: trivially unique.
- tag/tag_seq: solver must return exactly one candidate (e.g. Q6 rejects if >1 simple path).
- tag_set (Q2): enumerate all minimum valve cuts (iterate: find min cut, add constraint excluding it,
  re-solve until cut size grows); reject `NONUNIQUE` if >1.

### 7.2 Sufficiency (the signature check)
Inputs: Scene (geometry), ID buffer (uint32 per pixel = element id, 0 = background), question.
ID buffer is rasterised directly from geometry with Pillow `ImageDraw` (no anti-aliasing), same
coordinates, line widths and z-order as the visual render. Element ids encoded into RGB24.

Checks, at render resolution:
1. **Visibility:** every evidence element has ≥ `min_visible_px` (default 40) pixels in the ID buffer
   and ≥ `min_visible_frac` (0.6) of its own unoccluded pixel count (rasterise it alone to get the
   denominator). Fail → `OCCLUDED` / `TINY_ELEMENT`.
2. **Separation:** for every pair of distinct pipe/signal elements that are not connected in the
   graph, minimum Euclidean pixel distance (via `scipy.ndimage.distance_transform_edt` on each
   element mask, evaluated near the other) ≥ `min_sep_px` (default 4). Fail → `SEP_FAIL` with the
   pair and measured distance.
3. **Labels:** every label bbox overlaps no other ink element except its own leader; label glyph
   height ≥ `min_label_px` (default 8). Fail → `LABEL_COLLISION`.
4. **Glyph cues:** every jump arc and junction dot on an evidence route has ≥ `min_cue_px` pixels.
5. **Round-trip:** reconstruct the graph from pixels only:
   - node ↔ pipe connectivity = 4-neighbour pixel adjacency between a pipe element and a node
     element's port region;
   - pipe ↔ pipe connectivity only through a `dot` element (junction); `jump` elements do not connect;
   - flow direction from `arrow` elements adjacent to each pipe;
   - valve state from the node element's role variant (open/closed glyph ids);
   - signal vs process from element role.
   Re-run the same solver on the reconstructed graph. Must equal the source answer, else
   `ROUNDTRIP_MISMATCH`.

Reconstruction reads **only** the ID buffer plus the element-role table; it must not read the
ProcessGraph. Enforce by module boundary: `sufficiency.reconstruct()` takes `(idbuf, roles)` only.

### 7.3 Necessity (blind check)
- Run the question text, with no image, through ≥ 2 blind models from different providers, k = 3
  samples each, temperature per config.
- For answer types with chance < 10% (tag, tag_set, tag_seq, int with ≥5 options): reject
  `BLIND_LEAK` if any blind model is correct on ≥ 2 of 3 samples.
- For bool: per-item blind tests are statistically meaningless. Pair scoring makes the text-only
  route impossible by construction: twins share identical question text and have opposite answers,
  so a blind model's pair accuracy is 0. Record blind accuracy at set level per qtype and bin;
  report it. Flag (do not reject) if set-level blind accuracy > 60%.
- Budget control: run necessity after sufficiency, on survivors only.

### 7.4 Sensitivity (twin)
- Apply one mutation from the qtype's allowed list (§8), re-solve, require the answer to change
  (`TWIN_NOFLIP` otherwise; try up to 5 mutations), re-layout locally (keep all other placements and
  routes fixed where possible), render, and run 7.1–7.3 on the twin. Twin and base share
  `question.text` exactly.

### 7.5 Verifier self-test (certify/defects.py)
`inject-defects` takes certified items and applies known defects to the **geometry**, re-renders,
and re-runs sufficiency. Defects: merge two parallel pipes to 1 px gap; delete an arrowhead on an
evidence pipe; overlap a label onto a pipe; shrink a junction dot to 1 px; occlude a valve glyph
70%. Report detection rate per defect type with Wilson 95% CI. Target ≥ 95% per type. Any missed
defect gets a failing test before it is fixed.

## 8. Twin mutations (families/pid/mutations.py)

| QType | Mutations |
|---|---|
| Q1 | toggle state of a valve on every a→b path (flip false→true: open the only blocking valve) |
| Q2 | add a bypass with one valve around one cut valve; or remove a bypass |
| Q3 | reverse flow on one segment; move the instrument one segment |
| Q4 | junction ↔ jump at the referenced crossing (graph edit: add/remove tee) |
| Q5 | add or remove one inlet line |
| Q6 | re-route the middle hop through a different unit |
| Q7 | re-point the signal edge to another control valve |
| Q8 | the conventional-direction render of the same item (no graph change; scored as convention pair) |

Every mutation is a pure function `(graph, question) -> graph'` with a property test: answer flips.

## 9. Family protocol (reusability, Implementation criterion)

```python
class Family(Protocol):
    name: str
    def sample(self, rng, difficulty) -> GraphLike: ...
    def layout(self, g, rng, difficulty) -> Layout: ...
    def scene(self, g, layout, style) -> Scene: ...           # geometry + roles
    def questions(self) -> Sequence[QuestionProgram]: ...
    def mutations(self, qtype) -> Sequence[Mutation]: ...
    def reconstruct(self, idbuf, roles) -> GraphLike: ...     # pixel-only
```
Certifier, eval harness, analysis, store, and CLI depend only on this protocol. Tier 2 `transit`
family (lines = coloured routes, stations, interchanges; questions: fewest transfers, stop count,
which line serves X) must be addable without editing `certify/`, `eval/`, `analysis/`.

## 10. Evaluation harness

### 10.1 Prompt
System: "You are reading a process schematic. Use only what is drawn. The legend explains symbols."
User: image + question + format instruction:
`End your reply with exactly one line: ANSWER: <value>` where value format per type:
bool `yes|no`, int `<integer>`, tag `<TAG>`, tag_set `<TAG>, <TAG>` (any order), tag_seq
`<TAG> -> <TAG> -> ...`. Reasoning before the line is allowed.

### 10.2 Parse and score
- Parse the last `ANSWER:` line; normalise case and whitespace; tags matched against the sheet's tag
  set (unknown tag ⇒ wrong, not parse failure).
- No `ANSWER:` line ⇒ `PARSE_FAIL`, counted separately, reported both as wrong and excluded.
- Exact match per type; tag_set also reports set F1 (secondary). Isolation scoring is exact: a set
  missing one valve is wrong (safety semantics).
- Pair correct ⇔ base and twin both correct.

### 10.3 Adapters
`openai_compat` (base_url + key; covers organiser gateways and OpenRouter), `anthropic`, `google`.
Each: image encoding at exactly the certified pixel size (PNG, no resize), retry with exponential
backoff, per-call cost and latency logging, cache read/write (§CLAUDE 7). Model list and per-provider
max image size in `configs/models.yaml`.

### 10.4 Baselines
B0 chance (exact per type/item: 1/|options|), B1 blind (same as necessity, but on final set),
B2 graph-as-text (canonical JSON of the ProcessGraph incl. states, no image), B3 two-stage
(Tier 2: ask model to list all connections first, then answer), B4 humans (≈40 items, logged).

## 11. Milestones and acceptance (dates IST; today 19 Nov)

**M0 Headroom spike — 20–21 Nov (go/no-go).** `spikes/m0_headroom/`: minimal sampler + naive
layout + matplotlib or svg render, Q1/Q3/Q4/Q5, 3 difficulty levels × 8 items, 3 frontier models.
Accept: a table of accuracy by model × level saved to `docs/findings.md`. Go if any frontier model
< 80% at the hardest level. If all ≥ 90%: raise density, shrink gaps/labels, add distractors, rerun
once; still ≥ 90% ⇒ escalate (switch family) before 22 Nov.

**M1 Engine — 22–26 Nov.** schemas, rng/hash, grammar, solvers (+ brute-force tests), layout,
router, svg render, ID buffer, Q1–Q6, store, `generate` CLI.
Accept: `groundline generate --n 100` deterministic (hash-identical on rerun); router property tests
green; 5 manually inspected sheets look like schematics; golden ID buffers committed.

**M2 Certifier + twins + harness — 27–30 Nov.** uniqueness, sufficiency (all 5 checks), necessity,
mutations, twin pipeline, verifier self-test, adapters, parse/score, cache, `--replay`.
Accept: self-test ≥ 95% detection per defect type (or limitation logged); first pilot eval on 2
models across 5 bins; replay reproduces scores byte-identically.

**M3 Full run + analysis — 1–2 Dec.** grid_main (8 types × 5 bins × 16), Q7–Q8, B1/B2, report
(curves with Wilson CIs, D50 logistic fit, pair/consistency gap, perception gap, McNemar for Q8,
rejection rates by reason × bin, cost). Tier 2 in parallel if M2 landed on time: transit family,
viewer, human audit.
Accept: `runs/final/report.html` generated from cache; every number in it traceable.

**M4 Findings + package — 3–5 Dec.** `docs/findings.md` (5–8 findings, each with metric, CI, and
the command), README, LIMITATIONS, demo video (≤ 5 min), deck PDF (≤ 5 MB). Code freeze 4 Dec 23:59.

**Submit — 6 Dec, before 20:00 IST** (portal closes 23:55; leave buffer).

## 12. Submission

Portal fields: track (Visual Task Factory), prototype brief (≤1024 chars), tech stack (≤1024 chars),
public GitHub URL, demo video link, deck PDF ≤ 5 MB (organiser template).

API keys: the FAQ says keys may be included. Public repos get scanned: GitHub push protection
blocks many key formats, and several providers auto-revoke keys found in public repos. So:
(1) the repo works fully offline via `--replay` with the committed cache in `runs/final/cache/`;
(2) live runs read keys from `.env`; (3) if organiser-issued keys must be supplied, put them where
the organisers specify (or in a clearly named `.env.judges` only if they confirm that is wanted),
and record the choice in README. Never commit personal keys.

## 13. Out of scope (do not build)

Full ISA-5.1 coverage, scan-noise realism, multi-sheet drawings, mechanical drawings, fine-tuning,
hosted service, database, auth, GPU anything, LLM-generated questions or answers.

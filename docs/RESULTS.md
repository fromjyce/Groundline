# Results (generated)

Generator v0.2.0. Produced by `scripts/make_report.py` from `runs/showcase`; do not edit by hand. Unmeasured items are excluded, never imputed. Intervals are Wilson 95%.

Runs (predeclared): Finals grid (all types) — `grid_final.yaml`, seed 2026; Style variation (all types, seeded drawing styles) — `grid_styles.yaml`, seed 2027; Q1 sweep seed 101 — `grid_q1_pilot.yaml`, seed 101; Q1 sweep seed 202 — `grid_q1_pilot.yaml`, seed 202; Q1 sweep seed 303 — `grid_q1_pilot.yaml`, seed 303; Q1 sweep seed 404 — `grid_q1_pilot.yaml`, seed 404; Q1 sweep seed 505 — `grid_q1_pilot.yaml`, seed 505

## Certified yield (finals grid)

| type | bin 0 | bin 1 | bin 2 | bin 3 | bin 4 | total | 95% CI |
|---|---|---|---|---|---|---|---|
| Q1 · Reachability | 3/4 | 4/4 | 4/4 | 4/4 | 3/4 | **18/20** | 70%–97% |
| Q2 · Isolation set | 0/4 | 0/3 | 1/3 | 2/4 | 1/4 | **4/18** | 9%–45% |
| Q3 · First upstream instrument | 1/4 | 3/4 | 1/4 | 1/4 | 1/4 | **7/20** | 18%–57% |
| Q4 · Junction vs crossing | 0/1 | 0/2 | 1/4 | 3/4 | 0/4 | **4/15** | 11%–52% |
| Q5 · Inlet count | 1/4 | 1/4 | 1/4 | 1/4 | 0/4 | **4/20** | 8%–42% |
| Q6 · Ordered path | 4/4 | 4/4 | 4/4 | 3/4 | 2/4 | **17/20** | 64%–95% |
| Q7 · Control loop | 0/0 | 3/4 | 3/4 | 0/4 | 0/4 | **6/16** | 18%–61% |
| Q8 · Drawing convention | 4/4 | 3/4 | 4/4 | 3/4 | 1/4 | **15/20** | 53%–89% |

Q1 replication sweep (certified pairs / candidates): seed 101: 15/20, seed 202: 12/20, seed 303: 16/20, seed 404: 16/20, seed 505: 14/20

## Reject reasons

| code | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | total |
|---|---|---|---|---|---|---|---|---|---|
| TWIN_NOFLIP | 24 | 16 | 13 | 3 | 7 | 1 | 11 | 0 | 75 |
| LABEL_COLLISION | 0 | 2 | 2 | 3 | 2 | 2 | 2 | 4 | 17 |
| BLIND_LEAK | 0 | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 13 |
| ROUNDTRIP_MISMATCH | 5 | 1 | 3 | 0 | 0 | 0 | 1 | 1 | 11 |
| TINY_ELEMENT | 3 | 1 | 1 | 0 | 2 | 0 | 0 | 1 | 8 |
| SEP_FAIL | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 8 |
| OCCLUDED | 1 | 0 | 0 | 1 | 0 | 1 | 0 | 2 | 5 |
| LOW_CONTRAST | 0 | 1 | 0 | 1 | 1 | 0 | 1 | 0 | 4 |
| NECESSITY_UNTESTED | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 3 |

Generation-stage rejects: NO_CANDIDATE 15, ROUTE_FAIL 1

## Certifier self-test (injected defects and controls)

| injected | kind | rejected | 95% CI | expected check | n/a |
|---|---|---|---|---|---|
| delete | defect: must reject | 82/82 | 96%–100% | 82 | 278 |
| label_overlap | defect: must reject | 336/336 | 99%–100% | 249 | 24 |
| merge | defect: must reject | 360/360 | 99%–100% | 360 | 0 |
| occlude | defect: must reject | 350/350 | 99%–100% | 350 | 10 |
| shrink | defect: must reject | 204/204 | 98%–100% | 204 | 156 |
| washout | defect: must reject | 360/360 | 99%–100% | 360 | 0 |
| control_rerender | control: must pass | 0/360 | 0%–1% | 360 | 0 |
| control_shift | control: must pass | 0/360 | 0%–1% | 360 | 0 |

## Model results on certified pairs

| condition | model | items | item acc | item CI | pairs | pair acc | pair CI | answer flipped |
|---|---|---|---|---|---|---|---|---|
| B0 · image + question | qwen3.8-27b | 33/107 | 31% | 23%–40% | 3/53 | 6% | 2%–15% | 18/53 |
| B1 · question only (no image) | gpt-oss-120b | 28/188 | 15% | 11%–21% | 0/94 | 0% | 0%–4% | 0/94 |
| B2 · question + graph JSON (no image) | gpt-oss-120b | 79/132 | 60% | 51%–68% | 32/66 | 48% | 37%–60% | 38/66 |

### By question type

| type | cond. | model | items | item acc | pairs | pair acc | pair CI |
|---|---|---|---|---|---|---|---|
| Q1 · Reachability | B0 | qwen3.8-27b | 19/36 | 53% | 1/18 | 6% | 1%–26% |
| Q1 · Reachability | B1 | gpt-oss-120b | 23/46 | 50% | 0/23 | 0% | 0%–14% |
| Q1 · Reachability | B2 | gpt-oss-120b | 26/36 | 72% | 8/18 | 44% | 25%–66% |
| Q2 · Isolation set | B0 | qwen3.8-27b | 0/8 | 0% | 0/4 | 0% | 0%–49% |
| Q2 · Isolation set | B1 | gpt-oss-120b | 0/14 | 0% | 0/7 | 0% | 0%–35% |
| Q2 · Isolation set | B2 | gpt-oss-120b | 0/8 | 0% | 0/4 | 0% | 0%–49% |
| Q3 · First upstream instrument | B0 | qwen3.8-27b | 5/14 | 36% | 1/7 | 14% | 3%–51% |
| Q3 · First upstream instrument | B1 | gpt-oss-120b | 0/22 | 0% | 0/11 | 0% | 0%–26% |
| Q3 · First upstream instrument | B2 | gpt-oss-120b | 10/14 | 71% | 4/7 | 57% | 25%–84% |
| Q4 · Junction vs crossing | B0 | qwen3.8-27b | 3/6 | 50% | 0/3 | 0% | 0%–56% |
| Q4 · Junction vs crossing | B1 | gpt-oss-120b | 5/10 | 50% | 0/5 | 0% | 0%–43% |
| Q4 · Junction vs crossing | B2 | gpt-oss-120b | 5/6 | 83% | 2/3 | 67% | 21%–94% |
| Q5 · Inlet count | B0 | qwen3.8-27b | 2/8 | 25% | 0/4 | 0% | 0%–49% |
| Q5 · Inlet count | B1 | gpt-oss-120b | 0/8 | 0% | 0/4 | 0% | 0%–49% |
| Q5 · Inlet count | B2 | gpt-oss-120b | 8/8 | 100% | 4/4 | 100% | 51%–100% |
| Q6 · Ordered path | B0 | qwen3.8-27b | 2/20 | 10% | 1/10 | 10% | 2%–40% |
| Q6 · Ordered path | B1 | gpt-oss-120b | 0/46 | 0% | 0/23 | 0% | 0%–14% |
| Q6 · Ordered path | B2 | gpt-oss-120b | 12/28 | 43% | 5/14 | 36% | 16%–61% |
| Q7 · Control loop | B0 | qwen3.8-27b | 2/5 | 40% | 0/2 | 0% | 0%–66% |
| Q7 · Control loop | B1 | gpt-oss-120b | 0/12 | 0% | 0/6 | 0% | 0%–39% |
| Q7 · Control loop | B2 | gpt-oss-120b | 12/12 | 100% | 6/6 | 100% | 61%–100% |
| Q8 · Drawing convention | B0 | qwen3.8-27b | 0/10 | 0% | 0/5 | 0% | 0%–43% |
| Q8 · Drawing convention | B1 | gpt-oss-120b | 0/30 | 0% | 0/15 | 0% | 0%–20% |
| Q8 · Drawing convention | B2 | gpt-oss-120b | 6/20 | 30% | 3/10 | 30% | 11%–60% |

Q8 drawing convention (qwen3.8-27b, B0): 5 mirrored/standard pairs; right only on standard 0, only on mirrored 0; exact McNemar p = —.


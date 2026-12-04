# Groundline

Groundline is an offline-first P&ID visual-understanding task generator and evaluation harness.

## Run

```bash
make setup
make demo
make check
```

The demo generates 20 candidates, certifies the available items, and writes
`runs/demo/index.html`.

## Core commands

```bash
uv run groundline generate --family pid --n 640 --grid configs/grid_main.yaml --seed 1
uv run groundline certify --in runs/<id>
uv run groundline eval --items runs/<id>/items --models configs/models.yaml --cache runs/<id>/cache --out runs/<id>/eval
uv run groundline eval --items runs/<id>/items --cache runs/<id>/cache --out runs/<id>/eval --replay
uv run groundline report --run runs/<id>/eval --out runs/<id>
uv run groundline viewer --run runs/<id>
```

No live model response is synthesized: missing model measurements are explicitly `NOT MEASURED`.
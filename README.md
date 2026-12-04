# Groundline

Groundline is an offline-first P&ID visual-understanding task generator and evaluation harness.

## Run

```bash
make setup
make demo
make check
```

The demo generates 20 candidates, certifies items that pass the currently implemented checks, and
writes `runs/demo/index.html`. Certification coverage is partial; see [LIMITATIONS](docs/LIMITATIONS.md).

## Core commands

```bash
uv run groundline generate --family pid --n 640 --grid configs/grid_main.yaml --seed 1
uv run groundline certify --in runs/<id>
uv run groundline eval --items runs/<id>/items --models configs/models.yaml --cache runs/<id>/cache --out runs/<id>
uv run groundline eval --items runs/<id>/items --cache runs/<id>/cache --out runs/<id> --replay
uv run groundline report --run runs/<id>
uv run groundline viewer --run runs/<id>
```

No live model response is synthesized: missing model measurements are explicitly `NOT MEASURED`.
The current Groq pilot requires local credentials in `.env`; do not commit or share the key.
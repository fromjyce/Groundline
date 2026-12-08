.PHONY: setup check lint type test demo clean-demo showcase collect app

setup:
	uv sync --extra app
	uv run pre-commit install

lint:
	uv run ruff check src tests app scripts
	uv run ruff format --check src tests app scripts

type:
	uv run mypy

test:
	uv run --extra app pytest

check: lint type test

DEMO := runs/demo
demo:
	rm -rf $(DEMO)
	uv run groundline generate --family pid --n 20 --grid configs/grid_pilot.yaml --seed 7 --out $(DEMO)
	uv run groundline certify --in $(DEMO) --cache data/cache/blind --replay
	uv run groundline viewer --run $(DEMO)
	@echo "open $(DEMO)/index.html"

# Offline, from the committed response cache (~10 min). collect: spend API budget to fill the cache first.
showcase:
	uv run python scripts/build_showcase.py

collect:
	uv run python scripts/collect_showcase_responses.py

# Local only: binds 127.0.0.1 (.streamlit/config.toml). The container sets the hosting address itself.
app:
	@test -f runs/showcase/summary.json || $(MAKE) showcase
	uv run --extra app streamlit run app/streamlit_app.py

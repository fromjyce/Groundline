.PHONY: setup check lint type test demo clean-demo

setup:
	uv sync
	uv run pre-commit install

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

type:
	uv run mypy

test:
	uv run pytest

check: lint type test

DEMO := runs/demo
demo:
	rm -rf $(DEMO)
	uv run groundline generate --family pid --n 20 --grid configs/grid_pilot.yaml --seed 7 --out $(DEMO)
	uv run groundline certify --in $(DEMO)
	uv run groundline viewer --run $(DEMO)
	@echo "open $(DEMO)/index.html"

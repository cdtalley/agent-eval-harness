.PHONY: install test lint demo gate calibrate

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check . && ruff format --check .

demo:
	python -m agent_eval_harness demo --out docs

# The CI gate: run the suite against the committed baseline, exit 1 on regression.
gate:
	python -m agent_eval_harness run --baseline docs/baseline.json --out results.json

calibrate:
	python -m agent_eval_harness calibrate --min-kappa 0.4

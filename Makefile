# Common tasks. `make loop` reproduces the whole registry history from scratch.
export PYTHONPATH := src
export FRAUDSHIELD_ARTIFACT_ROOT := /mlops/artifacts
PY := .venv/bin/python

setup:            ## create the virtualenv with pinned dependencies
	uv venv -p 3.12 && uv pip sync requirements/dev.txt && cd web && npm ci

loop:             ## initial training -> drift check -> retrain -> gate -> canary -> promote
	cp serving_model/benchmark.json /tmp/fs-benchmark.json 2>/dev/null || true
	rm -rf mlops serving_model reports/drift && mkdir -p mlops serving_model && ln -sfn "$(CURDIR)/mlops" /mlops
	cp /tmp/fs-benchmark.json serving_model/benchmark.json 2>/dev/null || true
	$(PY) -m fraudshield.pipelines.training --scenario initial
	$(PY) -m fraudshield.pipelines.monitoring --tag drift

test:             ## lint + unit tests
	.venv/bin/ruff check src tests tools && $(PY) -m pytest -q

gate:             ## the CI model quality gate
	$(PY) tools/quality_gate.py

serve:            ## API + website on http://localhost:8000
	.venv/bin/uvicorn fraudshield.serving.app:app --port 8000

web:              ## build the website into web/dist
	cd web && npm run build

loadtest:         ## p99 latency under load (API must be running)
	$(PY) tools/loadtest.py --requests 3000 --concurrency 4 --budget-ms 10

up:               ## full stack: API, MLflow, Prometheus, Grafana
	docker compose up --build

.PHONY: setup loop test gate serve web loadtest up

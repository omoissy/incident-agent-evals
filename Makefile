VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
EVAL := $(VENV)/bin/incident-eval

.PHONY: setup test lint eval reliability freeze export check

setup: $(VENV)/bin/incident-eval

$(VENV)/bin/incident-eval: pyproject.toml
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

test: setup
	$(PY) -m pytest

lint: setup
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(VENV)/bin/mypy

eval: setup
	mkdir -p reports
	INCIDENT_AGENT_PROVIDER=mock INCIDENT_AGENT_JUDGE= $(EVAL) compare --left v2 --right v1 --report reports/v1-vs-v2.md
	INCIDENT_AGENT_PROVIDER=mock INCIDENT_AGENT_JUDGE= $(EVAL) run --prompt v2 --baseline baselines/main.json --report reports/regression.md

reliability: setup
	mkdir -p reports
	INCIDENT_AGENT_PROVIDER=mock INCIDENT_AGENT_JUDGE= $(EVAL) reliability --prompt v2 --trials 5 --report reports/reliability-v2.md
	INCIDENT_AGENT_PROVIDER=mock INCIDENT_AGENT_JUDGE= $(EVAL) reliability --prompt v1 --trials 5 --report reports/reliability-v1.md

freeze: setup
	INCIDENT_AGENT_PROVIDER=mock INCIDENT_AGENT_JUDGE= $(EVAL) freeze --prompt v2 --split eval --out baselines/main.json

export: setup
	$(EVAL) export-vally --out evals/incident-triage-smoke.eval.yaml

check: lint test eval

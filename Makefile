# Local checks for Helios. `make test` is the gate the pre-push hook runs.
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: test

test:
	$(PYTHON) -m unittest discover -s tests -v

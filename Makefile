.PHONY: resume-validate resume-render resume-check resume-evidence resume-gate resume-test
PYTHON ?= /usr/bin/python3

resume-validate:
	$(PYTHON) -m resume_engine validate

resume-render:
	$(PYTHON) -m resume_engine render

resume-check:
	$(PYTHON) -m resume_engine check

resume-evidence:
	$(PYTHON) -m resume_engine verify-evidence

resume-gate: resume-validate resume-check resume-evidence

resume-test:
	uv run --python $(PYTHON) --with pytest --with pyyaml --no-project -- python -m pytest tests/ -q

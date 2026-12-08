.PHONY: resume-validate resume-render resume-check resume-evidence resume-gate resume-test resume-diff resume-pdf resume-check-pdf resume-letters resume-check-letters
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

resume-diff:
	$(PYTHON) -m resume_engine diff

resume-test:
	uv run --python $(PYTHON) --with pytest --with pyyaml --no-project -- python -m pytest tests/test_resume_engine.py tests/test_resume_evidence.py tests/test_resume_diff.py tests/test_public_mode.py tests/test_resume_letters.py -q

resume-pdf:
	uv run --python $(PYTHON) --with weasyprint --with pyyaml --no-project -- python -m resume_engine render-pdf

resume-check-pdf:
	uv run --python $(PYTHON) --with weasyprint --with pyyaml --with pypdf --no-project -- python -m resume_engine check-pdf

resume-letters:
	uv run --python $(PYTHON) --with weasyprint --with pyyaml --no-project -- python -m resume_engine render-letters

resume-check-letters:
	uv run --python $(PYTHON) --with weasyprint --with pyyaml --with pypdf --no-project -- python -m resume_engine check-letters

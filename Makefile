PYTHON ?= python3

.PHONY: test-original test test-all

# Deployment.inc's own offline Harbour suite, run from inside the imported copy.
# PYTHONDONTWRITEBYTECODE and -p no:cacheprovider keep pytest from writing
# __pycache__/ or .pytest_cache/ inside original/, which must stay pristine.
test-original:
	cd original/deployment-inc/references/OP-01 && LLM_FAKE=1 PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest -p no:cacheprovider harbour/tests -q

# Our tests, including the pristine check of original/deployment-inc/.
test:
	$(PYTHON) -m pytest tests -q

test-all: test-original test

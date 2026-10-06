#!/bin/sh
# One word per mode; each mode hands over to its make target, which holds the work.
set -eu
cd "$(dirname "$0")/.."

usage() {
	cat >&2 <<'USAGE'
usage: scripts/reproduce.sh <mode>
  test   run both offline test suites; no key needed, pytest required
  serve  start our Harbour copy as an HTTP service; the cases it works need a key
  run    run the published cases on our Harbour copy and score them; needs a key
  eval   run the suite against our Harbour copy; needs a key
USAGE
	exit 2
}

[ "$#" -eq 1 ] || usage

case "$1" in
	test)
		if ! "${PYTHON:-python3}" -c "import pytest" >/dev/null 2>&1; then
			echo "pytest not found: pip install -r requirements.txt" >&2
			exit 1
		fi
		exec make test-all ${PYTHON:+PYTHON="$PYTHON"}
		;;
	serve)
		exec make serve ${PYTHON:+PYTHON="$PYTHON"}
		;;
	run)
		exec make run-new ${PYTHON:+PYTHON="$PYTHON"}
		;;
	eval)
		exec make eval-new ${PYTHON:+PYTHON="$PYTHON"}
		;;
	*)
		usage
		;;
esac

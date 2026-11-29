#!/usr/bin/env bash
# Run the test suite in a Python 3.14 container (Home Assistant needs 3.14).
# First run creates .venv-docker with pytest-homeassistant-custom-component.
set -euo pipefail
cd "$(dirname "$0")"
docker run --rm -v "$HOME/.cache/ha-soccer-pip:/root/.cache/pip" -v "$PWD:/src" -w /src python:3.14-slim bash -c '
  [ -x .venv-docker/bin/pytest ] || { python -m venv .venv-docker && .venv-docker/bin/pip -q install -r requirements-test.txt; }
  .venv-docker/bin/pytest "$@"' _ "$@"

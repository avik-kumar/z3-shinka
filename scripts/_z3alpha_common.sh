#!/usr/bin/env bash
# Shared setup for z3alpha UCT/PUCT launchers (source, do not execute).
set -euo pipefail

_z3alpha_script_dir="$(cd "$(dirname "${BASH_SOURCE[1]:-${BASH_SOURCE[0]}}")" && pwd)"
export Z3_SHINKA_ROOT="$(cd "${_z3alpha_script_dir}/.." && pwd)"
export Z3ALPHA_ROOT="${Z3ALPHA_ROOT:-/agent/repos/z3alpha}"
export PATH="${HOME}/.local/bin:${PATH}"

if [[ ! -d "${Z3ALPHA_ROOT}/z3alpha" ]]; then
  echo "Z3ALPHA_ROOT does not look like z3alpha checkout: ${Z3ALPHA_ROOT}" >&2
  exit 1
fi

cp "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha/env_config.cloud.json" \
  "${Z3ALPHA_ROOT}/env_config.json"

Z3_BIN="$(command -v z3 || true)"
if [[ -z "${Z3_BIN}" ]]; then
  echo "z3 binary not on PATH (pip install z3-solver in z3alpha venv)" >&2
  exit 1
fi

export Z3_SHINKA_TRAIN_BENCHMARK_DIR="${Z3_SHINKA_ROOT}/data/qfnia_dev/train/benchmarks"
export Z3_SHINKA_TEST_BENCHMARK_DIR="${Z3_SHINKA_ROOT}/data/qfnia_dev/test/benchmarks"

z3alpha_prepare_config() {
  local template="$1"
  local out="$2"
  python3 "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha/prepare_experiment.py" \
    "${template}" \
    -o "${out}" \
    --z3path "${Z3_BIN}"
}

z3alpha_latest_run_dir() {
  local parent_log="$1"
  ls -dt "${parent_log}"/out-* 2>/dev/null | head -1
}
#!/usr/bin/env bash
# Stage-1 UCT (no LLM prior) on qfnia_dev train; portfolio via --parallel.
set -euo pipefail
source "$(dirname "$0")/_z3alpha_common.sh"

TEMPLATE="${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha/experiments/qfnia_dev_uct.json"
CONFIG="$(mktemp)"
trap 'rm -f "${CONFIG}"' EXIT
z3alpha_prepare_config "${TEMPLATE}" "${CONFIG}"

cd "${Z3ALPHA_ROOT}"
python3 -m z3alpha.synthesize "${CONFIG}" --parallel --notes "z3-shinka qfnia_dev UCT smoke"

PARENT="$(python3 -c "import json; print(json.load(open('${CONFIG}'))['parent_log_dir'])")"
RUN_DIR="$(z3alpha_latest_run_dir "${PARENT}")"
if [[ -z "${RUN_DIR}" || ! -d "${RUN_DIR}" ]]; then
  echo "Could not find z3alpha run output under ${PARENT}" >&2
  exit 1
fi

OUT_TRAIN="${Z3_SHINKA_ROOT}/.cache/z3alpha_runs/uct/shared_result_train.json"
OUT_TEST="${Z3_SHINKA_ROOT}/.cache/z3alpha_runs/uct/shared_result_test.json"
python3 "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha_export.py" \
  --run-dir "${RUN_DIR}" \
  --split train \
  --method uct_mcts \
  --timeout-s 2 \
  -o "${OUT_TRAIN}"
python3 "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha_export.py" \
  --run-dir "${RUN_DIR}" \
  --split test \
  --method uct_mcts \
  --timeout-s 2 \
  --z3path "$(command -v z3)" \
  -o "${OUT_TEST}"

echo "UCT run: ${RUN_DIR}"
echo "shared_result train: ${OUT_TRAIN}"
echo "shared_result test:  ${OUT_TEST}"
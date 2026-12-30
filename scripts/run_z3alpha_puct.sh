#!/usr/bin/env bash
# Stage-1 PUCT (--llm-prior) on qfnia_dev train; portfolio via --parallel.
set -euo pipefail
source "$(dirname "$0")/_z3alpha_common.sh"

if [[ -z "${OPENROUTER_API_KEY:-}" && -z "${OPENAI_API_KEY:-}" ]]; then
  echo "PUCT requires OPENROUTER_API_KEY or OPENAI_API_KEY" >&2
  exit 1
fi

# Avoid reasoning-heavy free models that can stall structured-output calls.
export Z3ALPHA_LLM_MODEL="${Z3ALPHA_LLM_MODEL:-meta-llama/llama-3.1-8b-instruct}"

TEMPLATE="${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha/experiments/qfnia_dev_puct.json"
CONFIG="$(mktemp)"
trap 'rm -f "${CONFIG}"' EXIT
z3alpha_prepare_config "${TEMPLATE}" "${CONFIG}"

cd "${Z3ALPHA_ROOT}"
python3 -m z3alpha.synthesize "${CONFIG}" --parallel --llm-prior \
  --notes "z3-shinka qfnia_dev PUCT smoke"

PARENT="$(python3 -c "import json; print(json.load(open('${CONFIG}'))['parent_log_dir'])")"
RUN_DIR="$(z3alpha_latest_run_dir "${PARENT}")"
if [[ -z "${RUN_DIR}" || ! -d "${RUN_DIR}" ]]; then
  echo "Could not find z3alpha run output under ${PARENT}" >&2
  exit 1
fi

OUT_TRAIN="${Z3_SHINKA_ROOT}/.cache/z3alpha_runs/puct/shared_result_train.json"
OUT_TEST="${Z3_SHINKA_ROOT}/.cache/z3alpha_runs/puct/shared_result_test.json"
python3 "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha_export.py" \
  --run-dir "${RUN_DIR}" \
  --split train \
  --method puct_mcts \
  --prior-context \
  --timeout-s 2 \
  -o "${OUT_TRAIN}"
python3 "${Z3_SHINKA_ROOT}/examples/z3_strategy/z3alpha_export.py" \
  --run-dir "${RUN_DIR}" \
  --split test \
  --method puct_mcts \
  --prior-context \
  --timeout-s 2 \
  --z3path "$(command -v z3)" \
  -o "${OUT_TEST}"

echo "PUCT run: ${RUN_DIR}"
echo "shared_result train: ${OUT_TRAIN}"
echo "shared_result test:  ${OUT_TEST}"
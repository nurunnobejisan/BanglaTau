#!/usr/bin/env bash
# Phase 7: local evaluation on the frozen v1.0 set (and train-domain OOD dev).
#
# Everything is served locally. HOSTED_VLLM_API_BASE is supplied by the caller;
# no endpoint is hard-coded. DRY_RUN=1 prints the exact commands without running
# them (used by CI tests and by environments without a GPU).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

SIMULATOR="${BANGLATAU_SIMULATOR:-hosted_vllm/fixed-simulator}"
TRIALS="${EVAL_TRIALS:-4}"
MAX_STEPS="${EVAL_MAX_STEPS:-30}"
# Temperatures are fixed by the core runner (NativeToolAgent 0.0,
# LLMUserSimulator 0.7) and are identical for every model; there are no CLI
# flags to override them, so every stage uses the same values by construction.
CONDITIONS="C0,C1,C2,C3"
TOOL_PARSER="${EVAL_TOOL_PARSER:-qwen}"
API_BASE="${HOSTED_VLLM_API_BASE:-<set HOSTED_VLLM_API_BASE>}"
PROVENANCE="train/PROVENANCE.json"

log() { printf '%s\n' "$*"; }

log "fixed settings: simulator=${SIMULATOR} trials=${TRIALS} max_steps=${MAX_STEPS} agent_temperature=0.0 user_temperature=0.7"

run_stage() {
  local name="$1" path="$2" parser="$3"
  local test_dir="results/${name}"
  local dev_dir="train/reports/ood_dev/${name}"

  if [[ "${DRY_RUN:-0}" == "1" ]]; then
    log "vllm serve ${path} --served-model-name ${name} --enable-auto-tool-choice --tool-call-parser ${parser}"
    log "HOSTED_VLLM_API_BASE=${API_BASE} uv run banglatau run-suite --agent hosted_vllm/${name} --user ${SIMULATOR} --trials ${TRIALS} --max-steps ${MAX_STEPS} --conditions ${CONDITIONS} --out-dir ${test_dir}"
    log "BANGLATAU_DOMAINS=${ROOT}/train/domains HOSTED_VLLM_API_BASE=${API_BASE} uv run banglatau run-suite --agent hosted_vllm/${name} --user ${SIMULATOR} --trials ${TRIALS} --limit 20 --max-steps ${MAX_STEPS} --conditions ${CONDITIONS} --out-dir ${dev_dir}"
    log "uv run banglatau compare ${test_dir}/*.json ${dev_dir}/*.json"
    log "uv run banglatau export-summary ${test_dir} ${dev_dir}"
    log "uv run python scripts/train/record_provenance.py --run-dir ${test_dir} --run-dir ${dev_dir} --stage ${name} --trained-on BanglaTau-Train --decontaminated --out ${PROVENANCE}"
    log "uv run python scripts/train/record_provenance.py --run-dir ${test_dir} --run-dir ${dev_dir} --check-only"
    return 0
  fi

  if [[ -z "${HOSTED_VLLM_API_BASE:-}" ]]; then
    echo "HOSTED_VLLM_API_BASE must be set for a real evaluation run" >&2
    exit 1
  fi
  if [[ ! -e "${path}" ]]; then
    log "skip ${name}: model path ${path} does not exist (not measured)"
    return 0
  fi

  log "serving ${name} from ${path}"
  vllm serve "${path}" --served-model-name "${name}" \
    --enable-auto-tool-choice --tool-call-parser "${parser}" &
  local server_pid=$!
  trap 'kill ${server_pid} 2>/dev/null || true' RETURN
  for _ in $(seq 1 60); do
    if curl -fsS "${API_BASE}/models" >/dev/null 2>&1; then break; fi
    sleep 2
  done

  uv run banglatau run-suite --agent "hosted_vllm/${name}" --user "${SIMULATOR}" \
    --trials "${TRIALS}" --max-steps "${MAX_STEPS}" --conditions "${CONDITIONS}" \
    --out-dir "${test_dir}"
  BANGLATAU_DOMAINS="${ROOT}/train/domains" uv run banglatau run-suite \
    --agent "hosted_vllm/${name}" --user "${SIMULATOR}" --trials "${TRIALS}" \
    --limit 20 --max-steps "${MAX_STEPS}" --conditions "${CONDITIONS}" \
    --out-dir "${dev_dir}"
  uv run banglatau compare "${test_dir}"/*.json "${dev_dir}/*.json"
  uv run banglatau export-summary "${test_dir}" "${dev_dir}"
  uv run python scripts/train/record_provenance.py \
    --run-dir "${test_dir}" --run-dir "${dev_dir}" --stage "${name}" \
    --trained-on "BanglaTau-Train" --decontaminated --out "${PROVENANCE}"
  uv run python scripts/train/record_provenance.py \
    --run-dir "${test_dir}" --run-dir "${dev_dir}" --check-only
  kill "${server_pid}" 2>/dev/null || true
  trap - RETURN
}

# Evaluation order: baseline -> SFT -> SFT+DPO -> SFT+DPO+GRPO, then ablations.
run_stage baseline    "${BASELINE_MODEL:-Qwen/Qwen2.5-7B-Instruct}" "${TOOL_PARSER}"
run_stage sft         "${SFT_MODEL:-train/models/sft}" "${TOOL_PARSER}"
run_stage sft_dpo     "${DPO_MODEL:-train/models/dpo}" "${TOOL_PARSER}"
run_stage sft_dpo_grpo "${GRPO_MODEL:-train/models/grpo}" "${TOOL_PARSER}"
run_stage no_cmi_curriculum "${ABLATION_NO_CMI_MODEL:-train/models/sft_no_cmi}" "${TOOL_PARSER}"
run_stage paired_c0_c3      "${ABLATION_PAIRED_MODEL:-train/models/sft_paired}" "${TOOL_PARSER}"
run_stage no_address_reward  "${ABLATION_NO_ADDR_MODEL:-train/models/grpo_no_addr}" "${TOOL_PARSER}"

log "evaluation complete; provenance sidecar: ${PROVENANCE}"

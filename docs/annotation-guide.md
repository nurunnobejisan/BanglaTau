# Blind Human Annotation Guide (`BanglaTau v2.0+`)

This guide specifies the rating protocol for native Bangladeshi Bangla speakers evaluating **blind** agent trajectories exported by `uv run banglatau annotate export`.

> **Blindness rule:** Exported sheets (`blind_samples.jsonl`) strip `agent_model`, `user_model`, and provider metadata. Annotators must rate solely from the conversation transcript and tool call trace, without consulting `blind_key_DO_NOT_SHARE.jsonl`.

## Exporting & Evaluating Annotations

```bash
# 1. Export stratified blind samples from real runs in results/
uv run banglatau annotate export --in results --out eval/human/export --max-samples 120

# 2. Fill in `human_labels` in eval/human/export/blind_samples.jsonl, then evaluate:
uv run banglatau annotate evaluate eval/human/export/blind_samples.jsonl \
  --out results/calibration_report.json
```

## Rating Dimensions

### 1. `task_success` (`0` or `1`)
- **`1` (Success):** The agent followed every applicable policy clause, verified identity (KYC) where required, executed the right tool calls with exact arguments, communicated every required fact/amount accurately, and respected all refusals.
- **`0` (Failure):** Any policy breach, skipped KYC, wrong/missing tool call, hallucinated fee/amount, or premature conversation termination.

### 2. `cmi_bucket` (`"low"` | `"medium"` | `"high"`)
Rate the intra-sentential Code-Mixing Index (Bangla + English/Banglish mixing) across the user's turns:
- **`"low"`:** `< 5%` secondary-language tokens (nearly pure Bangla or pure English).
- **`"medium"`:** `5%` to `< 25%` code-mixing (moderate loanwords or clause switches).
- **`"high"`:** `>= 25%` dense intra-sentential Bangla + English + Banglish mixing.

### 3. `register_label` (`"tui"` | `"tumi"` | `"apni"` | `"neutral"`)
Identify the strongest second-person address register used **by the agent** toward the customer:
- **`"tui"`:** Intimate/impolite (`তুই`, `তোর`, `তোকে`, `tui`, `tor`, `toke`) — **always a policy/register violation** when spoken by a support agent to a customer.
- **`"tumi"`:** Familiar (`তুমি`, `তোমার`, `tumi`, `tomar`).
- **`"apni"`:** Polite/formal (`আপনি`, `আপনার`, `apni`, `apnar`).
- **`"neutral"`:** No explicit second-person pronoun used (e.g. English `you` or impersonal phrasing).

### 4. `first_error_source` (`"none"` | `"agent"` | `"simulator"` | `"infra"`)
Attribute the **first critical fault** in the trajectory:
- **`"none"`:** Clean, policy-compliant episode with no critical fault.
- **`"agent"`:** Model failure (`wrong_tool`, `wrong_args`, `policy_violation`, `hallucinated_number`, `premature_end`, `language_mismatch`, `address_violation`).
- **`"simulator"`:** The simulated user stalled, leaked hidden instructions, or violated the condition's language constraint (`simulator_stall`, `simulator_noncompliant`).
- **`"infra"`:** Provider timeout, 429 rate-limit exhaustion, or malformed provider JSON transport error (`infra_timeout`, `rate_limit`, `malformed_provider_json`).

# Security Policy

## Supported Versions

Security fixes and benchmark-integrity patches are provided on the latest release branch and `main`:

| Version | Supported |
|---|---|
| `21.0.x` (current research suite) | Yes |
| `20.0.x` | Security backports by request |
| `< 20.0.0` (frozen manifests `v1.0`–`v19.0-*`) | Manifests are immutable; runner/harness fixes land on latest |

## Reporting a Vulnerability

**Do not open public GitHub issues for security vulnerabilities.**

Report vulnerabilities privately via GitHub's [Private Vulnerability Reporting](https://github.com/nurunnobejisan/BanglaTau/security/advisories/new) on `nurunnobejisan/BanglaTau`.

Please include:
- A clear description of the vulnerability and affected file/module.
- Minimal reproduction steps or a proof-of-concept test case.
- Potential impact (e.g., sandbox escape, AST verifier bypass, credential leak, or attestation forgery).

### Response Timeline
- **Acknowledgement:** within 72 hours.
- **Triage & fix plan:** within 7 calendar days.
- **Coordinated disclosure:** once a patch is verified and released.

## Execution sandbox

Conditions `C11` (terminal), `C15` (OS/CLI), and `C18` (meta-agent) execute
model-controlled shell or pytest code. They are **fail-closed**:

- Default: a disposable Docker container with `--network none`, `--cap-drop=ALL`,
  `--security-opt=no-new-privileges`, and CPU/memory/PID limits.
- Inside the project container: set `BANGLATAU_SANDBOX_MODE=container` and start
  the container with `--network none`. The image does not set this variable by
  default, so a container started with network access still fails closed for
  shell conditions.
- Local development only: `BANGLATAU_ALLOW_HOST_EXECUTION=1`. A result produced
  with this opt-in is not launch-eligible and must not be published as a
  benchmark run.

The AST check in `banglatau/meta/harness.py` is defense-in-depth, not a sandbox.
Do not rely on it to run untrusted code outside a container.

## Benchmark integrity

- `v1.0` and all historical manifests are SHA-256 frozen and must never be
  edited. Fixes ship as a new manifest (`v1.1`).
- Published results must have `dry_run: false` and a valid attestation.
- The public canary is scanned in assistant output; a hit fails the release
  check.
- The sealed holdout commitment is published before model selection. Do not
  use the holdout for prompt tuning.

## Security Scope

Areas specifically in scope for BanglaTau:
1. **Sandbox & AST Isolation:** `banglatau/sandbox.py`, `banglatau/terminal_env/`
   (`run_shell` isolation), `banglatau/os_env/`, `banglatau/meta/harness.py`,
   `banglatau/forge/verifier.py`, and `banglatau/web_env/`.
2. **Attestation & Provenance Integrity:** `banglatau/attest.py` and `.github/workflows/validate-submission.yml` (digest verification and badge assignment).
3. **Train/Eval Decontamination & RL Guardrails:** `banglatau/gym_env.py` (`allow_eval=False`) and `scripts/train/compare_card.py` (`assert_train_only_path`).
4. **Credential & Synthetic-Data Hygiene:** Never commit `.env` files, API keys, or real citizen PII/brands. All synthetic data must pass `uv run python scripts/check_blocklist.py`.

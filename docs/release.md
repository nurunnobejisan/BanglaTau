# Release runbook

Cutting a BanglaTau release (tag `v*` → the `release` workflow):

1. **Preflight (CI gate, always runs):** the `build` job re-runs
   `banglatau oracle --all`, all four `verify-taskset` gates, and the test
   suite, then attaches the sdist/wheel to the GitHub Release.
2. **PyPI publish** — requires *one* of:
   - **Trusted publishing (recommended):** on pypi.org open the project →
     *Publishing* → *Add a new pending publisher* with
     `Owner: nurunnobejisan · Repository: BanglaTau · Workflow: release.yml ·
     Environment: pypi`, then flip the repo variable:
     `gh variable set PYPI_TRUSTED_PUBLISHING --body true -R nurunnobejisan/BanglaTau`
   - **API token:** create a token on pypi.org (Account settings → API
     tokens), then `gh secret set PYPI_API_TOKEN -R nurunnobejisan/BanglaTau`
3. **Hugging Face dataset** — create a **write** token on hf.co (Settings →
   Access tokens), then `gh secret set HF_TOKEN -R nurunnobejisan/BanglaTau`.

If a credential is missing, the workflow **skips** that publish step and
writes the exact one-time setup into the job summary (the deployment shows
green with a ⚠️ note instead of a red failure). Nothing is published without
the matching credential, and nothing is fabricated.

## Re-cutting a tag

The workflow executes the version checked out at the tag, so a tag moved to a
new commit runs the *new* workflow:

```bash
git tag -f v5.0.0 <commit> && git push origin :refs/tags/v5.0.0 v5.0.0
```

## Known-good sequence (2026-12-05)

- `v5.0.0` runs #1/#2 failed: the tag pointed at a commit **before** the
  `export-hf` argument fix, `huggingface_hub` was missing from the HF job, and
  neither PyPI trusted publishing nor `HF_TOKEN` was configured.
- Fixed by: fixing the `export-hf` invocation, installing `huggingface_hub`
  in-step, moving the tag to the fixed commit, and making both publish steps
  skip-with-instructions until their one-time setup is done.

# Agent notes

Frontend design rules live in `CLAUDE.md`; design tokens in `DESIGN.md`.
Read both before any `dashboard/` UI work. Installed skills
(`impeccable`, `design-taste-frontend`, `web-design-guidelines`) are
recorded in `skills-lock.json` — restore with
`npx skills experimental_install`. Playwright MCP is configured in
`opencode.json` for browser QA of dashboard changes.

Benchmark rules: `v1.0` tasksets/manifests are immutable (fixes ship as a
new manifest); launch scope is the frozen 192-task core over C0–C3 — see
`docs/RELEASE_READINESS.md`. Never fabricate model scores.

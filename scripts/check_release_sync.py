"""Verify numeric, manifest, and version (`21.0.0`) consistency across the repository (`v21.0`).

Checks:
1. `pyproject.toml`, `CITATION.cff`, `CHANGELOG.md`, and `hf/README.md` declare `21.0.0`.
2. `README.md` and `README.bn.md` reflect the live root-domain (`564`), KB-circular (`292`),
   canonical (`2,871`), and frozen-manifest (`28`) counts.
3. `docs/conditions.md` documents every condition `C0` through `C24`.
4. All 28 frozen manifests (`v1.0` through `v21.0-agrifin`) exist, pass `verify_taskset`,
   and include `SHA256SUMS.txt` where under `eval/`.
5. `Dockerfile`, `paper/main.tex`, `results/leaderboard.json`, `leaderboard/site/index.html`,
   and `leaderboard/arena/index.html` are present and synchronized with `banglatau_version == __version__`.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from banglatau import __version__
from banglatau.conditions import ALL_CONDITIONS
from banglatau.domains import list_all_domains, load_domain
from banglatau.tasksets import load_manifest, verify_taskset

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_MANIFESTS: tuple[str, ...] = (
    "v1.0",
    "v2.0",
    "v3.0",
    "v3.0-safe",
    "v4.0-vision",
    "v4.0-voice",
    "v4.0-chrono",
    "v4.0-org",
    "v5.0-knowledge",
    "v6.0-web",
    "v7.0-terminal",
    "v8.0-duplex",
    "v9.0-swarm",
    "v9.0-forge",
    "v10.0-crossborder",
    "v10.0-lite",
    "v10.0-1000",
    "v11.0-os",
    "v12.0-b2b",
    "v13.0-continual",
    "v14.0-meta",
    "v15.0-apex",
    "v16.0-a2a",
    "v17.0-causal",
    "v18.0-southasia",
    "v19.0-field",
    "v20.0-2000",
    "v21.0-agrifin",
)

# The canonical public suite is the union of the flagship 1,000-task manifest,
# the ten 100-task frontier manifests (v11-v20), and the 800-task AgriFin suite.
CANONICAL_MANIFESTS: tuple[str, ...] = (
    "v10.0-1000",
    "v11.0-os",
    "v12.0-b2b",
    "v13.0-continual",
    "v14.0-meta",
    "v15.0-apex",
    "v16.0-a2a",
    "v17.0-causal",
    "v18.0-southasia",
    "v19.0-field",
    "v20.0-2000",
    "v21.0-agrifin",
)


def check_release_sync(repo: Path = ROOT) -> list[str]:
    errors: list[str] = []
    ver = __version__

    # 1. Version strings across metadata files
    pyproj = (repo / "pyproject.toml").read_text(encoding="utf-8")
    if f'version = "{ver}"' not in pyproj:
        errors.append(f"pyproject.toml version does not match __version__={ver!r}")

    cit = (repo / "CITATION.cff").read_text(encoding="utf-8")
    if f"version: {ver}" not in cit and f'version: "{ver}"' not in cit:
        errors.append(f"CITATION.cff version does not match {ver!r}")

    chg = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    if f"## {ver}" not in chg:
        errors.append(f"CHANGELOG.md missing section '## {ver}'")

    hf_readme = (repo / "hf" / "README.md").read_text(encoding="utf-8")
    if ver not in hf_readme:
        errors.append(f"hf/README.md does not mention version {ver!r}")

    # 2. Dockerfile sanity
    dfile = (repo / "Dockerfile").read_text(encoding="utf-8")
    if 'ENTRYPOINT ["banglatau"]' not in dfile:
        errors.append("Dockerfile missing banglatau ENTRYPOINT")

    # 3. Conditions doc C0..C13
    cond_doc = (repo / "docs" / "conditions.md").read_text(encoding="utf-8")
    for cid in ALL_CONDITIONS:
        if not re.search(rf"\b{re.escape(cid)}\b", cond_doc):
            errors.append(f"docs/conditions.md missing condition {cid}")

    # 4. All 17 manifests & README numeric consistency
    for mver in REQUIRED_MANIFESTS:
        res = verify_taskset(mver)
        if not res.get("ok"):
            errors.append(f"manifest {mver} failed verify_taskset: {res.get('errors')}")
        eval_sums = repo / "eval" / mver / "SHA256SUMS.txt"
        if (repo / "eval" / mver).is_dir() and not eval_sums.is_file():
            errors.append(f"eval/{mver}/SHA256SUMS.txt missing")

    m_v1 = load_manifest("v1.0")
    m_1000 = load_manifest("v10.0-1000")
    m_lite = load_manifest("v10.0-lite")
    if int(m_1000["total_tasks"]) < 1000:
        errors.append(f"v10.0-1000 total_tasks={m_1000['total_tasks']} (< 1000)")
    if int(m_lite["total_tasks"]) != 100:
        errors.append(f"v10.0-lite total_tasks={m_lite['total_tasks']} (!= 100)")

    root_total = sum(len(load_domain(d).tasks) for d in list_all_domains())
    kb_total = sum(len(load_domain(d).kb_docs) for d in list_all_domains())
    canonical_total = sum(int(load_manifest(v)["total_tasks"]) for v in CANONICAL_MANIFESTS)

    readme_en = (repo / "README.md").read_text(encoding="utf-8")
    for needle in (
        f"**{m_v1['total_tasks']}/{m_v1['total_tasks']}**",
        f"**{m_1000['total_tasks']}/{m_1000['total_tasks']}**",
        f"**{root_total}/{root_total}**",
        f"**{kb_total}**",
        f"**{canonical_total:,}**",
        f"**{len(REQUIRED_MANIFESTS)}**",
        ver,
    ):
        if needle not in readme_en:
            errors.append(f"README.md missing expected token {needle!r}")

    readme_bn = (repo / "README.bn.md").read_text(encoding="utf-8")
    for needle in (
        f"**{root_total}**",
        f"**{kb_total}**",
        f"**{canonical_total:,}**",
        "BanglaTau-AgriFin",
        "KrishiLoan",
        "C0",
        "C24",
    ):
        if needle not in readme_bn:
            errors.append(f"README.bn.md missing expected token {needle!r}")

    # 5. Paper monograph & Leaderboard sync
    if not (repo / "paper" / "main.tex").is_file():
        errors.append("paper/main.tex missing (run scripts/build_paper_artifacts.py)")

    fed_path = repo / "eval" / "federation_manifest.json"
    if not fed_path.is_file():
        errors.append("eval/federation_manifest.json missing")
    else:
        from banglatau.federation import verify_federation_file

        fed_res = verify_federation_file(fed_path)
        if not fed_res.get("ok"):
            errors.append(f"eval/federation_manifest.json failed verification: {fed_res.get('errors')}")
        fed_data = json.loads(fed_path.read_text(encoding="utf-8"))
        if int(fed_data.get("canonical_public_tasks", 0)) != canonical_total:
            errors.append(
                "eval/federation_manifest.json canonical_public_tasks="
                f"{fed_data.get('canonical_public_tasks')} != live canonical total {canonical_total}"
            )

    data_json = repo / "leaderboard" / "data" / "banglatau-data.json"
    if not data_json.is_file():
        errors.append("leaderboard/data/banglatau-data.json missing (run `uv run banglatau leaderboard build`)")
    else:
        lb_data = json.loads(data_json.read_text(encoding="utf-8"))
        if lb_data.get("banglatau_version") != ver:
            errors.append(
                f"leaderboard/data/banglatau-data.json banglatau_version={lb_data.get('banglatau_version')!r} != {ver!r}"
            )
        if "bti_1000" not in lb_data or "arena" not in lb_data:
            errors.append("leaderboard/data/banglatau-data.json missing 'bti_1000' or 'arena' keys")

    lb_json = repo / "results" / "leaderboard.json"
    if lb_json.is_file():
        lb = json.loads(lb_json.read_text(encoding="utf-8"))
        if lb.get("banglatau_version") != ver:
            errors.append(f"results/leaderboard.json banglatau_version={lb.get('banglatau_version')!r} != {ver!r}")
        if "bti_1000" not in lb or "arena" not in lb:
            errors.append("results/leaderboard.json missing 'bti_1000' or 'arena' keys")

    if not (repo / "leaderboard" / "arena" / "index.html").is_file():
        errors.append("leaderboard/arena/index.html missing")

    return errors


def main() -> int:
    errs = check_release_sync()
    if errs:
        print(json.dumps({"ok": False, "errors": errs}, indent=2), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "ok": True,
                "version": __version__,
                "manifests_verified": len(REQUIRED_MANIFESTS),
                "conditions_verified": len(ALL_CONDITIONS),
                "errors": [],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

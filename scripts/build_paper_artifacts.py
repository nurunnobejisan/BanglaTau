"""Reproducible paper artifact builder (``paper/generated/``).

Reads verified, non-dry-run ``results/*.json`` files and writes:
- ``paper/generated/manifest.json``
- ``paper/generated/tables.md`` and ``paper/generated/tables.tex``
- SVG charts (``condition_degradation.svg``, ``failure_taxonomy.svg``,
  ``pass_k_decay.svg``)

When ``results/`` contains no verified runs yet, emits a clear empty-state
manifest warning instead of fabricating dummy charts or numbers.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau.leaderboard import build_data_bundle
from banglatau.paths import repo_root, results_dir


def _svg_bar_chart(title: str, bars: list[tuple[str, float]], *, max_val: float = 1.0) -> str:
    w, h = 640, 260
    pad_l, pad_b, pad_t = 55, 45, 40
    plot_w = w - pad_l - 25
    plot_h = h - pad_b - pad_t
    n = max(1, len(bars))
    bar_w = max(18, min(64, int(plot_w / n * 0.6)))
    step = plot_w / n
    rects: list[str] = []
    for idx, (label, val) in enumerate(bars):
        ratio = max(0.0, min(1.0, val / max(1e-9, max_val)))
        bh = round(ratio * plot_h, 1)
        x = round(pad_l + idx * step + (step - bar_w) / 2, 1)
        y = round(pad_t + plot_h - bh, 1)
        rects.append(
            f"<rect x='{x}' y='{y}' width='{bar_w}' height='{bh}' fill='#0f766e' rx='3'/>"
            f"<text x='{x + bar_w / 2:.1f}' y='{y - 6:.1f}' text-anchor='middle' font-size='11' fill='#0f172a'>{val:.3f}</text>"
            f"<text x='{x + bar_w / 2:.1f}' y='{pad_t + plot_h + 18}' text-anchor='middle' font-size='11' fill='#334155'>{label}</text>"
        )
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}'>"
        f"<rect width='{w}' height='{h}' fill='#ffffff'/>"
        f"<text x='{w/2}' y='22' text-anchor='middle' font-size='14' font-weight='bold' fill='#0f172a'>{title}</text>"
        f"<line x1='{pad_l}' y1='{pad_t + plot_h}' x2='{w - 20}' y2='{pad_t + plot_h}' stroke='#94a3b8'/>"
        f"{''.join(rects)}</svg>"
    )


def build_paper_artifacts(
    res_dir: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    rdir = res_dir or results_dir()
    odir = out_dir or (repo_root() / "paper" / "generated")
    odir.mkdir(parents=True, exist_ok=True)

    bundle = build_data_bundle(rdir)
    entries: list[dict[str, Any]] = bundle.get("entries") or []
    generated_at = datetime.now(timezone.utc).isoformat()

    if not entries:
        manifest: dict[str, Any] = {
            "status": "empty",
            "warning": "No verified non-dry-run results in results/; dummy charts omitted.",
            "generated_at": generated_at,
            "entries": 0,
            "artifacts": [],
        }
        (odir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (odir / "tables.md").write_text(
            "# BanglaTau Paper Tables\n\n> **No verified results yet.** Run models first; no dummy figures generated.\n",
            encoding="utf-8",
        )
        return manifest

    md_lines = [
        "# BanglaTau Verified Paper Tables\n",
        "| Model | Cond | Domain | pass^1 | Δ vs C0 | pass^4 | Script Match | Quarantine | Cost/Ep |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    tex_lines = [
        "\\begin{tabular}{llrrrrrr}",
        "\\toprule",
        "Model & Cond & Domain & pass\\textasciicircum 1 & $\\Delta$ vs C0 & pass\\textasciicircum 4 & Script & Quarantine \\\\",
        "\\midrule",
    ]
    by_cond_p1: dict[str, list[float]] = defaultdict(list)
    by_k: dict[int, list[float]] = defaultdict(list)
    fail_totals: Counter[str] = Counter()

    for row in entries:
        ph = row.get("pass_hat") or {}
        fid = row.get("fidelity") or {}
        p1 = ph.get("pass^1")
        p4 = ph.get("pass^4")
        dlt = row.get("delta_vs_c0")
        dlt_str = f"{float(dlt):+.3f}" if dlt is not None else "—"
        p4_str = f"{float(p4):.3f}" if p4 is not None else "—"
        p1_str = f"{float(p1):.3f}" if p1 is not None else "—"
        scr_str = f"{float(fid['script_match']):.3f}" if "script_match" in fid else "—"
        q_str = f"{float(row.get('quarantine_rate', 0.0)) * 100:.1f}%"
        c_str = f"${float(row.get('cost_per_episode', 0.0)):.4f}"
        md_lines.append(
            f"| `{row['model']}` | {row['condition']} | {row['domain']} | {p1_str} | {dlt_str} | {p4_str} | {scr_str} | {q_str} | {c_str} |"
        )
        tex_lines.append(
            f"{row['model']} & {row['condition']} & {row['domain']} & {p1_str} & {dlt_str} & {p4_str} & {scr_str} & {q_str} \\\\"
        )
        if p1 is not None:
            by_cond_p1[str(row["condition"])].append(float(p1))
        for k in (1, 2, 3, 4):
            kv = ph.get(f"pass^{k}")
            if kv is not None:
                by_k[k].append(float(kv))
        fail_totals.update(row.get("failures") or {})

    tex_lines.extend(["\\bottomrule", "\\end{tabular}"])
    (odir / "tables.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    (odir / "tables.tex").write_text("\n".join(tex_lines) + "\n", encoding="utf-8")

    cond_bars = [
        (c, round(sum(vs) / len(vs), 4)) for c, vs in sorted(by_cond_p1.items()) if vs
    ]
    pk_bars = [(f"pass^{k}", round(sum(vs) / len(vs), 4)) for k, vs in sorted(by_k.items()) if vs]
    max_fail = max(fail_totals.values(), default=1)
    fail_bars = [(k, float(v)) for k, v in fail_totals.most_common(6)]

    (odir / "condition_degradation.svg").write_text(
        _svg_bar_chart("Mean pass^1 by Language Condition", cond_bars), encoding="utf-8"
    )
    (odir / "pass_k_decay.svg").write_text(
        _svg_bar_chart("Mean pass^k Reliability Curve", pk_bars), encoding="utf-8"
    )
    (odir / "failure_taxonomy.svg").write_text(
        _svg_bar_chart("Failure Taxonomy Counts", fail_bars or [("none", 0.0)], max_val=float(max_fail)),
        encoding="utf-8",
    )

    artifacts = [
        "tables.md",
        "tables.tex",
        "condition_degradation.svg",
        "pass_k_decay.svg",
        "failure_taxonomy.svg",
    ]
    manifest = {
        "status": "ok",
        "generated_at": generated_at,
        "entries": len(entries),
        "artifacts": artifacts,
    }
    (odir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build paper tables and SVG plots from results/.")
    p.add_argument("--results-dir", default=None)
    p.add_argument("--out-dir", default=None)
    args = p.parse_args(argv)
    manifest = build_paper_artifacts(
        Path(args.results_dir) if args.results_dir else None,
        Path(args.out_dir) if args.out_dir else None,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

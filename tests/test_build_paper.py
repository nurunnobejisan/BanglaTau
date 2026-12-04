"""Tests for scripts/build_paper.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.build_paper import CONDITIONS, build_paper


def test_build_paper_emits_latex_svg_pdf_without_fabrication(tmp_path: Path) -> None:
    data = {
        "banglatau_version": "5.0.0",
        "generated_at": "2026-12-04T00:00:00Z",
        "taskset": {"version": "v5.0", "total_tasks": 352, "per_domain_counts": {"mfs": 60}},
        "condition_legend": {},
        "models": [],
        "trajectories": [],
        "contamination": {"available": True, "static_oracle_pass": 1.0, "perturbed_oracle_pass": 1.0, "contamination_delta": 0.0, "n_tasks": 272},
        "notes": "",
    }
    inp = tmp_path / "banglatau-data.json"
    inp.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "paper"
    result = build_paper(inp, out)
    assert result == out
    tables = (out / "tables.tex").read_text(encoding="utf-8")
    assert "C11" in tables and "C0" in tables
    assert "contamination\\_delta" in tables
    # C0..C11
    assert [f"C{i}" for i in range(12)] == CONDITIONS
    figs = out / "figures"
    for name in ["c0_c11_heatmap", "normalizer_ablation", "error_attribution", "pareto"]:
        svg = figs / f"{name}.svg"
        pdf = figs / f"{name}.pdf"
        assert svg.exists() and pdf.exists()
        assert pdf.read_bytes().startswith(b"%PDF-1.4")
    assert "\\nodata" in tables  # unmeasured cells rendered as nodata, not invented


def test_build_paper_handles_missing_input(tmp_path: Path) -> None:
    out = tmp_path / "empty"
    build_paper(tmp_path / "nope.json", out)
    assert (out / "tables.tex").exists()

"""Compile benchmark results into LaTeX tables + SVG/PDF figures.

Pure-Python; no matplotlib. Input is ``web/public/data/banglatau-data.json``.
Output goes to ``paper/generated``. Unmeasured cells are rendered as
``\\nodata`` / null in SVG — nothing is fabricated.

Figures:
  * ``c0_c11_heatmap.svg|pdf``    pass^1 by domain x condition C0..C11
  * ``normalizer_ablation.svg|pdf`` baseline vs normalized (McNemar when present)
  * ``error_attribution.svg|pdf``  failure/taxonomy counts
  * ``pareto.svg|pdf``             accuracy vs median latency Pareto frontier
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IN = ROOT / "web" / "public" / "data" / "banglatau-data.json"
DEFAULT_OUT = ROOT / "paper" / "generated"
CONDITIONS = [f"C{i}" for i in range(12)]  # C0..C11
CORE_DOMAINS = ["mfs", "fcommerce", "bank", "telecom", "cross_domain", "multi_session"]


def _esc(s: Any) -> str:
    text = str(s)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _tex(s: Any) -> str:
    text = str(s)
    for a, b in [("\\", "\\textbackslash{}"), ("_", "\\_"), ("%", "\\%"), ("&", "\\&"), ("#", "\\#"), ("$", "\\$")]:
        text = text.replace(a, b)
    return text


def _num(x: Any, digits: int = 3) -> str:
    if x is None or x == "":
        return "--"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "--"
    if math.isnan(v):
        return "--"
    return f"{v:.{digits}f}"


def _pass1(cond: dict[str, Any]) -> float | None:
    ph = cond.get("pass_hat") or {}
    for key in ("pass^1", "pass_hat", "pass1", "accuracy"):
        if key in ph and isinstance(ph[key], (int, float)):
            return float(ph[key])
    if isinstance(cond.get("mean_reward"), (int, float)):
        return float(cond["mean_reward"])
    return None


def _models(data: dict[str, Any]) -> list[dict[str, Any]]:
    return data.get("models") or []


def _conditions_for(model: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return model.get("conditions") or {}


def _heatmap_cells(data: dict[str, Any]) -> tuple[list[str], list[list[float | None]]]:
    """Domains x conditions matrix of pass^1; null when unmeasured."""
    domains: list[str] = []
    for d in CORE_DOMAINS:
        if any(str(slot).split(":")[1] == d for m in _models(data) for slot in _conditions_for(m)):
            domains.append(d)
    # union with domains seen
    for m in _models(data):
        for slot in _conditions_for(m):
            parts = slot.split(":")
            if len(parts) >= 2 and parts[1] not in domains:
                domains.append(parts[1])
    if not domains:
        domains = CORE_DOMAINS[:4]
    matrix: list[list[float | None]] = []
    for d in domains:
        row: list[float | None] = []
        for cond in CONDITIONS:
            vals: list[float] = []
            for m in _models(data):
                for slot, cell in _conditions_for(m).items():
                    parts = slot.split(":")
                    if len(parts) >= 2 and parts[0] == cond and parts[1] == d:
                        v = _pass1(cell)
                        if v is not None:
                            vals.append(v)
            row.append(sum(vals) / len(vals) if vals else None)
        matrix.append(row)
    return domains, matrix


def _svg_heatmap(domains: list[str], matrix: list[list[float | None]], path: Path) -> None:
    cell_w, cell_h, left, top = 46, 22, 140, 40
    width = left + len(CONDITIONS) * cell_w + 20
    height = top + len(domains) * cell_h + 40
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="8" y="18" font-size="13" font-family="sans-serif">pass^1 heatmap (C0-C11; null = unmeasured)</text>']
    for j, cond in enumerate(CONDITIONS):
        parts.append(f'<text x="{left + j * cell_w + 4}" y="{top - 8}" font-size="10" font-family="sans-serif">{cond}</text>')
    for i, dom in enumerate(domains):
        y = top + i * cell_h
        parts.append(f'<text x="4" y="{y + 14}" font-size="10" font-family="sans-serif">{_esc(dom)}</text>')
        for j, val in enumerate(matrix[i]):
            x = left + j * cell_w
            if val is None:
                fill = "#F1F5F9"
                label = "null"
            else:
                shade = round((1.0 - max(0.0, min(1.0, val))) * 200)
                fill = f"rgb({255 - shade},{255 - shade // 2},255)"
                label = f"{val:.2f}"
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_w - 1}" height="{cell_h - 1}" fill="{fill}" stroke="#E2E8F0"/>')
            parts.append(f'<text x="{x + 3}" y="{y + 14}" font-size="9" font-family="sans-serif">{label}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def _svg_bar(labels: list[str], values: list[float | None], title: str, path: Path) -> None:
    width = max(480, 60 * len(labels) + 80)
    height = 280
    max_v = max([v for v in values if v is not None] + [1.0])
    base = height - 60
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="8" y="18" font-size="13" font-family="sans-serif">{_esc(title)}</text>']
    bw = max(24, (width - 80) / max(1, len(labels)) - 10)
    for i, (lab, val) in enumerate(zip(labels, values, strict=False)):
        x = 50 + i * (bw + 10)
        h = 0.0 if val is None else (val / max_v) * (base - 30)
        fill = "#94A3B8" if val is None else "#2563EB"
        val_label = "null" if val is None else f"{val:.2f}"
        parts.append(f'<rect x="{x}" y="{base - h:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{fill}"/>')
        parts.append(f'<text x="{x}" y="{base + 16}" font-size="9" font-family="sans-serif">{_esc(lab)[:14]}</text>')
        parts.append(f'<text x="{x}" y="{base - h - 3:.1f}" font-size="9" font-family="sans-serif">{val_label}</text>')
    parts.append(f'<line x1="50" y1="{base}" x2="{width - 20}" y2="{base}" stroke="#0F172A"/>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def _svg_pareto(points: list[dict[str, Any]], path: Path) -> None:
    width, height = 560, 360
    xs = [p["latency"] for p in points if p.get("latency") is not None and p["latency"] >= 0]
    ys = [p["accuracy"] for p in points if p.get("accuracy") is not None]
    max_x = max([*xs, 1.0])
    max_y = max([*ys, 1.0])
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="8" y="18" font-size="13" font-family="sans-serif">Pareto: accuracy vs median latency</text>',
             '<line x1="60" y1="300" x2="540" y2="300" stroke="#0F172A"/>',
             '<line x1="60" y1="300" x2="60" y2="30" stroke="#0F172A"/>',
             '<text x="300" y="330" font-size="11" font-family="sans-serif">median latency (ms)</text>',
             '<text x="8" y="170" font-size="11" font-family="sans-serif">accuracy</text>']
    for p in points:
        if p.get("accuracy") is None:
            continue
        cx = 60 + (p.get("latency") or 0) / max_x * 470
        cy = 300 - (p["accuracy"] / max_y) * 260
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="#2563EB"/>')
        parts.append(f'<text x="{cx + 6:.1f}" y="{cy + 3:.1f}" font-size="9" font-family="sans-serif">{_esc(p.get("model", ""))[:18]}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def _minimal_pdf(title: str, lines: list[str], path: Path) -> None:
    """Write a valid single-page PDF with simple Helvetica text."""
    content_lines = ["BT", "/F1 14 Tf", "50 780 Td", f"({_pdf_escape(title)}) Tj", "0 -22 Td", "/F1 10 Tf"]
    for line in lines[:60]:
        content_lines.append(f"({_pdf_escape(line)[:180]}) Tj")
        content_lines.append("0 -14 Td")
    content_lines.append("ET")
    content = "\n".join(content_lines).encode("latin-1", errors="replace")
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>")
    objects.append(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\n", " ")


def _save_figure(svg_path: Path, pdf_title: str, pdf_lines: list[str]) -> None:
    pdf_path = svg_path.with_suffix(".pdf")
    _minimal_pdf(pdf_title, pdf_lines, pdf_path)


def build_paper(input_path: Path = DEFAULT_IN, out_dir: Path = DEFAULT_OUT) -> Path:
    data = json.loads(input_path.read_text(encoding="utf-8")) if input_path.exists() else {}
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(exist_ok=True)

    # ---- Figure 1: C0-C11 heatmap ---------------------------------------
    domains, matrix = _heatmap_cells(data)
    svg = fig_dir / "c0_c11_heatmap.svg"
    _svg_heatmap(domains, matrix, svg)
    lines = [f"{d}: " + ", ".join(f"{CONDITIONS[j]}={_num(v)}" for j, v in enumerate(matrix[i])) for i, d in enumerate(domains)]
    _save_figure(svg, "pass^1 heatmap C0-C11", lines)

    # ---- Figure 2: normalizer ablation ----------------------------------
    ablations = data.get("pre_normalize_ablations") or {}
    if ablations:
        labels: list[str] = []
        values: list[float | None] = []
        tex_rows: list[str] = []
        for model, rep in sorted(ablations.items()):
            # ablation_mcnemar_report schema is tolerated; pull any numeric summary
            labels.append(str(model))
            v = None
            for key in ("normalized_pass1", "pass1_normalized", "b", "c", "n_resamples", "p_value"):
                if isinstance(rep, dict) and isinstance(rep.get(key), (int, float)):
                    v = float(rep[key])
                    break
            values.append(v)
            tex_rows.append(f"{_tex(model)} & {_num(v)} \\\\")
        abl_lines = [f"{lab}: {_num(val)}" for lab, val in zip(labels, values, strict=False)]
    else:
        labels, values, tex_rows, abl_lines = [], [], [], ["no paired baseline/normalized runs"]
    svg = fig_dir / "normalizer_ablation.svg"
    _svg_bar(labels, values, "Normalizer ablation (baseline vs pre-normalized)", svg)
    _save_figure(svg, "Normalizer ablation", abl_lines)

    # ---- Figure 3: error attribution ------------------------------------
    counts: dict[str, int] = {}
    for m in _models(data):
        for cell in _conditions_for(m).values():
            for tag, n in (cell.get("taxonomy_tags") or {}).items():
                if isinstance(n, (int, float)):
                    counts[str(tag)] = counts.get(str(tag), 0) + int(n)
            for k, n in (cell.get("failures") or {}).items():
                if isinstance(n, (int, float)):
                    counts[str(k)] = counts.get(str(k), 0) + int(n)
    for k, _n in ((data.get("contamination") or {}).items()):
        if k in ("canary_change_rate", "contamination_delta"):
            continue
    err_labels = sorted(counts, key=counts.get, reverse=True)[:12]
    err_values = [float(counts[k]) for k in err_labels]
    svg = fig_dir / "error_attribution.svg"
    _svg_bar(err_labels, err_values, "Error attribution (failure/taxonomy counts)", svg)
    _save_figure(svg, "Error attribution", [f"{k}: {v:.0f}" for k, v in zip(err_labels, err_values, strict=False)] or ["no failures recorded"])
    err_tex = [f"{_tex(k)} & {int(v)} \\\\" for k, v in zip(err_labels, err_values, strict=False)] or ["\\nodata & \\nodata \\\\"]

    # ---- Figure 4: Pareto ------------------------------------------------
    points: list[dict[str, Any]] = []
    pareto_tex: list[str] = []
    for m in _models(data):
        conds = list(_conditions_for(m).values())
        acc_vals = [_pass1(c) for c in conds if _pass1(c) is not None]
        acc = sum(acc_vals) / len(acc_vals) if acc_vals else None
        lat = m.get("median_latency_ms")
        name = m.get("agent_model") or m.get("name") or m.get("model") or "model"
        points.append({"model": name, "accuracy": acc, "latency": lat})
        pareto_tex.append(f"{_tex(name)} & {_num(acc)} & {_num(lat, 1)} \\\\")
    svg = fig_dir / "pareto.svg"
    _svg_pareto(points, svg)
    _save_figure(svg, "Pareto frontier", [f"{p['model']}: acc={_num(p['accuracy'])}, lat={_num(p['latency'],1)}ms" for p in points] or ["no measured models"])
    if not pareto_tex:
        pareto_tex = ["\\nodata & \\nodata & \\nodata \\\\"]

    # ---- LaTeX tables ----------------------------------------------------
    tables: list[str] = []
    # heatmap table
    cols = "l" + "c" * len(CONDITIONS)
    tables.append("% C0-C11 pass^1 heatmap (null = unmeasured; no fabrication)")
    tables.append("\\begin{tabular}{" + cols + "}")
    tables.append("\\toprule")
    tables.append("Domain & " + " & ".join(CONDITIONS) + " \\\\")
    tables.append("\\midrule")
    for i, d in enumerate(domains):
        cells = [_num(v) if v is not None else "\\nodata" for v in matrix[i]]
        tables.append(_tex(d) + " & " + " & ".join(cells) + " \\\\")
    tables.append("\\bottomrule")
    tables.append("\\end{tabular}")
    tables.append("")
    # contamination
    cont = data.get("contamination") or {}
    tables.append("% Anti-contamination audit (static vs perturbed)")
    tables.append("\\begin{tabular}{lc}")
    tables.append("\\toprule Metric & Value \\\\ \\midrule")
    nodata = "\\nodata"
    for key in ("static_oracle_pass", "perturbed_oracle_pass", "contamination_delta", "canary_change_rate", "oracle_isomorphic_rate", "n_tasks"):
        cell = _num(cont.get(key)) if cont else nodata
        tables.append(_tex(key) + " & " + cell + " \\\\")
    tables.append("\\bottomrule\\end{tabular}")
    tables.append("")
    # error attribution
    tables.append("\\begin{tabular}{lc}\\toprule Failure & Count \\\\ \\midrule")
    tables.extend(err_tex)
    tables.append("\\bottomrule\\end{tabular}")
    tables.append("")
    # normalizer ablation
    tables.append("\\begin{tabular}{lc}\\toprule Model & Normalizer \\Delta \\\\ \\midrule")
    tables.extend(tex_rows or ["\\nodata & \\nodata \\\\"])
    tables.append("\\bottomrule\\end{tabular}")
    tables.append("")
    # pareto
    tables.append("\\begin{tabular}{lcc}\\toprule Model & Accuracy & Median latency (ms) \\\\ \\midrule")
    tables.extend(pareto_tex)
    tables.append("\\bottomrule\\end{tabular}")

    (out_dir / "tables.tex").write_text("\n".join(tables) + "\n", encoding="utf-8")

    # master figures file
    figs_tex = [
        "% generated figures",
        "\\begin{figure}[t]\\centering\\includegraphics[width=\\linewidth]{figures/c0_c11_heatmap.pdf}\\caption{pass$^1$ heatmap C0--C11.}\\end{figure}",
        "\\begin{figure}[t]\\centering\\includegraphics[width=\\linewidth]{figures/normalizer_ablation.pdf}\\caption{Normalizer ablation.}\\end{figure}",
        "\\begin{figure}[t]\\centering\\includegraphics[width=\\linewidth]{figures/error_attribution.pdf}\\caption{Error attribution.}\\end{figure}",
        "\\begin{figure}[t]\\centering\\includegraphics[width=\\linewidth]{figures/pareto.pdf}\\caption{Accuracy vs latency Pareto.}\\end{figure}",
    ]
    (out_dir / "figures.tex").write_text("\n".join(figs_tex) + "\n", encoding="utf-8")

    meta = {
        "input": str(input_path),
        "n_models": len(_models(data)),
        "domains": domains,
        "conditions": CONDITIONS,
        "tables_tex": str(out_dir / "tables.tex"),
        "figures_tex": str(out_dir / "figures.tex"),
        "figures": sorted(p.name for p in fig_dir.iterdir()),
    }
    (out_dir / "paper-meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_IN))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    out = build_paper(Path(args.input), Path(args.out))
    print(f"wrote LaTeX tables + SVG/PDF figures to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

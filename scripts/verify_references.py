"""Verify arXiv identifiers in `paper/references.bib`.

This is a network-dependent maintainer check, not a CI gate. It queries the
arXiv export API and reports missing/invalid ids and title mismatches. Run it
before a release:

    uv run python scripts/verify_references.py
"""

from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIB = ROOT / "paper" / "references.bib"
ARXIV_API = "https://export.arxiv.org/api/query?id_list={ids}"
_EPRINT_RE = re.compile(r"eprint\s*=\s*\{([^}]+)\}", re.IGNORECASE)
_TITLE_RE = re.compile(r"title\s*=\s*\{([^}]+)\}", re.IGNORECASE | re.DOTALL)
_AUTHOR_RE = re.compile(r"author\s*=\s*\{([^}]+)\}", re.IGNORECASE | re.DOTALL)


def _entries(text: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for block in re.split(r"\n\s*@", text):
        if "eprint" not in block:
            continue
        eprint = _EPRINT_RE.search(block)
        title = _TITLE_RE.search(block)
        authors = _AUTHOR_RE.search(block)
        if eprint:
            entries.append(
                {
                    "eprint": eprint.group(1).strip(),
                    "title": re.sub(r"\s+", " ", title.group(1)).strip() if title else "",
                    "authors": re.sub(r"\s+", " ", authors.group(1)).strip() if authors else "",
                }
            )
    return entries


def _normalise(text: str) -> str:
    text = text.replace("\\tau", "tau").replace("τ", "tau").replace("$", "").replace("^", "")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _last_name(name: str) -> str:
    name = name.strip()
    if "," in name:
        return _normalise(name.split(",", 1)[0])
    return _normalise(name.split()[-1]) if name else ""


def _last_names(authors: str) -> list[str]:
    return [_last_name(part) for part in authors.split(" and ") if part.strip()]


def verify(bib_path: Path) -> dict[str, object]:
    text = bib_path.read_text(encoding="utf-8")
    entries = _entries(text)
    ids = [entry["eprint"] for entry in entries]
    if not ids:
        return {"status": "fail", "error": "no arXiv eprints found", "entries": []}
    try:
        with urlopen(ARXIV_API.format(ids=",".join(ids)), timeout=30) as response:
            payload = response.read()
    except (URLError, TimeoutError) as exc:
        return {"status": "network_error", "error": str(exc), "entries": entries}

    root = ET.fromstring(payload)
    namespace = {"atom": "http://www.w3.org/2005/Atom"}
    found: dict[str, tuple[str, list[str]]] = {}
    for entry in root.findall("atom:entry", namespace):
        entry_id = entry.findtext("atom:id", default="", namespaces=namespace)
        title = entry.findtext("atom:title", default="", namespaces=namespace)
        names = [
            author.findtext("atom:name", default="", namespaces=namespace)
            for author in entry.findall("atom:author", namespace)
        ]
        arxiv_id = entry_id.rsplit("/", 1)[-1].split("v")[0]
        found[arxiv_id] = (title.strip(), names)

    results: list[dict[str, object]] = []
    ok = True
    for entry in entries:
        arxiv_id = entry["eprint"].split("v")[0]
        resolved = found.get(arxiv_id)
        arxiv_title, arxiv_authors = resolved if resolved else ("", [])
        title_match = bool(resolved) and _normalise(entry["title"]) in _normalise(arxiv_title)
        bib_last_names = _last_names(entry.get("authors", ""))
        arxiv_last_names = {_last_name(name) for name in arxiv_authors}
        authors_match = (
            all(name in arxiv_last_names for name in bib_last_names)
            if bib_last_names
            else None
        )
        item_ok = (
            bool(resolved)
            and (not entry["title"] or title_match)
            and (authors_match is not False)
        )
        ok = ok and item_ok
        results.append(
            {
                "eprint": entry["eprint"],
                "resolved": bool(resolved),
                "title_match": title_match if entry["title"] else None,
                "authors_match": authors_match,
                "arxiv_title": arxiv_title,
                "ok": item_ok,
            }
        )
    return {"status": "ok" if ok else "fail", "entries": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bib", type=Path, default=DEFAULT_BIB)
    args = parser.parse_args(argv)
    result = verify(args.bib)
    print(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())

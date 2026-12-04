"""Deterministic, offline helpers shared by the v5.0.0 audit scripts.

Nothing in this module calls a model or the network. The four evidence scripts
(:mod:`scripts.preflight_gate`, :mod:`scripts.audit_train_leakage`,
:mod:`scripts.analyze_failures`, :mod:`scripts.freeze_evidence`) import these
helpers so hashing, normalisation and similarity use one implementation.

Design rules (mirrored in ``results/audits/`` reports):

* **No fabrication.** Every number is derived from files on disk; missing
  inputs are surfaced as ``{"status": "missing"}`` rather than filled in.
* **One text-normalisation path.** :func:`canonical_text` is the only function
  used for overlap checks; it folds Bengali digits, zero-width characters and
  conservative Banglish spelling variants before comparison.
* **Repo hashing convention.** :func:`sha256_file` returns ``"sha256:<hex>"``
  (matching ``banglatau.tasksets.sha256_file``); :func:`sha256_file_hex`
  returns the bare hex used by ``sha256sum``-style manifests.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

# Word tokens keep Bengali combining marks (``\w`` with ``re.UNICODE``).
WORD_RE = re.compile(r"(?u)\w+")
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Conservative Banglish spelling folds. They are applied only to the
# *similarity* view of a string, never to displayed or hashed raw data, so a
# leak finding cannot be introduced by normalisation alone without the
# un-normalised strings also being close. Longest digraphs first.
_FOLDS: tuple[tuple[str, str], ...] = (
    ("ph", "f"),
    ("bh", "b"),
    ("dh", "d"),
    ("gh", "g"),
    ("kh", "k"),
    ("th", "t"),
    ("ch", "c"),
    ("sh", "s"),
    ("ss", "s"),
    ("ck", "k"),
    ("aa", "a"),
    ("ee", "i"),
    ("ii", "i"),
    ("oo", "u"),
    ("uu", "u"),
    ("y", "i"),
)
_FOLD_RE = re.compile("|".join(re.escape(key) for key, _ in _FOLDS))
_FOLD_MAP = dict(_FOLDS)

# Result files must expose these keys to be treated as a real run artefact.
RESULT_REQUIRED_KEYS = ("run_id", "domain", "condition", "aggregate")
TRANSCRIPT_REQUIRED_KEYS = ("task_id", "reward", "failure_labels")

MAX_EDIT_PAIRS = 5_000_000  # hard safety cap for the O(n*m) block


# --------------------------------------------------------------------------- #
# Hashing
# --------------------------------------------------------------------------- #
def sha256_hex(data: bytes) -> str:
    """Return the bare hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    """Return the bare hex SHA-256 of ``text`` encoded as UTF-8."""
    return sha256_hex(text.encode("utf-8"))


def sha256_file_hex(path: Path) -> str:
    """Return the bare hex SHA-256 of a file's raw bytes."""
    return sha256_hex(Path(path).read_bytes())


def sha256_file(path: Path) -> str:
    """Return ``sha256:<hex>`` for ``path`` (repository hashing convention)."""
    return f"sha256:{sha256_file_hex(path)}"


def relpath(path: Path, *, root: Path = REPO_ROOT) -> str:
    """Return ``path`` relative to ``root`` when possible, else the absolute path.

    Audit scripts accept input directories that may live outside the checkout
    (for example a fixture under ``tmp_path`` in tests). This helper keeps
    reporting readable without raising ``ValueError`` for such paths.
    """
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(Path(root).resolve()))
    except ValueError:
        return str(resolved)


def file_digest_map(paths: Iterable[Path]) -> dict[str, str]:
    """Map ``str(path)`` -> ``sha256:<hex>`` for every existing path."""
    return {str(path): sha256_file(path) for path in paths if Path(path).is_file()}


# --------------------------------------------------------------------------- #
# Text normalisation and similarity
# --------------------------------------------------------------------------- #
def _fold_transliteration(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        return _FOLD_MAP[match.group(0)]

    return _FOLD_RE.sub(_replace, text)


def canonical_text(text: str, *, fold_transliteration: bool = True) -> str:
    """Return a comparison-only canonical form of ``text``.

    Steps: NFKC -> casefold -> drop zero-width characters -> Bengali digits to
    ASCII -> transliteration folds (optional) -> punctuation to spaces ->
    whitespace collapse.
    """
    normalised = unicodedata.normalize("NFKC", str(text)).casefold()
    normalised = normalised.translate(_ZERO_WIDTH).translate(_BENGALI_DIGITS)
    if fold_transliteration:
        normalised = _fold_transliteration(normalised)
    normalised = "".join(ch if (ch.isalnum() or ch.isspace()) else " " for ch in normalised)
    return re.sub(r"\s+", " ", normalised).strip()


def word_tokens(text: str) -> list[str]:
    """Return lower-cased word tokens from ``text``."""
    return [token.casefold() for token in WORD_RE.findall(text)]


def word_ngrams(text: str, n: int = 8) -> set[tuple[str, ...]]:
    """Return the set of word ``n``-grams of ``text``."""
    words = word_tokens(text)
    if n <= 0 or len(words) < n:
        return set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def char_ngrams(text: str, n: int = 13) -> set[str]:
    """Return the set of character ``n``-grams of canonical ``text``."""
    norm = canonical_text(text)
    if n <= 0 or len(norm) < n:
        return set()
    return {norm[i : i + n] for i in range(len(norm) - n + 1)}


def jaccard(a: set[Any], b: set[Any]) -> float:
    """Return the Jaccard similarity of two sets (0.0 when both are empty)."""
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def minhash_signature(
    shingles: Sequence[Any], *, num_perm: int = 64, seed: int = 0
) -> tuple[int, ...]:
    """Return a deterministic MinHash signature over ``shingles``."""
    rng = random.Random(seed)
    a = [rng.randrange(1, 2**31) for _ in range(num_perm)]
    b = [rng.randrange(0, 2**31) for _ in range(num_perm)]
    prime = (1 << 61) - 1
    signature = [prime] * num_perm
    for shingle in shingles:
        token = " ".join(shingle) if isinstance(shingle, tuple) else str(shingle)
        base = int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")
        for i in range(num_perm):
            signature[i] = min(signature[i], (a[i] * base + b[i]) % prime)
    return tuple(signature)


def minhash_similarity(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """Return the fraction of equal positions between two MinHash signatures."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(1 for x, y in zip(a, b, strict=True) if x == y) / len(a)


def edit_similarity(a: str, b: str) -> float:
    """Return a length-guarded normalised edit similarity of two canonical strings."""
    from difflib import SequenceMatcher

    if not a or not b:
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(longer) > max(1, len(shorter)) * 4:
        return 0.0
    return SequenceMatcher(None, shorter, longer, autojunk=False).ratio()


def may_compare_edit_similarity(n_pairs: int) -> bool:
    """Return whether *n_pairs* is within the edit-distance safety cap."""
    return n_pairs <= MAX_EDIT_PAIRS


# --------------------------------------------------------------------------- #
# JSON / JSONL loading
# --------------------------------------------------------------------------- #
def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Yield dict rows from a JSONL file, skipping blanks and malformed lines."""
    with Path(path).open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                yield {"_line": lineno, **row}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Return all dict rows from a JSONL file."""
    return list(iter_jsonl(path))


def load_json(path: Path) -> Any:
    """Load a JSON file, returning ``None`` when it is absent or invalid."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


# --------------------------------------------------------------------------- #
# Run artefacts
# --------------------------------------------------------------------------- #
def is_result_document(data: Any) -> bool:
    """Return True when ``data`` is a real run result (not a summary/leaderboard)."""
    if not isinstance(data, dict):
        return False
    if not all(key in data for key in RESULT_REQUIRED_KEYS):
        return False
    return isinstance(data.get("aggregate"), dict)


def discover_result_files(paths: Sequence[Path]) -> list[Path]:
    """Return every ``*.json`` result file under ``paths`` (sorted, deduped)."""
    found: dict[Path, None] = {}
    for entry in paths:
        entry = Path(entry)
        if entry.is_file():
            if entry.suffix == ".json":
                found[entry.resolve()] = None
            continue
        for path in sorted(entry.rglob("*.json")):
            if path.is_file() and ".transcripts." not in path.name:
                found[path.resolve()] = None
    results: list[Path] = []
    for path in sorted(found):
        if is_result_document(load_json(path)):
            results.append(path)
    return results


def transcripts_path_for(result_path: Path) -> Path:
    """Return the conventional companion transcript path for a result file."""
    return result_path.with_name(f"{result_path.stem}.transcripts.jsonl")


def load_transcripts(result_path: Path) -> list[dict[str, Any]] | None:
    """Load the transcript rows for a result file, or ``None`` when absent."""
    path = transcripts_path_for(result_path)
    if not path.is_file():
        return None
    rows = [
        row for row in load_jsonl(path) if all(key in row for key in TRANSCRIPT_REQUIRED_KEYS)
    ]
    return rows


# --------------------------------------------------------------------------- #
# Tasksets
# --------------------------------------------------------------------------- #
def taskset_manifest_path(version: str = "v5.0") -> Path:
    """Return the pinned manifest path for a taskset version."""
    return REPO_ROOT / "banglatau" / "tasksets" / version / "manifest.json"


def load_taskset_manifest(version: str = "v5.0") -> dict[str, Any]:
    """Load a taskset manifest, raising ``FileNotFoundError`` when missing."""
    path = taskset_manifest_path(version)
    data = load_json(path)
    if not isinstance(data, dict):
        raise FileNotFoundError(f"taskset manifest not found or invalid: {path}")
    return data


def taskset_task_files(version: str = "v5.0") -> list[Path]:
    """Return the task JSONL paths pinned by a taskset manifest that exist on disk."""
    manifest = load_taskset_manifest(version)
    files = manifest.get("files") or {}
    if not isinstance(files, dict):
        return []
    paths: list[Path] = []
    for key in files:
        if not key.endswith("tasks.jsonl"):
            continue
        path = REPO_ROOT / key
        if path.is_file():
            paths.append(path)
    return sorted(paths)


def load_eval_tasks(version: str = "v5.0") -> list[dict[str, Any]]:
    """Return every evaluation task dict for a pinned taskset version."""
    tasks: list[dict[str, Any]] = []
    for path in taskset_task_files(version):
        for row in iter_jsonl(path):
            row.pop("_line", None)
            row["_source_file"] = str(path.relative_to(REPO_ROOT))
            tasks.append(row)
    return tasks


def task_instruction(task: dict[str, Any]) -> str:
    """Return a task's user instruction, tolerating schema variants."""
    user = task.get("user")
    if isinstance(user, dict):
        instruction = user.get("instructions")
        if isinstance(instruction, str) and instruction.strip():
            return instruction.strip()
    for key in ("instructions", "instruction", "prompt"):
        value = task.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


# --------------------------------------------------------------------------- #
# Small formatting helpers
# --------------------------------------------------------------------------- #
def pct(value: float) -> str:
    """Format a 0..1 value as a percentage with one decimal."""
    return f"{100.0 * float(value):.1f}%"


def round4(value: float) -> float:
    """Round to four decimals (matching result-JSON conventions)."""
    return round(float(value), 4)


def write_json(path: Path, payload: Any) -> Path:
    """Write ``payload`` as pretty UTF-8 JSON, creating parents."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path

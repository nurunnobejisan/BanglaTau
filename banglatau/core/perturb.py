"""Deterministic anti-contamination perturbation for BanglaTau v4.5.

A benchmark that is public on GitHub/HuggingFace can be memorized.  Perturbation
rewrites the *presentation* of a task — names, phone numbers, BDT amounts,
districts, dates and reference ids — while leaving the canonical database and
oracle assertions untouched.  Tool arguments are resolved back to canonical
values by the runner, so the final database hash remains exactly the same.

This is stronger than simple text masking: a model that memorized ``TXN-1001``
must actually follow the user's new reference id to open the right case.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from banglatau.hashing import canonical_json
from banglatau.schema import Task

__all__ = [
    "PerturbationMap",
    "Perturbator",
    "canary_hash",
    "collect_candidates",
    "perturb_task",
]

DISTRICTS = (
    "Dhaka",
    "Chattogram",
    "Sylhet",
    "Khulna",
    "Rajshahi",
    "Barishal",
    "Rangpur",
    "Mymensingh",
    "Cumilla",
    "Noakhali",
    "Bogura",
    "Jashore",
    "Cox's Bazar",
    "Dinajpur",
    "Faridpur",
)

ALT_NAMES = (
    "Arif Chowdhury",
    "Sadia Islam",
    "Nayeem Ahmed",
    "Taslima Begum",
    "Rasel Mahmud",
    "Jannatul Ferdous",
    "Sabbir Hossain",
    "Mahmuda Khanam",
    "Fahim Reza",
    "Sharmin Akter",
    "Mizanur Haque",
    "Nadia Sultana",
    "Tariqul Islam",
    "Rumana Parvin",
    "Ashiqur Rahman",
    "Laila Noor",
)

PHONE_RE = re.compile(r"(?:\+?880|0)1[0-9]\d{8}")
ID_RE = re.compile(
    r"\b(?:TXN|ORD|BNK|TEL|GOV|CASE|TPD|RMA|BIL|FD|LN|CU|FC)[-_]?[A-Z0-9][A-Z0-9-]{2,}\b"
)
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
AMOUNT_RE = re.compile(r"(?<![\d.])(\d{3,7})(?![\d.])")
NAME_KEYS = {"name", "customer_name", "recipient_name", "sender_name", "merchant_name"}
AMOUNT_KEYS = {
    "amount",
    "balance",
    "fee",
    "price",
    "limit",
    "total",
    "subtotal",
    "deposit",
    "emi",
}


def _walk_strings(obj: Any, key: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        for k, value in obj.items():
            out.extend(_walk_strings(value, str(k)))
    elif isinstance(obj, list):
        for value in obj:
            out.extend(_walk_strings(value, key))
    elif isinstance(obj, str):
        out.append(obj)
    return out


def _walk_values(obj: Any, keys: set[str]) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        for k, value in obj.items():
            if k in keys and not isinstance(value, (dict, list)):
                out.append(value)
            out.extend(_walk_values(value, keys))
    elif isinstance(obj, list):
        for value in obj:
            out.extend(_walk_values(value, keys))
    return out


def _add(mapping: dict[str, str], key: str, value: str) -> None:
    if key and key not in mapping and key != value:
        mapping[key] = value


def _number_variants(value: int) -> list[str]:
    plain = str(value)
    comma = f"{value:,}"
    variants = [plain]
    if comma != plain:
        variants.append(comma)
    return variants


@dataclass
class PerturbationMap:
    """Bidirectional canonical → alias mapping for one perturbation seed."""

    seed: int
    forward: dict[str, str] = field(default_factory=dict)
    reverse: dict[str, str] = field(default_factory=dict)
    int_forward: dict[int, int] = field(default_factory=dict)
    int_reverse: dict[int, int] = field(default_factory=dict)
    _text_re: re.Pattern[str] | None = None
    _reverse_re: re.Pattern[str] | None = None

    def _compile(self) -> None:
        if self._text_re is not None:
            return
        keys = sorted(self.forward, key=len, reverse=True)
        if keys:
            self._text_re = re.compile(
                r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(k) for k in keys) + r")(?![A-Za-z0-9])"
            )
        else:
            self._text_re = re.compile(r"(?!x)x")
        rkeys = sorted(self.reverse, key=len, reverse=True)
        if rkeys:
            self._reverse_re = re.compile(
                r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(k) for k in rkeys) + r")(?![A-Za-z0-9])"
            )
        else:
            self._reverse_re = re.compile(r"(?!x)x")

    def alias_text(self, text: str) -> str:
        if not text:
            return text
        self._compile()
        assert self._text_re is not None
        return self._text_re.sub(lambda m: self.forward.get(m.group(0), m.group(0)), text)

    def resolve_text(self, text: str) -> str:
        if not text:
            return text
        self._compile()
        assert self._reverse_re is not None
        return self._reverse_re.sub(lambda m: self.reverse.get(m.group(0), m.group(0)), text)

    def resolve_value(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: self.resolve_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve_value(v) for v in value]
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in self.int_reverse:
            return self.int_reverse[value]
        if isinstance(value, str):
            if value in self.reverse:
                return self.reverse[value]
            return self.resolve_text(value)
        return value

    def fingerprint(self) -> str:
        payload = json.dumps(
            {
                "seed": self.seed,
                "forward": self.forward,
                "int_forward": {str(k): v for k, v in sorted(self.int_forward.items())},
            },
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Perturbator:
    """Build a deterministic perturbation map from a domain DB and its tasks."""

    def __init__(self, seed: int, db: dict[str, Any], tasks: list[Task]):
        if seed < 0:
            raise ValueError("perturb seed must be non-negative")
        self.seed = seed
        self.map = PerturbationMap(seed=seed)
        self._build(db, tasks)

    # ------------------------------------------------------------------ #
    # Candidate collection
    # ------------------------------------------------------------------ #
    def _build(self, db: dict[str, Any], tasks: list[Task]) -> None:
        names: set[str] = set()
        for value in _walk_values(db, NAME_KEYS):
            if isinstance(value, str) and value.strip():
                names.add(value.strip())
        for task in tasks:
            for value in task.user.known_info.values():
                if isinstance(value, str) and value.strip() and " " in value and len(value) < 40:
                    names.add(value.strip())

        phones: set[str] = set()
        ids: set[str] = set()
        dates: set[str] = set()
        districts: set[str] = set()
        amounts: set[int] = set()
        for text in _walk_strings(db) + [t.user.instructions for t in tasks]:
            phones.update(PHONE_RE.findall(text))
            ids.update(ID_RE.findall(text))
            dates.update(DATE_RE.findall(text))
            for district in DISTRICTS:
                if district in text:
                    districts.add(district)
            for raw in AMOUNT_RE.findall(text):
                try:
                    number = int(raw.replace(",", ""))
                except ValueError:
                    continue
                if 100 <= number <= 1_000_000:
                    amounts.add(number)
        for task in tasks:
            for action in task.expected_actions:
                for key, value in action.args.items():
                    if key in AMOUNT_KEYS and isinstance(value, int) and not isinstance(value, bool):
                        amounts.add(value)

        self._map_names(sorted(names))
        self._map_phones(sorted(phones))
        self._map_ids(sorted(ids))
        self._map_dates(sorted(dates))
        self._map_districts(sorted(districts))
        self._map_amounts(sorted(amounts))

    def _map_names(self, names: list[str]) -> None:
        used = set(names)
        candidates = [n for n in ALT_NAMES if n not in used]
        for index, name in enumerate(names):
            alias = candidates[index % len(candidates)]
            if alias in used:
                alias = f"{alias} {self.seed + index}"
            used.add(alias)
            _add(self.map.forward, name, alias)
            _add(self.map.reverse, alias, name)

    def _map_phones(self, phones: list[str]) -> None:
        used = set(phones)
        for index, phone in enumerate(phones):
            for attempt in range(1000):
                tail = f"{(self.seed * 7919 + index * 131 + attempt):08d}"[-8:]
                short = f"1{3 + ((index + self.seed) % 7)}"
                alias = f"+880{short}{tail}"
                if alias not in used:
                    break
            else:  # pragma: no cover - practically impossible
                raise RuntimeError("could not allocate a perturbed phone number")
            used.add(alias)
            _add(self.map.forward, phone, alias)
            _add(self.map.reverse, alias, phone)
            local = f"0{short}{tail}"
            if local not in used:
                used.add(local)
                _add(self.map.forward, local, alias)
                _add(self.map.reverse, alias, phone)
                _add(self.map.reverse, local, phone)

    def _map_ids(self, ids: list[str]) -> None:
        used = set(ids)
        for index, ident in enumerate(ids):
            match = re.match(r"^(?P<prefix>[A-Z]+)(?P<sep>[-_]?)(?P<num>[A-Z0-9-]+)$", ident)
            if not match:
                continue
            prefix = match.group("prefix")
            sep = match.group("sep")
            num = match.group("num")
            digits = re.sub(r"\D", "", num)
            if digits:
                width = len(digits)
                shifted = (int(digits) + 7000 + (self.seed % 1000) + index) % (10**width)
                alias = f"{prefix}{sep}{shifted:0{width}d}"
            else:
                alias = f"{prefix}{sep}{num}X"
            if alias in used:
                alias = f"{alias}-P{index}"
            used.add(alias)
            _add(self.map.forward, ident, alias)
            _add(self.map.reverse, alias, ident)

    def _map_dates(self, dates: list[str]) -> None:
        for index, date_text in enumerate(dates):
            try:
                value = datetime.strptime(date_text, "%Y-%m-%d")
            except ValueError:
                continue
            alias = (value + timedelta(days=7 + (self.seed + index) % 21)).strftime("%Y-%m-%d")
            _add(self.map.forward, date_text, alias)
            _add(self.map.reverse, alias, date_text)

    def _map_districts(self, districts: list[str]) -> None:
        for index, district in enumerate(districts):
            alias = DISTRICTS[(DISTRICTS.index(district) + 3 + self.seed + index) % len(DISTRICTS)]
            if alias == district:
                alias = DISTRICTS[(DISTRICTS.index(district) + 4) % len(DISTRICTS)]
            _add(self.map.forward, district, alias)
            _add(self.map.reverse, alias, district)

    def _map_amounts(self, amounts: list[int]) -> None:
        used = set(amounts)
        for index, amount in enumerate(amounts):
            alias = amount + 137 + ((self.seed * 31 + index * 53) % 500)
            while alias in used:
                alias += 1
            used.add(alias)
            self.map.int_forward[amount] = alias
            self.map.int_reverse[alias] = amount
            for variant in _number_variants(amount):
                alias_variant = f"{alias:,}" if "," in variant else str(alias)
                _add(self.map.forward, variant, alias_variant)
                _add(self.map.reverse, alias_variant, variant)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def fingerprint(self) -> str:
        return self.map.fingerprint()

    def alias_text(self, text: str) -> str:
        return self.map.alias_text(text)

    def resolve_args(self, args: dict[str, Any]) -> dict[str, Any]:
        resolved = self.map.resolve_value(args)
        assert isinstance(resolved, dict)
        return resolved

    def perturb_task(self, task: Task) -> Task:
        data = task.model_dump(mode="json")
        user = data["user"]
        user["instructions"] = self.alias_text(str(user.get("instructions", "")))
        user["persona"] = self.alias_text(str(user.get("persona", "")))
        user["known_info"] = {
            str(k): self.alias_text(str(v)) for k, v in (user.get("known_info") or {}).items()
        }
        data["notes"] = self.alias_text(str(data.get("notes", "")))
        outputs: list[str] = []
        for output in data.get("required_outputs") or []:
            alternatives = [self.alias_text(part) for part in str(output).split("||")]
            unique: list[str] = []
            for alt in [str(output).split("||")[0], *alternatives]:
                if alt and alt not in unique:
                    unique.append(alt)
            outputs.append("||".join(unique))
        data["required_outputs"] = outputs
        for session in data.get("sessions") or []:
            if session.get("instructions"):
                session["instructions"] = self.alias_text(str(session["instructions"]))
            if session.get("persona"):
                session["persona"] = self.alias_text(str(session["persona"]))
            if session.get("known_info"):
                session["known_info"] = {
                    str(k): self.alias_text(str(v))
                    for k, v in session["known_info"].items()
                }
        return Task.model_validate(data)


def collect_candidates(domain_db: dict[str, Any], tasks: list[Task]) -> dict[str, list[str]]:
    """Expose the perturbation surface for audits and notebooks."""
    names = sorted({str(v) for v in _walk_values(domain_db, NAME_KEYS) if isinstance(v, str)})
    phones = sorted(
        {p for text in _walk_strings(domain_db) + [t.user.instructions for t in tasks] for p in PHONE_RE.findall(text)}
    )
    ids = sorted(
        {i for text in _walk_strings(domain_db) + [t.user.instructions for t in tasks] for i in ID_RE.findall(text)}
    )
    return {"names": names, "phones": phones, "ids": ids}


def canary_hash(task: Task) -> str:
    """A stable hash of the task's exact strings, used by the contamination audit."""
    payload = {
        "id": task.id,
        "instructions": task.user.instructions,
        "persona": task.user.persona,
        "known_info": task.user.known_info,
        "required_outputs": task.required_outputs,
        "expected_actions": [a.model_dump() for a in task.expected_actions],
    }
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def perturb_task(task: Task, perturbator: Perturbator) -> Task:
    """Convenience wrapper used by the runner and tests."""
    return perturbator.perturb_task(task)

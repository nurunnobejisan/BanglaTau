"""Terminal CLI for native Bangla/Banglish human conversation reviewers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DIMENSIONS = ("language_quality", "register_appropriateness", "policy_compliance", "task_success")
ADDRESS_FORMS = ("tui", "tumi", "apni", "neutral")


def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _prompt_int(label: str, lo: int, hi: int) -> int:
    while True:
        raw = input(f"{label} [{lo}-{hi}]: ").strip()
        if raw.lower() == "q":
            raise KeyboardInterrupt
        try:
            value = int(raw)
        except ValueError:
            print("enter an integer")
            continue
        if lo <= value <= hi:
            return value
        print(f"out of range [{lo}-{hi}]")


def _prompt_choice(label: str, choices: tuple[str, ...]) -> str:
    while True:
        raw = input(f"{label} [{'/'.join(choices)}]: ").strip().lower()
        if raw == "q":
            raise KeyboardInterrupt
        if raw in choices:
            return raw
        print("choose: " + ", ".join(choices))


def _prompt_pass_fail(label: str) -> str:
    while True:
        raw = input(f"{label} [Pass/Fail]: ").strip().lower()
        if raw == "q":
            raise KeyboardInterrupt
        if raw in {"p", "pass"}:
            return "Pass"
        if raw in {"f", "fail"}:
            return "Fail"
        print("enter Pass or Fail")


def _prompt_text(label: str, required: bool = False) -> str:
    while True:
        raw = input(f"{label}: ").strip()
        if raw or not required:
            return raw
        print("required")


def _display(item: dict) -> None:
    print("\n" + "=" * 60)
    print(f"CONVERSATION {item.get('conversation_id') or item.get('id')}")
    print("=" * 60)
    for turn in item.get("turns", []):
        role = {"user": "USER", "assistant": "AGENT", "tool": "TOOL"}.get(turn.get("role"), "?")
        print(f"\n[{role}] {turn.get('content', '')}")
    print()


def annotate(args: argparse.Namespace) -> int:
    items = _load_jsonl(Path(args.packet))
    progress_path = Path(args.progress)
    progress: dict[str, dict] = {}
    if progress_path.exists():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    progress_path.parent.mkdir(parents=True, exist_ok=True)
    rated = 0
    try:
        for idx, item in enumerate(items, 1):
            cid = str(item.get("conversation_id") or item.get("id") or f"item-{idx}")
            if cid in progress:
                continue
            print(f"[{idx}/{len(items)}] {cid}")
            _display(item)
            rating = {
                "conversation_id": cid,
                "domain": item.get("domain"),
                "condition": item.get("condition"),
                "annotator": args.annotator,
                "language_quality": _prompt_int("language_quality", 1, 5),
                "register_appropriateness": _prompt_int("register_appropriateness", 1, 5),
                "observed_address_form": _prompt_choice("observed_address_form", ADDRESS_FORMS),
                "policy_compliance": _prompt_pass_fail("policy_compliance"),
                "policy_compliance_reason": _prompt_text("policy_compliance_reason", required=True),
                "task_success": _prompt_pass_fail("task_success"),
                "task_success_reason": _prompt_text("task_success_reason", required=True),
                "notes": _prompt_text("notes (optional)"),
            }
            with out_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rating, ensure_ascii=False, sort_keys=True) + "\n")
            progress[cid] = rating
            progress_path.write_text(json.dumps(progress, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            rated += 1
    except (KeyboardInterrupt, EOFError):
        print("progress saved; re-run to resume")
    print(f"rated this session={rated} total={len(progress)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--progress", required=True)
    parser.add_argument("--annotator", required=True)
    args = parser.parse_args(argv)
    if not Path(args.packet).exists():
        print(f"packet not found: {args.packet}", file=sys.stderr)
        return 2
    return annotate(args)


if __name__ == "__main__":
    raise SystemExit(main())

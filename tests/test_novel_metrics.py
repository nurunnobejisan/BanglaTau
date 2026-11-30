"""Phase 8 tests: action consistency, address violations, paired SFT batches."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
for path in (ROOT, SCRIPTS_TRAIN):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import sft_logic as sl  # noqa: E402
from banglatau.compare import (  # noqa: E402
    compare_results,
    export_summary_csv,
    render_compare_markdown,
)
from banglatau.metrics import (  # noqa: E402
    action_consistency,
    action_consistency_from_results,
    address_violation_breakdown,
    normalise_action_sequence,
)
from banglatau.schema import load_tasks  # noqa: E402


def _call(name: str, args: dict[str, object] | None = None) -> dict[str, object]:
    return {"name": name, "args": args or {}}


def test_normalise_action_sequence() -> None:
    a = normalise_action_sequence([_call("get_balance", {"phone": "০১০০০০০০৯০১"})])
    b = normalise_action_sequence([_call("get_balance", {"phone": "01000000901"})])
    assert a == b
    assert normalise_action_sequence(["get_balance"]) == (("get_balance", "{}"),)


def test_action_consistency_across_conditions() -> None:
    seq = [_call("verify_identity", {"nid": "9001"}), _call("send_money", {"amount": 500})]
    same = {c: [seq, seq] for c in ("C0", "C1", "C2", "C3")}
    result = action_consistency(same)
    assert result["action_consistency"] == 1.0
    assert result["tasks_consistent_share"] == 1.0
    different = dict(same)
    different["C3"] = [[_call("send_money", {"amount": 501})]]
    assert action_consistency(different)["action_consistency"] < 1.0


def _doc(
    condition: str, calls: list[dict[str, object]], *, violation: bool = False
) -> dict[str, object]:
    trial = {
        "reward": 0,
        "failure_labels": ["address_violation"] if violation else [],
        "detail": {"tool_calls": [c["name"] for c in calls], "tool_call_specs": calls},
    }
    return {
        "run_id": f"run-{condition}",
        "agent_model": "agent",
        "user_model": "user",
        "domain": "mfs",
        "condition_id": condition,
        "condition": condition.lower(),
        "aggregate": {"pass_hat": {"pass^1": 0.0}, "n_tasks": 1},
        "tasks": {"mfs-0001": [trial, dict(trial)]},
        "trials": 2,
        "simulator_compliance": 1.0,
    }


def test_action_consistency_from_results_and_address_rate(tmp_path: Path) -> None:
    seq = [_call("get_balance", {"phone": "01000000901"})]
    docs = [_doc(c, seq, violation=(c == "C1")) for c in ("C0", "C1", "C2", "C3")]
    summary = action_consistency_from_results(docs)
    assert summary["action_consistency"] == 1.0
    assert summary["n_tasks"] == 1 and summary["n_trials"] == 8

    breakdown = address_violation_breakdown(docs)
    assert breakdown["by_condition"]["C1"] == 1.0
    assert breakdown["by_condition"]["C0"] == 0.0
    expected_form = load_tasks("mfs")[0].user.address_form
    assert breakdown["by_address_form"][expected_form] > 0

    suite = tmp_path / "suite"
    suite.mkdir()
    for doc in docs:
        (suite / f"mfs_{doc['condition_id']}.json").write_text(
            json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
        )
    report = compare_results([suite], n_resamples=50, seed=1)
    overall = report["pairs"][0]["overall"]
    assert overall["action_consistency"]["action_consistency"] == 1.0
    assert {"delta", "ci_low", "ci_high"} <= set(overall["action_consistency"]["bootstrap_ci"])
    markdown = render_compare_markdown(report)
    assert "Action consistency" in markdown and "Address-form violation" in markdown

    csv_out = export_summary_csv([suite], out_csv=tmp_path / "summary.csv")
    with csv_out.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 4
    assert rows[0]["action_consistency"] == "1.0"
    assert rows[0]["address_violation_rate"] in {"0.0", "1.0"}


def test_paired_condition_grouping_is_flag_controlled() -> None:
    rows = [
        {"task_id": "mfs-5001", "condition": c, "cmi": {"cmi": 0}} for c in ("C2", "C0", "C3", "C1")
    ] + [{"task_id": "mfs-5002", "condition": "C0", "cmi": {"cmi": 0}}]
    unchanged = sl.group_paired_conditions(rows, enabled=False)
    assert unchanged == rows
    grouped = sl.group_paired_conditions(rows, enabled=True)
    assert [row["condition"] for row in grouped[:4]] == ["C0", "C1", "C2", "C3"]
    assert len(sl.make_batches(grouped, 4)) >= 1

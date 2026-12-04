"""Unit tests for MCP stdio server, metrics.stats (bootstrap CI + McNemar), and export-submission."""

from __future__ import annotations

import io
import json
from pathlib import Path

from banglatau.cli import main as cli_main
from banglatau.mcp_server import BanglaTauMCPServer, serve_stdio
from banglatau.metrics.stats import (
    ablation_mcnemar_report,
    bootstrap_ci,
    mcnemar_test,
    paired_bootstrap_diff_ci,
)
from banglatau.schema import load_tasks
from banglatau.webexport import export_submission, sign_bundle, verify_submission_bundle


def test_mcp_server_full_live_episode_and_cross_domain() -> None:
    srv = BanglaTauMCPServer()
    init = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init is not None
    assert init["result"]["serverInfo"]["name"] == "banglatau-mcp"

    tools_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools_resp is not None
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert {
        "banglatau_list_tasks",
        "banglatau_start_episode",
        "banglatau_call_tool",
        "banglatau_send_message",
        "banglatau_evaluate_episode",
        "banglatau_get_state_diff",
    } <= tool_names

    # Run mfs-0004 (mutating send_money) via MCP
    task = load_tasks("mfs")[3]
    start = srv.start_episode(domain="mfs", task_id=task.id, condition="C2", normalize_banglish=True)
    sid = start["session_id"]
    for act in task.expected_actions:
        res = srv.call_tool(session_id=sid, tool_name=act.tool, args=act.args)
        assert res["ok"] is True

    diff = srv.get_state_diff(session_id=sid)
    assert diff["initial_db_hash"] != diff["current_db_hash"]
    assert any(d["scope"] == "accounts" for d in diff["cumulative_diffs"])

    reply_text = "thik ache, apnar taka pathano hoye geche: " + " ".join(
        o.split("||")[0] for o in task.required_outputs
    )
    srv.send_message(session_id=sid, message=reply_text)
    ev = srv.evaluate_session(session_id=sid)
    assert ev["passed"] is True
    assert ev["db_match"] is True
    assert ev["final_db_hash"] == task.final_db_hash
    assert ev["taxonomy_tags"] == []

    # Cross-domain live episode via MCP
    cd_task = load_tasks("cross_domain")[0]
    cd_start = srv.start_episode(domain="cross_domain", task_id=cd_task.id, condition="C1")
    cd_sid = cd_start["session_id"]
    for act in cd_task.expected_actions:
        res = srv.call_tool(session_id=cd_sid, tool_name=act.tool, args=act.args)
        assert res["ok"] is True
    srv.send_message(
        session_id=cd_sid,
        message=" ".join(o.split("||")[0] for o in cd_task.required_outputs),
    )
    cd_ev = srv.evaluate_session(session_id=cd_sid)
    assert cd_ev["passed"] is True
    assert cd_ev["db_match"] is True


def test_mcp_serve_stdio_jsonl_and_lsp_framing() -> None:
    req1 = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
    req2 = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "banglatau_list_tasks", "arguments": {"domain": "mfs", "limit": 2}},
        }
    ) + "\n"
    stdin = io.StringIO(req1 + req2)
    stdout = io.StringIO()
    rc = serve_stdio(stdin=stdin, stdout=stdout)
    assert rc == 0
    lines = [json.loads(ln) for ln in stdout.getvalue().splitlines() if ln.strip()]
    assert len(lines) == 2
    assert lines[0]["result"] == {}
    payload = json.loads(lines[1]["result"]["content"][0]["text"])
    assert len(payload["tasks"]) == 2

    # Content-Length framing
    body = json.dumps({"jsonrpc": "2.0", "id": 9, "method": "shutdown"})
    lsp_in = io.StringIO(f"Content-Length: {len(body.encode('utf-8'))}\r\n\r\n{body}")
    lsp_out = io.StringIO()
    assert serve_stdio(stdin=lsp_in, stdout=lsp_out) == 0
    assert "Content-Length:" in lsp_out.getvalue()


def test_stats_bootstrap_ci_and_mcnemar() -> None:
    ci = bootstrap_ci([1.0, 1.0, 0.0, 1.0, 0.0, 1.0], n_resamples=1000, seed=42)
    assert 0.0 <= ci.ci_low <= ci.mean <= ci.ci_high <= 1.0
    assert ci.n == 6

    diff = paired_bootstrap_diff_ci([0, 0, 0, 1, 0, 0], [1, 1, 1, 1, 0, 1], n_resamples=1000, seed=0)
    assert diff.delta > 0.0
    assert diff.ci_low <= diff.delta <= diff.ci_high

    # Exact McNemar (b+c <= 25)
    exact_res = mcnemar_test([0] * 12 + [1] * 4, [1] * 10 + [0] * 2 + [1] * 4)
    assert exact_res.exact is True
    assert exact_res.n_treatment_only == 10
    assert exact_res.n_baseline_only == 0
    assert exact_res.p_value < 0.01
    assert exact_res.significant_05 is True

    # Asymptotic chi-squared McNemar (b+c > 25)
    asym_res = mcnemar_test([0] * 30 + [1] * 10, [1] * 28 + [0] * 2 + [1] * 10)
    assert asym_res.exact is False
    assert asym_res.significant_05 is True

    # Identical outcomes
    tie_res = mcnemar_test([1, 0, 1], [1, 0, 1])
    assert tie_res.p_value == 1.0
    assert tie_res.significant_05 is False


def test_ablation_mcnemar_report_and_export_submission(tmp_path: Path) -> None:
    base_doc = {
        "agent_model": "ollama_chat/qwen2.5:7b",
        "user_model": "ollama_chat/qwen2.5:7b",
        "domain": "mfs",
        "condition_id": "C2",
        "run_id": "run-base",
        "created_at": "2026-12-01T00:00:00+00:00",
        "normalize_banglish": False,
        "dry_run": False,
        "cost_usd": 0.0,
        "aggregate": {
            "n_tasks": 4,
            "n_trials": 1,
            "pass_hat": {"pass^1": 0.25},
            "mean_reward": 0.25,
            "failures": {"wrong_args": 3},
            "fidelity": {"n": 4, "script_match": 1.0, "address_form_match": 1.0, "numeral_consistency": 1.0},
        },
        "tasks": {
            "mfs-0001": [{"reward": 1, "detail": {"latency_ms": 120.0}}],
            "mfs-0002": [{"reward": 0, "detail": {"latency_ms": 150.0, "taxonomy_tags": ["ASR_MISPARSE"]}}],
            "mfs-0003": [{"reward": 0, "detail": {"latency_ms": 180.0}}],
            "mfs-0004": [{"reward": 0, "detail": {"latency_ms": 200.0}}],
        },
    }
    norm_doc = {
        **base_doc,
        "run_id": "run-norm",
        "normalize_banglish": True,
        "aggregate": {**base_doc["aggregate"], "pass_hat": {"pass^1": 1.0}, "mean_reward": 1.0, "failures": {}},
        "tasks": {
            "mfs-0001": [{"reward": 1, "detail": {"latency_ms": 110.0}}],
            "mfs-0002": [{"reward": 1, "detail": {"latency_ms": 130.0}}],
            "mfs-0003": [{"reward": 1, "detail": {"latency_ms": 140.0}}],
            "mfs-0004": [{"reward": 1, "detail": {"latency_ms": 160.0}}],
        },
    }
    rep = ablation_mcnemar_report([base_doc], [norm_doc], n_resamples=500, seed=0)
    assert rep["n_paired"] == 4
    assert rep["treatment_pass_rate"] == 1.0
    assert rep["baseline_pass_rate"] == 0.25

    res_dir = tmp_path / "results"
    res_dir.mkdir()
    (res_dir / "base.json").write_text(json.dumps(base_doc), encoding="utf-8")
    (res_dir / "norm.json").write_text(json.dumps(norm_doc), encoding="utf-8")

    out_bundle = tmp_path / "banglatau-data.json"
    written = export_submission(paths=[res_dir], out=out_bundle, signing_key="secret-test-key")
    assert written == out_bundle
    bundle = json.loads(written.read_text(encoding="utf-8"))
    assert verify_submission_bundle(bundle, signing_key="secret-test-key") is True
    assert bundle["models"][0]["model_size_b"] == 7.0
    assert "ollama_chat/qwen2.5:7b" in bundle["pre_normalize_ablations"]

    # Tamper check
    tampered = json.loads(json.dumps(bundle))
    tampered["models"][0]["model_size_b"] = 999.0
    assert verify_submission_bundle(tampered, signing_key="secret-test-key") is False

    # Sign without HMAC key (canonical SHA-256)
    canon_signed = sign_bundle({"hello": "world"}, signing_key="")
    assert verify_submission_bundle(canon_signed, signing_key="") is True

    # CLI test for export-submission & stats
    out_cli = tmp_path / "cli-data.json"
    assert cli_main(["export-submission", str(res_dir), "--out", str(out_cli)]) == 0
    assert out_cli.exists()
    assert cli_main(["stats", "--baseline", str(res_dir), "--normalized", str(res_dir), "--resamples", "200"]) == 0

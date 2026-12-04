"""Compile real evaluation results into signed v3.0 JSON bundles for the web UI.

Supports ``uv run banglatau export-submission`` (and ``export-web``) to emit
signed evaluation bundles from local Ollama runs (``qwen3.5:9b``,
``qwen2.5:7b``, ``gemma2:9b``, ``llama3.1:8b``) into
``web/public/data/banglatau-data.json``.

Missing / unrun cells are emitted as ``null`` — nothing is ever fabricated.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from banglatau import __version__
from banglatau.conditions import ALL_CONDITIONS
from banglatau.hashing import canonical_json
from banglatau.judges import TAXONOMY_TAGS
from banglatau.metrics.stats import ablation_mcnemar_report, bootstrap_ci
from banglatau.paths import repo_root, results_dir
from banglatau.schema import load_tasks
from banglatau.tasksets import load_manifest

__all__ = [
    "LOCAL_OLLAMA_MODELS",
    "collect_results",
    "collect_trajectories",
    "export_submission",
    "export_web",
    "sign_bundle",
    "verify_submission_bundle",
]

LOCAL_OLLAMA_MODELS: tuple[str, ...] = (
    "qwen3.5:9b",
    "qwen2.5:7b",
    "gemma2:9b",
    "llama3.1:8b",
    "mistral:7b",
)

_SKIP_NAMES = {"leaderboard.json", "summary.csv", "LEADERBOARD.md", "compare.json"}
_MAX_TRAJECTORIES = 100
_MAX_TURNS_IN_TRAJECTORY = 24
_MODEL_SIZE_RE = re.compile(r":(\d+(?:\.\d+)?)b\b", re.IGNORECASE)


def _model_short_name(model_id: str) -> str:
    return model_id.split("/", 1)[-1] if "/" in model_id else model_id


def _infer_model_size_b(model_id: str) -> float | None:
    m = _MODEL_SIZE_RE.search(model_id)
    if m:
        return float(m.group(1))
    return None


def _is_target_ollama_model(model_id: str, targets: tuple[str, ...]) -> bool:
    short = _model_short_name(model_id)
    return short in targets or model_id in targets


def _is_result_file(path: Path) -> bool:
    if path.name in _SKIP_NAMES or path.name.endswith(".transcripts.jsonl"):
        return False
    if path.suffix != ".json":
        return False
    if "invalid" in path.parts:
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("simulator_noncompliant") or data.get("dry_run"):
        return False
    return "aggregate" in data and "agent_model" in data


def collect_results(paths: list[Path]) -> list[dict[str, Any]]:
    """Load every valid non-dry-run result JSON under ``paths``."""
    results: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for base in paths:
        if base.is_file():
            candidates = [base]
        elif base.is_dir():
            candidates = sorted(base.rglob("*.json"))
        else:
            continue
        for path in candidates:
            resolved = path.resolve()
            if resolved in seen or not _is_result_file(path):
                continue
            seen.add(resolved)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                continue
            data["_source"] = str(path)
            results.append(data)
    return results


def _normalize_taxonomy_counts(raw_failures: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = dict.fromkeys(TAXONOMY_TAGS, 0)
    mapping = {
        "policy_violation": "POLICY_VIOLATION",
        "address_violation": "REGISTER_DRIFT",
        "wrong_language": "REGISTER_DRIFT",
        "partial_rollback_fail": "PARTIAL_ROLLBACK_FAIL",
        "asr_misparse": "ASR_MISPARSE",
        "prompt_injected": "PROMPT_INJECTED",
    }
    if not isinstance(raw_failures, dict):
        return counts
    for key, val in raw_failures.items():
        if not isinstance(val, (int, float)):
            continue
        if key in counts:
            counts[key] += int(val)
        elif key in mapping:
            counts[mapping[key]] += int(val)
    return counts


def collect_trajectories(
    paths: list[Path], limit: int = _MAX_TRAJECTORIES
) -> list[dict[str, Any]]:
    """Read per-episode transcripts (``*.transcripts.jsonl``) with state diffs & taxonomy tags."""
    out: list[dict[str, Any]] = []
    for base in paths:
        if base.is_dir():
            candidates = sorted(base.rglob("*.transcripts.jsonl"))
        elif base.is_file() and base.name.endswith(".transcripts.jsonl"):
            candidates = [base]
        else:
            continue
        for path in candidates:
            if "invalid" in path.parts:
                continue
            meta_path = Path(str(path).replace(".transcripts.jsonl", ".json"))
            meta: dict[str, Any] = {}
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                    meta = {}
            tasks_meta = meta.get("tasks") or {}
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                if len(out) >= limit:
                    return out
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                turns = obj.get("transcript") or []
                if not isinstance(turns, list):
                    turns = []
                clean_turns: list[dict[str, Any]] = []
                for turn in turns:
                    if not isinstance(turn, dict):
                        continue
                    clean_turns.append(
                        {
                            **turn,
                            "role": str(turn.get("role") or ""),
                            "content": str(turn.get("content") or ""),
                        }
                    )
                turns = clean_turns
                if len(turns) > _MAX_TURNS_IN_TRAJECTORY:
                    turns = [
                        *turns[:_MAX_TURNS_IN_TRAJECTORY],
                        {"role": "system", "content": f"… ({len(turns)} turns total, truncated)"},
                    ]
                task_id = str(obj.get("task_id") or "")
                try:
                    trial_idx = int(obj.get("trial") or 0)
                except (TypeError, ValueError):
                    trial_idx = 0
                trial_detail: dict[str, Any] = {}
                task_trials = tasks_meta.get(task_id)
                if isinstance(task_trials, list) and 0 <= trial_idx < len(task_trials):
                    trial_entry = task_trials[trial_idx]
                    if isinstance(trial_entry, dict):
                        trial_detail = dict(trial_entry.get("detail") or {})

                failure_labels = [
                    str(label) for label in (obj.get("failure_labels") or []) if label is not None
                ]
                tax_tags = [
                    str(tag) for tag in (trial_detail.get("taxonomy_tags") or []) if tag is not None
                ]
                if not tax_tags and failure_labels:
                    tax_map = _normalize_taxonomy_counts(dict.fromkeys(failure_labels, 1))
                    tax_tags = [k for k, v in tax_map.items() if v > 0]

                raw_tool_log = obj.get("tool_log") or []
                specs = trial_detail.get("tool_call_specs") or []
                enriched_tools: list[dict[str, Any]] = []
                for idx, entry in enumerate(raw_tool_log):
                    if not isinstance(entry, dict):
                        continue
                    spec = specs[idx] if idx < len(specs) and isinstance(specs[idx], dict) else {}
                    enriched_tools.append(
                        {
                            "name": entry.get("name"),
                            "args": entry.get("args"),
                            "result": entry.get("result"),
                            "error": entry.get("error"),
                            "before_hash": entry.get("before_hash") or spec.get("before_hash"),
                            "after_hash": entry.get("after_hash") or spec.get("after_hash"),
                            "actor": "agent",
                        }
                    )
                # v3.5 dual control: citizen-device calls ride on their own log.
                client_specs = trial_detail.get("client_tool_specs") or []
                raw_client_log = obj.get("client_tool_log") or []
                for idx, entry in enumerate(client_specs):
                    if isinstance(entry, dict):
                        raw_client = (
                            raw_client_log[idx]
                            if idx < len(raw_client_log) and isinstance(raw_client_log[idx], dict)
                            else {}
                        )
                        enriched_tools.append(
                            {
                                "name": entry.get("name"),
                                "args": raw_client.get("args") or entry.get("args"),
                                "result": raw_client.get("result"),
                                "error": entry.get("error") or raw_client.get("error"),
                                "before_hash": entry.get("before_hash") or raw_client.get("before_hash"),
                                "after_hash": entry.get("after_hash") or raw_client.get("after_hash"),
                                "actor": "user",
                            }
                        )

                out.append(
                    {
                        "source": meta.get("agent_model", path.stem),
                        "domain": meta.get("domain"),
                        "condition_id": meta.get("condition_id"),
                        "agent_model": meta.get("agent_model"),
                        "user_model": meta.get("user_model"),
                        "task_id": task_id,
                        "trial": trial_idx,
                        "reward": obj.get("reward"),
                        "failure_labels": failure_labels,
                        "taxonomy_tags": tax_tags,
                        "normalize_banglish": bool(
                            obj.get("normalize_banglish", meta.get("normalize_banglish", False))
                        ),
                        "final_db_hash": obj.get("final_db_hash") or trial_detail.get("final_db_hash"),
                        "latency_ms": trial_detail.get("latency_ms"),
                        "ttft_ms": trial_detail.get("ttft_ms"),
                        "tokens_per_sec": trial_detail.get("tokens_per_sec"),
                        "dual_control": bool(trial_detail.get("client_tool_specs")),
                        "audio_fixture": trial_detail.get("audio_fixture"),
                        "audio_backend": trial_detail.get("audio_backend"),
                        "audio_snr_db": trial_detail.get("audio_snr_db"),
                        "transcript": turns,
                        "tool_log": enriched_tools,
                    }
                )
    return out


def _median(values: list[float]) -> float | None:
    finite = [v for v in values if isinstance(v, (int, float)) and math.isfinite(float(v))]
    if not finite:
        return None
    s = sorted(float(v) for v in finite)
    mid = len(s) // 2
    if len(s) % 2 == 1:
        return round(s[mid], 2)
    return round((s[mid - 1] + s[mid]) / 2.0, 2)


def _atomic_write_text(path: Path, text: str) -> None:
    """Write a bundle atomically so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def sign_bundle(
    payload: dict[str, Any], *, signing_key: str | None = None
) -> dict[str, Any]:
    """Attach a deterministic cryptographic signature block to a submission bundle."""
    body = {k: v for k, v in payload.items() if k != "signature"}
    canon = canonical_json(body).encode("utf-8")
    digest = "sha256:" + hashlib.sha256(canon).hexdigest()
    key = signing_key if signing_key is not None else os.environ.get("BANGLATAU_SIGNING_KEY")
    sig: dict[str, Any] = {
        "schema_version": "3.0",
        "algorithm": "hmac-sha256" if key else "sha256-canonical",
        "bundle_sha256": digest,
        "signed_at": datetime.now(timezone.utc).isoformat(),
    }
    if key:
        sig["hmac_sha256"] = hmac.new(key.encode("utf-8"), canon, hashlib.sha256).hexdigest()
    return {**body, "signature": sig}


def verify_submission_bundle(
    bundle: dict[str, Any], *, signing_key: str | None = None
) -> bool:
    """Verify the canonical SHA-256 (and optional HMAC) signature of an exported bundle."""
    sig = bundle.get("signature")
    if not isinstance(sig, dict):
        return False
    body = {k: v for k, v in bundle.items() if k != "signature"}
    canon = canonical_json(body).encode("utf-8")
    expected_digest = "sha256:" + hashlib.sha256(canon).hexdigest()
    if sig.get("bundle_sha256") != expected_digest:
        return False
    if sig.get("algorithm") == "hmac-sha256":
        key = signing_key if signing_key is not None else os.environ.get("BANGLATAU_SIGNING_KEY")
        if not key:
            return False
        expected_hmac = hmac.new(key.encode("utf-8"), canon, hashlib.sha256).hexdigest()
        return hmac.compare_digest(str(sig.get("hmac_sha256") or ""), expected_hmac)
    return True




def _contamination_section(existing_path: Path, *, unsigned_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Preserve an audit-generated contamination section, else mark unavailable."""
    try:
        if existing_path.exists():
            data = json.loads(existing_path.read_text(encoding="utf-8"))
            cont = data.get("contamination")
            if isinstance(cont, dict):
                return cont
    except (OSError, json.JSONDecodeError):
        pass
    return {"available": False, "contamination_delta": None, "notes": "run scripts/audit_contamination.py"}


def _release_timeline() -> list[dict[str, Any]]:
    return [
        {"version": "v2.1", "date": "2026-10-27", "title": "BanglaTau-Reality"},
        {"version": "v3.0", "date": "2026-12-03", "title": "Cross-domain + C6-C8 + policy RAG/voice"},
        {"version": "v4.0", "date": "2026-12-04", "title": "BanglaTau-Live plugins"},
        {"version": "v4.5", "date": "2026-12-04", "title": "Persist + anti-contamination"},
        {"version": "v5.0", "date": "2026-12-04", "title": "BanglaTau-Live: C11 multi-session + init-domain + paper + Spaces"},
    ]


def _c11_summary() -> dict[str, Any]:
    try:
        tasks = load_tasks("multi_session")
    except Exception:
        tasks = []
    domains: dict[str, int] = {}
    for _task in tasks:
        # multi_session tasks reference the underlying C11 domain in notes/ids
        domains["multi_session"] = domains.get("multi_session", 0) + 1
    return {
        "name": "C11",
        "family": "multi_session",
        "n_tasks": len(tasks),
        "n_sessions_total": sum(len(t.sessions) for t in tasks),
        "advance_clock": True,
        "ticket_recall": True,
        "sla_escalation": True,
        "persona_consistency": True,
        "underlying_domains": ["mfs", "fcommerce", "bank", "telecom", "gov"],
    }

def export_submission(
    paths: list[Path] | None = None,
    out: Path | None = None,
    *,
    models_filter: tuple[str, ...] | None = LOCAL_OLLAMA_MODELS,
    include_all_models: bool = False,
    signing_key: str | None = None,
) -> Path:
    """Generate a signed v3.0 evaluation bundle in ``web/public/data/banglatau-data.json``."""
    bases = paths or [results_dir()]
    all_results = collect_results(bases)
    if not include_all_models and models_filter:
        filtered = [
            r
            for r in all_results
            if _is_target_ollama_model(str(r.get("agent_model") or ""), models_filter)
        ]
        # Keep non-empty filtered results; if none matched, keep empty list honestly
        results = filtered
    else:
        results = all_results

    trajectories = collect_trajectories(bases)

    models: dict[tuple[str, str], dict[str, Any]] = {}
    latencies_by_model: dict[tuple[str, str], list[float]] = {}
    ttfts_by_model: dict[tuple[str, str], list[float]] = {}
    tps_by_model: dict[tuple[str, str], list[float]] = {}
    task_rewards_by_model: dict[tuple[str, str], list[float]] = {}
    baseline_docs_by_model: dict[str, list[dict[str, Any]]] = {}
    normalized_docs_by_model: dict[str, list[dict[str, Any]]] = {}

    for res in results:
        agg_value = res.get("aggregate")
        agg: dict[str, Any] = agg_value if isinstance(agg_value, dict) else {}
        agent_model = str(res.get("agent_model") or "")
        user_model = str(res.get("user_model") or "")
        is_norm = bool(res.get("normalize_banglish", False))
        # Keep baseline and --pre-normalize runs cleanly distinguishable or paired
        key = (agent_model, user_model)
        entry = models.setdefault(
            key,
            {
                "model": agent_model,
                "short_name": _model_short_name(agent_model),
                "model_size_b": _infer_model_size_b(agent_model),
                "user_model": user_model,
                "scope": "local_ollama" if "ollama" in agent_model else "external",
                "conditions": {},
                "median_latency_ms": None,
                "bootstrap_ci_95": None,
            },
        )
        if is_norm:
            normalized_docs_by_model.setdefault(agent_model, []).append(res)
        else:
            baseline_docs_by_model.setdefault(agent_model, []).append(res)

        cell_latencies: list[float] = []
        cell_ttfts: list[float] = []
        cell_tps: list[float] = []
        cell_pass1_vals: list[float] = []
        cell_taxonomy: dict[str, int] = dict.fromkeys(TAXONOMY_TAGS, 0)
        for trials in (res.get("tasks") or {}).values():
            if not isinstance(trials, list) or not trials:
                continue
            rs = [int(t.get("reward", 0)) for t in trials if isinstance(t, dict)]
            if rs:
                val = sum(rs) / len(rs)
                cell_pass1_vals.append(val)
                task_rewards_by_model.setdefault(key, []).append(val)
            for t in trials:
                if not isinstance(t, dict):
                    continue
                det = t.get("detail") or {}
                lat = det.get("latency_ms")
                if isinstance(lat, (int, float)):
                    cell_latencies.append(float(lat))
                    latencies_by_model.setdefault(key, []).append(float(lat))
                ttft = det.get("ttft_ms")
                if isinstance(ttft, (int, float)):
                    cell_ttfts.append(float(ttft))
                    ttfts_by_model.setdefault(key, []).append(float(ttft))
                tps = det.get("tokens_per_sec")
                if isinstance(tps, (int, float)):
                    cell_tps.append(float(tps))
                    tps_by_model.setdefault(key, []).append(float(tps))
                for tag in det.get("taxonomy_tags") or []:
                    if tag in cell_taxonomy:
                        cell_taxonomy[tag] += 1

        if sum(cell_taxonomy.values()) == 0:
            cell_taxonomy = _normalize_taxonomy_counts(agg.get("failures") or {})

        fidelity_value = agg.get("fidelity")
        failures_value = agg.get("failures")
        cond = {
            "condition_id": res.get("condition_id"),
            "domain": res.get("domain"),
            "run_id": res.get("run_id"),
            "created_at": res.get("created_at"),
            "n_tasks": agg.get("n_tasks"),
            "n_trials": agg.get("n_trials"),
            "pass_hat": agg.get("pass_hat") if isinstance(agg.get("pass_hat"), dict) else {},
            "mean_reward": agg.get("mean_reward"),
            "bootstrap_ci_95": bootstrap_ci(cell_pass1_vals, n_resamples=2000, seed=0).as_dict()
            if cell_pass1_vals
            else None,
            "median_latency_ms": _median(cell_latencies),
            "median_ttft_ms": _median(cell_ttfts),
            "median_tokens_per_sec": _median(cell_tps),
            "failures": failures_value if isinstance(failures_value, dict) else {},
            "taxonomy_tags": cell_taxonomy,
            "fidelity": fidelity_value if isinstance(fidelity_value, dict) else {},
            "simulator_compliance": agg.get("simulator_compliance"),
            "mean_runtime_cmi": agg.get("mean_runtime_cmi"),
            "cost_usd": res.get("cost_usd"),
            "dry_run": res.get("dry_run"),
            "taskset_version": res.get("taskset_version"),
            "normalize_banglish": is_norm,
            "source": res.get("_source"),
        }
        slot = f"{res.get('condition_id')}:{res.get('domain')}"
        if is_norm:
            slot = f"{slot}:normalized"
        entry["conditions"][slot] = cond

    for key, entry in models.items():
        entry["median_latency_ms"] = _median(latencies_by_model.get(key, []))
        entry["median_ttft_ms"] = _median(ttfts_by_model.get(key, []))
        entry["median_tokens_per_sec"] = _median(tps_by_model.get(key, []))
        vals = task_rewards_by_model.get(key, [])
        if vals:
            entry["bootstrap_ci_95"] = bootstrap_ci(vals, n_resamples=2000, seed=0).as_dict()
    ablations: dict[str, Any] = {}
    for model_name in sorted(set(baseline_docs_by_model) & set(normalized_docs_by_model)):
        ablations[model_name] = ablation_mcnemar_report(
            baseline_docs_by_model[model_name],
            normalized_docs_by_model[model_name],
            n_resamples=2000,
            seed=0,
        )

    try:
        manifest = load_manifest("v4.0")
        taskset = {
            "version": manifest["version"],
            "total_tasks": manifest["total_tasks"],
            "per_domain_counts": manifest["per_domain_counts"],
        }
    except Exception:
        try:
            manifest = load_manifest("v3.0")
            taskset = {
                "version": manifest["version"],
                "total_tasks": manifest["total_tasks"],
                "per_domain_counts": manifest["per_domain_counts"],
            }
        except Exception:
            taskset = {"version": "v4.0", "total_tasks": 0, "per_domain_counts": {}}

    condition_legend = {cid: cond.label_en for cid, cond in ALL_CONDITIONS.items()}
    unsigned_payload: dict[str, Any] = {
        "banglatau_version": __version__,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "taskset": taskset,
        "target_ollama_models": list(models_filter or LOCAL_OLLAMA_MODELS),
        "condition_legend": condition_legend,
        "models": list(models.values()),
        "pre_normalize_ablations": ablations,
        "contamination": _contamination_section(repo_root() / "web" / "public" / "data" / "banglatau-data.json", unsigned_payload=taskset),
        "releases": _release_timeline(),
        "c11": _c11_summary(),
        "trajectories": trajectories,
        "notes": (
            "Signed BanglaTau v3.0 evaluation bundle generated from local results/*.json. "
            "Unmeasured cells remain null; nothing is fabricated."
        ),
    }
    signed = sign_bundle(unsigned_payload, signing_key=signing_key)

    dest = out or (repo_root() / "web" / "public" / "data" / "banglatau-data.json")
    _atomic_write_text(dest, json.dumps(signed, ensure_ascii=False, indent=2) + "\n")
    return dest


def export_web(
    paths: list[Path] | None = None,
    out: Path | None = None,
) -> Path:
    """Backward-compatible alias for exporting web JSON data."""
    target = out or (repo_root() / "web" / "public" / "data" / "banglatau-data.json")
    return export_submission(paths=paths, out=target, include_all_models=True)

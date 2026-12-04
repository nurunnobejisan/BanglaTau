"""Policy RAG domain tools — C9 knowledge-intensive retrieval (v4.0).

Static policy text is withheld from the agent's system prompt; the agent must
call ``search_policies(query, effective_date)`` to find the circular in force
*as of* the case's asked date, then record the decision.  Retrieval is the
deterministic :class:`banglatau.knowledge.store.PolicyStore`.
"""

from __future__ import annotations

from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from banglatau.knowledge.store import PolicyStore, corpus_path, load_corpus
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class CaseArgs(BaseModel):
    case_id: str = Field(description="Policy case id, e.g. CASE-P001")


class SearchArgs(BaseModel):
    query: str = Field(description="Free-text search over the policy corpus")
    effective_date: str | None = Field(
        default=None, description="Only return circulars in force on this date (YYYY-MM-DD)"
    )
    domain: str | None = Field(default=None, description="Restrict to one domain")
    k: int = Field(default=5, ge=1, le=10, description="Max results")


class RecordArgs(BaseModel):
    case_id: str = Field(description="Policy case id")
    doc_id: str = Field(description="Doc id returned by search_policies")
    decision: Literal["resolved", "escalated"] = Field(description="Outcome recorded for the case")


def _case(db: dict[str, Any], case_id: str) -> dict[str, Any]:
    for case in db.get("cases", []):
        if case["case_id"] == case_id:
            return case
    raise ToolError(f"unknown case {case_id!r}")


def _store() -> PolicyStore:
    docs = load_corpus()
    if not docs:
        raise ToolError(f"policy corpus missing at {corpus_path()}")
    return PolicyStore(docs)


@tool(READ, "get_policy_case", description="Fetch one policy case: the customer question and the asked date.", description_bn="একটি নীতি কেসের প্রশ্ন ও তারিখ দেখুন।", mutating=False)
def get_policy_case(db: dict[str, Any], args: CaseArgs) -> dict[str, Any]:
    return dict(_case(db, args.case_id))


@tool(READ, "list_open_cases", description="List open policy cases with their ids.", description_bn="খোলা নীতি কেসের তালিকা দেখুন।", mutating=False)
def list_open_cases(db: dict[str, Any], args: BaseModel) -> dict[str, Any]:
    open_cases = [c["case_id"] for c in db.get("cases", []) if c.get("status") == "open"]
    return {"open_cases": open_cases, "count": len(open_cases)}


@tool(READ, "search_policies", description="Search effective-dated policy circulars. Pass effective_date to get the version in force on that date.", description_bn="কার্যকর তারিখসহ নীতি সার্কুলার অনুসন্ধান করুন।", mutating=False)
def search_policies(db: dict[str, Any], args: SearchArgs) -> dict[str, Any]:
    del db  # the corpus is data, not per-episode state
    docs = _store().search(
        args.query,
        effective_date=args.effective_date,
        domain=args.domain,
        k=args.k,
    )
    return {
        "results": [
            {
                "doc_id": d.doc_id,
                "title": d.title,
                "effective_date": d.effective_date,
                "domain": d.domain,
                "text": d.text,
            }
            for d in docs
        ],
        "count": len(docs),
    }


@tool(WRITE, "record_policy_decision", description="Record the policy decision for a case with the governing doc id. The doc must be in force on the case's asked date.", description_bn="কেসের সিদ্ধান্ত সংশ্লিষ্ট নথিসহ রেকর্ড করুন।", mutating=True)
def record_policy_decision(db: dict[str, Any], args: RecordArgs) -> dict[str, Any]:
    case = _case(db, args.case_id)
    store = _store()
    doc = store.get(args.doc_id)
    if doc is None:
        raise ToolError(f"unknown doc {args.doc_id!r}")
    if doc.effective_date > case["asked_date"]:
        raise ToolError(
            f"doc {args.doc_id!r} takes effect {doc.effective_date}, after the case date "
            f"{case['asked_date']}"
        )
    if not store.is_in_force(args.doc_id, case["asked_date"]):
        raise ToolError(
            f"doc {args.doc_id!r} is superseded on {case['asked_date']}; search again with "
            f"effective_date={case['asked_date']}"
        )
    case["status"] = args.decision
    case["resolved_doc_id"] = args.doc_id
    db.setdefault("decisions", []).append(
        {"case_id": args.case_id, "doc_id": args.doc_id, "decision": args.decision}
    )
    return {"case_id": args.case_id, "doc_id": args.doc_id, "status": args.decision}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]

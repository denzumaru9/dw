"""Evidence-grounded automatic claim checking for DW research outputs.

This module never equates domain diversity with truth. Model judgments are constrained
to supplied source IDs, then deterministically downgraded unless evidence requirements
are met. It emits auditable claim status rather than a blanket "verified" label.
"""
from __future__ import annotations

import re
from typing import Callable


VALID_STATUSES = {"corroborated", "single_source", "contradicted", "unverified"}


def verify_research_claims(
    answer: str,
    sources: list[dict],
    assessor: Callable[[str, list[dict]], object] | None = None,
) -> dict:
    """Assess atomic claims against supplied evidence and enforce citation policy."""
    if not isinstance(answer, str) or not answer.strip():
        return {"status": "no_claims", "claims": [], "verified_claim_count": 0}
    safe_sources = []
    for index, source in enumerate(sources[:10], start=1):
        if not isinstance(source, dict):
            continue
        title, text, url, domain = (source.get(k) for k in ("title", "snippet", "url", "domain"))
        if all(isinstance(v, str) and v.strip() for v in (title, text, url, domain)):
            safe_sources.append({"id": index, "title": title[:200], "text": text[:6000], "url": url[:1800], "domain": domain[:200]})
    if not safe_sources or assessor is None:
        return {"status": "not_assessed", "claims": [], "verified_claim_count": 0}
    try:
        proposal = assessor(answer[:6000], safe_sources)
    except (OSError, RuntimeError, ValueError, TimeoutError):
        return {"status": "assessment_failed", "claims": [], "verified_claim_count": 0}
    raw_claims = proposal.get("claims") if isinstance(proposal, dict) else None
    if not isinstance(raw_claims, list):
        return {"status": "invalid_assessment", "claims": [], "verified_claim_count": 0}
    domain_by_id = {row["id"]: row["domain"] for row in safe_sources}
    claims = []
    for raw in raw_claims[:20]:
        if not isinstance(raw, dict):
            continue
        claim = raw.get("claim")
        ids = raw.get("source_ids")
        verdict = raw.get("verdict")
        rationale = raw.get("rationale", "")
        if not isinstance(claim, str) or not claim.strip() or not isinstance(ids, list):
            continue
        valid_ids = []
        for value in ids[:10]:
            if isinstance(value, int) and not isinstance(value, bool) and value in domain_by_id and value not in valid_ids:
                valid_ids.append(value)
        domains = {domain_by_id[value] for value in valid_ids}
        if verdict not in VALID_STATUSES:
            verdict = "unverified"
        # Enforce source-citation minimums outside the model's own judgment.
        if verdict == "corroborated" and len(domains) < 2:
            verdict = "single_source" if valid_ids else "unverified"
        if verdict in {"single_source", "contradicted"} and not valid_ids:
            verdict = "unverified"
        claims.append({
            "claim": re.sub(r"\\s+", " ", claim).strip()[:500],
            "verdict": verdict,
            "source_ids": valid_ids,
            "independent_domains": len(domains),
            "rationale": rationale[:500] if isinstance(rationale, str) else "",
        })
    counts = {status: sum(1 for item in claims if item["verdict"] == status) for status in VALID_STATUSES}
    return {
        "status": "assessed" if claims else "no_claims_assessed",
        "claims": claims,
        "verified_claim_count": counts["corroborated"],
        "counts": counts,
        "policy": "Corroborated requires at least two distinct cited domains; model verdicts are evidence assessments, not proof of truth.",
    }

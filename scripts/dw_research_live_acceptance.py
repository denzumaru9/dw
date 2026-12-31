#!/usr/bin/env python3
"""Live zero-write acceptance for DW public research gateway and source relevance."""
from __future__ import annotations

import json
import sys

from dw_engine.networking import NetworkingUnavailable, networking_status, search_public_information, read_public_source
from dw_engine.research_agent import InternalResearchAgent


TOPIC = "Python 3.14 documentation release notes"


def main() -> int:
    status = networking_status()
    if status.get("research_available") is not True or status.get("external_fallback") is not False:
        print(json.dumps({"status": "BLOCKED", "reason": "authenticated_research_gateway_not_configured"}, indent=2))
        return 2
    try:
        result = search_public_information(TOPIC, limit=5)
        rows = result.get("results", [])
        relevant = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            score = InternalResearchAgent._relevance(TOPIC, str(row.get("title", "")) + " " + str(row.get("snippet", "")))
            if score > 0:
                relevant.append({**row, "relevance_score": score})
        if not relevant:
            print(json.dumps({
                "status": "FAIL",
                "reason": "live_search_returned_no_topically_relevant_sources",
                "transport": result.get("source", "unknown"),
                "raw_result_count": len(rows) if isinstance(rows, list) else 0,
                "relevant_result_count": 0,
            }, ensure_ascii=False, indent=2))
            return 1
        source = relevant[0]
        page = read_public_source(source["url"])
        page_text = page.get("text", "")
        page_score = InternalResearchAgent._relevance(TOPIC, str(page.get("title", "")) + " " + str(page_text))
        report = {
            "status": "PASS" if isinstance(page_text, str) and len(page_text) >= 80 and page_score > 0 else "FAIL",
            "transport": result.get("source", "unknown"),
            "query": TOPIC,
            "raw_result_count": len(rows),
            "relevant_result_count": len(relevant),
            "selected_source": {
                "title": source.get("title", "")[:200],
                "url": source.get("url", "")[:1800],
                "domain": __import__("urllib.parse", fromlist=["urlparse"]).urlparse(source["url"]).hostname,
                "relevance_score": source["relevance_score"],
                "page_read": isinstance(page_text, str) and len(page_text) >= 80,
                "page_relevance_score": page_score,
                "page_chars": len(page_text) if isinstance(page_text, str) else 0,
            },
            "external_inference_used": False,
            "writes_performed": False,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "PASS" else 1
    except (NetworkingUnavailable, OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({
            "status": "FAIL",
            "reason": type(exc).__name__,
            "detail": str(exc)[:240],
            "external_inference_used": False,
            "writes_performed": False,
        }, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

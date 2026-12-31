"""DW-owned, bounded research orchestration over the authenticated public-search transport.

The Brain owns the plan, query sequencing, source deduplication, evidence scoring,
and research record. The gateway only returns public search result metadata/snippets.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re
from typing import Callable
from urllib.parse import urlparse


@dataclass(frozen=True)
class ResearchSource:
    title: str
    snippet: str
    url: str
    domain: str
    query: str
    score: int
    page_read: bool = False


class InternalResearchAgent:
    """Plan and coordinate multi-query research inside the DW runtime."""

    MAX_QUERIES = 3
    RESULTS_PER_QUERY = 5
    MAX_SOURCES = 10

    def __init__(self, search: Callable[..., dict], read: Callable[..., dict] | None = None, planner: Callable[[str], object] | None = None) -> None:
        if not callable(search):
            raise TypeError("Research search adapter must be callable.")
        if read is not None and not callable(read):
            raise TypeError("Research source reader must be callable.")
        if planner is not None and not callable(planner):
            raise TypeError("Research planner must be callable.")
        self._search = search
        self._read = read
        self._planner = planner

    @staticmethod
    def _clean_topic(topic: str) -> str:
        if not isinstance(topic, str):
            raise ValueError("Research topic must be text.")
        value = re.sub(r"\s+", " ", topic).strip()
        if not 3 <= len(value) <= 400:
            raise ValueError("Research topic must contain 3..400 characters.")
        return value

    @classmethod
    def plan(cls, topic: str) -> tuple[str, ...]:
        """Create bounded complementary queries; strategy stays inside Brain."""
        topic = cls._clean_topic(topic)
        candidates = (
            topic,
            f"{topic} official documentation primary sources",
            f"{topic} evidence limitations independent analysis",
        )
        planned: list[str] = []
        seen: set[str] = set()
        for candidate in candidates:
            query = re.sub(r"\s+", " ", candidate).strip()[:160]
            key = query.casefold()
            if key not in seen:
                seen.add(key)
                planned.append(query)
        return tuple(planned[:cls.MAX_QUERIES])

    def _build_plan(self, topic: str) -> tuple[str, ...]:
        """Prefer a structured plan from DW's local inference; fail back to bounded rules."""
        if self._planner is not None:
            try:
                proposal = self._planner(topic)
                raw_queries = proposal.get("queries") if isinstance(proposal, dict) else proposal
                if isinstance(raw_queries, list):
                    accepted = []
                    seen = set()
                    for item in raw_queries[:self.MAX_QUERIES]:
                        if not isinstance(item, str):
                            continue
                        query = re.sub(r"\s+", " ", item).strip()[:160]
                        if len(query) < 3 or query.casefold() in seen:
                            continue
                        seen.add(query.casefold())
                        accepted.append(query)
                    if accepted:
                        return tuple(accepted)
            except (OSError, RuntimeError, ValueError, TimeoutError):
                pass
        return self.plan(topic)

    @staticmethod
    def _topic_tokens(topic: str) -> set[str]:
        stop = {"the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "about", "latest", "new", "info", "information", "documentation", "docs", "cari", "tentang", "dari", "yang", "dan"}
        return {token.strip("._-").casefold() for token in re.findall(r"[\w.]+", topic, flags=re.UNICODE)
                if len(token.strip("._-")) >= 2 and token.strip("._-").casefold() not in stop}

    @classmethod
    def _relevance(cls, topic: str, text: str) -> int:
        tokens = cls._topic_tokens(topic)
        if not tokens:
            return 1
        haystack = {token.strip("._-").casefold() for token in re.findall(r"[\w.]+", text, flags=re.UNICODE)}
        matched = len(tokens & haystack)
        # Require at least one distinctive topic token; unrelated search-engine
        # pages are discarded before evidence enters the synthesis context.
        return matched if matched >= (2 if len(tokens) >= 3 else 1) else 0

    @staticmethod
    def _source(row: dict, query: str, topic: str) -> ResearchSource | None:
        title = row.get("title")
        snippet = row.get("snippet", row.get("extract"))
        url = row.get("url")
        if not all(isinstance(value, str) and value.strip() for value in (title, snippet, url)):
            return None
        try:
            parsed = urlparse(url)
            domain = (parsed.hostname or "").lower().rstrip(".")
            if parsed.scheme != "https" or not domain or parsed.username or parsed.password:
                return None
            if domain in {"localhost", "127.0.0.1", "::1"} or domain.endswith(".local"):
                return None
        except (TypeError, ValueError):
            return None
        title, snippet = title.strip()[:200], snippet.strip()[:1600]
        relevance = InternalResearchAgent._relevance(topic, title + " " + snippet)
        if relevance == 0:
            return None
        score = 1 + min(relevance, 3)
        if any(token in domain for token in ("gov", "edu", "docs", "developer")):
            score += 2
        if len(snippet) >= 240:
            score += 1
        return ResearchSource(title, snippet, url, domain, query, score)

    def run(self, topic: str) -> dict:
        topic = self._clean_topic(topic)
        plan = self._build_plan(topic)
        sources: dict[str, ResearchSource] = {}
        provider_names: set[str] = set()
        query_outcomes: list[dict] = []

        for query in plan:
            try:
                result = self._search(query=query, limit=self.RESULTS_PER_QUERY)
            except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
                query_outcomes.append({"query": query, "status": "gateway_error", "error_type": type(exc).__name__, "results": 0})
                continue
            if not isinstance(result, dict):
                query_outcomes.append({"query": query, "status": "invalid_response", "results": 0})
                continue
            provider = result.get("source")
            if isinstance(provider, str):
                provider_names.add(provider[:40])
            rows = result.get("results", [])
            accepted = 0
            if isinstance(rows, list):
                for row in rows[:self.RESULTS_PER_QUERY]:
                    if not isinstance(row, dict):
                        continue
                    source = self._source(row, query, topic)
                    if source is None:
                        continue
                    key = source.url.split("#", 1)[0]
                    previous = sources.get(key)
                    if previous is None or source.score > previous.score or len(source.snippet) > len(previous.snippet):
                        sources[key] = source
                    accepted += 1
            query_outcomes.append({"query": query, "status": "completed" if accepted else "no_relevant_results", "results": accepted})

        ranked = sorted(sources.values(), key=lambda item: (-item.score, item.domain, item.url))
        ranked = ranked[:self.MAX_SOURCES]
        if self._read is not None:
            enriched: list[ResearchSource] = []
            for source in ranked[:4]:
                try:
                    page = self._read(source.url)
                    page_text = page.get("text") if isinstance(page, dict) else None
                    page_title = page.get("title") if isinstance(page, dict) else None
                    final_url = page.get("url") if isinstance(page, dict) else None
                    if isinstance(page_text, str) and len(page_text.strip()) >= 80 and self._relevance(topic, str(page_title or "") + " " + page_text) > 0:
                        enriched.append(ResearchSource(
                            title=(page_title if isinstance(page_title, str) and page_title.strip() else source.title)[:200],
                            snippet=page_text.strip()[:10_000],
                            url=(final_url if isinstance(final_url, str) and final_url.startswith("https://") else source.url),
                            domain=source.domain,
                            query=source.query,
                            score=source.score + 2,
                            page_read=True,
                        ))
                    else:
                        enriched.append(source)
                except (OSError, RuntimeError, ValueError, TimeoutError):
                    enriched.append(source)
            ranked = enriched + ranked[4:]
        domains: dict[str, int] = defaultdict(int)
        for source in ranked:
            domains[source.domain] += 1

        # Corroboration is source diversity, not proof of factual correctness.
        evidence = []
        for source in ranked:
            independent_domains = len({item.domain for item in ranked if item.domain != source.domain})
            evidence.append({
                "title": source.title,
                "snippet": source.snippet,
                "url": source.url,
                "domain": source.domain,
                "query": source.query,
                "source_quality_score": source.score,
                "page_read": source.page_read,
                "independent_domains_in_research_set": independent_domains,
            })

        return {
            "agent": "dw_internal_research",
            "topic": topic,
            "plan": list(plan),
            "query_outcomes": query_outcomes,
            "provider_transport": sorted(provider_names),
            "sources": evidence,
            "source_count": len(evidence),
            "distinct_domain_count": len(domains),
            "verification_note": (
                "DW Core menyusun rencana dan membandingkan bukti lintas domain. Isi halaman yang berhasil dibaca ditandai page_read. "
                "Klaim harus dibedakan antara didukung beberapa sumber, didukung satu sumber, dan belum terverifikasi; sumber yang bertentangan harus diungkapkan."
            ),
            "research_status": "evidence_collected" if evidence else "no_evidence",
            "failed_query_count": sum(1 for item in query_outcomes if item.get("status") == "gateway_error"),
        }

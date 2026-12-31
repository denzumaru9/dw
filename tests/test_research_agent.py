import unittest

from dw_engine.research_agent import InternalResearchAgent


class InternalResearchAgentTests(unittest.TestCase):
    def test_plans_complementary_queries_and_searches_iteratively(self):
        calls = []

        def search(query, limit):
            calls.append((query, limit))
            return {
                "source": "bing_rss",
                "results": [
                    {
                        "title": "Python 3.14 official reference",
                        "snippet": "Python 3.14 runtime changes: a detailed source extract about the research topic and implementation.",
                        "url": "https://docs.example.org/reference",
                    },
                    {
                        "title": "Python 3.14 independent analysis",
                        "snippet": "Python 3.14 runtime changes: independent evidence and limitations analysis.",
                        "url": "https://research.example.net/analysis",
                    },
                ],
            }

        report = InternalResearchAgent(search).run("Python 3.14 runtime changes")

        self.assertEqual(len(calls), 3)
        self.assertTrue(all(limit == 5 for _, limit in calls))
        self.assertEqual(len(report["plan"]), 3)
        self.assertEqual(report["source_count"], 2)
        self.assertEqual(report["distinct_domain_count"], 2)
        self.assertEqual(report["research_status"], "evidence_collected")
        self.assertEqual(report["agent"], "dw_internal_research")

    def test_prefers_structured_internal_model_plan(self):
        calls = []

        def search(query, limit):
            calls.append(query)
            return {"source": "test", "results": []}

        def planner(topic):
            self.assertEqual(topic, "Research planning topic")
            return {"queries": ["primary source overview", "independent evidence review"]}

        report = InternalResearchAgent(search, planner=planner).run("Research planning topic")
        self.assertEqual(report["plan"], ["primary source overview", "independent evidence review"])
        self.assertEqual(calls, report["plan"])

    def test_invalid_model_plan_falls_back_to_internal_bounded_plan(self):
        report = InternalResearchAgent(
            lambda query, limit: {"results": []},
            planner=lambda _topic: {"queries": ["x", 123]},
        ).run("A valid research topic")
        self.assertEqual(len(report["plan"]), 3)
        self.assertEqual(report["plan"][0], "A valid research topic")

    def test_reads_top_sources_and_marks_page_evidence(self):
        read_urls = []

        def search(query, limit):
            return {
                "source": "bing_rss",
                "results": [
                    {"title": "Research source reading workflow — Source A", "snippet": "Research source reading workflow; short search snippet.", "url": "https://a.example.org/doc"},
                    {"title": "Research source reading workflow — Source B", "snippet": "Research source reading workflow; another short snippet.", "url": "https://b.example.net/doc"},
                ],
            }

        def read(url):
            read_urls.append(url)
            return {
                "url": url,
                "title": "Research source reading workflow full source",
                "text": "Research source reading workflow. Full source content " * 20,
            }

        report = InternalResearchAgent(search, read=read).run("Research source reading workflow")
        self.assertEqual(len(read_urls), 2)
        self.assertTrue(all(item["page_read"] for item in report["sources"]))
        self.assertIn("Full source content", report["sources"][0]["snippet"])

    def test_deduplicates_sources_across_queries(self):
        calls = 0

        def search(query, limit):
            nonlocal calls
            calls += 1
            return {
                "source": "duckduckgo_html",
                "results": [{
                    "title": "A sufficiently clear research topic — Same source",
                    "snippet": "A sufficiently clear research topic; same public source extract returned for every query.",
                    "url": "https://example.org/source",
                }],
            }

        report = InternalResearchAgent(search).run("A sufficiently clear research topic")
        self.assertEqual(calls, 3)
        self.assertEqual(report["source_count"], 1)

    def test_rejects_non_https_and_local_sources(self):
        def search(query, limit):
            return {
                "source": "test",
                "results": [
                    {"title": "HTTP", "snippet": "not secure", "url": "http://example.org"},
                    {"title": "Local", "snippet": "local", "url": "https://127.0.0.1/private"},
                    {"title": "A sufficiently clear research topic — Valid", "snippet": "A sufficiently clear research topic; a useful source extract.", "url": "https://example.org/public"},
                ],
            }

        report = InternalResearchAgent(search).run("A sufficiently clear research topic")
        self.assertEqual(report["source_count"], 1)
        self.assertEqual(report["sources"][0]["url"], "https://example.org/public")


    def test_rejects_unrelated_results_for_specific_research_topic(self):
        def search(query, limit):
            return {"source": "test", "results": [
                {"title": "Windows accessibility features", "snippet": "Accessibility tools for Windows users.", "url": "https://microsoft.example/accessibility"},
                {"title": "Python 3.14 documentation", "snippet": "Python 3.14 library reference and release notes.", "url": "https://docs.python.org/3.14/"},
            ]}
        report = InternalResearchAgent(search).run("Python 3.14 documentation")
        self.assertEqual(report["source_count"], 1)
        self.assertEqual(report["sources"][0]["url"], "https://docs.python.org/3.14/")

    def test_continues_query_plan_after_one_gateway_failure(self):
        calls = []

        def search(query, limit):
            calls.append(query)
            if len(calls) == 1:
                raise RuntimeError("gateway transient failure")
            return {"source": "test", "results": [{
                "title": "A sufficiently clear research topic source",
                "snippet": "Evidence for a sufficiently clear research topic.",
                "url": "https://evidence.example.org/page",
            }]}

        report = InternalResearchAgent(search).run("A sufficiently clear research topic")
        self.assertEqual(len(calls), 3)
        self.assertEqual(report["failed_query_count"], 1)
        self.assertEqual(report["source_count"], 1)
        self.assertEqual(report["query_outcomes"][0]["status"], "gateway_error")
    def test_rejects_invalid_topic(self):
        with self.assertRaises(ValueError):
            InternalResearchAgent(lambda **_: {}).run("x")


if __name__ == "__main__":
    unittest.main()

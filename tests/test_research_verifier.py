import unittest

from dw_engine.research_verifier import verify_research_claims


class ResearchVerifierTests(unittest.TestCase):
    def setUp(self):
        self.sources = [
            {"title": "Python docs", "snippet": "Python 3.14 supports feature X.", "url": "https://docs.python.org/3.14/", "domain": "docs.python.org"},
            {"title": "Python release notes", "snippet": "Python 3.14 includes feature X in the release.", "url": "https://python.example/release", "domain": "python.example"},
            {"title": "Third source", "snippet": "Unrelated material.", "url": "https://other.example/", "domain": "other.example"},
        ]

    def test_corroboration_requires_two_distinct_valid_domains(self):
        result = verify_research_claims(
            "Python 3.14 feature X.",
            self.sources,
            assessor=lambda *_: {"claims": [
                {"claim": "Feature X is in Python 3.14.", "source_ids": [1, 2], "verdict": "corroborated"},
            ]},
        )
        self.assertEqual(result["verified_claim_count"], 1)
        self.assertEqual(result["claims"][0]["verdict"], "corroborated")
        self.assertEqual(result["claims"][0]["independent_domains"], 2)

    def test_www_alias_and_scheme_variants_are_not_independent_hosts(self):
        sources = [
            {"title": "Source A", "snippet": "Supports claim.", "url": "https://www.example.org/a"},
            {"title": "Source B", "snippet": "Also supports claim.", "url": "http://example.org/b"},
            {"title": "Source C", "snippet": "Another alias.", "url": "https://EXAMPLE.ORG./c"},
        ]
        result = verify_research_claims(
            "Claim",
            sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim", "supporting_source_ids": [1, 2, 3],
                "verdict": "corroborated",
            }]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "single_source")
        self.assertEqual(result["claims"][0]["independent_domains"], 1)

    def test_unknown_verdict_and_malformed_assessment_fail_closed(self):
        sources = [
            {"title": "Source A", "snippet": "Some evidence.", "url": "https://alpha.example/a"},
        ]
        result = verify_research_claims(
            "Claim",
            sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim", "supporting_source_ids": [1],
                "verdict": "certainly_true",
            }]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "unverified")
        malformed = verify_research_claims("Claim", sources, assessor=lambda *_: {"claims": "not-a-list"})
        self.assertEqual(malformed["status"], "invalid_assessment")
        self.assertEqual(malformed["verified_claim_count"], 0)

    def test_model_cannot_corroborate_claim_with_single_domain(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [
                {"claim": "Claim", "source_ids": [1, 1], "verdict": "corroborated"},
            ]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "single_source")
        self.assertEqual(result["verified_claim_count"], 0)

    def test_caller_supplied_domain_cannot_forge_independent_sources(self):
        sources = [
            {"title": "A", "snippet": "Evidence A", "url": "https://www.example.com/a", "domain": "alpha.example"},
            {"title": "B", "snippet": "Evidence B", "url": "https://example.com/b", "domain": "beta.example"},
        ]
        result = verify_research_claims(
            "Claim",
            sources,
            assessor=lambda _answer, rows: {
                "claims": [{"claim": "Claim", "source_ids": [1, 2], "verdict": "corroborated"}]
            },
        )
        self.assertEqual(result["claims"][0]["independent_domains"], 1)
        self.assertEqual(result["claims"][0]["verdict"], "single_source")

    def test_invalid_citation_urls_are_excluded(self):
        sources = [
            {"title": "Bad scheme", "snippet": "Evidence", "url": "javascript:alert(1)", "domain": "one.example"},
            {"title": "Bad host", "snippet": "Evidence", "url": "https:///missing-host", "domain": "two.example"},
            {"title": "Valid", "snippet": "Evidence", "url": "https://valid.example/path", "domain": "valid.example"},
        ]
        captured = {}
        result = verify_research_claims(
            "Claim",
            sources,
            assessor=lambda _answer, rows: captured.update(rows=rows) or {"claims": []},
        )
        self.assertEqual(result["status"], "no_claims_assessed")
        self.assertEqual([row["id"] for row in captured["rows"]], [3])
        self.assertEqual(captured["rows"][0]["domain"], "valid.example")

    def test_invalid_source_ids_are_removed_and_claim_downgraded(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [
                {"claim": "Claim", "source_ids": [999], "verdict": "corroborated"},
            ]},
        )
        self.assertEqual(result["claims"][0]["source_ids"], [])
        self.assertEqual(result["claims"][0]["verdict"], "unverified")

    def test_claim_whitespace_is_normalized(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [
                {"claim": "  Feature   X\n is   available. ", "source_ids": [1], "verdict": "single_source"},
            ]},
        )
        self.assertEqual(result["claims"][0]["claim"], "Feature X is available.")

    def test_contradiction_label_requires_cited_evidence(self):
        result = verify_research_claims(
            "Claim", self.sources,
            assessor=lambda *_: {"claims": [
                {"claim": "Claim", "source_ids": [], "verdict": "contradicted"},
            ]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "unverified")

    def test_no_assessor_never_claims_verification(self):
        result = verify_research_claims("Claim", self.sources)
        self.assertEqual(result["status"], "not_assessed")
        self.assertEqual(result["verified_claim_count"], 0)

    def test_assessment_failure_fails_closed(self):
        def fail(*_):
            raise RuntimeError("model unavailable")
        result = verify_research_claims("Claim", self.sources, assessor=fail)
        self.assertEqual(result["status"], "assessment_failed")
        self.assertEqual(result["verified_claim_count"], 0)


    def test_contradiction_requires_explicit_supporting_and_opposing_sources(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim", "source_ids": [1], "verdict": "contradicted",
            }]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "single_source")
        self.assertEqual(result["claims"][0]["contradicting_source_ids"], [])

    def test_contradiction_requires_two_sided_evidence_from_distinct_hosts(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim",
                "supporting_source_ids": [1],
                "contradicting_source_ids": [2],
                "verdict": "contradicted",
                "rationale": "Sources report different outcomes.",
            }]},
        )
        claim = result["claims"][0]
        self.assertEqual(claim["verdict"], "contradicted")
        self.assertEqual(claim["supporting_source_ids"], [1])
        self.assertEqual(claim["contradicting_source_ids"], [2])
        self.assertEqual(claim["independent_domains"], 2)

    def test_same_source_cannot_support_and_contradict_same_claim(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim",
                "supporting_source_ids": [1],
                "contradicting_source_ids": [1],
                "verdict": "contradicted",
            }]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "single_source")
        self.assertEqual(result["claims"][0]["contradicting_source_ids"], [])

    def test_invalid_opposing_source_id_is_removed(self):
        result = verify_research_claims(
            "Claim",
            self.sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim",
                "supporting_source_ids": [1],
                "contradicting_source_ids": [999],
                "verdict": "contradicted",
            }]},
        )
        self.assertEqual(result["claims"][0]["verdict"], "single_source")
        self.assertEqual(result["claims"][0]["contradicting_source_ids"], [])


if __name__ == "__main__":
    unittest.main()

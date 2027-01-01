from scripts.benchmark_phase1c_retrieval import ranking_metrics


def test_ranking_metrics_cover_precision_recall_mrr_ndcg_and_false_positive_share():
    metrics = ranking_metrics(["wrong-a", "relevant", "wrong-b"], {"relevant"}, k=3)
    assert metrics["precision@3"] == 1 / 3
    assert metrics["recall@3"] == 1.0
    assert metrics["mrr"] == 0.5
    assert metrics["ndcg@3"] > 0.0
    assert round(metrics["irrelevant_share@3"], 6) == round(2 / 3, 6)


def test_ranking_metrics_return_zero_recall_when_no_relevant_candidate_is_ranked():
    metrics = ranking_metrics(["wrong-a", "wrong-b"], {"missing"}, k=2)
    assert metrics["precision@2"] == 0.0
    assert metrics["recall@2"] == 0.0
    assert metrics["mrr"] == 0.0
    assert metrics["ndcg@2"] == 0.0
    assert metrics["irrelevant_share@2"] == 1.0

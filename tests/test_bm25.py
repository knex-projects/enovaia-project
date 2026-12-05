import pytest

from enovaia.search.bm25 import BM25Index


def test_score_follows_bm25_with_k1_1_2_and_b_0_75() -> None:
    index = BM25Index([["luz"], ["agua", "agua"]])

    assert index.scores(["luz"]) == pytest.approx([0.80259, 0.0], abs=1e-5)


def test_rank_orders_documents_by_descending_score() -> None:
    index = BM25Index([["agua"], ["luz", "corte"], ["luz"]])

    assert index.rank(["luz", "corte"]) == [1, 2, 0]


def test_ties_keep_indexing_order() -> None:
    index = BM25Index([["agua"], ["luz"], ["gas"], ["luz"]])

    assert index.rank(["luz"]) == [1, 3, 0, 2]


def test_repeated_query_terms_count_each_time() -> None:
    index = BM25Index([["luz"], ["agua", "agua"]])

    assert index.scores(["luz", "luz"]) == pytest.approx([2 * 0.80259, 0.0], abs=1e-5)


def test_empty_index_ranks_nothing() -> None:
    assert BM25Index([]).rank(["luz"]) == []


def test_documents_without_terms_score_zero() -> None:
    assert BM25Index([[], []]).scores(["luz"]) == [0.0, 0.0]

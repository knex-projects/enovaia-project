import pytest

from enovaia.evaluation import CaseResult, summarize


def result(gold: set[str], predicted: set[str], abstained: bool = False) -> CaseResult:
    return CaseResult(
        case_id="1", gold=frozenset(gold), predicted=frozenset(predicted), abstained=abstained
    )


def test_f2_adds_up_hits_wrong_and_missed_of_all_cases_before_computing() -> None:
    metrics = summarize([result({"700", "800"}, {"700"}), result({"617"}, {"617", "900"})])

    assert metrics.f2 == pytest.approx(10 / 15)


def test_f2_by_pairs_counts_208_209_617_618_and_619_679_as_one_obf_each() -> None:
    metrics = summarize(
        [
            result({"208", "209"}, {"208"}),
            result({"617"}, {"618"}),
            result({"619", "700"}, {"679"}),
        ]
    )

    assert metrics.f2_pairs == pytest.approx(15 / 19)


def test_coverage_is_the_share_of_gold_found_and_precision_the_share_of_predicted_right() -> None:
    metrics = summarize(
        [result({"700", "800", "617"}, {"700", "617", "900"}), result({"692"}, set())]
    )

    assert metrics.coverage == pytest.approx(2 / 4)
    assert metrics.precision == pytest.approx(2 / 3)


def test_precision_is_undefined_when_nothing_was_predicted() -> None:
    assert summarize([result({"692"}, set(), abstained=True)]).precision is None


def test_exact_rate_is_the_share_of_cases_with_the_gold_set_and_nothing_else() -> None:
    metrics = summarize(
        [
            result({"208", "209"}, {"208", "209"}),
            result({"208", "209"}, {"208"}),
            result({"700"}, {"700", "800"}),
            result(set(), set(), abstained=True),
        ]
    )

    assert metrics.exact_rate == pytest.approx(2 / 4)


def test_corrections_per_case_add_wrong_and_missed_obfs() -> None:
    metrics = summarize(
        [
            result({"700", "800"}, {"700", "900"}),
            result({"617"}, {"617"}),
            result({"692"}, set()),
            result({"208"}, {"208"}),
        ]
    )

    assert metrics.corrections_per_case == pytest.approx(3 / 4)


def test_less_frequent_obfs_leave_out_692_208_209_and_687_and_count_gold_found() -> None:
    metrics = summarize(
        [
            result({"692", "208", "700"}, {"692", "208", "700"}),
            result({"617", "618", "687"}, {"617"}),
            result({"209"}, {"209", "800"}),
        ]
    )

    assert (metrics.less_frequent_gold, metrics.less_frequent_found) == (3, 2)


def test_abstentions_are_counted_and_the_case_scores_as_nothing_predicted() -> None:
    metrics = summarize(
        [
            result({"700"}, {"700"}),
            result({"617"}, set(), abstained=True),
            result(set(), set(), True),
        ]
    )

    assert metrics.cases == 3
    assert metrics.abstained == 2
    assert metrics.coverage == pytest.approx(1 / 2)

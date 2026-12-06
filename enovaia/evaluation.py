from collections.abc import Callable, Sequence
from dataclasses import dataclass
from random import Random
from statistics import quantiles

from enovaia.indication import PAIRS

BETA = 2
FREQUENT_OBFS = frozenset({"692", "208", "209", "687"})
INTERVAL_CUTS = 40


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    gold: frozenset[str]
    predicted: frozenset[str]
    abstained: bool = False


@dataclass(frozen=True)
class Metrics:
    cases: int
    f2: float
    f2_pairs: float
    coverage: float | None
    precision: float | None
    exact_rate: float | None
    corrections_per_case: float | None
    less_frequent_gold: int
    less_frequent_found: int
    abstained: int


@dataclass(frozen=True)
class _Counts:
    hits: int
    wrong: int
    missed: int


def f_beta(hits: int, wrong: int, missed: int, beta: float = BETA) -> float:
    weight = beta * beta
    denominator = (1 + weight) * hits + weight * missed + wrong
    return (1 + weight) * hits / denominator if denominator else 1.0


def collapse_pairs(obfs: frozenset[str]) -> frozenset[str]:
    collapsed = set(obfs)
    for pair in PAIRS:
        if collapsed & set(pair):
            collapsed -= set(pair)
            collapsed.add("+".join(pair))
    return frozenset(collapsed)


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _unchanged(obfs: frozenset[str]) -> frozenset[str]:
    return obfs


def _counts(
    results: Sequence[CaseResult],
    transform: Callable[[frozenset[str]], frozenset[str]] = _unchanged,
) -> _Counts:
    compared = [(transform(result.gold), transform(result.predicted)) for result in results]
    return _Counts(
        hits=sum(len(gold & predicted) for gold, predicted in compared),
        wrong=sum(len(predicted - gold) for gold, predicted in compared),
        missed=sum(len(gold - predicted) for gold, predicted in compared),
    )


def _f2(counts: _Counts) -> float:
    return f_beta(counts.hits, counts.wrong, counts.missed)


def _less_frequent(obfs: frozenset[str]) -> frozenset[str]:
    return obfs - FREQUENT_OBFS


def _f2_pairs(results: Sequence[CaseResult]) -> float:
    return _f2(_counts(results, collapse_pairs))


def summarize(results: Sequence[CaseResult]) -> Metrics:
    counts = _counts(results)
    less_frequent = _counts(results, _less_frequent)
    return Metrics(
        cases=len(results),
        f2=_f2(counts),
        f2_pairs=_f2_pairs(results),
        coverage=_ratio(counts.hits, counts.hits + counts.missed),
        precision=_ratio(counts.hits, counts.hits + counts.wrong),
        exact_rate=_ratio(sum(result.gold == result.predicted for result in results), len(results)),
        corrections_per_case=_ratio(counts.wrong + counts.missed, len(results)),
        less_frequent_gold=less_frequent.hits + less_frequent.missed,
        less_frequent_found=less_frequent.hits,
        abstained=sum(result.abstained for result in results),
    )


def _resampled(lawsuits: Sequence[Sequence[CaseResult]], generator: Random) -> list[CaseResult]:
    drawn = generator.choices(lawsuits, k=len(lawsuits))
    return [result for lawsuit in drawn for result in lawsuit]


def f2_pairs_interval(
    lawsuits: Sequence[Sequence[CaseResult]], resamples: int, seed: int
) -> tuple[float, float]:
    generator = Random(seed)
    values = [_f2_pairs(_resampled(lawsuits, generator)) for _ in range(resamples)]
    cut_points = quantiles(values, n=INTERVAL_CUTS, method="inclusive")
    return cut_points[0], cut_points[-1]

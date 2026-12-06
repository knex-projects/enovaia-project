import hashlib
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

import psycopg

from enovaia.data import Case, CatalogEntry, normalize_lawsuit
from enovaia.database import (
    Correction,
    NewSuggestion,
    SuggestionUnderReview,
    current_version_id,
    load_active_cases,
    load_obf_catalog,
    lock_suggestion_for_review,
    save_correction,
    save_review,
    save_suggestion,
)
from enovaia.generation.llm import LlmClient, cost_in_dollars
from enovaia.generation.prompt import build_instructions, build_user_input
from enovaia.indication import CheckedAnswer, check_answer
from enovaia.search.precedents import PrecedentSearch

MILLISECONDS_PER_SECOND = 1000


class Outcome(StrEnum):
    ACCEPTED = "accepted"
    CORRECTED = "corrected"


@dataclass(frozen=True)
class BaseSnapshot:
    version_id: int
    catalog: Mapping[str, CatalogEntry]
    search: PrecedentSearch
    instructions: str
    prompt_hash: str


@dataclass(frozen=True)
class Review:
    suggestion_id: int
    obfs: frozenset[str]
    reviewer: str
    lawsuit: str | None = None
    supersedes_case_id: int | None = None


class SuggestionNotFoundError(LookupError):
    pass


class SuggestionAlreadyReviewedError(ValueError):
    pass


@dataclass(frozen=True)
class Suggested:
    suggestion_id: int
    answer: CheckedAnswer
    base_version_id: int
    model: str


def _load_snapshot(connection: psycopg.Connection, version_id: int) -> BaseSnapshot:
    catalog = load_obf_catalog(connection)
    instructions = build_instructions(catalog)
    return BaseSnapshot(
        version_id=version_id,
        catalog=catalog,
        search=PrecedentSearch(load_active_cases(connection), catalog),
        instructions=instructions,
        prompt_hash=hashlib.sha256(instructions.encode()).hexdigest(),
    )


class ActiveBase:
    def __init__(self) -> None:
        self._snapshot: BaseSnapshot | None = None

    def snapshot(self, connection: psycopg.Connection) -> BaseSnapshot:
        version_id = current_version_id(connection)
        snapshot = self._snapshot
        if snapshot is None or snapshot.version_id != version_id:
            snapshot = _load_snapshot(connection, version_id)
            self._snapshot = snapshot
        return snapshot


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * MILLISECONDS_PER_SECOND)


def suggest(
    connection: psycopg.Connection,
    active_base: ActiveBase,
    llm: LlmClient,
    ruling: str,
    lawsuit: str | None,
) -> Suggested:
    started = time.perf_counter()
    base = active_base.snapshot(connection)
    normalized_lawsuit = normalize_lawsuit(lawsuit or "")
    precedents = base.search.select_slotted_precedents(ruling, normalized_lawsuit)
    cases = [precedent.case for precedent in precedents]
    model_answer, usage = llm.generate(
        base.instructions, build_user_input(ruling, cases, base.catalog)
    )
    answer = check_answer(model_answer, ruling, cases, base.catalog)
    suggestion_id = save_suggestion(
        connection,
        NewSuggestion(
            ruling=ruling,
            lawsuit=normalized_lawsuit or None,
            base_version_id=base.version_id,
            model=llm.model,
            prompt_hash=base.prompt_hash,
            precedents=precedents,
            answer=answer,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=cost_in_dollars(replace(usage, model=llm.model)),
            latency_ms=_elapsed_ms(started),
        ),
    )
    return Suggested(suggestion_id, answer, base.version_id, llm.model)


def _reviewable(
    suggestion: SuggestionUnderReview | None, suggestion_id: int
) -> SuggestionUnderReview:
    if suggestion is None:
        raise SuggestionNotFoundError(f"suggestion {suggestion_id} does not exist")
    if suggestion.outcome is not None:
        raise SuggestionAlreadyReviewedError(
            f"suggestion {suggestion_id} was already reviewed: {suggestion.outcome}"
        )
    return suggestion


def _correction(review: Review, suggestion: SuggestionUnderReview) -> Correction:
    return Correction(
        lawsuit=suggestion.lawsuit or review.lawsuit or "",
        decision_type=None,
        ruling=suggestion.ruling,
        obfs=review.obfs,
        author=review.reviewer,
        supersedes_case_id=review.supersedes_case_id,
        suggestion_id=review.suggestion_id,
    )


def review_suggestion(connection: psycopg.Connection, review: Review) -> Case | None:
    with connection.transaction():
        locked = lock_suggestion_for_review(connection, review.suggestion_id)
        suggestion = _reviewable(locked, review.suggestion_id)
        if review.obfs == suggestion.indicated_obfs:
            save_review(connection, review.suggestion_id, Outcome.ACCEPTED.value, review.reviewer)
            return None
        case = save_correction(connection, _correction(review, suggestion))
        save_review(connection, review.suggestion_id, Outcome.CORRECTED.value, review.reviewer)
    return case

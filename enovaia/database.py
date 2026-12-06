from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import psycopg

from enovaia.data import Case, CatalogEntry, normalize_lawsuit
from enovaia.indication import CheckedAnswer
from enovaia.ruling_hash import ruling_hash
from enovaia.search.precedents import Precedent

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@dataclass(frozen=True)
class Correction:
    lawsuit: str
    decision_type: str | None
    ruling: str
    obfs: frozenset[str]
    author: str
    supersedes_case_id: int | None = None
    suggestion_id: int | None = None


@dataclass(frozen=True)
class NewSuggestion:
    ruling: str
    lawsuit: str | None
    base_version_id: int
    model: str
    prompt_hash: str
    precedents: Sequence[Precedent]
    answer: CheckedAnswer
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    latency_ms: int


class MissingLawsuitError(ValueError):
    pass


class BlockedLawsuitError(ValueError):
    pass


class UnknownObfError(ValueError):
    pass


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


class NothingToRevertError(LookupError):
    pass


class RulingConflictError(ValueError):
    def __init__(self, cases: list[Case]) -> None:
        case_ids = [case.case_id for case in cases]
        super().__init__(f"the confirmation must name one of these conflicting cases: {case_ids}")
        self.cases = cases


INSERT_OBF = "INSERT INTO obf (code, description, guidance) VALUES (%s, %s, %s)"
INSERT_OBF_RELATION = "INSERT INTO obf_relation (code_a, code_b, kind) VALUES (%s, %s, %s)"
INSERT_CASE = """
    INSERT INTO cases (
        external_id,
        lawsuit,
        decision_type,
        ruling,
        ruling_hash,
        source,
        author,
        supersedes_case_id,
        suggestion_id
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING id
"""
INSERT_CASE_OBF = "INSERT INTO case_obf (case_id, obf_code) VALUES (%s, %s)"
INSERT_VERSION = "INSERT INTO base_version (reason, author) VALUES (%s, %s) RETURNING id"
INSERT_CHANGE = "INSERT INTO base_change (version_id, case_id, action) VALUES (%s, %s, %s)"
SELECT_VERSION_TO_REVERT = """
    SELECT max(id)
    FROM base_version
    WHERE reason NOT IN ('seed', 'revert')
        AND NOT EXISTS (
            SELECT 1
            FROM base_version AS reverting
            WHERE reverting.reverts_version_id = base_version.id
        )
"""
INSERT_REVERT_VERSION = """
    INSERT INTO base_version (reason, author, reverts_version_id)
    VALUES ('revert', %s, %s)
    RETURNING id
"""
INSERT_INVERSE_CHANGES = """
    INSERT INTO base_change (version_id, case_id, action)
    SELECT %s, case_id, CASE action WHEN 'add' THEN 'remove' ELSE 'add' END
    FROM base_change
    WHERE version_id = %s
"""
INSERT_BLOCKED_LAWSUIT = "INSERT INTO blocked_lawsuit (lawsuit) VALUES (%s)"
SELECT_BLOCKED_LAWSUIT = "SELECT lawsuit FROM blocked_lawsuit WHERE lawsuit = %s"
SELECT_OBF_CODES = "SELECT code FROM obf"
SELECT_OBF_CATALOG = "SELECT code, description, guidance FROM obf ORDER BY position"
SELECT_CURRENT_VERSION = "SELECT max(id) FROM base_version"
SELECT_SUGGESTION_TO_REVIEW = """
    SELECT ruling, lawsuit, outcome FROM suggestion WHERE id = %s FOR UPDATE
"""
SELECT_INDICATED_OBFS = """
    SELECT obf_code FROM suggestion_obf WHERE suggestion_id = %s AND kind = 'indicated'
"""
UPDATE_SUGGESTION_REVIEW = """
    UPDATE suggestion
    SET outcome = %s, reviewer = %s, reviewed_at = CURRENT_TIMESTAMP
    WHERE id = %s
"""
INSERT_SUGGESTION = """
    INSERT INTO suggestion (
        ruling,
        lawsuit,
        base_version_id,
        model,
        prompt_hash,
        abstained,
        abstention_reason,
        input_tokens,
        output_tokens,
        cost_usd,
        latency_ms
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING id
"""
INSERT_SUGGESTION_PRECEDENT = """
    INSERT INTO suggestion_precedent (suggestion_id, case_id, rank, slot)
    VALUES (%s, %s, %s, %s)
"""
INSERT_SUGGESTION_OBF = """
    INSERT INTO suggestion_obf (
        suggestion_id,
        obf_code,
        kind,
        justification,
        excerpt,
        votes,
        band,
        declared_confidence
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""
SELECT_ACTIVE_CASE_ROWS = """
    SELECT
        active_cases.id,
        active_cases.lawsuit,
        active_cases.decision_type,
        active_cases.ruling,
        case_obf.obf_code
    FROM active_cases
    LEFT JOIN case_obf ON case_obf.case_id = active_cases.id
"""
ORDER_BY_CASE = "ORDER BY active_cases.id, case_obf.obf_code"
SELECT_ACTIVE_CASES = f"{SELECT_ACTIVE_CASE_ROWS} {ORDER_BY_CASE}"
SELECT_ACTIVE_CASES_BY_HASH = (
    f"{SELECT_ACTIVE_CASE_ROWS} WHERE active_cases.ruling_hash = %s {ORDER_BY_CASE}"
)


def create_schema(connection: psycopg.Connection) -> None:
    connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


def _insert_many(connection: psycopg.Connection, query: str, rows: Sequence[tuple]) -> None:
    with connection.cursor() as cursor:
        cursor.executemany(query, rows)


def save_catalog(
    connection: psycopg.Connection,
    catalog: Mapping[str, CatalogEntry],
    pairs: Iterable[tuple[str, str]],
    exclusions: Iterable[tuple[str, str]],
) -> None:
    obfs = [(entry.code, entry.description, entry.guidance) for entry in catalog.values()]
    _insert_many(connection, INSERT_OBF, obfs)
    relations = [(*pair, "pair") for pair in pairs] + [
        (*exclusion, "exclusive") for exclusion in exclusions
    ]
    _insert_many(connection, INSERT_OBF_RELATION, relations)


def load_obf_catalog(connection: psycopg.Connection) -> dict[str, CatalogEntry]:
    rows = connection.execute(SELECT_OBF_CATALOG).fetchall()
    return {code: CatalogEntry(code, description, guidance) for code, description, guidance in rows}


def _insert_case(
    connection: psycopg.Connection,
    case: Case,
    source: str,
    author: str,
    external_id: str | None = None,
    supersedes_case_id: int | None = None,
    suggestion_id: int | None = None,
) -> int:
    row = connection.execute(
        INSERT_CASE,
        (
            external_id,
            case.lawsuit,
            case.decision_type,
            case.ruling,
            ruling_hash(case.ruling),
            source,
            author,
            supersedes_case_id,
            suggestion_id,
        ),
    ).fetchone()
    return row[0]


def _insert_case_obfs(
    connection: psycopg.Connection, case_ids: Sequence[int], cases: Sequence[Case]
) -> None:
    case_obfs = [
        (case_id, code)
        for case_id, case in zip(case_ids, cases, strict=True)
        for code in sorted(case.obfs)
    ]
    _insert_many(connection, INSERT_CASE_OBF, case_obfs)


def save_cases(
    connection: psycopg.Connection, cases: Sequence[Case], source: str, author: str
) -> list[int]:
    case_ids = [
        _insert_case(connection, case, source, author, external_id=case.case_id) for case in cases
    ]
    _insert_case_obfs(connection, case_ids, cases)
    return case_ids


def save_version(
    connection: psycopg.Connection,
    reason: str,
    author: str,
    added: Collection[int] = (),
    removed: Collection[int] = (),
) -> None:
    version_id = connection.execute(INSERT_VERSION, (reason, author)).fetchone()[0]
    changes = [(version_id, case_id, "add") for case_id in added] + [
        (version_id, case_id, "remove") for case_id in removed
    ]
    _insert_many(connection, INSERT_CHANGE, changes)


def save_blocked_lawsuits(connection: psycopg.Connection, lawsuits: Iterable[str]) -> None:
    _insert_many(connection, INSERT_BLOCKED_LAWSUIT, [(lawsuit,) for lawsuit in lawsuits])


def _cases_from_rows(rows: Sequence[tuple]) -> list[Case]:
    return [
        Case(
            case_id=str(case_id),
            lawsuit=lawsuit,
            decision_type=decision_type,
            ruling=ruling,
            obfs=frozenset(row[-1] for row in group if row[-1] is not None),
        )
        for (case_id, lawsuit, decision_type, ruling), group in groupby(
            rows, key=itemgetter(0, 1, 2, 3)
        )
    ]


def load_active_cases(connection: psycopg.Connection) -> list[Case]:
    return _cases_from_rows(connection.execute(SELECT_ACTIVE_CASES).fetchall())


def _conflicting_cases(connection: psycopg.Connection, correction: Correction) -> list[Case]:
    rows = connection.execute(
        SELECT_ACTIVE_CASES_BY_HASH, (ruling_hash(correction.ruling),)
    ).fetchall()
    return [case for case in _cases_from_rows(rows) if case.obfs != correction.obfs]


def _refuse_missing_or_blocked_lawsuit(connection: psycopg.Connection, lawsuit: str) -> None:
    if not lawsuit:
        raise MissingLawsuitError("a correction needs the lawsuit number")
    if connection.execute(SELECT_BLOCKED_LAWSUIT, (lawsuit,)).fetchone():
        raise BlockedLawsuitError(f"lawsuit {lawsuit} is blocked")


def _refuse_unknown_obfs(connection: psycopg.Connection, obfs: frozenset[str]) -> None:
    known = {code for (code,) in connection.execute(SELECT_OBF_CODES).fetchall()}
    unknown = sorted(obfs - known)
    if unknown:
        raise UnknownObfError(f"OBFs outside the catalog: {unknown}")


def _refuse_unconfirmed_conflict(conflicts: list[Case], confirmation: int | None) -> None:
    conflict_ids = {int(case.case_id) for case in conflicts}
    if (conflicts or confirmation is not None) and confirmation not in conflict_ids:
        raise RulingConflictError(conflicts)


def save_correction(connection: psycopg.Connection, correction: Correction) -> Case:
    case = Case(
        case_id="",
        lawsuit=normalize_lawsuit(correction.lawsuit),
        decision_type=correction.decision_type,
        ruling=correction.ruling,
        obfs=correction.obfs,
    )
    with connection.transaction():
        _refuse_missing_or_blocked_lawsuit(connection, case.lawsuit)
        _refuse_unknown_obfs(connection, case.obfs)
        conflicts = _conflicting_cases(connection, correction)
        _refuse_unconfirmed_conflict(conflicts, correction.supersedes_case_id)
        case_id = _insert_case(
            connection,
            case,
            "correction",
            correction.author,
            supersedes_case_id=correction.supersedes_case_id,
            suggestion_id=correction.suggestion_id,
        )
        _insert_case_obfs(connection, [case_id], [case])
        save_version(
            connection,
            reason="correction",
            author=correction.author,
            added=[case_id],
            removed=[int(conflict.case_id) for conflict in conflicts],
        )
    return replace(case, case_id=str(case_id))


def revert_last_version(connection: psycopg.Connection, author: str) -> None:
    with connection.transaction():
        target_id = connection.execute(SELECT_VERSION_TO_REVERT).fetchone()[0]
        if target_id is None:
            raise NothingToRevertError("no version left to revert")
        version_id = connection.execute(INSERT_REVERT_VERSION, (author, target_id)).fetchone()[0]
        connection.execute(INSERT_INVERSE_CHANGES, (version_id, target_id))


def current_version_id(connection: psycopg.Connection) -> int | None:
    return connection.execute(SELECT_CURRENT_VERSION).fetchone()[0]


def _precedent_rows(suggestion_id: int, precedents: Sequence[Precedent]) -> list[tuple]:
    return [
        (suggestion_id, int(precedent.case.case_id), rank, precedent.slot.value)
        for rank, precedent in enumerate(precedents, start=1)
    ]


def _obf_rows(suggestion_id: int, answer: CheckedAnswer) -> list[tuple]:
    indicated = [
        (
            suggestion_id,
            item.code,
            "indicated",
            item.justification,
            item.excerpt,
            item.votes,
            item.band.value,
            item.confidence,
        )
        for item in answer.indications
    ]
    to_check = [
        (suggestion_id, item.code, "to_check", None, None, item.votes, None, None)
        for item in answer.suggestions_to_check
    ]
    return indicated + to_check


def save_suggestion(connection: psycopg.Connection, suggestion: NewSuggestion) -> int:
    with connection.transaction():
        row = connection.execute(
            INSERT_SUGGESTION,
            (
                suggestion.ruling,
                suggestion.lawsuit,
                suggestion.base_version_id,
                suggestion.model,
                suggestion.prompt_hash,
                suggestion.answer.abstained,
                suggestion.answer.abstention_reason,
                suggestion.input_tokens,
                suggestion.output_tokens,
                suggestion.cost_usd,
                suggestion.latency_ms,
            ),
        ).fetchone()
        suggestion_id = row[0]
        _insert_many(
            connection,
            INSERT_SUGGESTION_PRECEDENT,
            _precedent_rows(suggestion_id, suggestion.precedents),
        )
        _insert_many(connection, INSERT_SUGGESTION_OBF, _obf_rows(suggestion_id, suggestion.answer))
    return suggestion_id


def _indicated_obfs(connection: psycopg.Connection, suggestion_id: int) -> frozenset[str]:
    rows = connection.execute(SELECT_INDICATED_OBFS, (suggestion_id,)).fetchall()
    return frozenset(code for (code,) in rows)


def _record_review(connection: psycopg.Connection, review: Review, outcome: str) -> None:
    connection.execute(UPDATE_SUGGESTION_REVIEW, (outcome, review.reviewer, review.suggestion_id))


def _suggestion_to_review(
    connection: psycopg.Connection, suggestion_id: int
) -> tuple[str, str | None]:
    row = connection.execute(SELECT_SUGGESTION_TO_REVIEW, (suggestion_id,)).fetchone()
    if row is None:
        raise SuggestionNotFoundError(f"suggestion {suggestion_id} does not exist")
    ruling, lawsuit, outcome = row
    if outcome is not None:
        raise SuggestionAlreadyReviewedError(
            f"suggestion {suggestion_id} was already reviewed: {outcome}"
        )
    return ruling, lawsuit


def _correction(review: Review, ruling: str, lawsuit: str | None) -> Correction:
    return Correction(
        lawsuit=lawsuit or review.lawsuit or "",
        decision_type=None,
        ruling=ruling,
        obfs=review.obfs,
        author=review.reviewer,
        supersedes_case_id=review.supersedes_case_id,
        suggestion_id=review.suggestion_id,
    )


def review_suggestion(connection: psycopg.Connection, review: Review) -> Case | None:
    with connection.transaction():
        ruling, lawsuit = _suggestion_to_review(connection, review.suggestion_id)
        if review.obfs == _indicated_obfs(connection, review.suggestion_id):
            _record_review(connection, review, "accepted")
            return None
        case = save_correction(connection, _correction(review, ruling, lawsuit))
        _record_review(connection, review, "corrected")
    return case

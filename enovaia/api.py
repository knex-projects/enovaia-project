from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel, StringConstraints

from enovaia.config import get_settings
from enovaia.data import Case
from enovaia.database import (
    BlockedLawsuitError,
    MissingLawsuitError,
    RulingConflictError,
    UnknownObfError,
    load_obf_catalog,
)
from enovaia.generation.llm import GenerationError, LlmClient
from enovaia.indication import Band, Indication, Suggestion, partner_in_catalog
from enovaia.suggestions import (
    ActiveBase,
    Outcome,
    Review,
    Suggested,
    SuggestionAlreadyReviewedError,
    SuggestionNotFoundError,
    review_suggestion,
    suggest,
)

app = FastAPI(title="enovaia")

REFUSAL_STATUS = {
    MissingLawsuitError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    BlockedLawsuitError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    UnknownObfError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    SuggestionNotFoundError: status.HTTP_404_NOT_FOUND,
    SuggestionAlreadyReviewedError: status.HTTP_409_CONFLICT,
}
LLM_FAILURES = (GenerationError, OpenAIError)
LLM_UNAVAILABLE = "the LLM did not answer; send the request to human review"
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

NonBlankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class IndicationRequest(BaseModel):
    ruling: NonBlankText
    lawsuit: str | None = None


class IndicatedObf(BaseModel):
    code: str
    description: str
    justification: str
    band: Band
    votes: int
    excerpt: str | None
    completed_pair: bool


class ObfToCheck(BaseModel):
    code: str
    description: str
    votes: int


class IndicationResponse(BaseModel):
    suggestion_id: int
    indications: list[IndicatedObf]
    suggestions_to_check: list[ObfToCheck]
    abstained: bool
    abstention_reason: str | None
    base_version_id: int
    model: str


class CatalogObf(BaseModel):
    code: str
    description: str
    partner: str | None


class CorrectionRequest(BaseModel):
    suggestion_id: int
    obfs: list[str]
    reviewer: NonBlankText
    lawsuit: str | None = None
    supersedes_case_id: int | None = None


class CorrectionResponse(BaseModel):
    outcome: Outcome
    case_id: int | None


def get_connection() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_settings().database_url, autocommit=True) as connection:
        yield connection


def _llm_unavailable() -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, LLM_UNAVAILABLE)


@lru_cache
def _configured_llm() -> LlmClient:
    return LlmClient.from_settings(get_settings())


def get_llm() -> LlmClient:
    try:
        return _configured_llm()
    except OpenAIError as error:
        raise _llm_unavailable() from error


@lru_cache
def get_active_base() -> ActiveBase:
    return ActiveBase()


Connection = Annotated[psycopg.Connection, Depends(get_connection)]
Llm = Annotated[LlmClient, Depends(get_llm)]
Base = Annotated[ActiveBase, Depends(get_active_base)]


def _refusal_status(error: Exception) -> int:
    return next(code for kind, code in REFUSAL_STATUS.items() if isinstance(error, kind))


def _conflicting(case: Case) -> dict:
    return {"case_id": int(case.case_id), "lawsuit": case.lawsuit, "obfs": sorted(case.obfs)}


def _conflict(error: RulingConflictError) -> HTTPException:
    detail = {
        "message": str(error),
        "conflicting_cases": [_conflicting(case) for case in error.cases],
    }
    return HTTPException(status.HTTP_409_CONFLICT, detail)


def _indicated(indication: Indication) -> IndicatedObf:
    return IndicatedObf(
        code=indication.code,
        description=indication.description,
        justification=indication.justification,
        band=indication.band,
        votes=indication.votes,
        excerpt=indication.excerpt,
        completed_pair=indication.completed_pair,
    )


def _to_check(suggestion: Suggestion) -> ObfToCheck:
    return ObfToCheck(
        code=suggestion.code, description=suggestion.description, votes=suggestion.votes
    )


def _indication_response(suggested: Suggested) -> IndicationResponse:
    return IndicationResponse(
        suggestion_id=suggested.suggestion_id,
        indications=[_indicated(item) for item in suggested.answer.indications],
        suggestions_to_check=[_to_check(item) for item in suggested.answer.suggestions_to_check],
        abstained=suggested.answer.abstained,
        abstention_reason=suggested.answer.abstention_reason,
        base_version_id=suggested.base_version_id,
        model=suggested.model,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/obfs")
def list_obfs(connection: Connection) -> list[CatalogObf]:
    catalog = load_obf_catalog(connection)
    return [
        CatalogObf(
            code=entry.code,
            description=entry.description,
            partner=partner_in_catalog(entry.code, catalog),
        )
        for entry in catalog.values()
    ]


@app.post("/v1/indications")
def create_indication(
    request: IndicationRequest, connection: Connection, llm: Llm, active_base: Base
) -> IndicationResponse:
    try:
        suggested = suggest(connection, active_base, llm, request.ruling, request.lawsuit)
    except LLM_FAILURES as error:
        raise _llm_unavailable() from error
    return _indication_response(suggested)


@app.post("/v1/corrections")
def create_correction(request: CorrectionRequest, connection: Connection) -> CorrectionResponse:
    review = Review(
        suggestion_id=request.suggestion_id,
        obfs=frozenset(request.obfs),
        reviewer=request.reviewer,
        lawsuit=request.lawsuit,
        supersedes_case_id=request.supersedes_case_id,
    )
    try:
        case = review_suggestion(connection, review)
    except RulingConflictError as error:
        raise _conflict(error) from error
    except tuple(REFUSAL_STATUS) as error:
        raise HTTPException(_refusal_status(error), str(error)) from error
    if case is None:
        return CorrectionResponse(outcome=Outcome.ACCEPTED, case_id=None)
    return CorrectionResponse(outcome=Outcome.CORRECTED, case_id=int(case.case_id))


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

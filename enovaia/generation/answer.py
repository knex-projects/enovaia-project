from pydantic import BaseModel


class ModelIndication(BaseModel):
    code: str
    justification: str
    confidence: int
    excerpt: str


class ModelAnswer(BaseModel):
    orders: list[str]
    indications: list[ModelIndication]
    abstained: bool
    abstention_reason: str | None

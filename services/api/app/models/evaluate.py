from pydantic import BaseModel, Field

from app.models.text import RequestText


class EvaluateRequest(BaseModel):
    query: RequestText = Field(..., min_length=1, max_length=500)


class CollectionScore(BaseModel):
    collection: str
    score: float = Field(ge=0.0, le=1.0)


class EvaluateResponse(BaseModel):
    query: str
    remaining: int
    scores: list[CollectionScore]


class ExplainRequest(BaseModel):
    query: RequestText = Field(..., min_length=1, max_length=500)
    scores: list[CollectionScore] = Field(..., min_length=1, max_length=15)

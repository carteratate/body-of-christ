from pydantic import BaseModel, Field, field_validator

from app.models.text import RequestText
from app.rag.constants import VALID_COLLECTIONS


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

    @field_validator("scores")
    @classmethod
    def known_collections_once(cls, scores: list[CollectionScore]) -> list[CollectionScore]:
        """The page sends back the scores it was given, which a model wrote: a name that is
        no collection, or a second score for one, is left out rather than refused."""
        known: dict[str, CollectionScore] = {}
        for item in scores:
            if item.collection in VALID_COLLECTIONS:
                known.setdefault(item.collection, item)
        if not known:
            raise ValueError("No known collection to explain")
        return list(known.values())

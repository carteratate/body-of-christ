from pydantic import BaseModel, Field
from typing import Literal, Optional

from app.models.corpus import Tombstone
from app.models.text import RequestText


class ReadingProgressUpdate(BaseModel):
    chapter_key: RequestText = Field(..., min_length=1, max_length=500)
    anchor: Optional[RequestText] = Field(default=None, min_length=1, max_length=500)


class ReadingProgressItem(BaseModel):
    document_id: str
    chapter_key: str
    chapter_label: str
    anchor: Optional[str] = None
    updated_at: str
    collection: str
    document_title: str
    author: Optional[str] = None
    # The document's translation; lists and the single-document GET fill it in.
    translation: Optional[str] = None
    # "removed" (with the tombstone) only on the single-document GET for a retired
    # document; lists leave such rows out (2.4a).
    status: Literal["current", "removed"] = "current"
    tombstone: Optional[Tombstone] = None


class ReadingProgressListResponse(BaseModel):
    items: list[ReadingProgressItem]

from pydantic import BaseModel, Field
from typing import Optional

from app.models.corpus import PassageStatus, Redirect, Tombstone
from app.models.search import Footnote, PassageHeading, PassageSource
from app.models.text import RequestText


class BookmarkCreate(BaseModel):
    chunk_id: str


class BookmarkNoteUpdate(BaseModel):
    note: Optional[RequestText] = Field(None, max_length=3000)


class BookmarkSource(PassageSource):
    """A saved passage's source. The labels matter most here: a bookmarked Summa objection
    renders as ordinary teaching without its `unit_label`, and a bookmark is the
    longest-lived surface in the product."""


class BookmarkChunk(BaseModel):
    content: str
    source: BookmarkSource
    # Same as ChunkResult.footnotes (issue #279).
    footnotes: list[Footnote] = Field(default_factory=list)
    # Same as ChunkResult.headings (issue #445).
    headings: list[PassageHeading] = Field(default_factory=list)


class BookmarkResponse(BaseModel):
    id: str
    chunk_id: str
    created_at: str
    note: Optional[str] = None
    chunk: Optional[BookmarkChunk] = None
    # Same as ChunkResult (2.4a); the note is kept in every state.
    status: PassageStatus = "current"
    tombstone: Optional[Tombstone] = None
    redirect: Optional[Redirect] = None


class BookmarkListResponse(BaseModel):
    bookmarks: list[BookmarkResponse]


class BookmarkId(BaseModel):
    id: str
    chunk_id: str


class BookmarkIdsResponse(BaseModel):
    bookmarks: list[BookmarkId]

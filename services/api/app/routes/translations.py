"""GET /v1/bible-translations: the Bible translations a search can use now.

Public, like the search page that reads it to decide whether to offer a choice."""
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import translations

logger = logging.getLogger(__name__)
router = APIRouter()


class BibleTranslationsResponse(BaseModel):
    translations: list[str]


@router.get("/bible-translations", response_model=BibleTranslationsResponse)
async def get_bible_translations() -> BibleTranslationsResponse:
    try:
        live = await translations.is_live()
    except Exception as exc:
        logger.warning("Bible translations check failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    return BibleTranslationsResponse(translations=[
        translations.BIBLE_TRANSLATION, *([translations.DOUAY_RHEIMS] if live else [])])

"""Text a request may carry: what PostgreSQL can store and JSON can send back."""
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator


def _without_nulls(value: Any) -> Any:
    """Invisible, and PostgreSQL cannot hold it, but a paste can carry one. Dropped before the
    length is checked, so that text of nothing else counts as empty."""
    return value.replace("\x00", "") if isinstance(value, str) else value


def _storable(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Text must be valid Unicode") from None
    return value


# Every free-text field and query parameter uses this instead of `str`.
RequestText = Annotated[str, BeforeValidator(_without_nulls), AfterValidator(_storable)]

"""Text a request may carry: what PostgreSQL can store and JSON can send back."""
from typing import Annotated

from pydantic import AfterValidator


def _storable(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text must not contain a null character")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Text must be valid Unicode") from None
    return value


# Every free-text field and query parameter uses this instead of `str`.
RequestText = Annotated[str, AfterValidator(_storable)]

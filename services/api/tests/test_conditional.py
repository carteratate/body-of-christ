from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.conditional import ConditionalRoute

router = APIRouter(route_class=ConditionalRoute)
words = {"text": "first"}


@router.get("/book")
async def book(missing: bool = False) -> dict:
    if missing:
        raise HTTPException(status_code=404)
    return words


app = FastAPI()
app.include_router(router)


def test_an_answer_that_is_the_same_is_not_sent_again():
    client = TestClient(app)
    words["text"] = "first"
    first = client.get("/book")
    assert first.json() == {"text": "first"}
    assert first.headers["cache-control"] == "private, no-cache"
    tag = first.headers["etag"]
    # A host in between may take the weak mark off.
    for known in (tag, tag.removeprefix("W/")):
        again = client.get("/book", headers={"if-none-match": known})
        assert (again.status_code, again.content, again.headers["etag"]) == (304, b"", tag)
    words["text"] = "corrected"
    assert client.get("/book", headers={"if-none-match": tag}).json() == {"text": "corrected"}


def test_a_failure_is_never_kept():
    failed = TestClient(app).get("/book?missing=true")
    assert failed.status_code == 404
    assert "etag" not in failed.headers

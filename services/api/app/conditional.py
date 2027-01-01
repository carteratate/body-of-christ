"""Answers a browser may keep and ask about again: one that is still the same comes back as a
few bytes (304) in place of the whole. For routers that serve only the corpus, which is the
same for every account. The browser asks each time, so who may read what, and how fresh it is,
are as without it."""
from hashlib import blake2b
from typing import Callable

from fastapi import Request, Response
from fastapi.routing import APIRoute


def etag_of(body: bytes) -> str:
    """Weak, since the hosts in between compress the body, and they may add or drop the `W/`."""
    return f'W/"{blake2b(body, digest_size=12).hexdigest()}"'


class ConditionalRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        answer = super().get_route_handler()

        async def handle(request: Request) -> Response:
            response = await answer(request)
            if request.method != "GET" or response.status_code != 200:
                return response
            # A route that keeps its answer keeps the tag with it.
            etag = response.headers.get("etag") or etag_of(bytes(response.body))
            tag = etag.removeprefix("W/").strip('"')
            headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
            if tag in request.headers.get("if-none-match", ""):
                return Response(status_code=304, headers=headers)
            response.headers.update(headers)
            return response

        return handle

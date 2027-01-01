"""Answers a browser may keep and ask about again: one that is still the same comes back as a
few bytes (304) in place of the whole. For routers that serve only the corpus, which is the
same for every account. The browser asks each time, so who may read what, and how fresh it is,
are as without it."""
from hashlib import blake2b
from typing import Callable

from fastapi import Request, Response
from fastapi.routing import APIRoute


class ConditionalRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        answer = super().get_route_handler()

        async def handle(request: Request) -> Response:
            response = await answer(request)
            if request.method != "GET" or response.status_code != 200:
                return response
            tag = blake2b(response.body, digest_size=12).hexdigest()
            # Weak, since the hosts in between compress it, and they may add or drop the `W/`.
            headers = {"ETag": f'W/"{tag}"', "Cache-Control": "private, no-cache"}
            if tag in request.headers.get("if-none-match", ""):
                return Response(status_code=304, headers=headers)
            response.headers.update(headers)
            return response

        return handle

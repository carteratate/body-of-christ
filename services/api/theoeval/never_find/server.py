"""The hunter's tools over Claude Code's tool protocol (MCP on stdin and stdout). Started by the hunt, once per question.

``python -m theoeval.never_find.server <folder>``: the folder holds ``hunt.json`` and receives every call and find.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Mapping
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np

from theoeval.never_find import embedders, library
from theoeval.never_find.desk import TOOLS, Desk, Library
from theoeval.policy import SpendPolicy

ALLOWANCE = Decimal("0.25")  # what one hunt's searches may cost; the runner holds it against the cap
API = Path(__file__).resolve().parents[2]
OPENAI_PER_MILLION = Decimal("0.13")


async def answer(ready: Awaitable[Desk], asked: Mapping[str, Any]) -> dict[str, Any] | None:
    """One protocol message's reply; None for a notice, which gets none. Only a tool waits for the library to be read in."""
    method, params = asked.get("method"), asked.get("params") or {}
    if "id" not in asked:
        return None
    if method == "initialize":
        result: dict[str, Any] = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "library", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": list(TOOLS)}
    elif method == "tools/call":
        said, bad = await (await ready).call(params["name"], params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": said}], "isError": bad}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": asked["id"], "error": {"code": -32601, "message": f"no method {method}"}}
    return {"jsonrpc": "2.0", "id": asked["id"], "result": result}


async def vectors_of(buyer: embedders.Buyer, text: str) -> dict[str, np.ndarray]:
    """The search as each model reads it."""
    from app.rag.steps import embed

    async def ours() -> np.ndarray:
        usd = (len(text.encode()) + 16) * OPENAI_PER_MILLION / 1_000_000
        name = f"openai:{os.getpid()}:{asyncio.get_running_loop().time()}"
        held = buyer.policy.reserve(usd)
        buyer.store.log(id=name, state="reserved", usd=str(usd))
        buyer.policy.settle(held, usd)
        return np.asarray(await embed.run(text), dtype=np.float32)

    got = await asyncio.gather(ours(), *(buyer.embed(e, [text], e.query, f"{e.name}:hunt") for e in embedders.ALL.values()))
    return {library.OURS: got[0], **{e.name: v[0] for e, v in zip(embedders.ALL.values(), got[1:], strict=True)}}


async def serve(folder: Path) -> None:
    from app.rag.steps.embed import close_embed, init_embed

    setup = json.loads((folder / "hunt.json").read_text("utf-8"))
    buyer = embedders.Buyer(embedders.store(), SpendPolicy("paid", ALLOWANCE, setup["authorized_by"]))
    init_embed()

    async def open_library() -> Desk:
        return Desk(await asyncio.to_thread(Library.load, (library.OURS, *embedders.ALL)), setup["shown"], partial(vectors_of, buyer), folder)

    loop, ready = asyncio.get_running_loop(), asyncio.create_task(open_library())

    async def reply(line: str) -> None:
        if (said := await answer(ready, json.loads(line))) is not None:
            sys.stdout.write(json.dumps(said, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    async with asyncio.TaskGroup() as tasks:
        while line := await loop.run_in_executor(None, sys.stdin.readline):
            if line.strip():
                tasks.create_task(reply(line))
    await buyer.http.aclose()
    await close_embed()


if __name__ == "__main__":
    os.chdir(API)  # production's settings are read from here, never put in the environment
    asyncio.run(serve(Path(sys.argv[1])))

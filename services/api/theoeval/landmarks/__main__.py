"""python -m theoeval.landmarks buy --cap USD --authorized-by WHO | read --json PATH   (QDRANT_READ_COLLECTION=chunks_live)"""

from __future__ import annotations

import argparse
import asyncio
import json
from decimal import Decimal
from pathlib import Path


async def _buy(cap: Decimal, who: str) -> None:
    from theoeval.landmarks import study
    from theoeval.live import production_providers
    from theoeval.rerankers.providers import Client

    client = Client()
    try:
        async with production_providers():
            await study.buy(client, cap_usd=cap, authorized_by=who, say=lambda s: print(s, flush=True))
    finally:
        await client.close()


def main() -> None:
    p = argparse.ArgumentParser(prog="theoeval.landmarks")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("buy")
    b.add_argument("--cap", type=Decimal, required=True)
    b.add_argument("--authorized-by", required=True)
    sub.add_parser("read").add_argument("--json", type=Path, required=True)
    a = p.parse_args()
    if a.cmd == "buy":
        asyncio.run(_buy(a.cap, a.authorized_by))
        return
    from theoeval.landmarks import study

    got = study.read()
    a.json.write_text(json.dumps(got, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps({k: v for k, v in got.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()

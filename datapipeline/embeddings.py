"""OpenAI embeddings: one call with its retries, and the enrichment stage's client."""
from __future__ import annotations

import asyncio

import openai


async def embed_texts(client: openai.AsyncOpenAI, texts: list[str], **request
                      ) -> list[list[float]]:
    """One vector for each text, in order; `request` holds the model and any dimensions."""
    for attempt in range(3):
        try:
            resp = await client.embeddings.create(input=texts, **request)
            return [r.embedding for r in sorted(resp.data, key=lambda r: r.index)]
        except openai.RateLimitError:
            if attempt == 2:
                raise
            await asyncio.sleep(2 ** (attempt + 1))
    raise RuntimeError("unreachable")


class EmbeddingClient:
    def __init__(self, api_key: str, model: str, dimensions: int) -> None:
        self._client = openai.AsyncOpenAI(api_key=api_key)
        self._model = model
        self._dimensions = dimensions

    async def close(self) -> None:
        await self._client.close()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await embed_texts(self._client, texts, model=self._model,
                                 dimensions=self._dimensions)

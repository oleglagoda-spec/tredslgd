from __future__ import annotations

import httpx


class OllamaClient:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url
        self.model = model

    async def healthcheck(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get(self.base_url.rsplit("/api/generate", 1)[0])
                return response.status_code < 500
        except httpx.HTTPError:
            return False

    async def generate_comment(self, source_text: str) -> str:
        prompt = (
            "Act as a sarcastic Threads user and write a comment under 15 words.\n\n"
            f"Input:\n{source_text}\n\nReply:"
        )
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(self.base_url, json=payload)
            response.raise_for_status()
        return response.json().get("response", "").strip()

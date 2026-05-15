from __future__ import annotations

import os

import httpx


class LLMClient:
    def __init__(self, provider: str, api_url: str, model: str) -> None:
        self.provider = provider.lower().strip()
        self.api_url = api_url
        self.model = model

    async def healthcheck(self) -> bool:
        if self.provider != "openrouter":
            return False
        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            return False
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    self.api_url,
                    headers=self._headers(api_key),
                    json={
                        "model": self.model,
                        "messages": [{"role": "user", "content": "Reply with: ok"}],
                        "max_tokens": 8,
                    },
                )
                return response.status_code < 500
        except httpx.HTTPError:
            return False

    async def generate_comment(self, source_text: str) -> str:
        if self.provider != "openrouter":
            raise ValueError(f"Unsupported LLM provider: {self.provider}")

        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is missing.")

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "Act as a sarcastic Threads user and write a comment under 15 words.",
                },
                {"role": "user", "content": source_text},
            ],
            "temperature": 0.8,
            "max_tokens": 80,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                self.api_url,
                headers=self._headers(api_key),
                json=payload,
            )
            response.raise_for_status()
        data = response.json()
        choices = data.get("choices", [])
        if not choices:
            return ""
        message = choices[0].get("message", {})
        return str(message.get("content", "")).strip()

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://local-control-center",
            "X-Title": "Threads Control Center",
        }

import os

import httpx
from fastapi import APIRouter, Depends, HTTPException

from dependencies import get_current_user
from models import User

router = APIRouter(tags=["LLM"])

PROVIDER_URL = "https://polza.ai/api/v1/chat/completions"

# Deep-research models (e.g. perplexity/sonar-deep-research) answer in
# 200-250s, so the read timeout must be well above the default 60s.
PROVIDER_TIMEOUT = httpx.Timeout(connect=15.0, read=600.0, write=60.0, pool=15.0)


@router.post("/llm/chat/completions")
async def llm_proxy(body: dict, user: User = Depends(get_current_user)):
    """Server-side LLM proxy: the provider key never leaves the backend."""
    if not isinstance(body.get("messages"), list) or not body.get("model"):
        raise HTTPException(status_code=400, detail="model and messages are required")

    api_key = os.environ.get("POLZA_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="LLM provider is not configured")

    try:
        async with httpx.AsyncClient(timeout=PROVIDER_TIMEOUT) as client:
            response = await client.post(
                PROVIDER_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="LLM provider is unreachable")

    if not response.is_success:
        raise HTTPException(status_code=502, detail="LLM provider request failed")

    return response.json()

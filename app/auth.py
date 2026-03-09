import os
from fastapi import Request, HTTPException


async def verify_api_key(request: Request):
    """Validate the X-API-Key header on every protected route."""
    api_key = os.getenv("API_KEY", "dev-key")
    key = request.headers.get("X-API-Key")
    if not key:
        raise HTTPException(status_code=401, detail="Missing API key")
    if key != api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")

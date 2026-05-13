"""WhatsApp instance status and QR code endpoints (UazAPI proxy)."""
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.integrations.whatsapp.uazapi import UazAPIProvider
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])
logger = logging.getLogger("dermahub.whatsapp")


@router.get("/status")
async def whatsapp_status(_user: User = Depends(get_current_user)):
    """Return the WhatsApp instance status.

    Response shape: { "status": "connected"|"disconnected"|"connecting"|"unknown",
                      "raw": <full payload from UazAPI> }
    """
    provider = UazAPIProvider()
    try:
        raw = await provider.get_instance_status()
    except httpx.HTTPStatusError as e:
        logger.error(f"UazAPI status error: {e.response.status_code} {e.response.text}")
        raise HTTPException(status_code=502, detail="Failed to query WhatsApp provider")
    except Exception as e:
        logger.error(f"UazAPI status error: {e}")
        raise HTTPException(status_code=502, detail="Failed to query WhatsApp provider")

    # Normalize the status field — UazAPI variants
    instance = raw.get("instance") if isinstance(raw, dict) else None
    candidate = (instance or raw or {}).get("status") if isinstance(instance or raw, dict) else None
    status = (candidate or "").lower() if isinstance(candidate, str) else "unknown"

    # Map UazAPI states to our simple vocabulary
    if status in ("connected", "open", "online"):
        normalized = "connected"
    elif status in ("connecting", "loading", "qrcode"):
        normalized = "connecting"
    else:
        normalized = "disconnected"

    return {"status": normalized, "raw": raw}


@router.post("/connect")
async def whatsapp_connect(_user: User = Depends(get_current_user)):
    """Request a fresh QR code from UazAPI for pairing.

    Response: { "qrcode": "data:image/png;base64,...", "raw": ... }
    """
    provider = UazAPIProvider()
    try:
        raw = await provider.get_qrcode()
    except httpx.HTTPStatusError as e:
        logger.error(f"UazAPI connect error: {e.response.status_code} {e.response.text}")
        raise HTTPException(status_code=502, detail="Failed to get QR code")
    except Exception as e:
        logger.error(f"UazAPI connect error: {e}")
        raise HTTPException(status_code=502, detail="Failed to get QR code")

    # Try a few common field names UazAPI returns
    qrcode = None
    if isinstance(raw, dict):
        for key in ("qrcode", "qr_code", "qr", "base64"):
            if raw.get(key):
                qrcode = raw[key]
                break
        # nested under instance
        inst = raw.get("instance") if isinstance(raw.get("instance"), dict) else None
        if not qrcode and inst:
            for key in ("qrcode", "qr_code", "qr"):
                if inst.get(key):
                    qrcode = inst[key]
                    break

    return {"qrcode": qrcode, "raw": raw}

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core.app.session_manager import provider
from core.security.store import security_store

router = APIRouter(prefix="/api/provider")


@router.get("")
def status():
    return provider.status()


@router.post("/connect")
def connect():
    try:
        provider.get_broker(reconnect=True)
    except KeyError:
        security_store().event("broker_authentication", "configuration")
        return JSONResponse(
            {"code": "configuration", "message": "Configure AngelOne on the server."},
            409,
        )
    except RuntimeError:
        return JSONResponse(
            {
                "code": "broker_auth",
                "message": "Provider authentication failed. Check server configuration and connectivity.",
            },
            502,
        )
    return status()


@router.post("/disconnect")
def disconnect():
    provider.disconnect()
    return status()

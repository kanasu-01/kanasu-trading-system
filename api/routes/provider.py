from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core.app.session_manager import provider
from core.logging.events import check, emit
from core.security.store import security_store

router = APIRouter(prefix="/api/provider")


@router.get("")
def status():
    return provider.status()


@router.post("/connect")
def connect():
    check("broker", "Angel One API")
    try:
        provider.get_broker(reconnect=True)
    except KeyError:
        check("broker", "Angel One API", False)
        security_store().event("broker_authentication", "configuration")
        return JSONResponse(
            {"code": "configuration", "message": "Configure AngelOne on the server."},
            409,
        )
    except RuntimeError:
        emit("broker_auth", "ERROR", subject="broker", transition="Action Required")
        return JSONResponse(
            {
                "code": "broker_auth",
                "message": "Provider authentication failed. Check server configuration and connectivity.",
            },
            502,
        )
    result = status()
    verified = result["authentication"] == "Authenticated"
    check("broker", "Angel One API", verified)
    if not verified:
        return JSONResponse(
            {
                "code": "broker_auth",
                "message": "Provider authentication could not be verified.",
            },
            502,
        )
    return result


@router.post("/disconnect")
def disconnect():
    provider.disconnect()
    return status()

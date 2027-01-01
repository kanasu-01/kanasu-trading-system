"""Constrain SmartAPI to authenticated market data and prevent SDK request logging."""

import re
from urllib.parse import urljoin

import requests
from SmartApi import SmartConnect as SDK

from core.logging.log_config import secure_provider_logging

secure_provider_logging()


# The broker's codes that say the sign-in is invalid or expired.
EXPIRED = ("AG8001", "AG8002", "AG8003", "AB1010")


class ProviderExpired(RuntimeError):
    def __init__(self, message, status=None, code=""):
        super().__init__(message)
        self.status, self.code, self.too_many = status, code, False


class ProviderRefused(ConnectionError):
    """A refusal that does not say the sign-in is over."""

    def __init__(self, message, status=None, code="", too_many=False):
        super().__init__(message)
        self.status, self.code, self.too_many = status, code, too_many


def refusal(response):
    """The error code of a refused request, and whether it said there were too many.

    The reply's own text is only looked at here. It is never kept.
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    body = body if isinstance(body, dict) else {}
    code = str(body.get("errorcode") or body.get("errorCode") or "")
    code = code if re.fullmatch(r"[A-Z]{2}\d{4}", code) else ""
    text = getattr(response, "text", "")
    said = f"{text if isinstance(text, str) else ''} {body.get('message', '')}".lower()
    too_many = (
        response.status_code == 429 or code == "AB1021"
        or "access rate" in said or "too many" in said
    )
    return code, too_many


class SmartConnect(SDK):
    # SDK 1.5.5 logs request headers, params and responses on errors and sends
    # refreshToken as a profile query parameter. Retain its session protocol,
    # endpoints and header construction, but own the transport like our WSS adapter.
    def _request(self, route, method, parameters=None):
        if (route, method) not in {
            ("api.login", "POST"),
            ("api.user.profile", "GET"),
            ("api.candle.data", "POST"),
            ("api.logout", "POST"),
        }:
            raise PermissionError("Only market data and authentication are enabled.")
        headers = self.requestHeaders()
        if self.access_token:
            headers["Authorization"] = "Bearer " + self.access_token
        response = requests.request(
            method,
            urljoin(self._rootUrl, self._routes[route]),
            headers=headers,
            json=parameters if method == "POST" else None,
            verify=True,
            allow_redirects=False,
            timeout=self.timeout,
        )
        status = response.status_code
        if not 200 <= status < 300:
            code, too_many = refusal(response)
            if status == 401 or code in EXPIRED:
                raise ProviderExpired("Provider authentication required", status, code)
            raise ProviderRefused("Provider unavailable", status, code, too_many)
        result = response.json()
        if result.get("errorcode") in EXPIRED:
            raise ProviderExpired(
                "Provider authentication required", status, result["errorcode"]
            )
        if result.get("status") is False:
            raise ProviderRefused("Provider request rejected", status, *refusal(response))
        if route in ("api.login", "api.user.profile"):
            data = result.get("data")
            if result.get("status") is not True or not isinstance(data, dict):
                raise RuntimeError("Provider authentication failed")
            if route == "api.login":
                # The SDK prepends "Bearer " even to an empty JWT. Validate
                # before it builds authenticated headers or requests a profile.
                for field in ("jwtToken", "refreshToken", "feedToken"):
                    token = data.get(field)
                    if (
                        not isinstance(token, str)
                        or not token
                        or any(c.isspace() for c in token)
                    ):
                        raise RuntimeError("Invalid provider token")
            elif not data.get("clientcode"):
                raise RuntimeError("Invalid provider profile")
        return result

"""Constrain SmartAPI to authenticated market data and prevent SDK request logging."""

from urllib.parse import urljoin

import requests
from SmartApi import SmartConnect as SDK

from core.logging.log_config import secure_provider_logging

secure_provider_logging()


class ProviderExpired(RuntimeError):
    pass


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
        if response.status_code in (401, 403):
            raise ProviderExpired("Provider authentication required")
        if not 200 <= response.status_code < 300:
            raise ConnectionError("Provider unavailable")
        result = response.json()
        if result.get("errorcode") in {"AG8001", "AG8002", "AG8003", "AB1010"}:
            raise ProviderExpired("Provider authentication required")
        if result.get("status") is False:
            raise RuntimeError("Provider request rejected")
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

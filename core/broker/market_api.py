"""Constrain SmartAPI to authenticated market data and prevent SDK request logging."""

from urllib.parse import urljoin

import requests
from SmartApi import SmartConnect as SDK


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
        return result

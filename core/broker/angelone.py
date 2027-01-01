import base64
import json
import math
import re
import time
from datetime import datetime
from typing import List, Optional

import pyotp
import pytz

from core.broker.angelone_config import AngelOneConfig
from core.broker.base_broker import BaseBroker
from core.broker.market_api import (
    EXPIRED, ProviderExpired, ProviderRefused, SmartConnect,
)
from core.entities.candle import Candle
from core.execution.order import Order
from core.execution.order_response import OrderResponse, OrderStatus
from core.logging.events import emit
from core.logging.logger import get_logger
from core.market_data.historical_coverage import TimeRange
from core.market_data.provider_instrument_binding import (
    ProviderInstrumentBinding,
    resolve_provider_bindings,
)
from core.security.store import security_store
from core.utils.retry import RetryPolicy


# Candle's own messages, which are safe to repeat to the owner.
CANDLE_FAULTS = (
    "OHLCV values must be finite.",
    "High price cannot be lower than open / close",
    "Low cannot be higher than open / close.",
    "Volume cannot be negative.",
)


def candle_fault(exc) -> str:
    return str(exc) if str(exc) in CANDLE_FAULTS else "The row could not be read."


def record_refusal(symbol, status, code, too_many=False):
    """Keep what the broker answered for one stock. Never the reply's own text."""
    said = [
        symbol if re.fullmatch(r"[A-Z0-9&_-]{1,25}", symbol) else "stock",
        code if re.fullmatch(r"[A-Z]{2}\d{4}", str(code)) else "no error code",
    ]
    if too_many:
        said.append("too many requests")
    emit(
        "broker_refused", "WARNING", service="Historical Data",
        module="core.broker.angelone", http_status=status, category=" · ".join(said),
    )


class AngelOneBroker(BaseBroker):
    """
    AngelOne SmartAPI adapter.
    - Paper trading supported
    - Historical data API wired (Phase 10.10-C)
    - Live trading intentionally disabled
    """

    # The most days of candles one historical request may cover.
    HISTORICAL_LIMITS = {
        "1m": 30,
        "3m": 60,
        "5m": 100,
        "10m": 100,
        "15m": 200,
        "30m": 200,
        "1h": 400,
        "1d": 2000,
    }

    def __init__(
        self,
        config: AngelOneConfig,
        paper_mode: bool = True,
        enable_historical_api: bool = False,
        login_retry_attempts: int = 2,
        login_retry_delay_seconds: float = 2.0,
    ):
        self.config = config
        self.paper_mode = paper_mode
        self.enable_historical_api = enable_historical_api
        self.login_retry_attempts = login_retry_attempts
        self.login_retry_delay_seconds = (
            login_retry_delay_seconds
        )

        self._logged_in = False
        self._api: Optional[SmartConnect] = None
        self._auth_token: Optional[str] = None
        self._feed_token: Optional[str] = None
        self.logger = get_logger(__name__)

    # --------------------------------------------------
    # AUTH
    # --------------------------------------------------

    def login(self) -> bool:
        """
        Login to AngelOne SmartAPI.

        NOTE:
            - Required for historical data
            - Required for live data
            - paper_mode affects ONLY order execution
        """

        self.disconnect()
        try:
            api = SmartConnect(api_key=self.config.api_key)
            if not self.config.totp_secret:
                raise RuntimeError("Missing provider configuration")
            totp = pyotp.TOTP(self.config.totp_secret).now()
            session = RetryPolicy(
                max_retries=self.login_retry_attempts,
                delay_seconds=self.login_retry_delay_seconds,
            ).execute(api.generateSession, self.config.client_id, self.config.client_pin, totp)
            if session.get("status") is False:
                raise RuntimeError("Provider rejected login")
            profile = session["data"]
            if "clientcode" in profile and (
                profile["clientcode"].casefold() != self.config.client_id.casefold()
            ):
                raise RuntimeError("Unexpected provider account")
            jwt_token = profile["jwtToken"]
            feed_token = api.getfeedToken()
            if not all(isinstance(value, str) and value for value in (jwt_token, feed_token)):
                raise RuntimeError("Missing provider authorization")
        except Exception:
            self.disconnect("failed")
            raise RuntimeError("AngelOne login request failed") from ConnectionError(
                "Provider authentication unavailable"
            )
        self._api = api
        self._auth_token = jwt_token
        self._feed_token = feed_token
        self._logged_in = True
        if not self.authenticated():
            raise RuntimeError("Provider authentication expired")
        return True

    def authenticated(self):
        # A JWT exp claim can shorten local validity, never grant access.
        # SmartAPI remains authoritative for revocation and opaque tokens.
        if self._logged_in and self._auth_token and self._auth_token.count(".") == 2:
            try:
                payload = self._auth_token.split(".")[1]
                claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
                expired = not isinstance(claims, dict)
                if not expired and "exp" in claims:
                    expiry = float(claims["exp"])
                    expired = not math.isfinite(expiry) or expiry <= time.time()
            except (ValueError, TypeError, OverflowError):
                expired = True
            if expired:
                self.disconnect("expired")
        return self._logged_in

    def disconnect(self, failure=None):
        self._logged_in = False
        self._api = self._auth_token = self._feed_token = None
        if failure:
            security_store().event("broker_authentication", failure)

    def get_live_market_data_session(self) -> tuple[str, str]:
        """Return authenticated material required by SmartWebSocketV2."""
        if (
            not self.authenticated()
            or self._auth_token is None
            or self._feed_token is None
        ):
            raise RuntimeError(
                "AngelOne live market-data session unavailable"
            )

        return self._auth_token, self._feed_token

    # --------------------------------------------------
    # ORDERS (PAPER ONLY)
    # --------------------------------------------------

    def place_order(self, order: Order) -> OrderResponse:
        if not self._logged_in:
            return OrderResponse(
                order_id="NA",
                status=OrderStatus.REJECTED,
                message="Not logged in",
            )

        if self.paper_mode:
            return OrderResponse(
                order_id="PAPER_ORDER",
                status=OrderStatus.FILLED,
                filled_price=order.price,
                message="Paper trade",
            )

        return OrderResponse(
            order_id="NA",
            status=OrderStatus.REJECTED,
            message="Live trading disabled",
        )

    def cancel_order(self, order_id: str) -> bool:
        return True if self.paper_mode else False

    def get_order_status(self, order_id: str) -> OrderResponse:
        return OrderResponse(
            order_id=order_id,
            status=OrderStatus.FILLED,
            message="Paper trade",
        )

    def get_account_balance(self) -> float:
        return 1_000_000.0 if self.paper_mode else 0.0

    def get_open_positions(self):

        return []

        # --------------------------------------------------

    # LIVE DATA (NOT SUPPORTED YET)
    # --------------------------------------------------

    def subscribe_live(self, Symbol: str):
        raise NotImplementedError(
            "Live data subscription not implemented for AngelOneBroker"
        )

    # -------------------------------------------------
    # HISTORICAL DATA LIMITS
    # -------------------------------------------------
    # Seconds to wait before asking again after "too many requests".
    busy_waits = (2, 5)

    def get_historical_limits(self) -> dict:
        """
        Return historical data limits per timeframe for AngelOne SmartAPI.
        """
        return dict(self.HISTORICAL_LIMITS)

    # --------------------------------------------------
    # HISTORICAL DATA (PHASE 10.10-C)
    # --------------------------------------------------

    def get_historical_candles(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
        *,
        provider_binding: ProviderInstrumentBinding | None = None,
        rejected: list | None = None,
    ) -> List[Candle]:
        """
        Fetch historical candles from AngelOne SmartAPI.

        A row that fails its checks stops the request, unless the caller passes
        `rejected`: then only that row is left out and (time, reason) is added to it.
        """

        if not self.enable_historical_api:
            raise RuntimeError(
                "AngelOne historical API disabled. "
                "Enable via enable_historical_api=True"
            )

        if not self.authenticated() or self._api is None:
            raise RuntimeError("AngelOne broker not logged in")

        # ---- AngelOne timeframe mapping ----
        interval_map = {
            "1m": "ONE_MINUTE",
            "3m": "THREE_MINUTE",
            "5m": "FIVE_MINUTE",
            "10m": "TEN_MINUTE",
            "15m": "FIFTEEN_MINUTE",
            "30m": "THIRTY_MINUTE",
            "1h": "ONE_HOUR",
            "1d": "ONE_DAY",
        }

        if timeframe not in interval_map:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        interval = interval_map[timeframe]

        # ---- AngelOne provider wall time (Asia/Kolkata) ----
        ist = pytz.timezone("Asia/Kolkata")
        start_dt = (
            ist.localize(start)
            if start.utcoffset() is None
            else start.astimezone(ist)
        )
        end_dt = (
            ist.localize(end)
            if end.utcoffset() is None
            else end.astimezone(ist)
        )

        # ---- Resolve AngelOne provider identity ----
        if provider_binding is None:
            # Legacy compatibility path. M9.3e will wire canonical
            # instrument resolution into the application/research path.
            symbol_token_map = self.config.symbol_token_map
            if symbol_token_map is None:
                raise RuntimeError(
                    "Angelone symbol toke map is not configured"
                )
            if symbol not in symbol_token_map:
                raise RuntimeError("error")
            exchange = self.config.exchange
            symbol_token = symbol_token_map[symbol]
        else:
            if not isinstance(
                provider_binding,
                ProviderInstrumentBinding,
            ):
                raise TypeError(
                    "provider_binding must be a "
                    "ProviderInstrumentBinding"
                )

            if provider_binding.provider != "angelone":
                raise ValueError(
                    "provider binding is not for AngelOne"
                )

            if provider_binding.provider_exchange is None:
                raise ValueError(
                    "AngelOne provider binding requires "
                    "provider_exchange"
                )

            # A single adapter call must stay inside one resolved
            # binding interval. M9.3e owns splitting a larger canonical
            # request across multiple effective-dated bindings.
            resolve_provider_bindings(
                instrument_id=provider_binding.instrument_id,
                provider="angelone",
                request=TimeRange(
                    start=start,
                    end=end,
                ),
                bindings=(provider_binding,),
            )

            exchange = provider_binding.provider_exchange
            symbol_token = (
                provider_binding.provider_instrument_id
            )

        query = {
            "exchange": exchange,
            "symboltoken": symbol_token,
            "interval": interval,
            "fromdate": start_dt.strftime("%Y-%m-%d %H:%M"),
            "todate": end_dt.strftime("%Y-%m-%d %H:%M"),
        }
        # Told there were too many requests: wait, then ask again.
        for wait in (*self.busy_waits, None):
            try:
                response = self._api.getCandleData(query)
                break
            except ProviderExpired as refused:
                record_refusal(symbol, refused.status, refused.code)
                self.logger.warning("AngelOne session rejected")
                self.disconnect("expired")
                raise RuntimeError("Provider authentication required") from None
            except ProviderRefused as refused:
                record_refusal(symbol, refused.status, refused.code, refused.too_many)
                if refused.too_many and wait:
                    time.sleep(wait)
                    continue
                self.logger.error("AngelOne historical fetch failed")
                raise RuntimeError("AngelOne historical data request failed") from None
            except Exception:
                record_refusal(symbol, None, "")
                self.logger.error("AngelOne historical fetch failed")
                raise RuntimeError("AngelOne historical data request failed") from None

        if isinstance(response, dict) and response.get("errorcode") in EXPIRED:
            record_refusal(symbol, None, response["errorcode"])
            self.logger.warning("AngelOne session rejected (code %s)", response["errorcode"])
            self.disconnect("expired")
            raise RuntimeError("Provider authentication required")
        if not isinstance(response, dict):
            raise RuntimeError("Invalid historical data response from AngelOne")

        # Only a short, well-formed provider code is repeated, never its free text.
        code = str(response.get("errorcode") or "")
        code = f" (code {code})" if re.fullmatch(r"[A-Z]{2}\d{4}", code) else ""

        if "data" not in response:
            raise RuntimeError("Missing data in AngelOne historical response" + code)

        data = response["data"]
        if not isinstance(data, list):
            raise RuntimeError("Invalid data in AngelOne historical response" + code)

        candles: List[Candle] = []

        for row in data:
            ts = None
            try:
                ts = datetime.fromisoformat(row[0])

                candles.append(
                    Candle(
                        timestamp=ts,
                        open=float(row[1]),
                        high=float(row[2]),
                        low=float(row[3]),
                        close=float(row[4]),
                        volume=float(row[5]),
                    )
                )
            except (ValueError, TypeError, IndexError, KeyError) as exc:
                if rejected is None:
                    raise
                rejected.append((ts, candle_fault(exc)))

        return candles

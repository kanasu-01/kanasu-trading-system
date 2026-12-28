"""Angel One quotes for several NSE stocks over one verified socket."""

from threading import Thread

from core.app.session_manager import provider
from core.logging.logger import get_logger
from core.market_data.angelone_live_market_data import quote_update
from core.market_data.angelone_verified_websocket import VerifiedSmartWebSocketV2

_NSE_CM, _QUOTE = 1, 2


class AngelOneTickFeed:
    """One connection. After it is lost, the owner makes a new one.

    The callbacks run on the socket's thread and must only hand the event on.
    """

    def __init__(self, config, auth_token, feed_token, on_open, on_update, on_lost,
                 socket_factory=VerifiedSmartWebSocketV2):
        self.config = config
        self.auth_token, self.feed_token = auth_token, feed_token
        self.on_open, self.on_update, self.on_lost = on_open, on_update, on_lost
        self.factory = socket_factory
        self.tokens = set()
        self.connected = False
        self.closed = False
        self.socket = None
        self.logger = get_logger(__name__)
        self.thread = Thread(target=self.run, name="kanasu-paper-feed", daemon=True)

    def start(self, tokens):
        self.tokens = set(tokens)
        provider.bind(self)
        self.thread.start()

    def subscribe(self, tokens):
        new = set(tokens) - self.tokens
        self.tokens |= new
        if new and self.connected:
            self._send(new)

    def _send(self, tokens):
        self.socket.subscribe(
            "kanasuPaper", _QUOTE, [{"exchangeType": _NSE_CM, "tokens": sorted(tokens)}]
        )

    def run(self):
        try:
            socket = self.factory(
                self.auth_token, self.config.api_key, self.config.client_id, self.feed_token,
                max_retry_attempt=0,
            )
            self.socket = socket
            socket.on_open = self._open
            socket.on_data = self._data
            socket.on_error = self._error
            socket.on_close = lambda *_: self._lost()
            if not self.closed:
                socket.connect()
        except Exception:  # noqa: BLE001 - reported as a lost connection
            self.logger.error("Angel One Paper price connection failed")
        finally:
            self._lost()

    def _open(self, _app):
        if self.closed:
            return
        self.connected = True
        self._send(self.tokens)
        self.on_open()

    def _data(self, _app, message):
        token = message.get("token") if isinstance(message, dict) else None
        if self.closed or token not in self.tokens:
            return
        try:
            update = quote_update(message, token)
        except ValueError:
            self.logger.error("Angel One sent an unreadable Paper price")
            return
        self.on_update(token, update)
        provider.received(update.timestamp)

    def _error(self, _app, error):
        if getattr(error, "status_code", None) in (401, 403):
            provider.expired(self.auth_token)
        self._lost()

    def _lost(self):
        if self.closed:
            return
        self.close()
        self.on_lost()

    def close(self):
        self.closed, self.connected = True, False
        socket, self.socket = self.socket, None
        if socket is not None:
            try:
                socket.close_connection()
            except Exception:  # noqa: BLE001 - already closed or never opened
                pass

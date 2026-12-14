"""Process-local broker ownership, independent of owner browser sessions."""

from threading import RLock
from weakref import WeakSet

from core.broker.angelone import AngelOneBroker
from core.broker.angelone_config import AngelOneConfig


class SessionManager:
    def __init__(
        self, broker_name, config=None, paper_mode=True, enable_historical=True
    ):
        self.broker_name = broker_name
        self.config = config
        self.paper_mode = paper_mode
        self.enable_historical = enable_historical
        self._broker = None
        self._lock = RLock()
        self._streams = WeakSet()
        self._adapters = WeakSet()
        self._disabled = False
        self._last_update = None

    def get_broker(
        self, config=None, *, factory=AngelOneBroker, historical=None, reconnect=False
    ):
        with self._lock:
            if self.broker_name != "ANGELONE" or not self.paper_mode:
                raise ValueError("Only simulated AngelOne trading is available.")
            if self._disabled and not reconnect:
                raise RuntimeError("Reconnect AngelOne before using provider data.")
            config = config or self.config or AngelOneConfig.load_from_env()
            historical = self.enable_historical if historical is None else historical
            broker = self._broker
            if (
                not reconnect
                and broker is not None
                and isinstance(broker, AngelOneBroker)
                and broker.authenticated()
                and broker.config == config
            ):
                if historical:
                    broker.enable_historical_api = True
                return broker
            broker = factory(
                config=config, paper_mode=True, enable_historical_api=historical
            )
            broker.login()
            self._disabled = False
            if isinstance(broker, AngelOneBroker):
                self._adapters.add(broker)
            self._broker = broker
            return broker

    def bind(self, stream):
        with self._lock:
            broker = self._broker
            if (
                broker
                and isinstance(broker, AngelOneBroker)
                and broker.authenticated()
                and (
                    broker.get_live_market_data_session()
                    == (stream.auth_token, stream.feed_token)
                )
            ):
                self._streams.add(stream)
                return True
            return False

    def tokens(self):
        with self._lock:
            if self._disabled or not self._broker:
                raise ConnectionError("Provider disconnected")
            return self._broker.get_live_market_data_session()

    def expired(self, token):
        with self._lock:
            for adapter in list(self._adapters):
                if adapter._auth_token == token:
                    adapter.disconnect("expired")

    def received(self, timestamp):
        self._last_update = timestamp

    def disconnect(self):
        with self._lock:
            self._disabled = True
            for adapter in list(self._adapters):
                adapter.disconnect()
            self._broker = None
            streams = list(self._streams)
        for stream in streams:
            stream.close()
            stream.auth_token = stream.feed_token = None

    def status(self):
        with self._lock:
            try:
                AngelOneConfig.load_from_env()
            except KeyError:
                authentication = "Not configured"
            else:
                authentication = (
                    "Authenticated"
                    if isinstance(self._broker, AngelOneBroker)
                    and self._broker.authenticated()
                    else "Authentication required"
                )
            return {
                "authentication": authentication,
                "connected": any(s.connected for s in self._streams),
                "last_update": self._last_update,
            }


provider = SessionManager("ANGELONE")

from dataclasses import dataclass
from datetime import datetime
from math import isfinite


@dataclass(frozen=True)
class LiveMarketUpdate:
    """
    Broker-neutral live market update.

    cumulative_volume is the source's cumulative traded volume for the
    current trading session.
    """

    timestamp: datetime
    price: float
    cumulative_volume: float
    sequence: int
    bid: float | None = None
    ask: float | None = None

    def __post_init__(self) -> None:
        if any(
            v is not None and (not isfinite(v) or v <= 0) for v in (self.bid, self.ask)
        ) or (self.bid and self.ask and self.bid > self.ask):
            raise ValueError("Invalid bid or ask")
        if self.timestamp.utcoffset() is None:
            raise ValueError("live market update timestamp must be timezone-aware")

        if not isfinite(self.price) or self.price <= 0:
            raise ValueError("live market update price must be finite and positive")

        if not isfinite(self.cumulative_volume) or self.cumulative_volume < 0:
            raise ValueError(
                "live market update cumulative volume must be finite "
                "and non-negative"
            )

        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 0
        ):
            raise ValueError(
                "live market update sequence must be a non-negative integer"
            )

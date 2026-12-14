from core.app.session_manager import provider
from core.broker.angelone import AngelOneBroker
from core.broker.angelone_config import (
    AngelOneConfig,
)
from core.broker.base_broker import BaseBroker


def create_angelone_broker(
    paper_mode: bool,
    enable_historical_api: bool,
) -> BaseBroker:

    config = AngelOneConfig.load_from_env()

    if not paper_mode:
        raise ValueError("Live trading is disabled.")
    broker = provider.get_broker(
        config, factory=AngelOneBroker, historical=enable_historical_api
    )

    return broker

# main.py (root)
import sys
from datetime import datetime

import pytz
from core.runtime.walk_forward_runtime import (
    run_walk_forward,
)
from core.backup.maintenance import lease
from core.config.app_config import AppConfig
from core.config.loaders import load_app_config
from core.config.paper_data_source import PaperDataSource
from core.config.runtime_mode import RuntimeMode
from core.logging.events import context, emit
from core.logging.log_config import configure_logging
from core.runtime.backtest_runtime import (
    run_backtest,
)
from core.config.backtest_config import (
    BacktestConfig,
    BACKTEST_CONFIG,
)
from core.strategies.strategy_factory import (
    create_strategy,
)
from core.runtime.runtime_context import RuntimeContext

from core.runtime.dataset_context import DatasetContext
from core.runtime.live_paper_session import (
    resolve_live_paper_session_window,
)
from core.runtime.live_paper_warmup import (
    load_live_paper_warmup,
)
from dotenv import load_dotenv
from core.runtime.paper_runtime import (
    run_live_paper_trading,
    run_paper_trading,
)

from core.market_data.mock_live_feed import (
    MockLiveFeed,
)
from core.market_data.angelone_live_candle_feed import (
    AngelOneLiveCandleFeed,
)
from core.broker.angelone import AngelOneBroker
from core.broker.angelone_config import AngelOneConfig

from core.market_data.csv_candle_loader import (
    load_candles_from_csv,
)
from core.market_data.historical_source_factory import (
    create_historical_source,
)

load_dotenv()



def main(app_config: AppConfig, backtest_config: BacktestConfig) -> None:
    if __name__ == "__main__":
        context.set(dict(environment={RuntimeMode.PAPER:"Paper Trading",
                         RuntimeMode.BACKTEST:"Backtesting",RuntimeMode.WALK_FORWARD:"WFA"}.get(app_config.runtime_mode,"System"),
                         strategy=backtest_config.strategy_name,instrument=backtest_config.symbol))

    # -------- MODE --------

    # -------- BACKTEST FLOW --------
    if app_config.runtime_mode == RuntimeMode.BACKTEST:

        historical_source = create_historical_source(app_config)
        strategy = create_strategy(backtest_config)
        run_backtest(
            historical_source=historical_source,
            strategy=strategy,
            config=backtest_config,
            runtime_context=RuntimeContext(
                risk_per_trade_pct=app_config.risk_per_trade_pct,
            ),
            dataset_context=DatasetContext(
                symbol=backtest_config.symbol,
                timeframe=backtest_config.timeframe,
                timezone=backtest_config.timezone,
            ),
        )

    elif app_config.runtime_mode == RuntimeMode.WALK_FORWARD:

        historical_source = create_historical_source(app_config)
        run_walk_forward(
            historical_source=historical_source,
            config=backtest_config,
            runtime_context=RuntimeContext(
                risk_per_trade_pct=app_config.risk_per_trade_pct,
            ),
        )

    elif app_config.runtime_mode == RuntimeMode.PAPER:

        strategy = create_strategy(backtest_config)

        runtime_context = RuntimeContext(
            risk_per_trade_pct=app_config.risk_per_trade_pct,
        )
        dataset_context = DatasetContext(
            symbol=backtest_config.symbol,
            timeframe=backtest_config.timeframe,
            timezone=backtest_config.timezone,
        )

        if app_config.paper_data_source == PaperDataSource.MOCK:
            candles = load_candles_from_csv(
                filepath=(
                    "data/mock_live/"
                    f"{backtest_config.symbol}_"
                    f"{backtest_config.timeframe}.csv"
                )
            )

            mock_feed = MockLiveFeed(
                candles=candles,
                interval_seconds=0.0,
            )

            run_paper_trading(
                feed=mock_feed,
                strategy=strategy,
                runtime_context=runtime_context,
                dataset_context=dataset_context,
                initial_capital=backtest_config.initial_capital,
            )

        elif app_config.paper_data_source == PaperDataSource.ANGELONE:
            ist = pytz.timezone("Asia/Kolkata")
            current_time = datetime.now(ist)
            session_window = resolve_live_paper_session_window(
                current_time=current_time,
                session_start=app_config.paper_session_start,
                session_end=app_config.paper_session_end,
            )

            historical_source = create_historical_source(
                app_config
            )

            history_bars = load_live_paper_warmup(
                app_config=app_config,
                historical_source=historical_source,
                strategy=strategy,
                dataset_context=dataset_context,
                current_time=current_time,
                session_start=session_window.start,
            )

            angelone_config = AngelOneConfig.load_from_env()

            broker = AngelOneBroker(
                config=angelone_config,
                paper_mode=True,
                enable_historical_api=False,
                login_retry_attempts=(
                    app_config.broker_retry_attempts
                ),
                login_retry_delay_seconds=(
                    app_config.broker_retry_delay_sec
                ),
            )
            broker.login()

            auth_token, feed_token = (
                broker.get_live_market_data_session()
            )

            # Historical warm-up, broker login, and token acquisition may
            # take long enough to cross the configured session boundary.
            # Revalidate immediately before admitting the live feed/runtime.
            current_time = datetime.now(ist)
            session_window = resolve_live_paper_session_window(
                current_time=current_time,
                session_start=app_config.paper_session_start,
                session_end=app_config.paper_session_end,
            )

            feed = AngelOneLiveCandleFeed(
                config=angelone_config,
                auth_token=auth_token,
                feed_token=feed_token,
                symbol=backtest_config.symbol,
                timeframe=backtest_config.timeframe,
                session_start=app_config.paper_session_start,
            )

            run_live_paper_trading(
                feed=feed,
                strategy=strategy,
                runtime_context=runtime_context,
                dataset_context=dataset_context,
                session_end=session_window.end,
                now=lambda: datetime.now(ist),
                reconnect_attempts=app_config.broker_retry_attempts,
                reconnect_delay_seconds=(
                    app_config.broker_retry_delay_sec
                ),
                clock_interval_seconds=(
                    app_config.paper_clock_interval_sec
                ),
                initial_capital=backtest_config.initial_capital,
                history_bars=history_bars,
                historical_source=historical_source,
            )

        else:
            raise ValueError(
                f"Unsupported paper data source: "
                f"{app_config.paper_data_source}"
            )

    elif app_config.runtime_mode == RuntimeMode.LIVE:

        run_live_trading()

    else:

        raise ValueError(f"Unsupported runtime mode: " f"{app_config.runtime_mode}")


def run_live_trading():

    print("\n=== LIVE MODE NOT IMPLEMENTED ===")


def run_configured_application() -> None:
    main(
        app_config=load_app_config(),
        backtest_config=BACKTEST_CONFIG,
    )


if __name__ == "__main__":

    log = configure_logging()
    try:
        with lease():
            run_configured_application()
    except Exception:
        emit("application_error", "ERROR")
        print("Kanasu startup failed. Check Logs & Diagnostics.")
        sys.exit(1)
    finally:
        log.stop()

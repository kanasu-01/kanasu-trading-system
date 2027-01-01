"""Structured events for API requests, Python loggers and background activities."""

import hashlib
import logging
import re
import os
import queue
import sqlite3
import sys
from types import MappingProxyType
import threading
import time
from contextvars import ContextVar
from functools import wraps
from uuid import uuid4

from core.logging.storage import LogStore
from core.runtime.activity import Cancelled

# These are server-authored messages. Never interpolate request data, exception
# text, provider responses, credentials, logger arguments or arbitrary extras.
MESSAGES = {
    "startup": "Kanasu started",
    "backup_failed": "Backup or recovery failed. Check storage, permissions and backup history.",
    "operation": "Operation completed",
    "application_error": "Operation failed. Check activity state before continuing.",
    "invalid_request": "Request validation failed",
    "conflict": "Request declined. Check current state or configuration.",
    "missing": "Requested record unavailable",
    "browser_error": "Workspace could not be displayed",
    "connection_lost": "Browser lost contact with Kanasu",
    "database_error": "Research database check failed",
    "storage_error": "Application storage unavailable",
    "history_error": "Historical storage check failed",
    "history_missing": "Required historical coverage is unavailable",
    "history_failed": "Historical retrieval failed",
    "block_failed": "A historical download block failed. The other blocks continue.",
    "block_stopped": "Historical download stopped after three failed blocks in a row.",
    "broker_auth": "Provider authentication failed",
    "broker_refused": "A broker request was refused or failed",
    "market_gap": "Market data interrupted. Reconciliation required.",
    "protection_only": "Reconciliation failed. Entry restrictions remain in force.",
    "paper_failed": "Paper Trading stopped with a runtime failure",
    "persistence_failed": "Paper campaign terminal state could not be saved",
    "backtest_execution_failed": "Backtest execution failed",
    "result_unverified": "Saved Backtest verification failed",
    "interrupted": "Interrupted activity detected at startup",
    "check": "Recovery check started",
    "verified": "Recovery check succeeded",
    "check_failed": "Recovery check failed. Intervention required.",
    "runtime": "Runtime event",
    "runtime_error": "Runtime operation failed",
    "strategy_signal": "Strategy signal received",
    "entry": "Simulated entry",
    "exit": "Simulated position closed",
    "schedule_missed": "Scheduled work was missed. Check coverage and recovery requirements.",
    "schedule_failed": "Scheduled work failed. Check permissions and previous output.",
    "activity_retry": "Recovery requested using saved configuration",
    "activity_failed": "Activity failed. Check inputs, saved results and storage before retrying.",
    "activity_cancelled": "Activity cancelled. Completed results are preserved.",
    "activity_started": "Activity started",
    "activity_completed": "Activity completed",
    "request": "Request received",
    "stream_retry": "Market data reconnection attempted",
    "stream_failed": "Market data reconnection failed",
    "stream_update": "Market data received after reconnect",
    "service_failure": "Service status could not be verified",
    "log_failure": "Technical logging interrupted. Some records may be missing.",
}
REJECTIONS = (
    "Drawdown limit reached",
    "Invalid entry price or stop",
    "Stop is not below actual entry fill",
    "Invalid quantity",
    "Insufficient cash",
    "Portfolio risk limit",
)
for n, reason in enumerate(REJECTIONS):
    MESSAGES[f"rejected_{n}"] = "Trade rejected · " + reason
# Why one downloaded candle was left out, by event code.
CANDLE_FAULTS = {
    "candle_high": "High price cannot be lower than open / close",
    "candle_low": "Low cannot be higher than open / close.",
    "candle_range": "High and low must include open and close.",
    "candle_volume": "Volume cannot be negative.",
    "candle_finite": "OHLCV values must be finite.",
    "candle_time": "The candle time had no time zone.",
    "candle_twice": "Two different candles arrived for one time.",
    "candle_forming": "Still forming or awaiting publication.",
    "candle_values": "The values are not valid.",
    "candle_row": "The row could not be read.",
}
MESSAGES.update({
    code: "Downloaded candle left out · " + text for code, text in CANDLE_FAULTS.items()
})

context = ContextVar("diagnostics", default=MappingProxyType({}))
_current = None


def reference(value):
    """Only known catalogue values and generated identifiers can be displayed
    verbatim. Correlate other identifiers by a stable opaque fingerprint."""
    if value is None:
        return None
    if isinstance(value, str) and (
        value in ("sma_crossover", "pivotboss", "sma-crossover-v1", "RELIANCE")
        or re.fullmatch(
            r"(?:sha256:)?[a-f0-9]{64}|[a-f0-9]{32}|[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}|paper-(?:mock|live)-[0-9]{8}-[0-9]{6}-RELIANCE-[0-9a-f]{8}",
            value,
        )
    ):
        return value
    return "ref-" + hashlib.sha256(str(value).encode()).hexdigest()[:20]


def diagnostics():
    return _current


def emit(code, severity="INFO", *, subject=None, transition=None, **fields):
    if _current:
        _current.submit(code, severity, subject, transition, context.get() | fields)


def check(subject, service, outcome=None, **fields):
    """Called only by the component that owns the check. No client-supplied outcomes."""
    code, state = {
        None: ("check", "Recovering"),
        True: ("verified", "Resolved"),
        False: ("check_failed", "Action Required"),
    }[outcome]
    emit(
        code,
        "ERROR" if outcome is False else "INFO",
        subject=subject,
        transition=state,
        service=service,
        **fields,
    )


class Diagnostics(logging.Handler):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.pending = queue.Queue(2048)
        self.write_failed = self.cleanup_failed = False
        self.dropped = 0
        self.debug = {}
        self.recent = {}
        self.writer_lock = threading.Lock()
        self.worker = threading.Thread(
            target=self.run, daemon=True, name="technical-log"
        )
        self.previous = []

    def start(self):
        global _current
        _current = self
        for name in ("api", "core", "__main__"):
            logger = logging.getLogger(name)
            self.previous.append((logger, logger.level, logger.propagate))
            logger.setLevel(logging.DEBUG)
            logger.addHandler(self)
            logger.propagate = False
        self.worker.start()

    def stop(self):
        global _current
        for logger, level, propagate in self.previous:
            logger.removeHandler(self)
            logger.setLevel(level)
            logger.propagate = propagate
        _current = None
        self.pending.put(None)
        self.worker.join()

    def submit(self, code, severity, subject, transition, fields):
        try:
            module = fields.get("module", "api")
            now = self.store.clock()
            if severity == "DEBUG" and not any(
                until > now and (module == name or module.startswith(name + "."))
                for name, until in self.debug.items()
            ):
                return
            request = reference(fields.get("request"))
            activity = reference(fields.get("activity"))
            if not subject:
                subject = request or activity
                if not subject and severity in ("ERROR", "CRITICAL"):
                    subject = uuid4().hex
            event = dict(
                timestamp=now,
                severity=severity,
                code=code,
                message=MESSAGES[code],
                module=module,
                service=fields.get("service", "Kanasu Server"),
                environment=fields.get("environment", "System"),
                request=request,
                activity=activity,
                strategy=reference(fields.get("strategy")),
                revision=reference(fields.get("revision")),
                instrument=reference(fields.get("instrument")),
                notification=reference(fields.get("notification")),
                operation=fields.get("operation"),
                http_status=fields.get("http_status"),
                line=fields.get("line"),
                category=fields.get("category"),
                subject=reference(subject),
                transition=transition,
            )
            # Leave queue headroom for failures during market bursts.
            if (
                severity in ("DEBUG", "INFO")
                and not transition
                and self.pending.qsize() >= 1792
            ):
                self.dropped += 1
                return
            self.pending.put_nowait(event)
        except Exception:
            self.dropped += 1

    def emit(self, record):
        # Project existing Python events onto a closed vocabulary. Neither
        # getMessage() nor traceback formatting is safe at this boundary.
        msg = record.msg if isinstance(record.msg, str) else ""
        code = "runtime_error" if record.levelno >= logging.ERROR else "runtime"
        if msg.startswith("TRADE REJECTED | ") and msg[17:] in REJECTIONS:
            code = f"rejected_{REJECTIONS.index(msg[17:])}"
        elif msg.startswith("STRATEGY SIGNAL"):
            code = "strategy_signal"
        elif msg.startswith("LONG ENTRY"):
            code = "entry"
        elif msg.startswith("POSITION CLOSED"):
            code = "exit"
        elif msg.startswith("Security "):
            code = "storage_error"
        elif msg.startswith("Saved Backtest verification"):
            code = "result_unverified"
        elif msg.startswith("Backtest API execution"):
            code = "backtest_execution_failed"
        elif msg.startswith("LIVE PAPER RECONCILIATION"):
            code = "protection_only"
        elif msg.startswith(("LIVE PAPER TRADING FAILED", "PAPER TRADING FAILED")):
            code = "paper_failed"
        elif "STARTED |" in msg:
            code = "activity_started"
        elif "COMPLETED |" in msg:
            code = "activity_completed"
        # Other handlers on the same application logger must only see the
        # projection too, including when the event is sampled or suppressed.
        exc = record.exc_info[1] if record.exc_info else None
        record.msg, record.args = MESSAGES[code], ()
        record.exc_info = record.exc_text = record.stack_info = None
        module = (
            record.name
            if record.name in sys.modules or record.name in self.debug
            else record.name.split(".")[0]
        )
        if module.startswith("core.security"):
            module = "core.security"
        if record.levelno == logging.INFO and code not in (
            "activity_started",
            "activity_completed",
        ):
            key = (module, code)
            now = time.monotonic()
            if self.recent.get(key, 0) > now:
                return
            self.recent[key] = now + 2
        severity = record.levelname
        if code in ("protection_only", "result_unverified") or msg.startswith(
            "Backtest runtime failure"
        ):
            severity = "CRITICAL"
        fields = context.get() | dict(module=module, line=record.lineno)
        if exc is not None:
            fields["category"] = category(exc)
        if module.startswith("core.market_data"):
            fields["service"] = "Live Market Data"
        if code == "protection_only":
            self.submit(
                code,
                severity,
                "gap-" + str(fields.get("activity")),
                "Action Required",
                fields,
            )
        else:
            self.submit(code, severity, None, None, fields)

    @property
    def failed(self):
        return self.write_failed or self.cleanup_failed

    def maintain(self):
        try:
            with self.writer_lock:
                self.store.maintain()
                self.cleanup_failed = False
        except Exception:
            self.cleanup_failed = True

    def run(self):
        self.maintain()
        deadline = time.monotonic() + 60
        while True:
            if time.monotonic() >= deadline:
                self.maintain()
                deadline = time.monotonic() + 60
            try:
                first = self.pending.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                continue
            batch = [first]
            while (
                batch[-1] is not None and len(batch) < 32 and not self.pending.empty()
            ):
                batch.append(self.pending.get_nowait())
            closing = batch[-1] is None
            try:
                data = batch[:-1] if closing else batch
                if data:
                    with self.writer_lock:
                        self.store.write(data)
                    if self.write_failed:
                        self.write_failed = False
                        # The failed write could not log its own incident. Record
                        # the gap and the verified next write together.
                        emit(
                            "log_failure",
                            "ERROR",
                            subject="writer",
                            service="Technical logs",
                        )
                        check("writer", "Technical logs")
                        check("writer", "Technical logs", True)
            except Exception:
                self.write_failed = True
                self.dropped += len(batch)
            finally:
                for _ in batch:
                    self.pending.task_done()
            if closing:
                return


def category(exc):
    for kind in (
        TimeoutError,
        ConnectionError,
        sqlite3.Error,
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
    ):
        if isinstance(exc, kind):
            return kind.__name__
    return "Unexpected"


def configure_logging(log_dir=None):
    recorder = Diagnostics(
        LogStore(log_dir or os.getenv("KANASU_LOG_DIR", "data/diagnostics"))
    )
    recorder.start()
    emit("startup")
    return recorder


_lock = threading.Lock()
_activity = {}


def activity_info(service):
    with _lock:
        return _activity.get(service, (0, None, None))


def monitored(service, environment=None):
    """Observe an existing synchronous activity without invoking or retrying it."""

    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            scope = context.get().copy()
            scope.update(service=service, module=fn.__module__)
            if environment:
                scope["environment"] = environment
            if not scope.get("activity"):
                scope["activity"] = uuid4().hex
            token = context.set(scope)
            with _lock:
                count, last, ok = _activity.get(service, (0, None, None))
                _activity[service] = count + 1, last, ok
            success = False
            try:
                level = "DEBUG" if service == "Historical Data" else "INFO"
                emit("activity_started", level)
                result = fn(*args, **kwargs)
                success = getattr(result, "state", None) not in (
                    "FAILED",
                    "INTERRUPTED",
                )
                if success:
                    emit("activity_completed", level)
                else:
                    emit("runtime_error", "ERROR")
                return result
            except Cancelled:
                success = True
                raise
            except Exception as exc:
                emit(
                    "history_failed"
                    if service == "Historical Data"
                    else "runtime_error",
                    "CRITICAL" if isinstance(exc, sqlite3.Error) else "ERROR",
                    category=category(exc),
                )
                raise
            finally:
                with _lock:
                    count, last, _ = _activity[service]
                    _activity[service] = (
                        count - 1,
                        time.time() if success else last,
                        success,
                    )
                context.reset(token)

        return wrapped

    return decorate

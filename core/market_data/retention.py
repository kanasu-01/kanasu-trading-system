"""Explicit removal of reviewed primary history. Legacy stores are never rewritten."""

from pydantic import Field

from core.market_data.archive import Dataset, audit_event, combine, permit, rights
from core.market_data.market_store import read
from core.market_data.reference import Record, Text
from core.research.activities import (
    ACTIVE,
    Conflict,
    configuration,
    encode,
    fingerprint,
    now,
)


class Removal(Record):
    datasets: tuple[Dataset, ...] = Field(min_length=1, max_length=100)
    confirmation: Text | None = None


def references(db, dataset, versions):
    """Protect exact pins and conservatively hold unresolved trial and selection dependencies."""
    key = dataset.instrument
    protected = []
    active = False
    for row in db.execute("SELECT * FROM activity_attempts"):
        payload = configuration(row)
        for record in [payload, payload.get("preparation") or {}, *payload.get("selected", [])]:
            market = record.get("market") or {}
            pin = market.get("archive")
            if pin and versions.intersection(pin["versions"]):
                protected.append(row["id"])
                active |= row["state"] in ACTIVE
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='backtest_batches'").fetchone():
        from core.research.backtest_batch import batch_configuration

        for batch in db.execute("SELECT * FROM backtest_batches"):
            for record in batch_configuration(batch)["selected_markets"]:
                pin = record["market"].get("archive")
                if pin and versions.intersection(pin["versions"]):
                    protected.append(batch["id"])
    for trial, state in db.execute(
        """SELECT t.trial_id,j.state FROM trials t LEFT JOIN research_jobs j
            ON t.trial_id=j.trial_id WHERE t.instrument_id=?""",
        (key,),
    ):
        protected.append(trial)
        active |= state in ("RUNNING", "QUEUED")
    for (name,) in db.execute(
        "SELECT DISTINCT key FROM market_versions WHERE key NOT IN ('catalogue','checks')"
    ):
        saved = read(db, name)
        choice = saved.get("request", {})
        if choice.get("deleted"):
            continue
        s = choice.get("selection") or {}
        resolved = saved.get("preview") or {}
        execution = resolved.get("execution") or {}
        if key in (
            s.get("signal"),
            s.get("execution"),
            execution.get("id"),
            saved.get("market", {}).get("execution"),
        ):
            protected.append(name)
    return sorted(set(protected)), active


def remove(service, request, activities):
    if len(set(request.datasets)) != len(request.datasets):
        raise Conflict("Choose each dataset once.")
    confirm = bool(request.confirmation)
    with (
        service.store.connection(True) as db,
        service.archive.connection(confirm) as prices,
    ):
        if prices is None:
            raise Conflict("No primary records selected.")
        tasks = [
            t
            for j in activities(db)
            if j["state"] in ("queued", "running", "paused", "interrupted")
            for t in j["tasks"]
        ]
        review = []
        pending = []
        allowed = True
        for d in request.datasets:
            grant = rights(d.source)
            directive = grant.get("mandatory_removal", {}).get(d.instrument)
            if not (
                isinstance(directive, str)
                and directive.strip()
                and grant.get("retain") is False
            ):
                permit(d, "retain", "use")
                directive = None
            versions = {}
            dates = []
            for row in prices.execute(
                "SELECT * FROM historical_events WHERE dataset=? ORDER BY revision",
                (d.key,),
            ):
                event = audit_event(row)
                if event.get("removed"):
                    continue
                versions[row[0]] = row[4]
                if event["changes"]:
                    dates.append(row[2])
                pending.append((row[:3], row[4], directive))
            if not dates:
                raise Conflict("Dataset changed. Inspect storage again.")
            deps, busy = references(db, d, set(versions))
            busy |= any(
                t["instrument"] == d.instrument and t["source"] == d.source
                for t in tasks
            )
            allowed &= not busy and (not deps or directive is not None)
            review.append(
                dict(
                    **d.model_dump(),
                    first=min(dates),
                    last=max(dates),
                    revisions=list(versions),
                    dependencies=deps,
                    busy=busy,
                    license_notice=directive,
                    identity=fingerprint(encode(versions)),
                )
            )
        token = fingerprint(encode(review))
        if confirm:
            if token != request.confirmation or not allowed:
                raise Conflict(
                    "Dependencies or data changed. Inspect the affected work before deletion."
                )
            prices.execute("PRAGMA secure_delete=ON")
            for (rev, key, day), digest, directive in pending:
                event = dict(
                    at=now(),
                    reason="License removal" if directive else "Owner deletion",
                    changes=[],
                    removed=digest,
                    license=directive,
                )
                prices.execute(
                    "UPDATE historical_events SET payload=?,digest=? WHERE revision=?",
                    (encode(event), fingerprint(encode([rev, key, day, event])), rev),
                )
            combine.cache_clear()
        return dict(
            affected=review,
            allowed=allowed,
            confirmation=token,
            deleted=confirm,
            consequence="Original prices and prior versions will be removed. Recovery requires an authorized backup. License removal can prevent reproduction. Review independent copies separately.",
        )


def pinned_records(payload):
    return [payload, payload.get("preparation") or {}, *payload.get("selected", [])]


def pin_rows(history, payload):
    """Revision and stored digest of every pinned price row. Removing prices changes the
    digest, so this is enough to confirm, under a write lock, what was checked before it."""
    revisions = sorted({
        revision for record in pinned_records(payload)
        for revision in ((record.get("market") or {}).get("archive") or {}).get("versions", ())
        if revision
    })
    found = {}
    if history is not None:
        for start in range(0, len(revisions), 500):
            part = revisions[start:start + 500]
            marks = ",".join("?" * len(part))
            found.update(history.execute(
                f"SELECT revision,digest FROM historical_events WHERE revision IN ({marks})", part
            ).fetchall())
    return found


def check_pins(history, payload, *, research, restoring=False):
    """Run on consistent backup cuts and on admission. It rebuilds every pinned candle, so
    a large test takes minutes: do not hold the research write lock around it."""
    for record in pinned_records(payload):
        market = record.get("market") or {}
        pin = market.get("archive")
        if not pin:
            continue
        if history is None:
            raise Conflict("Missing historical archive.")
        removed = False
        for revision in pin["versions"]:
            if revision == 0:
                continue
            row = history.execute(
                "SELECT * FROM historical_events WHERE revision=?", (revision,)
            ).fetchone()
            if not row:
                raise Conflict("Missing historical revision.")
            event = audit_event(row)
            d = Dataset.model_validate_json(row[1])
            if not (
                d.instrument == market["signal"]
                and d.source == pin["source"]
                and d.basis == "raw"
                and d.interval in ("1m", market["interval"])
            ):
                raise Conflict("Historical reference changed.")
            if event.get("removed"):
                if not (restoring and event.get("license")):
                    raise Conflict("Prices removed. Saved evidence remains available.")
                removed = True
        release = read(research, "catalogue", market["version"])
        if not release:
            raise Conflict("Missing historical reference release.")
        if not removed:
            verify_inputs(history, release, market, pin)


def verify_inputs(history, release, market, pin):
    """Rebuild the recorded candles on the pinned database cut, including legacy inputs."""
    from core.market_data.admission import identify, standalone_archive_evidence
    from core.market_data.archive import Archive
    from core.market_data.history_plan import inspect
    from core.market_data.reference import Catalogue, Period

    book = Catalogue.model_validate(release["catalogue"])
    (coverage,) = market["data"]
    period = Period(start=coverage["start"], end=coverage["end"])
    dataset = Dataset(
        instrument=market["signal"], source=pin["source"], interval=market["interval"]
    )
    if market.get("standalone_candles"):
        observed = standalone_archive_evidence(Archive, history, book, dataset, market, pin["revision"])
    else:
        observed = inspect(
            Archive, history, book, dataset, period, revision=pin["revision"],
            require_trading_terms=not market.get("defer_fill_terms"),
        )
    if identify(observed) != pin:
        raise Conflict("Historical prices differ from the saved research inputs.")

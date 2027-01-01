"""Preview and submit explicit historical trials through the common Study queue."""

from datetime import UTC, datetime, time, timedelta

from fastapi import APIRouter, Request

from api import backtest_application
from api.models.backtest_models import BacktestRunRequest
from api.models.backtesting_workflow import Plan, SaveResultParameters, StartSetup, Submission
from api.routes.activities import Identity, describe, workers
from api.strategy_research import ensure_current, register_fixed_trial
from core.market_data.backtest_preparation import (
    PreparationUnavailable,
    prepare_market,
    verify_calendar_days,
)
from core.market_data.historical_coverage import TimeRange
from core.market_data.market_store import group_members
from core.market_data.reference import IST
from core.research.registered_study_registration import DEFAULT_RESEARCH_MAX_TRIALS_PER_REVISION
from core.research.activities import Conflict, encode, fingerprint
from core.research.backtest_batch import batch_configuration, describe_batch, read_batch
from core.security.store import security_store
from core.strategies.saved_strategy import SavedStrategy
from core.strategies.library import Selection, identities, load

router = APIRouter(prefix="/api/backtesting")


@router.get("/setups")
def named_setups(request: Request):
    book, _ = workers(request).market.current()
    listings = {item.id: item.symbol for item in book.listings} if book else {}
    with security_store().transaction() as (db, _):
        result = []
        for identity in identities(db):
            _, strategy = load(db, identity)
            if not strategy or strategy.state != "Current":
                continue
            for key, versions in strategy.setups.items():
                for index, setup in enumerate(versions, 1):
                    _, rules, values = setup.bind(strategy.at(setup.revision))
                    result.append({
                        **setup.model_dump(mode="json"), "strategy": str(identity),
                        "setup": str(key), "version": index,
                        "symbol": listings.get(setup.signal, setup.signal),
                        "execution_symbol": listings.get(rules.execution, rules.execution),
                        "underlying_symbol": listings.get(setup.underlying, setup.underlying),
                        "values": values,
                    })
    return result


def chosen_setup(body):
    with security_store().transaction() as (db, _):
        _, item = load(db, body.strategy)
        if not item or item.state != "Current":
            raise Conflict("Select a current strategy setup.")
        return item.setup_at(body.setup, body.version)


def setup_request(service, body, *, instrument=None, current=None):
    """The request for a setup, or for one stock of a setup that has several."""
    setup = chosen_setup(body)
    if instrument:
        setup = setup.single(instrument)
    book, version = current or service.market.current()
    if not book:
        raise Conflict("Load verified historical market records in Market Data.")
    listing = next((i for i in book.listings if i.id == setup.signal and i.exchange == setup.exchange), None)
    if listing is None:
        raise Conflict("Verify the setup's listing in Market Data.")
    today = datetime.now(IST).date()
    if body.last > today:
        raise Conflict("Choose completed trading dates.")
    sessions = [
        s for s in book.sessions if not s.instrument and s.exchange == setup.exchange
        and s.segment == listing.segment and (s.continuous or s.phase == "Holiday")
        and body.first <= s.start.astimezone(IST).date() <= body.last
    ]
    trading = [s for s in sessions if s.continuous]
    start = datetime.combine(body.first, time(), IST)
    end = datetime.combine(body.last + timedelta(days=1), time(), IST)
    try:
        verify_calendar_days(sessions, body.first, body.last)
        if trading:
            start, end = min(s.start for s in trading), max(s.end for s in trading)
    except Conflict:
        pass
    symbol = listing.symbol
    request = BacktestRunRequest(
        symbol=symbol, instrument_id=setup.signal,
        timeframe=setup.settings.resolution or setup.interval, strategy_id=str(body.strategy),
        start=start, end=end, timezone="Asia/Kolkata", initial_capital=setup.capital,
        strategy_params=Selection(identity=body.strategy, revision=setup.revision, setup=body.setup,
                                  setup_revision=body.version, execution=setup.settings,
                                  instrument=instrument),
    )
    return request, version


@router.post("/setups/start", status_code=202)
def start_named_setup(request: Request, body: StartSetup, request_id: Identity):
    service = workers(request)
    if len((setup := chosen_setup(body)).stocks) > 1:
        from api import stock_runs

        try:
            return stock_runs.start(service, request_id, body, setup)
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
    key = str(request_id)
    inputs = body.model_dump(mode="json")
    if existing := service.store.existing(key):
        from core.research.activities import configuration

        if configuration(existing).get("named_setup") != inputs:
            raise Conflict("This request already belongs to another Backtest.")
        return describe(existing, service)
    try:
        resolved, market_version = setup_request(service, body)
        row = service.submit(key, resolved, named_setup=inputs, market_version=market_version)
        return describe(row, service)
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


def population(service, plan):
    """Resolve an explicit target list or a verified common-market universe."""
    if not plan.universe:
        return [(test, None) for test in plan.tests]
    scope = plan.universe
    book, _ = service.market.current()
    if book is None:
        raise Conflict("Verify market records before expanding the universe.")
    group = ()
    if scope.group:
        with service.store.connection() as db:
            group = group_members(db, scope)
    rows = {}
    for template in plan.tests:
        period = TimeRange(template.start, template.end)
        if scope.index:
            memberships = [
                (item, state.applied_range, state.snapshot)
                for state in book.universe(scope.index, period)
                for item in state.snapshot.members
            ]
        else:
            members = group or {
                item.id for item in book.listings
                if (item.exchange, item.segment) == (scope.exchange, scope.segment)
                and item.kind != "Index" and item.start < period.end and period.start < item.end
            }
            memberships = [(key, period, None) for key in sorted(members)]
        for instrument, applicable, membership in memberships:
            listings = [
                item for item in book.listings
                if item.id == instrument and item.start < applicable.end and applicable.start < item.end
            ]
            if not listings:
                test = template.model_copy(update={"instrument_id": instrument, "symbol": instrument})
            else:
                listing = max(listings, key=lambda item: item.start)
                test = template.model_copy(update={
                    "instrument_id": instrument, "symbol": listing.symbol,
                    "start": applicable.start, "end": applicable.end,
                })
            key = (encode(test.model_dump(mode="json")), membership.snapshot_id if membership else None)
            rows[key] = (test, membership)
            if len(rows) > DEFAULT_RESEARCH_MAX_TRIALS_PER_REVISION:
                raise Conflict("This Study request is too large. Split the planned population.")
    if not rows:
        raise Conflict("No verified universe members for the selected periods.")
    return list(rows.values())


def preview(service, plan):
    study = service.catalog.load_study(plan.study)
    if not study or study.archived:
        raise Conflict("Choose an active Study.")
    if not service.binding or not service.executor or not service.wfa:
        raise Conflict("Configure verified historical research bindings before Backtesting.")
    rows, ready = [], {}
    for i, (test, membership) in enumerate(population(service, plan)):
        row = {"id": i, "symbol": test.symbol, "start": test.start.isoformat(),
               "end": test.end.isoformat(), "resolution": test.timeframe,
               "revision": test.strategy_params.revision,
               "parameter_set": str(test.strategy_params.selected or ""),
               "capital": test.initial_capital, "instrument": test.instrument_id,
               "membership": membership.snapshot_id if membership else None}
        try:
            with security_store().transaction() as (db, _):
                binding = test.strategy_params.bind(db)
            market = prepare_market(service, test, binding)
        except (Conflict, ValueError) as exc:
            # Shared persistence/I/O failures propagate instead of looking like a valid subset.
            row.update(state="Blocked", reason=str(exc))
            row["recoverable"] = isinstance(exc, PreparationUnavailable) or any(
                word in str(exc).lower() for word in ("history", "coverage", "historical observations")
            )
            if isinstance(exc, PreparationUnavailable):
                row["recovery"] = {"start": exc.start.isoformat(), "end": exc.end.isoformat()}

        else:
            ready[i] = (test, binding, market, membership)
            historical = market["historical_plan"]
            warmup = historical["warmup"]
            row.update(state="Ready", fingerprint=fingerprint(encode(
                {"binding": binding.model_dump(mode="json"), "market": market}
            )), preparation=warmup and {"start": warmup["start"], "end": warmup["end"]})
        rows.append(row)
    public = {"tests": rows, "ready": len(ready), "total": len(rows),
              "risk": service.config.risk_per_trade_pct}
    public["preview"] = fingerprint(encode(public | {"plan": plan.model_dump(mode="json")}))
    return public, ready, study


def submit(service, key, body, *, original=None):
    plan_json = body.plan.model_dump(mode="json")
    selected = sorted(set(body.selected))
    if len(selected) != len(body.selected):
        raise Conflict("Choose each ready combination once.")

    def existing(db):
        row = db.execute("SELECT * FROM backtest_batches WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        payload = batch_configuration(row)
        if (payload["plan"], payload["selected"], payload["preview"]["preview"]) != (
            plan_json, selected, body.preview
        ):
            raise Conflict("This request already belongs to another Backtest batch.")
        return describe_batch(db, row, payload)

    with service.store.connection() as db:
        if result := existing(db):
            return result
    if original is None:
        public, ready, study = preview(service, body.plan)
    else:
        public, ready, study = original
    if public["preview"] != body.preview or not set(selected) <= ready.keys():
        raise Conflict("Readiness changed. Check the current plan and choose ready tests.")
    identity = backtest_application.GitSoftwareIdentityProvider().resolve()
    if not identity.is_exact:
        raise Conflict("Registered Backtesting requires a verified clean software revision.")
    members, pins = [], []
    stamp = datetime.now(UTC)
    with security_store().transaction() as (security, _):
        for i in selected:
            test, binding, market, membership = ready[i]
            strategy = SavedStrategy(binding, market)
            if original is None:
                ensure_current(strategy, security)
            else:
                from core.strategies.library import load

                _, strategy_record = load(security, binding.selection.identity)
                if not strategy_record or strategy_record.state != "Current":
                    raise Conflict("Restore the saved strategy before reproducing its result.")
            pins.append({"market": market})
            prep = market["historical_plan"]["warmup"]
            if prep:
                pins.append({"market": prep["market"]})
            revision, trial = register_fixed_trial(
                service, f"{key}/{i}", study, test, binding, market,
                identity, stamp, membership=membership,
            )
            # Exercise the same authoritative provider and preparation path the worker uses.
            authority = service.wfa.service
            inputs = authority._resolve_inputs(authority.plan_resolver.resolve(trial.trial_id))
            if original is None:
                ensure_current(inputs.strategy, security)
            members.append({"choice": i, "revision": revision, "trial": trial.trial_id,
                            "request": test.model_dump(mode="json")})
        payload = {"plan": plan_json, "selected": selected, "members": members,
                   "preview": public, "selected_markets": pins, "software": identity.repository_revision}
        raw = encode(payload)
        from core.market_data.retention import check_pins

        with service.store.connection(True) as db:
            if result := existing(db):
                return result
            if db.execute(
                "SELECT 1 FROM activity_attempts WHERE id=? UNION ALL "
                "SELECT 1 FROM activity_batch_requests WHERE id=?",
                (key, key),
            ).fetchone():
                raise Conflict("This identifier belongs to another research request.")
            active = db.execute(
                "SELECT archived FROM studies WHERE study_id=?", (body.plan.study,)
            ).fetchone()
            if active is None or active[0]:
                raise Conflict("Choose an active Study.")
            with service.history.archive.connection() as historical:
                check_pins(historical, {"selected": pins}, research=db)
            db.execute("""INSERT INTO backtest_batches
                       (id,owner,study,created,configuration,fingerprint) VALUES(?,1,?,?,?,?)""",
                       (key, body.plan.study, stamp.isoformat(), raw, fingerprint(raw)))
            for member in members:
                service.catalog.start_study_revision_batch(member["revision"], stamp, db=db)
            row, stored = read_batch(db, key)
            result = describe_batch(db, row, stored)
    service.wake.set()
    return result


@router.post("/preview")
def review(request: Request, body: Plan):
    return preview(workers(request), body)[0]


@router.post("/batches", status_code=202)
def start(request: Request, body: Submission, request_id: Identity):
    return submit(workers(request), str(request_id), body)


@router.get("/batches")
def batches(request: Request):
    service = workers(request)
    with service.store.connection() as db:
        return [describe_batch(db, row, batch_configuration(row)) for row in db.execute(
            "SELECT * FROM backtest_batches ORDER BY rowid DESC LIMIT 50"
        )]


@router.post("/batches/{key}/stop")
def stop(request: Request, key: str):
    from api.routes.activities import cancel_job

    service = workers(request)
    with service.store.connection(True) as db:
        row, payload = read_batch(db, key)
        db.execute(
            "UPDATE backtest_batches SET stop_requested=COALESCE(stop_requested,?) WHERE id=?",
            (datetime.now(UTC).isoformat(timespec="microseconds"), key),
        )
        jobs = describe_batch(db, row, payload)["jobs"]
    for item in jobs:
        if item["state"] in ("QUEUED", "RUNNING"):
            cancel_job(request, item["id"])
    with service.store.connection() as db:
        return describe_batch(db, *read_batch(db, key))


@router.post("/batches/{key}/reproduce/{choice}", status_code=202)
def reproduce(request: Request, key: str, choice: int, request_id: Identity):
    """Use retained evidence and historical pins, independent of current data revisions."""
    from api.models.backtest_models import BacktestRunRequest

    service = workers(request)
    with service.store.connection() as db:
        row, payload = read_batch(db, key)
        member = next((item for item in payload["members"] if item["choice"] == choice), None)
        result = next(
            (job for job in describe_batch(db, row, payload)["jobs"] if job["choice"] == choice), None
        )
    if not member or not result or result["state"] != "SUCCEEDED" or not result["evidence"]:
        raise Conflict("Choose a completed test with verified evidence.")
    if not service.wfa:
        raise Conflict("Registered historical bindings are unavailable.")
    identity = backtest_application.GitSoftwareIdentityProvider().resolve()
    if not identity.is_exact or identity.repository_revision != payload["software"]:
        raise Conflict("Exact reproduction needs the recorded compatible software revision.")
    backtest_application.get_saved_backtest(result["evidence"])
    authority = service.wfa.service
    try:
        original_plan = authority.plan_resolver.resolve(member["trial"])
        inputs = authority._resolve_inputs(original_plan)
    except (ValueError, RuntimeError) as error:
        raise Conflict("Exact reproduction cannot verify the original inputs.") from error
    test = BacktestRunRequest.model_validate(member["request"])
    study = service.catalog.load_study(row["study"])
    if not study or study.archived:
        raise Conflict("Restore the original Study before reproducing the test.")
    strategy = inputs.strategy
    if not isinstance(strategy, SavedStrategy) or not strategy.historical_plan:
        raise Conflict("This test lacks the retained preparation evidence required for reproduction.")
    market = dict(inputs.market)
    market.pop("bindings", None)
    membership = None
    selected = next(entry for entry in payload["preview"]["tests"] if entry["id"] == choice)
    if selected.get("membership"):
        book, _ = service.market.current(market["version"])
        candidates = [
            state.snapshot for state in book.universe(
                payload["plan"]["universe"]["index"], TimeRange(test.start, test.end)
            ) if state.snapshot.snapshot_id == selected["membership"]
        ]
        if len(candidates) != 1:
            raise Conflict("Original membership evidence is unavailable.")
        membership = candidates[0]
    selection = Plan(study=row["study"], tests=[test])
    token = fingerprint(encode({"original": key, "choice": choice}))
    public = {"tests": [selected | {"id": 0}], "ready": 1, "total": 1, "preview": token}
    return submit(
        service, str(request_id), Submission(plan=selection, preview=token, selected=[0]),
        original=(public, {0: (test, strategy.binding, market, membership)}, study),
    )


@router.post("/results/{evidence}/parameter-set")
def save_parameters(
    request: Request, evidence: str, body: SaveResultParameters, request_id: Identity,
):
    from core.strategies.library import Action, Binding, key, load, manage
    from uuid import uuid5
    import json

    workers(request)
    result = backtest_application.get_saved_backtest(evidence)
    try:
        params = result.strategy_params or {}
        binding = Binding.model_validate(
            json.loads(params["configuration"])["binding"] if "configuration" in params else params
        )
    except (ValueError, KeyError, TypeError) as error:
        raise Conflict("This result has no verified saved-strategy parameters.") from error
    strategy = binding.selection.identity
    action = Action(kind="Save set", name=body.name, values=binding.values)
    with security_store().transaction() as (db, now):
        version, record = load(db, strategy)
        if not record:
            raise Conflict("The original saved strategy is unavailable.")
        if body.version is not None and body.version != version:
            raise Conflict("The strategy changed. Review the current values before saving.")
        set_id = uuid5(request_id, key(strategy))
        existing = record.sets.get(set_id)
        if existing:
            if existing.name != body.name or existing.versions != (binding.values,) or existing.deleted:
                raise Conflict("This request already belongs to another parameter set.")
        else:
            manage(db, strategy, version, request_id, now, action, lambda _: (False, False))
    return {"id": str(set_id), "strategy": str(strategy)}


@router.get("/bounds")
def available_bounds(request: Request, instrument: str, resolution: str):
    """Show available date bounds. Readiness still verifies every required interval."""
    from datetime import date, timedelta

    from core.market_data.reference import IST
    from core.market_data.selection import MINUTES

    service = workers(request)
    if resolution not in MINUTES:
        raise Conflict("Choose a supported execution resolution.")
    book, _ = service.market.current()
    dates = []
    if book is not None:
        dates.extend(
            (item.start.astimezone(IST).date(),
             (item.end - timedelta(microseconds=1)).astimezone(IST).date())
            for item in book.coverage
            if item.instrument == instrument and item.interval == resolution
            and item.state == "Available" and item.basis == "raw"
        )
    dates.extend(
        (date.fromisoformat(data["first"]), date.fromisoformat(data["last"]))
        for data in service.history.archive.datasets()
        if data["instrument"] == instrument and data["interval"] == resolution
        and data["basis"] == "raw"
    )
    if not dates:
        raise Conflict("No verified history is available at this resolution.")
    start = min(pair[0] for pair in dates)
    end = min(max(pair[1] for pair in dates) + timedelta(days=1), datetime.now(IST).date())
    if start >= end:
        raise Conflict("No completed dates are available at this resolution.")
    return {"start": start.isoformat(), "end_exclusive": end.isoformat()}

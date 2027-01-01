"""Owner scoped revisions. The callers hold a single security-store transaction."""

from datetime import date
from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field, model_validator

from core.execution.instructions import ExecutionSettings
from core.market_data.reference import Interval, Record, Text
from core.market_data.selection import MINUTES
from core.research.activities import Conflict
from core.security.workspace import change, finish, read
from core.strategies.definition import Draft


class Revision(Record):
    saved: float
    definition: Draft


class SavedSet(Record):
    name: Text
    versions: tuple[dict[Text, Text], ...] = Field(min_length=1)
    deleted: bool = False


class Stock(Record):
    """One stock of a setup that tests or trades several, with its NSE listing date."""

    instrument: Text
    symbol: Text
    listed: date | None = None


class NamedSetup(Record):
    name: Text
    revision: int = Field(ge=1, strict=True)
    exchange: Literal["NSE", "BSE"]
    signal: Text
    execution: Text | None = None
    underlying: Text | None = None
    interval: Interval
    overrides: dict[Text, Text] = Field(default_factory=dict)
    capital: float = Field(gt=0, allow_inf_nan=False)
    settings: ExecutionSettings
    stocks: tuple[Stock, ...] = Field((), max_length=600, exclude_if=lambda value: not value)
    stock_list: Literal["NIFTY 50"] | None = Field(None, exclude_if=lambda value: value is None)
    list_date: date | None = Field(None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def valid_stocks(self):
        if len({s.instrument for s in self.stocks}) != len(self.stocks):
            raise ValueError("Choose each stock once.")
        if self.stocks and self.signal != self.stocks[0].instrument:
            raise ValueError("The first stock must be the setup's signal stock.")
        if bool(self.stock_list) != bool(self.list_date) or self.stock_list and not self.stocks:
            raise ValueError("Save a stock list with its date.")
        return self

    def single(self, instrument):
        """This setup for one of its stocks."""
        if not any(s.instrument == instrument for s in self.stocks):
            raise Conflict("Choose a stock of this setup.")
        return self.model_copy(update=dict(
            signal=instrument, stocks=(), stock_list=None, list_date=None,
        ))

    def bind(self, definition):
        mode = definition.execution_mode
        if mode:
            fields = definition.rules | {"signal": self.signal, "interval": self.interval}
            if mode == "Contract rule":
                if not self.underlying or self.execution:
                    raise ValueError("Choose the underlying reference for this setup.")
                fields["rule"] = fields["rule"] | {"underlying": self.underlying}
            elif self.underlying or (mode == "Separate instrument") != bool(self.execution):
                raise ValueError("Choose the execution listing required by the strategy.")
            else:
                fields["execution"] = self.execution or self.signal
            definition = definition.model_copy(update={"rules": fields, "execution_mode": None})
        rules, values = definition.resolve(overrides=self.overrides)
        if rules.long and not rules.long.protectionEnabled and self.settings.liquidate:
            raise ValueError("Retain open positions at the end for an exit-signal-only setup.")
        if (rules.signal, rules.interval, rules.execution, rules.rule.underlying if rules.rule else None) != (
            self.signal, self.interval, self.signal if mode == "Same instrument" else self.execution, self.underlying,
        ):
            raise ValueError("The setup must match the saved revision's market requirements.")
        signal = MINUTES[self.interval]
        resolution = MINUTES[self.settings.resolution or self.interval]
        if resolution > signal or (self.interval != "1d" and signal % resolution):
            raise ValueError("Choose a compatible execution resolution.")
        return definition, rules, values


class Strategy(Record):
    name: Text
    category: str
    description: str
    favorite: bool = False
    state: Literal["Current", "Archived", "Deleted"] = "Current"
    revisions: tuple[Revision, ...] = Field(min_length=1)
    sets: dict[UUID, SavedSet] = Field(default_factory=dict)
    default: UUID | None = None
    setups: dict[UUID, tuple[NamedSetup, ...]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )

    def setup_at(self, identity, revision):
        versions = self.setups.get(identity, ())
        if not 1 <= revision <= len(versions):
            raise Conflict("Choose an available named setup version.")
        return versions[revision - 1]

    def at(self, n):
        if not 1 <= n <= len(self.revisions):
            raise Conflict("Check the chosen revision.")
        return self.revisions[n - 1].definition

    def editable(self, n=None):
        return self.at(n or len(self.revisions)).model_copy(
            update=self.model_dump(include={"name", "category", "description"})
        )

    def effective(self, n, selected=None, overrides=None):
        if self.state != "Current":
            raise Conflict("Restore the strategy before a new activity.")
        choice = self.sets.get(selected)
        if selected and (not choice or choice.deleted):
            raise Conflict("The selected set is unavailable.")
        return self.at(n).resolve(choice.versions[-1] if choice else None, overrides)


def key(identity):
    return "strategy/" + str(UUID(str(identity)))


def load(db, identity):
    version, record = read(db, key(identity))
    return version, Strategy.model_validate(
        record.values
    ) if record and record.values else None


def identities(db):
    return sorted(
        {
            UUID(row[0].split("/")[1])
            for row in db.execute(
                "SELECT workspace FROM inputs WHERE workspace LIKE 'strategy/%'"
            )
        }
    )


def save_draft(db, identity, version, base, request, now, draft):
    current, item = load(db, identity)
    if draft is not None and (
        current != base or current and (not item or item.state != "Current")
    ):
        raise Conflict("Review the changed original before editing.")
    return change(
        db,
        key(identity) + "/draft",
        version=version,
        base=base,
        request=request,
        now=now,
        inputs=draft,
    )


def finalize(db, identity, version, base, request, now, validate=None):
    def publish(db, values):
        draft = Draft.model_validate(values)
        rules, _ = draft.resolve()
        if validate and not draft.execution_mode:
            validate(rules)
        current, saved = load(db, identity)
        if current != base or current and (not saved or saved.state != "Current"):
            raise Conflict("The original changed. Review the latest strategy.")
        meta = draft.model_dump(include={"name", "category", "description"})
        revisions = saved.revisions if saved else ()
        if not saved or draft.logic() != saved.editable().logic():
            revisions += (Revision(saved=now, definition=draft),)
        item = (
            saved.model_copy(update={**meta, "revisions": revisions})
            if saved
            else Strategy(**meta, revisions=revisions)
        )
        if item != saved:
            change(
                db,
                key(identity),
                version=current,
                request=request,
                now=now,
                inputs=item,
            )

    return finish(
        db,
        key(identity) + "/draft",
        version=version,
        base=base,
        request=request,
        now=now,
        finalize=publish,
    )


class Action(Record):
    kind: Literal[
        "Rename",
        "Favorite",
        "Archive",
        "Restore",
        "Delete",
        "Purge",
        "Copy",
        "Restore revision",
        "Save set",
        "Rename set",
        "Delete set",
        "Copy set",
        "Default",
        "Make reusable",
    ]
    name: Text | None = None
    selected: UUID | None = None
    revision: int | None = Field(None, ge=1)
    values: dict[Text, Text] | None = None
    confirm: bool = False


def set_changes(item, action, unique):
    sets = dict(item.sets)
    selected = action.selected
    old = sets.get(selected)
    if selected and (not old or old.deleted):
        raise Conflict("Choose an available set.")
    kind = action.kind
    default = item.default
    if kind == "Default":
        item.effective(len(item.revisions), selected)
        default = selected
    elif kind == "Delete set" and old:
        sets[selected] = old.model_copy(update={"deleted": True})
        if selected == default:
            default = None
    elif kind == "Rename set" and old and action.name:
        sets[selected] = old.model_copy(update={"name": action.name})
    elif kind in ("Save set", "Copy set") and action.name:
        if kind == "Copy set" and not old:
            raise Conflict("Select a set to copy.")
        values = old.versions[-1] if kind == "Copy set" else action.values
        if values is None:
            raise Conflict("Provide all values.")
        item.editable().resolve(values)
        edit = old and kind == "Save set"
        versions = old.versions if edit else ()
        if not versions or versions[-1] != values:
            versions += (values,)
        sets[selected if edit else unique] = SavedSet(
            name=action.name, versions=versions
        )
    else:
        raise Conflict("Check the set and name.")
    return {"sets": sets, "default": default}


def manage(db, identity, version, request, now, action, dependencies):
    current, item = load(db, identity)
    kind = action.kind
    unique = uuid5(request, key(identity))
    target = unique if kind == "Copy" else identity
    previous, receipt = read(db, key(target))
    # Bind a retry to both the source version and the original mutation.
    token = uuid5(request, action.model_dump_json() + str(identity))
    if receipt and receipt.request == token and receipt.base == version:
        return target
    if current != version or not item:
        raise Conflict("Refresh the strategy before continuing.")
    if item.state != "Current" and kind not in ("Restore", "Delete", "Purge"):
        raise Conflict("Restore the strategy first.")
    changes = {}
    if kind == "Rename":
        if not action.name:
            raise Conflict("Enter a name.")
        changes["name"] = action.name
    elif kind == "Favorite":
        changes["favorite"] = not item.favorite
    elif kind == "Restore":
        changes["state"] = "Current"
    elif kind in ("Archive", "Delete", "Purge"):
        active, retained = dependencies(identity)
        if kind == "Archive":
            if active and not action.confirm:
                raise Conflict("Confirm archive. Running activities will continue.")
            changes["state"] = "Archived"
        else:
            if not action.confirm or active:
                raise Conflict(
                    "Confirm deletion and resolve running work, orders and positions first."
                )
            if kind == "Purge":
                _, draft = read(db, key(identity) + "/draft")
                if (
                    item.state != "Deleted"
                    or retained
                    or draft
                    and draft.values is not None
                ):
                    raise Conflict("A retained reference or draft prevents removal.")
                item = None
            else:
                changes["state"] = "Deleted"
    elif kind == "Make reusable":
        source = item.editable(action.revision)
        rules, _ = source.resolve()
        if source.execution_mode:
            raise Conflict("This revision already uses named setups.")
        fields = {k: v for k, v in source.rules.items() if k not in {"signal", "interval", "execution"}}
        if rules.rule:
            mode = "Contract rule"
            fields["rule"] = {k: v for k, v in fields["rule"].items() if k != "underlying"}
        else:
            mode = "Same instrument" if rules.signal == rules.execution else "Separate instrument"
        reusable = source.model_copy(update={"execution_mode": mode, "rules": fields})
        reusable.resolve()
        changes["revisions"] = item.revisions + (Revision(saved=now, definition=reusable),)
    elif kind in ("Copy", "Restore revision"):
        source = item.editable(action.revision)
        source.resolve()
        if kind == "Copy":
            if previous or not action.name:
                raise Conflict("Choose a new copy name.")
            copies = {}
            default = None
            for ident, record in item.sets.items():
                if record.deleted:
                    continue
                try:
                    source.resolve(record.versions[-1])
                except ValueError:
                    continue
                copied = uuid5(target, str(ident))
                copies[copied] = SavedSet(
                    name=record.name, versions=(record.versions[-1],)
                )
                if item.default == ident:
                    default = copied
            source = source.model_copy(update={"name": action.name})
            item = Strategy(
                name=source.name,
                category=source.category,
                description=source.description,
                sets=copies,
                default=default,
                revisions=(Revision(saved=now, definition=source),),
            )
        else:
            if not action.revision or action.revision == len(item.revisions):
                raise Conflict("Select an earlier revision.")
            changes["revisions"] = item.revisions + (
                Revision(saved=now, definition=source),
            )
    else:
        changes = set_changes(item, action, unique)
    change(
        db,
        key(target),
        version=previous,
        base=version,
        request=token,
        now=now,
        inputs=item.model_copy(update=changes) if item else None,
    )
    return target


class Selection(Record):
    execution: ExecutionSettings | None = Field(None, exclude_if=lambda v: v is None)
    identity: UUID
    revision: int = Field(ge=1, strict=True)
    selected: UUID | None = None
    set_revision: int | None = Field(None, ge=1, strict=True)
    overrides: dict[Text, Text] = Field(default_factory=dict)
    setup: UUID | None = Field(None, exclude_if=lambda value: value is None)
    setup_revision: int | None = Field(None, ge=1, strict=True, exclude_if=lambda value: value is None)
    instrument: Text | None = Field(None, exclude_if=lambda value: value is None)

    def bind(self, db):
        _, item = load(db, self.identity)
        if not item or item.state != "Current":
            raise Conflict("Select a current saved strategy.")
        if self.setup:
            if not self.setup_revision or self.selected or self.set_revision or self.overrides:
                raise Conflict("Use the saved setup settings.")
            setup = item.setup_at(self.setup, self.setup_revision)
            if self.instrument:
                setup = setup.single(self.instrument)
            elif len(setup.stocks) > 1:
                raise Conflict("This setup has several stocks. Only Backtest can run them yet.")
            if setup.revision != self.revision or setup.settings != self.execution:
                raise Conflict("Review the saved setup settings.")
            definition, _, values = setup.bind(item.at(self.revision))
            return Binding(selection=self, definition=definition, values=values)
        if self.setup_revision or self.instrument or item.at(self.revision).execution_mode:
            raise Conflict("Select a named setup for this strategy revision.")
        chosen = item.sets.get(self.selected)
        if (
            self.selected
            and (
                not chosen
                or chosen.deleted
                or len(chosen.versions) != self.set_revision
            )
            or not self.selected
            and self.set_revision is not None
        ):
            raise Conflict("Review the changed parameter set.")
        try:
            _, values = item.effective(self.revision, self.selected, self.overrides)
        except ValueError as exc:
            raise Conflict("Check values and revision.") from exc
        return Binding(selection=self, definition=item.at(self.revision), values=values)


class Binding(Record):
    selection: Selection
    definition: Draft
    values: dict[Text, Text]


def choices(db):
    for identity in identities(db):
        _, item = load(db, identity)
        if not item or item.state != "Current":
            continue
        for rev in range(len(item.revisions), 0, -1):
            if item.at(rev).execution_mode:
                continue
            for ident in sorted([None, *item.sets], key=lambda i: i != item.default):
                selected = item.sets.get(ident)
                if selected and selected.deleted:
                    continue
                try:
                    rules, values = item.effective(rev, ident)
                except ValueError:
                    continue
                code = f"{identity}:{rev}"
                label = f"{item.name} · r{rev} · {str(identity)[:8]}"
                v = len(selected.versions) if selected else None
                if selected:
                    code += f":{ident}:{v}"
                    label += f" · {selected.name} v{v}"
                yield {
                    "id": code,
                    "name": label,
                    "selection": Selection(
                        identity=identity, revision=rev, selected=ident, set_revision=v
                    ),
                    "signal": rules.signal,
                    "interval": rules.interval,
                    "values": values,
                    "configurable": [
                        p.name for p in item.at(rev).parameters if p.configurable
                    ],
                }


def save_setup(db, identity, setup_id, setup, version, request, now, book):
    current, item = load(db, identity)
    if not item or item.state != "Current":
        raise Conflict("Select a current saved strategy.")
    previous, receipt = read(db, key(identity))
    token = uuid5(request, str(setup_id) + setup.model_dump_json())
    if receipt and receipt.request == token and receipt.base == version:
        return len(item.setups[setup_id])
    if current != version:
        raise Conflict("Refresh the strategy and review the latest setup.")
    _, rules, _ = setup.bind(item.at(setup.revision))
    rules.check_roles(book)
    if not any(r.id == rules.signal and r.exchange == setup.exchange for r in book.listings):
        raise Conflict("The signal listing differs from the setup exchange.")
    if setup.stocks:
        if item.at(setup.revision).execution_mode != "Same instrument":
            raise Conflict("Several stocks need a reusable strategy revision that trades its signal stock.")
        known = {r.id: r for r in book.listings}
        for stock in setup.stocks:
            row = known.get(stock.instrument)
            if not row or (row.exchange, row.kind, row.symbol) != (setup.exchange, "Equity", stock.symbol):
                raise Conflict(f"Verify {stock.symbol} in Market Data.")
    if any(identity != setup_id and versions[-1].name.casefold() == setup.name.casefold()
           for identity, versions in item.setups.items()):
        raise Conflict("Use a distinct setup name for this strategy.")
    versions = item.setups.get(setup_id, ())
    if not versions or versions[-1] != setup:
        versions += (setup,)
        change(db, key(identity), version=previous, base=version, request=token, now=now,
               inputs=item.model_copy(update={"setups": item.setups | {setup_id: versions}}))
    return len(versions)

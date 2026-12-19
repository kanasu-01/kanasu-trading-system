"""Owner scoped revisions. The callers hold a single security-store transaction."""

from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field

from core.execution.instructions import ExecutionSettings
from core.market_data.reference import Record, Text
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


class Strategy(Record):
    name: Text
    category: str
    description: str
    favorite: bool = False
    state: Literal["Current", "Archived", "Deleted"] = "Current"
    revisions: tuple[Revision, ...] = Field(min_length=1)
    sets: dict[UUID, SavedSet] = Field(default_factory=dict)
    default: UUID | None = None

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
        if validate:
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

    def bind(self, db):
        _, item = load(db, self.identity)
        if not item or item.state != "Current":
            raise Conflict("Select a current saved strategy.")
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

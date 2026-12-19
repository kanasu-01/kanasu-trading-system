from uuid import uuid4

import pytest

from core.research.activities import Conflict
from core.security.workspace import read
from core.strategies.definition import Draft, Parameter
from core.strategies.library import (
    Action,
    Selection,
    choices,
    finalize,
    key,
    load,
    manage,
    save_draft,
)
from tests import test_backup
from tests.market_reference import ABC, START, example

backup = test_backup.env


def example_draft(period=20):
    ma = {
        "op": "indicator",
        "study": {"name": "EMA", "params": [{"parameter": "trend"}]},
    }
    operands = [{"op": "close"}, ma]
    side = {
        "entry": {"op": ">", "args": operands},
        "exit": {"op": "<", "args": operands},
        "sizes": [{"method": "Quantity", "amount": 1}],
        "protections": [
            {"stop": {"basis": "Points", "amount": {"op": "number", "value": 5}}}
        ],
    }
    window = {
        "start": {"basis": "After open", "minutes": 5},
        "end": {"basis": "Before close", "minutes": 35},
    }
    return Draft(
        name="Morning",
        parameters=[
            Parameter(
                name="trend",
                kind="Whole",
                default=str(period),
                minimum=2,
                maximum=200,
                step=2,
            )
        ],
        rules={
            "style": "Intraday",
            "signal": ABC,
            "execution": ABC,
            "interval": "5m",
            "long": side,
            "schedules": [{"windows": [window]}],
            "cutoff": window["end"],
            "leave": {"basis": "Before close", "minutes": 5},
        },
    )


def test_values_and_references():
    d = example_draft()
    rules, values = d.resolve({"trend": "12"}, {"trend": "16"})
    assert rules.long.entry.history == rules.long.exit.history == 16 and values == {
        "trend": "16"
    }
    assert d.resolve()[0].long.entry.history == 20
    assert rules.instruments(example(), START)[0].id == ABC
    for bad in ({}, {"bad": "20"}, {"trend": "1"}, {"trend": "5"}, {"trend": "abc"}):
        with pytest.raises(ValueError):
            d.resolve(bad)
    with pytest.raises(ValueError):
        Draft(rules={"password": "x"})


def test_roles():
    draft = example_draft()
    draft.rules.update(signal="N50", execution="N50")
    with pytest.raises(ValueError):
        draft.resolve()[0].instruments(example(), START)
    draft.rules.update(
        execution=None,
        rule={
            "underlying": "N50",
            "kind": "Option",
            "expiry": "Nearest",
            "side": "Call",
            "money": "ATM",
        },
    )
    sig, contract = draft.resolve()[0].instruments(example(), START)
    assert sig.id == "N50" and contract.id == "Call1-110"


@pytest.mark.parametrize(
    "kind,default,value",
    [
        ("Time", "09:15", 555),
        ("Yes/No", "No", False),
        ("Choice", "one", "one"),
        ("Decimal", "0.05", 0.05),
        ("Percent", "2.5", 2.5),
        ("Whole", "20", 20),
    ],
)
def test_types(kind, default, value):
    p = Parameter(name="test", kind=kind, default=default, choices=["one", "two"])
    assert p.parse(default) == value


def publish(db, item, draft):
    base, _ = load(db, item)
    v = read(db, key(item) + "/draft")[0]
    save_draft(db, item, v, base, uuid4(), 1, draft)
    req = uuid4()
    assert (
        finalize(db, item, v + 1, base, req, 2)
        == finalize(db, item, v + 1, base, req, 2)
        == v + 2
    )
    return load(db, item)[1]


def do(db, item, kind, active=False, referenced=False, **kw):
    v, _ = load(db, item)
    action = Action(kind=kind, **kw)
    req = uuid4()

    def execute():
        return manage(db, item, v, req, 3, action, lambda _: (active, referenced))

    identity = execute()
    assert identity == execute()
    return identity, load(db, identity)[1]


def test_failed_save(backup):
    item = uuid4()
    with backup.owner.transaction() as (db, _):
        save_draft(db, item, 0, 0, uuid4(), 1, Draft())
    with pytest.raises(ValueError), backup.owner.transaction() as (db, _):
        finalize(db, item, 1, 0, uuid4(), 2)
    with backup.owner.transaction() as (db, _):
        assert read(db, key(item) + "/draft")[1].values["name"] == ""
        with pytest.raises(Conflict):
            save_draft(db, item, 0, 0, uuid4(), 3, Draft(name="Stale"))
        publish(db, item, example_draft())
        save_draft(db, item, 3, 1, uuid4(), 4, example_draft(22))
        do(db, item, "Rename", name="New")
        with pytest.raises(Conflict):
            finalize(db, item, 4, 1, uuid4(), 5)
        assert load(db, item)[1].name == "New"


def test_history_and_copy(backup):
    item = uuid4()
    with backup.owner.transaction() as (db, _):
        publish(db, item, example_draft())
        assert len(publish(db, item, example_draft()).revisions) == 1
        assert len(publish(db, item, example_draft(30)).revisions) == 2
        _, current = do(db, item, "Restore revision", revision=1)
        assert [r.definition.resolve()[1]["trend"] for r in current.revisions] == [
            "20",
            "30",
            "20",
        ]
        _, current = do(db, item, "Save set", name="Fast", values={"trend": "8"})
        selected = next(iter(current.sets))
        do(db, item, "Default", selected=selected)
        pinned = next(choices(db))["selection"]
        assert pinned.bind(db).values == {"trend": "8"}
        _, current = do(
            db, item, "Save set", name="Fast", selected=selected, values={"trend": "10"}
        )
        with pytest.raises(Conflict):
            pinned.bind(db)
        assert len(current.sets[selected].versions) == 2
        clone, copied = do(db, item, "Copy", name="Separate", revision=2)
        assert (
            clone != item and len(copied.revisions) == 1 and selected not in copied.sets
        )
        assert copied.effective(1, copied.default)[1] == {"trend": "10"}
        _, current = do(db, item, "Delete set", selected=selected)
        assert (
            current.default is None
            and current.sets[selected].versions[0]["trend"] == "8"
        )
        with pytest.raises(Conflict):
            current.effective(1, selected)
        save_draft(db, item, 6, load(db, item)[0], uuid4(), 5, Draft(name="Not ready"))
    point = backup.service.create()

    def check(paths):
        from contextlib import closing

        from core.backup.validation import reader

        with closing(reader(paths["owner"])) as db:
            assert load(db, item)[1] == current
            assert read(db, key(item) + "/draft")[1].values["name"] == "Not ready"
            assert load(db, clone)[1] == copied

    backup.service.verify(point["id"], inspect=check)


def test_retention(backup):
    item = uuid4()
    with backup.owner.transaction() as (db, _):
        publish(db, item, example_draft())
        with pytest.raises(Conflict):
            do(db, item, "Archive", active=True)
        do(db, item, "Archive", active=True, confirm=True)
        with pytest.raises(Conflict):
            Selection(identity=item, revision=1).bind(db)
        do(db, item, "Restore")
        with pytest.raises(Conflict):
            do(db, item, "Delete", active=True, confirm=True)
        do(db, item, "Delete", confirm=True)
        do(db, item, "Restore")
        do(db, item, "Delete", confirm=True)
        with pytest.raises(Conflict):
            do(db, item, "Purge", referenced=True, confirm=True)
        assert do(db, item, "Purge", confirm=True)[1] is None


def test_constraints_alternatives_and_override():
    draft = example_draft(4)
    draft = draft.model_copy(
        update={
            "parameters": (
                Parameter(
                    name="trend",
                    kind="Whole",
                    default="4",
                    below="slow",
                    optimize=True,
                    candidates=["2", "4", "6"],
                ),
                Parameter(
                    name="slow",
                    kind="Whole",
                    default="6",
                    minimum=4,
                    maximum=8,
                    step=2,
                    optimize=True,
                ),
            )
        }
    )
    assert draft.alternatives()["total"] == 9
    assert draft.alternatives()["excluded"] == 3
    with pytest.raises(ValueError, match="less than"):
        draft.resolve(overrides={"trend": "6"})


def test_conflicting_and_unavailable_directions():
    from copy import deepcopy

    from core.strategies.conditions import Evaluation

    d = example_draft(2)
    side = d.rules["long"]
    d.rules["short"] = deepcopy(side)
    evaluation = Evaluation([{"state": "Complete", "close": v} for v in [100.0, 102.0]])
    assert d.resolve()[0].inspect(evaluation)["direction"] == "Conflict"
    side["entry"] = {
        "op": ">",
        "args": [{"op": "volume"}, {"op": "number", "value": 0}],
    }
    assert d.resolve()[0].inspect(evaluation)["direction"] == "Unavailable"
    side["entry"] = side["exit"]
    assert d.resolve()[0].inspect(evaluation)["direction"] == "Short"
    d.rules["long"]["sizes"][0]["amount"] = {"parameter": "truth"}
    d = d.model_copy(
        update={
            "parameters": (
                *d.parameters,
                Parameter(name="truth", kind="Yes/No", default="Yes"),
            )
        }
    )
    with pytest.raises(ValueError, match="wrong type"):
        d.resolve()

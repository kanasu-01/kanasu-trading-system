"""Apply current discoveries to the shared, versioned catalogue."""

from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from core.market_data.reference import Binding, Catalogue, Listing

END = datetime.max.replace(tzinfo=timezone.utc)
SOURCE = "Angel One verified against NSE"


def merge(book, matches, unresolved, at):
    listings = list(book.listings if book else ())
    bindings = list(book.bindings if book else ())
    by_symbol, by_isin, by_token, by_id = (defaultdict(list) for _ in range(4))
    mapped = {}
    future_mappings = set()
    legacy = defaultdict(list)
    for index, row in enumerate(listings):
        if row.exchange != "NSE":
            continue
        by_symbol[row.symbol].append(index)
        if row.isin:
            by_isin[row.isin].append(index)
        by_id[row.id].append(index)
    for index, binding in enumerate(bindings):
        if binding.provider == "angelone" and binding.end > at:
            by_token[binding.token].append(index)
            if binding.contains(at):
                mapped[binding.instrument] = index
            else:
                future_mappings.add(binding.instrument)
    for record in book.legacy if book else ():
        if record.end > at:
            legacy[record.instrument].append(record)

    counts = dict(added=0, changed=0, unchanged=0)
    processed = set()
    for key, (symbol, name, isin, exchange_id, token) in matches.items():
        identity_rows = by_isin[isin]
        possible = {listings[i].id for i in identity_rows}
        current = [
            i for i in by_symbol[symbol]
            if listings[i].end > at
        ]
        if not possible and len(current) == 1:
            row = listings[current[0]]
            if not row.isin and row.exchange_id == exchange_id:
                possible.add(row.id)
        if len(possible) > 1 or any(listings[i].id not in possible for i in current):
            unresolved[key] = "Existing catalogue identity conflicts with the listing."
            continue
        identity = next(iter(possible), None)
        if identity and identity in processed:
            unresolved[key] = "Multiple matching rows refer to one catalogue identity."
            continue
        latest = max(by_id.get(identity, []), key=lambda i: listings[i].start, default=None)
        old = listings[latest] if latest is not None else None
        if old and (
            (old.kind, old.segment) != ("Equity", "EQ")
            or old.start >= at
            or old.known > at
            or old.status in {"Suspended", "Delisted", "Expired"}
            or old.isin not in (None, isin)
        ):
            unresolved[key] = "Existing lifecycle, share class or effective date needs review."
            continue
        binding_index = mapped.get(identity)
        binding = bindings[binding_index] if binding_index is not None else None
        if any(i != binding_index for i in by_token[token]) or identity in future_mappings:
            unresolved[key] = "Broker mapping overlaps another catalogue record."
            continue
        if old and old.symbol == symbol and old.source != SOURCE:
            name = old.name
        aliases = old.aliases if old and old.symbol == symbol else ()
        changes = dict(
            name=name, symbol=symbol, isin=isin, exchange_id=exchange_id,
            aliases=tuple(dict.fromkeys((*aliases, key))),
        )
        listing_changed = not old or old.end <= at or any(
            getattr(old, field) != value for field, value in changes.items()
        )
        token_changed = not binding or binding.token != token
        if not listing_changed and not token_changed:
            counts["unchanged"] += 1
            processed.add(identity)
            continue
        if legacy[identity] or (binding and binding.start >= at):
            unresolved[key] = "Update overlaps a verified dated reference."
            continue

        identity = identity or f"NSE-EQ-{uuid4()}"
        processed.add(identity)
        effective = dict(start=at, end=END, obtained=at, known=at, source=SOURCE)
        if listing_changed:
            if old and old.end > at:
                listings[latest] = old.model_copy(update={"end": at})
            fields = old.model_dump() if old and old.end > at else dict(
                id=identity, exchange="NSE", segment="EQ", kind="Equity", status="Active",
            )
            listings.append(Listing.model_validate(fields | changes | effective))
        if token_changed:
            if binding:
                bindings[binding_index] = binding.model_copy(update={"end": at})
            bindings.append(Binding(
                **effective, id=str(uuid4()), instrument=identity, provider="angelone", token=token
            ))
        counts["changed" if old else "added"] += 1
    if not counts["added"] and not counts["changed"]:
        return None, counts
    fields = book.model_dump() if book else {}
    return Catalogue.model_validate(fields | dict(
        source=SOURCE, verified=at, listings=listings, bindings=bindings,
    )), counts

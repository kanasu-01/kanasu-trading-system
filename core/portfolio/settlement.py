"""Apply evidenced financial events inside an existing journal transaction."""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from core.execution.instructions import Instruction
from core.execution.order import WorkingOrder
from core.portfolio.financial_records import number, require
from core.portfolio.obligations import (
    Contract,
    ContractEvent,
    Distribution,
    ExitObservation,
    RiskLimits,
)


@dataclass(frozen=True)
class Exposure:
    terms: Contract
    reference: Decimal
    mark: Decimal
    at: datetime


def open_contract(book, at, allocation, terms, order_id=None):
    terms.validate_open(at, book.account.environment == "PAPER")
    require(
        allocation.account == book.account
        and allocation.symbol == terms.listing.id
        and allocation.trade_id not in book.trades,
        "Unmatched contract",
    )
    for owner, lot in book.contracts.items():
        if owner.symbol == allocation.symbol and lot.terms.product == terms.product:
            require(
                lot.terms.side == terms.side and owner.strategy != allocation.strategy,
                "Conflicting position",
            )
    if book.account.environment == "PAPER":
        require(order_id and order_id.strip(), "Paper confirmation needs an order")
    if order_id:
        reservation = book.reservations.get(order_id)
        require(
            reservation and reservation.allocation == allocation, "Unknown commitment"
        )
        book.release(at, reservation)
    book.check_capacity(float(terms.required))
    p = book.portfolio
    book.trades.add(allocation.trade_id)
    book.contracts[allocation] = Exposure(terms, terms.price, terms.price, at)
    p.margin[allocation] = float(terms.margin)
    p.contract_values[allocation] = float(terms.premium)
    p.restricted[allocation] = float(max(0, -terms.premium))
    debit = -float(terms.premium + terms.charges)
    p.financial_change(debit)
    book._record(
        at, "CONTRACT", debit, allocation, order_id, reason=terms.model_dump_json()
    )


def contract_event(book, at, allocation, event):
    lot = book.contracts.get(allocation)
    require(lot is not None and at >= lot.at, "Unknown or out-of-order contract")
    terms, p = lot.terms, book.portfolio
    item = terms.listing
    closing = event.kind in ("Expiry", "Exit")
    price = event.price if event.price is not None else lot.mark
    if event.kind == "Expiry":
        price = terms.expiry_value(at, price)
    elif event.kind == "Exit":
        require(
            item.executable(at) and price > 0 and not price % item.tick,
            "Ineligible exit",
        )
    elif event.kind == "Daily":
        require(
            terms.product == "Future" and price > 0 and at < item.cutoff,
            "Daily settlement needs futures mark",
        )
        key = (allocation, "Daily", at.astimezone(item.cutoff.tzinfo).date())
        require(key not in book.actions, "Duplicate daily settlement")
        book.actions.add(key)
    elif event.kind == "Unresolved":
        book.obligations[allocation] = event.source
    elif item.cutoff and at >= item.cutoff:
        raise ValueError(
            "Contract past cutoff. Require settlement or outstanding obligation."
        )
    if (
        not closing
        and terms.exit_by
        and at >= terms.exit_by
        and event.kind != "Unresolved"
    ):
        book.obligations[allocation] = (
            "Mandatory pre-expiry exit at next eligible execution"
        )
    if event.margin is not None:
        require(not terms.requires_margin or event.margin or closing, "Missing margin")
        p.margin[allocation] = float(event.margin)
    difference = (price - lot.reference) * terms.units
    movement = realized = -event.charges
    reference = lot.reference
    if closing or event.price is not None:
        book.stale.pop(allocation, None)
    if closing:
        movement += price * terms.units if terms.product == "Option" else difference
        realized += difference - terms.charges
        for values in (p.margin, p.contract_values, p.restricted, book.contracts):
            del values[allocation]
        book.obligations.pop(allocation, None)
        book.completed.add(allocation.trade_id)
        book.risk.completed += 1
    else:
        if event.kind == "Daily":
            movement += difference
            realized += difference
            reference = price
        p.contract_values[allocation] = float(
            price * terms.units
            if terms.product == "Option"
            else (price - reference) * terms.units
        )
        book.contracts[allocation] = Exposure(
            terms, reference, price, lot.at if event.price is None else at
        )
        if event.liquidation_required:
            book.obligations[allocation] = (
                "Mandatory liquidation at next eligible execution"
            )
    p.financial_change(float(movement), float(realized))
    book._record(
        at,
        event.kind.upper(),
        float(movement),
        allocation,
        reason=event.model_dump_json(),
        mark=float(price),
    )


def compulsory_exit(book, at, allocation, quote):
    """Consume only a current, eligible price for a previously requested full exit."""
    lot = book.contracts.get(allocation)
    require(lot and allocation in book.obligations, "No outstanding contract exit")
    terms = lot.terms
    item = terms.listing
    session = quote.session
    require(
        session.exchange == item.exchange
        and session.segment == item.segment
        and session.instrument in (None, item.id),
        "Quote belongs to another instrument",
    )
    buy = terms.side == "Short"
    ref = (quote.ask if buy else quote.bid) or quote.last
    if (
        not ref
        or quote.observed != at
        or not session.continuous
        or not session.contains(at)
        or session.known > at
        or not item.executable(at)
    ):
        book._record(at, "EXIT_PENDING", 0, allocation, reason=quote.model_dump_json())
        return
    order = WorkingOrder(
        f"{allocation.trade_id}/mandatory",
        "Mandatory",
        buy,
        Instruction(),
        terms.quantity,
        allocation.trade_id,
    )
    order.validate_listing(item, allocation.symbol, at, pre_expiry=terms.exit_by)
    reference, _, _ = order.match(ref, item.tick, True)
    price = quote.slippage.price(reference, buy, item.tick, None)
    order.confirm(order.identity, price, terms.quantity, item.lot)
    book._record(
        at,
        "MANDATORY_FILL",
        0,
        allocation,
        order.identity,
        reason=quote.model_dump_json(),
        mark=price,
    )
    contract_event(
        book,
        at,
        allocation,
        ContractEvent(
            kind="Exit", source=quote.source, price=order.average, charges=quote.charges
        ),
    )


def distribution(book, at, allocation, action):
    # The symbol may change between entitlement and payment.
    entitlement = (
        allocation.strategy,
        allocation.revision,
        allocation.trade_id,
        action.identity,
    )
    key = (entitlement, action.kind)
    require(
        key not in book.actions and allocation.account == book.account,
        "Duplicate or foreign action",
    )
    p = book.portfolio
    symbol = book.position_key(allocation)
    amount = 0
    if action.kind == "Payment":
        amount = book.dividends.get(entitlement)
        require(
            amount is not None
            and (action.amount is None or amount == float(action.amount)),
            "Verify dividend entitlement",
        )
        del book.dividends[entitlement]
        p.financial_change(amount, amount)
    elif action.kind == "Contract adjustment":
        lot = book.contracts[allocation]
        item = action.replacement
        require(
            item
            and item.executable(at)
            and item.kind == lot.terms.listing.kind
            and item.underlying == lot.terms.listing.underlying
            and item.side == lot.terms.listing.side,
            "Check adjustment terms",
        )
        quantity, remainder = divmod(
            lot.terms.quantity * action.numerator, action.denominator
        )
        require(
            not remainder and quantity and not quantity % item.lot,
            "Unsupported quantity",
        )
        terms = lot.terms.model_copy(update={"listing": item, "quantity": quantity})
        ratio = lot.terms.units / terms.units
        terms = terms.model_copy(update={"price": terms.price * ratio})
        new = replace(allocation, symbol=item.id)
        require(new == allocation or new not in book.contracts, "Duplicate contract")
        del book.contracts[allocation]
        book.contracts[new] = Exposure(
            terms, lot.reference * ratio, lot.mark * ratio, at
        )
        for values in (
            p.margin,
            p.contract_values,
            p.restricted,
            book.obligations,
            book.stale,
        ):
            if allocation in values:
                values[new] = values.pop(allocation)
    else:
        require(book.positions.get(symbol) == allocation, "Unknown action holding")
        position = p.position_book.get_position(symbol)
        if action.kind == "Dividend":
            require(action.amount, "Missing dividend amount")
            book.dividends[entitlement] = float(action.amount * position.quantity)
        else:
            new = allocation
            if action.kind == "Rename":
                require(
                    action.symbol and action.numerator == action.denominator,
                    "Check new symbol",
                )
                new = replace(allocation, symbol=action.symbol)
            quantity, remainder = divmod(
                position.quantity * action.numerator, action.denominator
            )
            require(not remainder and quantity > 0, "Resolve fractional entitlement")
            target = book.position_key(new)
            p.adjust_holding(symbol, target, quantity)
            if allocation in book.stale:
                book.stale[new] = book.stale.pop(allocation)
            del book.positions[symbol], book.marks[symbol]
            book.positions[target] = new
            book.marks[target] = (p._mark_prices[target], at)
    book.actions.add(key)
    book._record(
        at, action.kind.upper(), amount, allocation, reason=action.model_dump_json()
    )


def apply_financial_event(book, change):
    kind, at, amount = change.kind, change.at, change.amount
    p = book.portfolio
    if kind == "STALE":
        a = change.allocation
        require(
            change.reason.strip()
            and (a in book.contracts or book.positions.get(book.position_key(a)) == a),
            "Unknown stale holding",
        )
        book.stale[a] = change.reason
        book._record(at, kind, 0, a, reason=change.reason)
    elif kind in ("DEPOSIT", "WITHDRAW"):
        require(not book.stale, "Verify valuation before moving funds")
        require(number(amount) and amount > 0, "Invalid funding amount")
        if kind == "WITHDRAW":
            require(amount <= book.available, "Funds are committed")
            amount = -amount
        book.risk.flows += amount
        book.risk.peak += amount
        p.financial_change(amount, external=True)
        book._record(at, kind, amount)
    elif kind == "LIMITS":
        book.risk.limits = RiskLimits.model_validate_json(change.reason)
        book._record(at, kind, 0, reason=change.reason)
    elif kind == "SESSION":
        from core.market_data.reference import IST

        day = at.astimezone(IST).date()
        require(
            book.risk.session is None or day > book.risk.session,
            "Session already recorded",
        )
        book.risk.begin(day, p.equity)
        book._record(at, kind, 0)
    elif kind == "RESUME":
        book.assess(resume=True)
        require(not book.restrictions, "Restriction is still active")
        book._record(at, kind, 0)
    elif kind == "CONTRACT":
        open_contract(
            book,
            at,
            change.allocation,
            Contract.model_validate_json(change.reason),
            change.order_id,
        )
    elif kind == "EXIT_OBSERVATION":
        compulsory_exit(
            book,
            at,
            change.allocation,
            ExitObservation.model_validate_json(change.reason),
        )
    elif kind == "CONTRACT_EVENT":
        contract_event(
            book,
            at,
            change.allocation,
            ContractEvent.model_validate_json(change.reason),
        )
    elif kind == "DISTRIBUTION":
        distribution(
            book, at, change.allocation, Distribution.model_validate_json(change.reason)
        )
    else:
        raise ValueError("Unknown financial event")

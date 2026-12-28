"""The one virtual account, read from and written to the existing Paper ledger."""

from core.portfolio.financial_records import Account, number, require
from core.portfolio.paper_records import PaperChange, PaperFinancialStore
from core.market_data.reference import IST

ACCOUNT = Account(1, "PAPER", "shared")
SALES = ("SELL", "STOP_EXIT", "TARGET_EXIT")


class SharedAccount:
    def __init__(self, research_path):
        self.store = PaperFinancialStore(research_path, owner_id=1)
        self.history = None
        self.problem = ""

    def load(self):
        """Verify the whole ledger. Never creates or resets an account."""
        self.history, self.problem = None, ""
        if not self.store.path.exists():
            return
        try:
            self.history = self.store.current()
            if self.history.discrepancy:
                self.problem = self.history.discrepancy
        except ValueError:
            self.problem = "Kanasu cannot verify the Paper account. No setup can buy."

    @property
    def opened(self):
        return self.history is not None

    def open(self, amount, at):
        """Set the starting money once. A repeated request changes nothing."""
        self.load()
        if self.history or self.problem:
            require(not self.problem, self.problem)
            return
        require(number(amount) and 0 < amount <= 1e12, "Enter a starting amount above zero.")
        self.history = self.store.initialize(
            PaperChange(ACCOUNT, "open", at, "OPEN", amount=float(amount))
        )

    @property
    def account(self):
        return self.history.account

    @property
    def capital(self):
        return self.history.entries[0].equity

    @property
    def cash(self):
        return self.history.entries[-1].cash

    @property
    def last_at(self):
        return self.history.entries[-1].timestamp

    def reservations(self):
        """Money set aside, by waiting order."""
        held = {}
        for entry in self.history.entries:
            if entry.kind == "RESERVE":
                held[entry.order_id] = entry
            elif entry.kind in ("RELEASE", "REVERSAL"):
                if entry.order_id in held and entry.linked_entry == held[entry.order_id].entry_id:
                    del held[entry.order_id]
        return held

    def reserved(self, excluding=None):
        return sum(
            e.amount for e in self.reservations().values() if e.allocation.setup != excluding
        )

    def unsettled(self, day):
        """As in Backtest: a positional sale's money waits for the next trading day.

        An intraday setup's sale money is usable the same day.
        """
        overnight = {o["order"] for o in self.history.orders if o["product"] == "Positional"}
        return sum(
            e.amount for e in self.history.entries
            if e.kind in SALES and e.order_id in overnight
            and e.timestamp.astimezone(IST).date() == day
        )

    def realized(self, setup):
        return sum(
            e.fill.net_pnl for e in self.history.entries
            if e.fill and e.fill.net_pnl is not None and e.allocation.setup == setup
        )

    def holdings(self):
        return {h.allocation.setup: h for h in self.history.holdings}

    def commit(self, changes, states):
        """Money, orders and the setup states they belong to are saved together."""
        if changes:
            self.history = self.store.append_batch(changes, None, states)
        elif states:
            self.store.save_states(states)

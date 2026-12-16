"""Opt-in periodic slots for trusted server operations. No executable input from HTTP."""

import time

from core.logging.events import emit


def backup_handlers(backups):
    """Trusted entry points only. Both recheck the existing backup authorization."""

    def verify_latest():
        latest = backups.status().get("latest")
        if not latest:
            raise RuntimeError("No verified recovery point available")
        return backups.verify(latest["id"])

    return {"daily_backup": lambda: backups.create("daily"), "verify_restoration": verify_latest}


class Schedules:
    def __init__(self, activities, handlers, clock=time.time):
        self.activities = activities
        self.handlers = dict(handlers)
        self.clock = clock

    def configure(self, name, *, enabled, due, period):
        if (
            name not in self.handlers
            or type(enabled) is not bool
            or type(period) is not int
            or period <= 0
            or type(due) is not int
        ):
            raise ValueError("Invalid schedule or unauthorized handler")
        with self.activities.connection(True) as db:
            db.execute(
                """INSERT INTO activity_schedules VALUES(?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled,
                due=excluded.due,period=excluded.period""",
                (name, enabled, due, period),
            )

    def recover(self):
        for row in self.activities.interrupt_schedules(int(self.clock())):
            emit(
                "interrupted",
                "ERROR",
                subject=row[0],
                activity=row[0],
                transition="Action Required",
            )

    def _claim(self):
        stamp = int(self.clock())
        with self.activities.connection() as db:
            if not db.execute(
                "SELECT 1 FROM activity_schedules WHERE enabled=1 AND due<=?", (stamp,)
            ).fetchone():
                return None
        with self.activities.connection(True) as db:
            rows = db.execute(
                """SELECT name,due,period FROM activity_schedules s
                WHERE enabled=1 AND due<=? AND NOT EXISTS
                (SELECT 1 FROM scheduled_runs r WHERE r.name=s.name AND r.state='running')
                ORDER BY due,name""",
                (stamp,),
            ).fetchall()
            for name, due, period in rows:
                slot = due + (stamp - due) // period * period
                if slot > due:
                    db.execute(
                        """INSERT OR IGNORE INTO scheduled_runs
                        VALUES(?,?,'missed',?,?)""",
                        (
                            name,
                            due,
                            stamp,
                            f"Check coverage for {(slot - due) // period} missed slots.",
                        ),
                    )
                    emit("schedule_missed", "WARNING", activity=name)
                db.execute(
                    "UPDATE activity_schedules SET due=? WHERE name=?", (slot + period, name)
                )
                if db.execute(
                    """INSERT OR IGNORE INTO scheduled_runs
                        VALUES(?,?,'running',?,NULL)""",
                    (name, slot, stamp),
                ).rowcount:
                    return name, slot

    def run_due(self):
        claim = self._claim()
        if not claim:
            return False
        name, slot = claim
        try:
            # Backups.create and Backups.verify keep their own archive integrity,
            # daily deduplication, verification cadence and maintenance lease.
            outcome = self.handlers[name]()
            if outcome is False:
                raise RuntimeError("Operation failed")
            state, detail = "completed", None
        except Exception:
            state, detail = "failed", "Check service permissions and prior output."
        with self.activities.connection(True) as db:
            if not db.execute(
                """UPDATE scheduled_runs SET state=?,updated=?,detail=?
                    WHERE name=? AND due=? AND state='running'""",
                (state, int(self.clock()), detail, name, slot),
            ).rowcount:
                raise RuntimeError("Scheduling ownership was lost")
        if state == "failed":
            emit(
                "schedule_failed",
                "ERROR",
                subject=name,
                activity=name,
                transition="Action Required",
            )
        else:
            emit("activity_completed", activity=name)
        return True

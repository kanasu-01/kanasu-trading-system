"""The owner's switches and the daily list, kept with the research records."""

import json


class PaperControl:
    def __init__(self, connection):
        """connection(write) opens the research database, as the activity store does."""
        self.connection = connection
        with connection(True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS paper_control("
                "id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS paper_journal("
                "seq INTEGER PRIMARY KEY, at TEXT NOT NULL, setup TEXT, text TEXT NOT NULL)"
            )

    def read(self):
        with self.connection() as db:
            row = db.execute("SELECT body FROM paper_control WHERE id=1").fetchone()
        empty = dict(all=False, on={}, order=0, sell=[], watched=None)
        return empty | (json.loads(row[0]) if row else {})

    def write(self, value, notes=()):
        """Save the switches and what changed together. notes are (at, setup, text)."""
        with self.connection(True) as db:
            db.execute(
                "INSERT INTO paper_control VALUES(1,?) ON CONFLICT(id) "
                "DO UPDATE SET body=excluded.body",
                (json.dumps(value, sort_keys=True),),
            )
            self._add(db, notes)

    def note(self, at, text, setup=None):
        with self.connection(True) as db:
            self._add(db, [(at, setup, text)])

    @staticmethod
    def _add(db, notes):
        db.executemany(
            "INSERT INTO paper_journal(at,setup,text) VALUES(?,?,?)",
            [(at.isoformat(), setup, text) for at, setup, text in notes],
        )

    def journal(self, limit=200):
        with self.connection() as db:
            rows = db.execute(
                "SELECT at,setup,text FROM paper_journal ORDER BY seq DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(at=row[0], setup=row[1], text=row[2]) for row in rows]

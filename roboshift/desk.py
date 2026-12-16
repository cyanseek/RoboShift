"""A real local work queue. Physical receipts live on a separate journal."""
from __future__ import annotations
import sqlite3

from .scenarios import COLORS, PLACES, STOPS


class Desk:
    def __init__(self, orders, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE work(code TEXT PRIMARY KEY, kit TEXT, dest TEXT, rev INTEGER,
                          cancelled INTEGER, issued INTEGER);
        CREATE TABLE entries(num INTEGER PRIMARY KEY, code TEXT, rev INTEGER, ref TEXT, at_step INTEGER);
        CREATE TABLE changes(num INTEGER PRIMARY KEY, code TEXT, rev INTEGER, kit TEXT, dest TEXT,
                             cancelled INTEGER, at_step INTEGER);
        """)
        with self.db:
            for o in orders:
                self.db.execute("INSERT INTO work VALUES(?,?,?,?,?,?)",
                                (o.code, o.kit, o.to, o.rev, o.cancelled, 0))

    def current(self):
        return [dict(code=r["code"], kit=r["kit"], to=r["dest"], rev=r["rev"],
                     cancelled=bool(r["cancelled"]), since=r["issued"])
                for r in self.db.execute("SELECT * FROM work ORDER BY rowid")]

    def rows(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM entries ORDER BY num")]

    def changes(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM changes ORDER BY num")]

    def revise(self, code, kit, dest, step):
        existing = next((o for o in self.current() if o["code"] == code), None)
        if not existing or kit not in COLORS or dest not in STOPS + PLACES + ("cancel",):
            raise ValueError("unknown order or destination")
        if any(r["code"] == code for r in self.rows()):
            raise ValueError("a signed order requires a new ticket")
        cancel = dest == "cancel"
        dest = existing["to"] if cancel else dest
        revision = existing["rev"] + 1
        with self.db:
            self.db.execute("UPDATE work SET kit=?,dest=?,rev=?,cancelled=?,issued=? WHERE code=?",
                            (kit, dest, revision, cancel, step, code))
            self.db.execute("INSERT INTO changes(code,rev,kit,dest,cancelled,at_step) VALUES(?,?,?,?,?,?)",
                            (code, revision, kit, dest, cancel, step))

    def sign(self, code, revision, ref, step):
        # Like a manual register it records what the operator claims. It cannot
        # consult the station's private journal to tell the operator if it is right.
        with self.db:
            self.db.execute("INSERT INTO entries(code,rev,ref,at_step) VALUES(?,?,?,?)",
                            (code, revision, ref, step))

    def close(self):
        self.db.close()

"""Atomic persistent admission budgets, distinct from the VND travel budget."""

import hashlib
import math
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo


class BudgetExceeded(RuntimeError):
    pass


def units(cost: float) -> int:
    if not math.isfinite(cost) or cost < 0:
        raise ValueError("Cost must be finite and nonnegative")
    return math.ceil(cost * 1_000_000)


class SpendLedger:
    def __init__(self, path, *, timezone="Asia/Bangkok", clock=None):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.timezone = ZoneInfo(timezone)
        self.clock = clock or (lambda: datetime.now(UTC))
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS spend (
              day TEXT, user TEXT, spent INTEGER NOT NULL DEFAULT 0,
              reserved INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day,user));
            CREATE TABLE IF NOT EXISTS reservations (
              id TEXT PRIMARY KEY, day TEXT, user TEXT, amount INTEGER);
            CREATE TABLE IF NOT EXISTS alerts (
              month TEXT, threshold INTEGER, PRIMARY KEY(month,threshold));
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            with db:
                yield db
        finally:
            db.close()

    def day(self):
        return self.clock().astimezone(self.timezone).date().isoformat()

    def reserve(self, user_id: str, maximum_cost: float, daily_cap: float) -> str:
        amount, cap = units(maximum_cost), units(daily_cap)
        user = hashlib.sha256(user_id.encode()).hexdigest()
        day, token = self.day(), uuid4().hex
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO spend(day,user) VALUES (?,?)", (day, user))
            spent, reserved = db.execute(
                "SELECT spent,reserved FROM spend WHERE day=? AND user=?", (day, user)
            ).fetchone()
            if spent + reserved + amount > cap:
                raise BudgetExceeded("Daily LLM operating-cost allowance exhausted")
            db.execute(
                "UPDATE spend SET reserved=reserved+? WHERE day=? AND user=?", (amount, day, user)
            )
            db.execute("INSERT INTO reservations VALUES (?,?,?,?)", (token, day, user, amount))
        return token

    def settle(self, token: str, actual_cost: float | None, monthly_budget: float) -> list[int]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT day,user,amount FROM reservations WHERE id=?", (token,)
            ).fetchone()
            if row is None:
                raise ValueError("Unknown or already settled reservation")
            day, user, reserved = row
            charged = reserved if actual_cost is None else units(actual_cost)
            db.execute(
                "UPDATE spend SET reserved=reserved-?,spent=spent+? WHERE day=? AND user=?",
                (reserved, charged, day, user),
            )
            db.execute("DELETE FROM reservations WHERE id=?", (token,))
            month = day[:7]
            total = db.execute(
                "SELECT COALESCE(SUM(spent),0) FROM spend WHERE day LIKE ?", (month + "%",)
            ).fetchone()[0]
            alerts = []
            for threshold in (50, 80, 100):
                if total >= units(monthly_budget) * threshold / 100:
                    cursor = db.execute(
                        "INSERT OR IGNORE INTO alerts VALUES (?,?)", (month, threshold)
                    )
                    if cursor.rowcount:
                        alerts.append(threshold)
            return alerts

    def summary(self, user_id: str) -> dict:
        user = hashlib.sha256(user_id.encode()).hexdigest()
        with self.connect() as db:
            row = db.execute(
                "SELECT spent,reserved FROM spend WHERE day=? AND user=?", (self.day(), user)
            ).fetchone() or (0, 0)
        return {"day": self.day(), "spent_usd": row[0] / 1e6, "reserved_usd": row[1] / 1e6}

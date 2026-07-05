"""
Работа с базой данных SQLite для финансового бота.
Хранит пользователей, траты и настройки бюджета.
"""

import sqlite3
from datetime import datetime, timedelta
from contextlib import contextmanager

DB_PATH = "finance_bot.db"


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Создаёт таблицы, если их ещё нет."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                plan TEXT DEFAULT 'free',
                monthly_budget REAL DEFAULT 0,
                created_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount REAL,
                category TEXT,
                description TEXT,
                created_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_expenses_user_date
            ON expenses (user_id, created_at)
        """)


def ensure_user(user_id: int, username: str | None):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, username, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username
            """,
            (user_id, username, datetime.utcnow().isoformat()),
        )


def add_expense(user_id: int, amount: float, category: str, description: str):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO expenses (user_id, amount, category, description, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, amount, category, description, datetime.utcnow().isoformat()),
        )


def get_expenses_since(user_id: int, since: datetime):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT amount, category, description, created_at
            FROM expenses
            WHERE user_id = ? AND created_at >= ?
            ORDER BY created_at DESC
            """,
            (user_id, since.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]


def get_totals_by_category(user_id: int, since: datetime):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT category, SUM(amount) as total, COUNT(*) as count
            FROM expenses
            WHERE user_id = ? AND created_at >= ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (user_id, since.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]


def get_month_total(user_id: int):
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) as total
            FROM expenses
            WHERE user_id = ? AND created_at >= ?
            """,
            (user_id, start_of_month.isoformat()),
        ).fetchone()
        return row["total"]


def set_budget(user_id: int, amount: float):
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET monthly_budget = ? WHERE user_id = ?",
            (amount, user_id),
        )


def get_budget(user_id: int) -> float:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT monthly_budget FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return row["monthly_budget"] if row else 0

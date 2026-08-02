"""Database abstraction layer supporting both SQLite and PostgreSQL.

Provides unified database access, transparent parameter translation (? -> %s for PostgreSQL),
lastrowid auto-capture via RETURNING id, dictionary row mapping, and auto-initialization.
"""

import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_database_type() -> str:
    """Returns 'postgres' if PostgreSQL configuration is present, else 'sqlite'."""
    db_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    postgres_db = os.environ.get("POSTGRES_DB") or os.environ.get("DB_NAME")

    # If running unit tests under pytest, force SQLite unless explicitly overridden
    main_script = sys.argv[0] if sys.argv else ""
    is_pytest = "pytest" in main_script or "PYTEST_CURRENT_TEST" in os.environ
    if is_pytest and not os.environ.get("FORCE_TEST_POSTGRES"):
        return "sqlite"

    if db_url or postgres_db:
        return "postgres"
    return "sqlite"


def get_sqlite_path() -> Path:
    """Returns SQLite database path for local dev/testing."""
    if os.environ.get("CUSTOM_DB_PATH"):
        return Path(os.environ["CUSTOM_DB_PATH"])
    main_script = sys.argv[0] if sys.argv else ""
    if "pytest" in main_script or "PYTEST_CURRENT_TEST" in os.environ:
        return Path("bookings.db")
    return PROJECT_ROOT / "bookings.db"


class DictRow(dict):
    """Dict subclass allowing key and index-based access like sqlite3.Row."""

    def __init__(self, items: dict):
        super().__init__(items)
        self._keys = list(items.keys())
        self._values = list(items.values())

    def __getitem__(self, item: Any) -> Any:
        if isinstance(item, int):
            return self._values[item]
        return super().__getitem__(item)

    def keys(self):
        return self._keys

    def __iter__(self):
        return iter(self._values)


class SmartCursor:
    """Cursor wrapper that translates ? to %s for PostgreSQL and captures lastrowid."""

    def __init__(self, real_cursor, is_postgres: bool):
        self._cursor = real_cursor
        self._is_postgres = is_postgres
        self.lastrowid = None

    def execute(self, sql: str, params: tuple = ()):
        if self._is_postgres:
            pg_sql = sql.replace("?", "%s")
            # Convert SQLite PRAGMA table_info to PostgreSQL query if called
            if "PRAGMA table_info" in pg_sql:
                table_name = pg_sql.split("(")[-1].split(")")[0].strip("'\" ")
                pg_sql = f"SELECT column_name as name FROM information_schema.columns WHERE table_name = '{table_name}'"
            
            is_insert = pg_sql.strip().upper().startswith("INSERT")
            if is_insert and "RETURNING" not in pg_sql.upper():
                pk_col = "invoice_id" if "INTO INVOICES" in pg_sql.upper() else "id"
                pg_sql += f" RETURNING {pk_col}"

            self._cursor.execute(pg_sql, params)

            if is_insert:
                try:
                    row = self._cursor.fetchone()
                    if row:
                        self.lastrowid = row[0] if isinstance(row, (tuple, list)) else row.get("id") or row[0]
                except Exception:
                    pass
        else:
            self._cursor.execute(sql, params)
            self.lastrowid = getattr(self._cursor, "lastrowid", None)
        return self

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        if self._is_postgres:
            return DictRow(dict(row))
        return row

    def fetchall(self):
        rows = self._cursor.fetchall()
        if not rows:
            return []
        if self._is_postgres:
            return [DictRow(dict(r)) for r in rows]
        return rows

    def __iter__(self):
        rows = self.fetchall()
        return iter(rows)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._cursor, name)


class SmartConnection:
    """Connection wrapper providing a uniform interface for SQLite and PostgreSQL."""

    def __init__(self, real_conn, is_postgres: bool):
        self._conn = real_conn
        self._is_postgres = is_postgres

    def cursor(self):
        real_cursor = self._conn.cursor()
        return SmartCursor(real_cursor, is_postgres=self._is_postgres)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        else:
            self.commit()
        self.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


def connect_db() -> SmartConnection:
    """Creates and returns a SmartConnection for PostgreSQL or SQLite."""
    db_type = get_database_type()

    if db_type == "postgres":
        import psycopg2
        import psycopg2.extras

        db_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
        if db_url:
            real_conn = psycopg2.connect(db_url, cursor_factory=psycopg2.extras.DictCursor)
        else:
            host = os.environ.get("POSTGRES_HOST") or os.environ.get("DB_HOST", "localhost")
            port = int(os.environ.get("POSTGRES_PORT") or os.environ.get("DB_PORT", 5432))
            dbname = os.environ.get("POSTGRES_DB") or os.environ.get("DB_NAME", "everhome_db")
            user = os.environ.get("POSTGRES_USER") or os.environ.get("DB_USER", "postgres")
            password = os.environ.get("POSTGRES_PASSWORD") or os.environ.get("DB_PASSWORD", "")

            cloud_sql_instance = os.environ.get("INSTANCE_CONNECTION_NAME")
            if cloud_sql_instance and os.path.exists(f"/cloudsql/{cloud_sql_instance}"):
                host = f"/cloudsql/{cloud_sql_instance}"

            real_conn = psycopg2.connect(
                dbname=dbname,
                user=user,
                password=password,
                host=host,
                port=port,
                cursor_factory=psycopg2.extras.DictCursor,
            )
        return SmartConnection(real_conn, is_postgres=True)
    else:
        db_path = get_sqlite_path()
        real_conn = sqlite3.connect(db_path)
        real_conn.row_factory = sqlite3.Row
        return SmartConnection(real_conn, is_postgres=False)


@contextmanager
def get_db_connection() -> Generator[SmartConnection, None, None]:
    """Yields a SmartConnection context manager."""
    conn = connect_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def execute_query(sql: str, params: tuple = (), fetch: str = "none") -> Any:
    """Executes a SQL query against SQLite or PostgreSQL.

    Returns DictRow objects or values depending on fetch ('one', 'all', 'lastrowid', 'none').
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        if fetch == "lastrowid":
            return cursor.lastrowid
        elif fetch == "one":
            return cursor.fetchone()
        elif fetch == "all":
            return cursor.fetchall()
        return None


def init_db() -> None:
    """Initializes schema for bookings and invoices tables."""
    db_type = get_database_type()

    if db_type == "postgres":
        bookings_table_sql = """
        CREATE TABLE IF NOT EXISTS bookings (
            id SERIAL PRIMARY KEY,
            customer_name TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            email TEXT,
            service_type TEXT NOT NULL,
            preferred_date TEXT NOT NULL,
            photos TEXT,
            additional_notes TEXT,
            service_details TEXT DEFAULT '',
            status TEXT DEFAULT 'Pending',
            assigned_workers TEXT DEFAULT '',
            assigned_vehicle TEXT DEFAULT '',
            task_checklist TEXT DEFAULT '{"workers_assigned": false, "vehicle_assigned": false, "customer_confirmed": false, "materials_prepared": false, "team_dispatched": false, "work_started": false, "work_completed": false, "invoice_generated": false}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            payment_status TEXT DEFAULT 'Unpaid',
            paid_at TEXT,
            pricing_total DOUBLE PRECISION,
            quotation_details TEXT DEFAULT '',
            is_archived INTEGER DEFAULT 0
        );
        """
        invoices_table_sql = """
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id SERIAL PRIMARY KEY,
            booking_id INTEGER NOT NULL,
            invoice_number TEXT,
            customer_name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            preferred_date TEXT,
            subtotal DOUBLE PRECISION NOT NULL,
            discount DOUBLE PRECISION DEFAULT 0.0,
            discount_type TEXT DEFAULT 'None',
            tax DOUBLE PRECISION NOT NULL,
            total DOUBLE PRECISION NOT NULL,
            payment_status TEXT DEFAULT 'Unpaid',
            status TEXT DEFAULT 'Unpaid',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            service_details TEXT,
            assigned_workers TEXT DEFAULT '',
            assigned_vehicle TEXT DEFAULT '',
            vat_percentage DOUBLE PRECISION,
            invoice_breakdown TEXT,
            due_date TEXT,
            items_json TEXT,
            pdf_path TEXT,
            FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
        );
        """
        execute_query(bookings_table_sql)
        execute_query(invoices_table_sql)
        try:
            execute_query("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS quotation_details TEXT DEFAULT ''")
        except Exception:
            pass
        try:
            execute_query("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS is_archived INTEGER DEFAULT 0")
        except Exception:
            pass
    else:
        bookings_table_sql = """
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            email TEXT,
            service_type TEXT NOT NULL,
            preferred_date TEXT NOT NULL,
            photos TEXT,
            additional_notes TEXT,
            service_details TEXT DEFAULT '',
            status TEXT DEFAULT 'Pending',
            assigned_workers TEXT DEFAULT '',
            assigned_vehicle TEXT DEFAULT '',
            task_checklist TEXT DEFAULT '{"workers_assigned": false, "vehicle_assigned": false, "customer_confirmed": false, "materials_prepared": false, "team_dispatched": false, "work_started": false, "work_completed": false, "invoice_generated": false}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            payment_status TEXT DEFAULT 'Unpaid',
            paid_at TEXT,
            pricing_total REAL,
            quotation_details TEXT DEFAULT '',
            is_archived INTEGER DEFAULT 0
        );
        """
        invoices_table_sql = """
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            invoice_number TEXT,
            customer_name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            preferred_date TEXT,
            subtotal REAL NOT NULL,
            discount REAL DEFAULT 0.0,
            discount_type TEXT DEFAULT 'None',
            tax REAL NOT NULL,
            total REAL NOT NULL,
            payment_status TEXT DEFAULT 'Unpaid',
            status TEXT DEFAULT 'Unpaid',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            service_details TEXT,
            assigned_workers TEXT DEFAULT '',
            assigned_vehicle TEXT DEFAULT '',
            vat_percentage REAL,
            invoice_breakdown TEXT,
            due_date TEXT,
            items_json TEXT,
            pdf_path TEXT,
            FOREIGN KEY (booking_id) REFERENCES bookings(id)
        );
        """
        execute_query(bookings_table_sql)
        execute_query(invoices_table_sql)
        try:
            execute_query("ALTER TABLE bookings ADD COLUMN quotation_details TEXT DEFAULT ''")
        except Exception:
            pass
        try:
            execute_query("ALTER TABLE bookings ADD COLUMN is_archived INTEGER DEFAULT 0")
        except Exception:
            pass

"""Unit tests for app/db.py database abstraction module."""

import pytest
from pathlib import Path

from app.db import DictRow, execute_query, get_database_type, init_db


@pytest.fixture(autouse=True)
def setup_tmp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def test_get_database_type_default() -> None:
    assert get_database_type() == "sqlite"


def test_dict_row_indexing() -> None:
    row = DictRow({"id": 1, "customer_name": "Alice", "status": "Pending"})
    assert row["id"] == 1
    assert row[0] == 1
    assert row["customer_name"] == "Alice"
    assert row[1] == "Alice"
    assert list(row.keys()) == ["id", "customer_name", "status"]


def test_execute_query_sqlite_crud() -> None:
    init_db()
    
    # Insert test booking
    booking_id = execute_query(
        """
        INSERT INTO bookings (customer_name, phone_number, email, service_type, preferred_date, service_details)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("Unit Test User", "+49 123 45678", "test@db.com", "Moving", "2026-08-10", "{}"),
        fetch="lastrowid",
    )
    assert booking_id is not None
    assert booking_id > 0

    # Select single booking
    row = execute_query(
        "SELECT * FROM bookings WHERE id = ?",
        (booking_id,),
        fetch="one",
    )
    assert row is not None
    assert row["customer_name"] == "Unit Test User"
    assert row["phone_number"] == "+49 123 45678"

    # Select all
    rows = execute_query("SELECT * FROM bookings WHERE customer_name = ?", ("Unit Test User",), fetch="all")
    assert len(rows) >= 1
    assert rows[0]["email"] == "test@db.com"

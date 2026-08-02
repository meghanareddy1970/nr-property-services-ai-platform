"""Migration script to transfer existing bookings and invoices from SQLite to PostgreSQL."""

import os
import sqlite3
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.db import connect_db, init_db


def migrate_sqlite_to_postgres(sqlite_path: str = "bookings.db") -> None:
    """Reads rows from local SQLite database and populates PostgreSQL."""
    sq_path = Path(sqlite_path)
    if not sq_path.is_absolute():
        sq_path = PROJECT_ROOT / sq_path

    if not sq_path.exists():
        print(f"SQLite file '{sq_path}' not found. Nothing to migrate.")
        return

    print(f"Reading from local SQLite: {sq_path}")
    sqlite_conn = sqlite3.connect(sq_path)
    sqlite_conn.row_factory = sqlite3.Row
    sqlite_cur = sqlite_conn.cursor()

    print("Initializing PostgreSQL tables if needed...")
    init_db()

    pg_conn = connect_db()
    if not pg_conn._is_postgres:
        print("Error: Target database is not PostgreSQL! Set DATABASE_URL or POSTGRES_DB environment variable.")
        return

    pg_cur = pg_conn.cursor()

    # Migrate Bookings
    sqlite_cur.execute("SELECT * FROM bookings")
    raw_bookings = sqlite_cur.fetchall()
    print(f"Migrating {len(raw_bookings)} bookings to PostgreSQL...")

    for raw_b in raw_bookings:
        b = dict(raw_b)
        pg_cur.execute(
            """
            INSERT INTO bookings (
                id, customer_name, phone_number, email, service_type, preferred_date,
                photos, additional_notes, service_details, status, assigned_workers,
                assigned_vehicle, task_checklist, created_at, payment_status, paid_at, pricing_total
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                customer_name = EXCLUDED.customer_name,
                phone_number = EXCLUDED.phone_number,
                email = EXCLUDED.email,
                service_type = EXCLUDED.service_type,
                preferred_date = EXCLUDED.preferred_date,
                status = EXCLUDED.status,
                payment_status = EXCLUDED.payment_status
            """,
            (
                b["id"],
                b["customer_name"],
                b["phone_number"],
                b["email"],
                b["service_type"],
                b["preferred_date"],
                b["photos"],
                b["additional_notes"],
                b["service_details"],
                b["status"],
                b.get("assigned_workers", ""),
                b.get("assigned_vehicle", ""),
                b.get("task_checklist", ""),
                b["created_at"],
                b.get("payment_status", "Unpaid"),
                b.get("paid_at"),
                b.get("pricing_total"),
            ),
        )

    # Migrate Invoices if table exists
    try:
        sqlite_cur.execute("SELECT * FROM invoices")
        raw_invoices = sqlite_cur.fetchall()
        print(f"Migrating {len(raw_invoices)} invoices to PostgreSQL...")
        for raw_inv in raw_invoices:
            inv = dict(raw_inv)
            pg_cur.execute(
                """
                INSERT INTO invoices (
                    invoice_id, booking_id, invoice_number, customer_name, service_type,
                    preferred_date, subtotal, discount, discount_type, tax, total,
                    payment_status, status, created_at, service_details, assigned_workers,
                    assigned_vehicle, vat_percentage, invoice_breakdown, due_date, items_json, pdf_path
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (invoice_id) DO NOTHING
                """,
                (
                    inv["invoice_id"],
                    inv["booking_id"],
                    inv.get("invoice_number"),
                    inv["customer_name"],
                    inv["service_type"],
                    inv.get("preferred_date"),
                    inv["subtotal"],
                    inv.get("discount", 0.0),
                    inv.get("discount_type", "None"),
                    inv["tax"],
                    inv["total"],
                    inv.get("payment_status", "Unpaid"),
                    inv.get("status", "Unpaid"),
                    inv["created_at"],
                    inv.get("service_details"),
                    inv.get("assigned_workers", ""),
                    inv.get("assigned_vehicle", ""),
                    inv.get("vat_percentage"),
                    inv.get("invoice_breakdown"),
                    inv.get("due_date"),
                    inv.get("items_json"),
                    inv.get("pdf_path"),
                ),
            )
    except Exception as e:
        print("Note on invoices migration:", e)

    pg_conn.commit()
    pg_conn.close()
    sqlite_conn.close()

    # Reset auto-increment sequence for PostgreSQL
    with connect_db() as pg_c:
        c = pg_c.cursor()
        c.execute("SELECT setval('bookings_id_seq', (SELECT MAX(id) FROM bookings))")
        c.execute("SELECT setval('invoices_invoice_id_seq', (SELECT MAX(invoice_id) FROM invoices))")
        pg_c.commit()

    print("Data migration to PostgreSQL completed successfully!")


if __name__ == "__main__":
    migrate_sqlite_to_postgres()

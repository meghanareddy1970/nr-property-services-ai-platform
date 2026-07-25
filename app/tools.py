import datetime
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

from typing import Any

from app.pricing import calculate_pricing_breakdown
from app.validation import (
    validate_address,
    validate_date,
    validate_dimensions,
    validate_email,
    validate_floors,
    validate_furniture_quantity,
    validate_kitchen_brand,
    validate_name,
    validate_phone,
    validate_problem_description,
    validate_yes_no,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _get_db_path() -> Path:
    """Returns the path to the SQLite database."""
    if os.environ.get("CUSTOM_DB_PATH"):
        return Path(os.environ["CUSTOM_DB_PATH"])
    # If running inside pytest with isolated tmp_path CWD, respect CWD's bookings.db
    main_script = sys.argv[0] if sys.argv else ""
    if "pytest" in main_script or "PYTEST_CURRENT_TEST" in os.environ:
        return Path("bookings.db")
    return PROJECT_ROOT / "bookings.db"


def enforce_db_safety(db_path: Path) -> None:
    """Enforces safety rules to prevent accidental deletion/overwriting of the production database."""
    abs_path = db_path.resolve()
    # Check if the path targets the production bookings.db at the project root
    is_prod_db = (
        abs_path.name == "bookings.db" and (abs_path.parent / "pyproject.toml").exists()
    )
    if is_prod_db:
        # Determine if we are running in a standalone script context
        main_script = sys.argv[0] if sys.argv else ""
        is_testing = "pytest" in main_script or "PYTEST_CURRENT_TEST" in os.environ
        is_server = (
            "uvicorn" in main_script
            or "fast_api_app" in main_script
            or "gunicorn" in main_script
            or "adk" in main_script
            or "agents-cli" in main_script
            or "python" in main_script
        )

        # If not running in a test or standard server run, and not forced, raise error
        if not (is_testing or is_server) and not os.environ.get("FORCE_PROD_DB"):
            print(
                f"ERROR: Safeguard block! Access to the production database '{abs_path}' "
                f"from standalone script '{main_script}' was blocked to prevent data loss.\n"
                f"To bypass this check, set environment variable FORCE_PROD_DB=1.",
                file=sys.stderr,
            )
            sys.exit(1)


def _init_db(db_path: Path | None = None) -> None:
    """Initializes the SQLite database and migrates existing JSON/SQLite bookings to the new schema if necessary."""
    if db_path is None:
        db_path = _get_db_path()
    enforce_db_safety(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()

        # Create invoices table if it does not exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER,
                invoice_number TEXT UNIQUE,
                customer_name TEXT,
                service_type TEXT,
                subtotal REAL,
                discount REAL,
                discount_type TEXT DEFAULT 'None',
                tax REAL,
                total REAL,
                payment_status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                service_details TEXT,
                assigned_workers TEXT DEFAULT '',
                assigned_vehicle TEXT DEFAULT '',
                vat_percentage REAL,
                invoice_breakdown TEXT,
                due_date TEXT
            )
        """)
        conn.commit()

        # Check invoices columns for migration
        cursor.execute("PRAGMA table_info(invoices)")
        invoice_columns = [row[1] for row in cursor.fetchall()]
        if invoice_columns:
            modified = False
            if "discount_type" not in invoice_columns:
                cursor.execute(
                    "ALTER TABLE invoices ADD COLUMN discount_type TEXT DEFAULT 'None'"
                )
                modified = True
            if "service_details" not in invoice_columns:
                cursor.execute("ALTER TABLE invoices ADD COLUMN service_details TEXT")
                modified = True
            if "assigned_workers" not in invoice_columns:
                cursor.execute(
                    "ALTER TABLE invoices ADD COLUMN assigned_workers TEXT DEFAULT ''"
                )
                modified = True
            if "assigned_vehicle" not in invoice_columns:
                cursor.execute(
                    "ALTER TABLE invoices ADD COLUMN assigned_vehicle TEXT DEFAULT ''"
                )
                modified = True
            if "vat_percentage" not in invoice_columns:
                cursor.execute("ALTER TABLE invoices ADD COLUMN vat_percentage REAL")
                modified = True
            if "invoice_breakdown" not in invoice_columns:
                cursor.execute("ALTER TABLE invoices ADD COLUMN invoice_breakdown TEXT")
                modified = True
            if "due_date" not in invoice_columns:
                cursor.execute("ALTER TABLE invoices ADD COLUMN due_date TEXT")
                modified = True
            if modified:
                conn.commit()

            # Populate missing due_dates
            cursor.execute("SELECT invoice_id, created_at, due_date FROM invoices")
            rows = cursor.fetchall()
            for r_id, created_at, due_date in rows:
                if not due_date:
                    try:
                        date_str = created_at.split()[0]
                        dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
                    except Exception:
                        dt = datetime.datetime.utcnow()
                    due_dt = dt + datetime.timedelta(days=14)
                    due_str = due_dt.strftime("%Y-%m-%d")
                    cursor.execute(
                        "UPDATE invoices SET due_date = ? WHERE invoice_id = ?",
                        (due_str, r_id),
                    )
            conn.commit()

        # Check if the table exists and check its columns
        cursor.execute("PRAGMA table_info(bookings)")
        columns = [row[1] for row in cursor.fetchall()]

        if columns:
            modified = False
            if "status" not in columns:
                # If the table exists but lacks the status column, alter it to add the column
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN status TEXT DEFAULT 'Pending'"
                )
                modified = True
            if "assigned_workers" not in columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN assigned_workers TEXT DEFAULT ''"
                )
                modified = True
            if "assigned_vehicle" not in columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN assigned_vehicle TEXT DEFAULT ''"
                )
                modified = True
            if "task_checklist" not in columns:
                cursor.execute(
                    'ALTER TABLE bookings ADD COLUMN task_checklist TEXT DEFAULT \'{"workers_assigned": false, "vehicle_assigned": false, "customer_confirmed": false, "materials_prepared": false, "team_dispatched": false, "work_started": false, "work_completed": false, "invoice_generated": false}\''
                )
                modified = True
            if "payment_status" not in columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN payment_status TEXT DEFAULT 'Unpaid'"
                )
                modified = True
            if "paid_at" not in columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN paid_at TEXT"
                )
                modified = True
            if modified:
                conn.commit()
                # Refresh columns list
                cursor.execute("PRAGMA table_info(bookings)")
                columns = [row[1] for row in cursor.fetchall()]

        if columns and "service_details" not in columns:
            # Migration needed from old SQLite schema to new SQLite schema
            cursor.execute("ALTER TABLE bookings RENAME TO bookings_old")

            # Create new table
            cursor.execute("""
                CREATE TABLE bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_name TEXT NOT NULL,
                    phone_number TEXT NOT NULL,
                    email TEXT,
                    service_type TEXT NOT NULL,
                    preferred_date TEXT NOT NULL,
                    photos TEXT,
                    additional_notes TEXT,
                    service_details TEXT NOT NULL,
                    status TEXT DEFAULT 'Pending',
                    assigned_workers TEXT DEFAULT '',
                    assigned_vehicle TEXT DEFAULT '',
                    task_checklist TEXT DEFAULT '{"workers_assigned": false, "vehicle_assigned": false, "customer_confirmed": false, "materials_prepared": false, "team_dispatched": false, "work_started": false, "work_completed": false, "invoice_generated": false}',
                    payment_status TEXT DEFAULT 'Unpaid',
                    paid_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Query all old bookings
            cursor.execute("""
                SELECT id, customer_name, phone_number, service_type, from_address, to_address,
                       preferred_date, number_of_floors, elevator_available, furniture_quantity,
                       photos, additional_notes, email, created_at
                FROM bookings_old
            """)
            old_rows = cursor.fetchall()
            for r in old_rows:
                # Construct service_details for Moving or Cleaning
                if r[3] == "Cleaning":
                    notes = r[11] or ""
                    property_type = "N/A"
                    property_size = "N/A"
                    cleaning_type = "Regular"
                    clean_notes = notes
                    if notes.startswith("[Cleaning Details]"):
                        try:
                            # E.g. "[Cleaning Details] Property Type: Apartment, Property Size: 100sqm, Cleaning Type: Deep\nNotes: <Customer notes>"
                            header, *rest = notes.split("\n", 1)
                            clean_notes = rest[0] if rest else ""
                            if clean_notes.startswith("Notes:"):
                                clean_notes = clean_notes[len("Notes:") :].strip()
                            # Parse details
                            details_part = header.replace(
                                "[Cleaning Details]", ""
                            ).strip()
                            parts = [p.strip() for p in details_part.split(",")]
                            for part in parts:
                                if part.startswith("Property Type:"):
                                    property_type = part.replace(
                                        "Property Type:", ""
                                    ).strip()
                                elif part.startswith("Property Size:"):
                                    property_size = part.replace(
                                        "Property Size:", ""
                                    ).strip()
                                elif part.startswith("Cleaning Type:"):
                                    cleaning_type = part.replace(
                                        "Cleaning Type:", ""
                                    ).strip()
                        except Exception:
                            pass

                    service_details = {
                        "property_address": r[4],  # Was mapped to from_address
                        "property_type": property_type,
                        "property_size": property_size,
                        "cleaning_type": cleaning_type,
                    }
                else:
                    # Treat as Moving
                    service_details = {
                        "from_address": r[4],
                        "to_address": r[5],
                        "number_of_floors": r[7],
                        "elevator_available": bool(r[8]),
                        "furniture_quantity": r[9],
                    }

                cursor.execute(
                    """
                    INSERT INTO bookings (
                        id, customer_name, phone_number, email, service_type, preferred_date,
                        photos, additional_notes, service_details, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        r[0],
                        r[1],
                        r[2],
                        r[12],
                        r[3],
                        r[6],
                        r[10],
                        clean_notes if r[3] == "Cleaning" else r[11],
                        json.dumps(service_details),
                        "Pending",
                        r[13],
                    ),
                )

            cursor.execute("DROP TABLE bookings_old")
            conn.commit()

        elif not columns:
            # Create new table from scratch
            cursor.execute("""
                CREATE TABLE bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_name TEXT NOT NULL,
                    phone_number TEXT NOT NULL,
                    email TEXT,
                    service_type TEXT NOT NULL,
                    preferred_date TEXT NOT NULL,
                    photos TEXT,
                    additional_notes TEXT,
                    service_details TEXT NOT NULL,
                    status TEXT DEFAULT 'Pending',
                    assigned_workers TEXT DEFAULT '',
                    assigned_vehicle TEXT DEFAULT '',
                    task_checklist TEXT DEFAULT '{"workers_assigned": false, "vehicle_assigned": false, "customer_confirmed": false, "materials_prepared": false, "team_dispatched": false, "work_started": false, "work_completed": false, "invoice_generated": false}',
                    payment_status TEXT DEFAULT 'Unpaid',
                    paid_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

            # Migrate legacy bookings.json if it exists (inserting into new format)
            json_path = Path("bookings.json")
            if json_path.exists():
                try:
                    with open(json_path, encoding="utf-8") as f:
                        bookings = json.load(f)
                    if isinstance(bookings, list):
                        for b in bookings:
                            srv_type = b.get("service_type", "Moving")
                            if srv_type == "Cleaning":
                                srv_details = {
                                    "property_address": b.get("from_address", ""),
                                    "property_type": "N/A",
                                    "property_size": "N/A",
                                    "cleaning_type": "Regular",
                                }
                            else:
                                srv_details = {
                                    "from_address": b.get("from_address", ""),
                                    "to_address": b.get("to_address", ""),
                                    "number_of_floors": b.get("number_of_floors", 0),
                                    "elevator_available": b.get(
                                        "elevator_available", False
                                    ),
                                    "furniture_quantity": b.get(
                                        "furniture_quantity", ""
                                    ),
                                }
                            cursor.execute(
                                """
                                INSERT INTO bookings (
                                    customer_name, phone_number, email, service_type, preferred_date,
                                    photos, additional_notes, service_details
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                                (
                                    b.get("customer_name"),
                                    b.get("phone_number"),
                                    b.get("email"),
                                    srv_type,
                                    b.get("preferred_date", ""),
                                    json.dumps(b.get("photos", [])),
                                    b.get("additional_notes"),
                                    json.dumps(srv_details),
                                ),
                            )
                        conn.commit()
                    backup_path = json_path.with_suffix(".json.bak")
                    json_path.rename(backup_path)
                except Exception:
                    pass
    finally:
        conn.close()


def save_booking(
    customer_name: str,
    phone_number: str,
    service_type: str,
    preferred_date: str,
    service_details: dict,
    photos: list[str] | None = None,
    additional_notes: str | None = None,
    email: str | None = None,
) -> dict:
    """Saves the booking details collected from the customer.

    Args:
        customer_name: The full name of the customer.
        phone_number: The contact phone number of the customer.
        service_type: The type of service requested (e.g., Moving, Kitchen Installation, Furniture Assembly, Cleaning, Painting, Plumbing, or Electrical).
        preferred_date: The customer's preferred date for the service.
        service_details: A dictionary containing service-specific details.
        photos: An optional list of photo filenames or descriptions uploaded by the customer.
        additional_notes: Any additional notes or special requirements.
        email: The customer's email address for sending the quotation.

    Returns:
        A dictionary containing the status of the operation, a copy of the saved details, and the new booking ID.
    """
    # 1. Validate customer inputs
    if not validate_name(customer_name):
        return {
            "status": "error",
            "message": "Invalid customer name format. Must contain at least 2 characters (letters, spaces, hyphens, or apostrophes).",
        }

    if not validate_phone(phone_number):
        return {
            "status": "error",
            "message": "Invalid phone number. It must be a valid international or local number of 8-15 digits.",
        }

    if email and not validate_email(email):
        return {
            "status": "error",
            "message": "Invalid email address format.",
        }

    if not validate_date(preferred_date):
        return {
            "status": "error",
            "message": "Invalid preferred date. It must be natural language like 'Today'/'Tomorrow'/'Next Monday' or a valid DD-MM-YYYY / DD/MM/YYYY / YYYY-MM-DD date.",
        }

    # 2. Normalize and validate service-specific details
    normalized_details = service_details.copy() if service_details is not None else {}

    if service_type == "Moving":
        from_addr = normalized_details.get("from_address")
        to_addr = normalized_details.get("to_address")
        if not validate_address(from_addr) or not validate_address(to_addr):
            return {
                "status": "error",
                "message": "Invalid from_address or to_address. Please provide a valid location, city, or street address.",
            }

        floors = normalized_details.get("number_of_floors")
        if not validate_floors(floors):
            return {
                "status": "error",
                "message": "Invalid number of floors. Must be a positive integer.",
            }
        normalized_details["number_of_floors"] = int(floors)

        elevator = normalized_details.get("elevator_available")
        norm_elevator = validate_yes_no(elevator)
        if norm_elevator is None:
            return {
                "status": "error",
                "message": "Invalid elevator_available value. Must be Yes, No, Y, N or boolean.",
            }
        normalized_details["elevator_available"] = norm_elevator

        qty = normalized_details.get("furniture_quantity")
        if not validate_furniture_quantity(qty):
            return {
                "status": "error",
                "message": "Invalid furniture quantity. Please provide a meaningful description.",
            }

    elif service_type == "Cleaning":
        addr = normalized_details.get("property_address")
        if not validate_address(addr):
            return {
                "status": "error",
                "message": "Invalid property address. Please provide a valid location, city, or street address.",
            }

    elif service_type == "Kitchen Installation":
        addr = normalized_details.get("installation_address")
        if not validate_address(addr):
            return {
                "status": "error",
                "message": "Invalid installation address. Please provide a valid location, city, or street address.",
            }

        brand = normalized_details.get("kitchen_brand")
        if not validate_kitchen_brand(brand):
            return {
                "status": "error",
                "message": "Invalid kitchen brand. Please provide a valid brand name.",
            }

        dim = normalized_details.get("kitchen_dimensions")
        if not validate_dimensions(dim):
            return {
                "status": "error",
                "message": "Invalid kitchen dimensions. Please provide a meaningful measurement.",
            }

        removed = normalized_details.get("old_kitchen_removed")
        norm_removed = validate_yes_no(removed)
        if norm_removed is None:
            return {
                "status": "error",
                "message": "Invalid old_kitchen_removed value. Must be Yes, No, Y, N or boolean.",
            }
        normalized_details["old_kitchen_removed"] = norm_removed

    elif service_type == "Furniture Assembly":
        addr = normalized_details.get("assembly_address")
        if not validate_address(addr):
            return {
                "status": "error",
                "message": "Invalid assembly address. Please provide a valid location, city, or street address.",
            }

        qty = normalized_details.get("furniture_quantity")
        if not validate_furniture_quantity(qty):
            return {
                "status": "error",
                "message": "Invalid furniture quantity. Please provide a meaningful description.",
            }

    elif service_type == "Painting":
        addr = normalized_details.get("property_address")
        if not validate_address(addr):
            return {
                "status": "error",
                "message": "Invalid property address. Please provide a valid location, city, or street address.",
            }

    elif service_type in ["Plumbing", "Electrical"]:
        addr = normalized_details.get("property_address")
        if not validate_address(addr):
            return {
                "status": "error",
                "message": "Invalid property address. Please provide a valid location, city, or street address.",
            }

        desc = normalized_details.get("problem_description")
        if not validate_problem_description(desc):
            return {
                "status": "error",
                "message": "Invalid problem description. Please provide a meaningful description of the issue.",
            }

        emergency = normalized_details.get("emergency")
        norm_emergency = validate_yes_no(emergency)
        if norm_emergency is None:
            return {
                "status": "error",
                "message": "Invalid emergency value. Must be Yes, No, Y, N or boolean.",
            }
        normalized_details["emergency"] = norm_emergency

    default_checklist = {
        "workers_assigned": False,
        "vehicle_assigned": False,
        "customer_confirmed": False,
        "materials_prepared": False,
        "team_dispatched": False,
        "work_started": False,
        "work_completed": False,
        "invoice_generated": False,
    }

    booking = {
        "customer_name": customer_name,
        "phone_number": phone_number,
        "service_type": service_type,
        "preferred_date": preferred_date,
        "service_details": normalized_details,
        "photos": photos if photos is not None else [],
        "additional_notes": additional_notes,
        "email": email,
        "status": "Pending",
        "assigned_workers": "",
        "assigned_vehicle": "",
        "task_checklist": default_checklist,
        "payment_status": "Unpaid",
        "paid_at": None,
    }

    db_path = _get_db_path()

    # Initialize the database and perform schema migration if needed
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
            "booking": booking,
        }

    # Save details to SQLite
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO bookings (
                    customer_name, phone_number, email, service_type, preferred_date,
                    photos, additional_notes, service_details, assigned_workers, assigned_vehicle, task_checklist
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    customer_name,
                    phone_number,
                    email,
                    service_type,
                    preferred_date,
                    json.dumps(booking["photos"]),
                    additional_notes,
                    json.dumps(normalized_details),
                    "",
                    "",
                    json.dumps(default_checklist),
                ),
            )
            conn.commit()
            booking_id = cursor.lastrowid
            booking["id"] = booking_id
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to save booking to database: {e!s}",
            "booking": booking,
        }

    return {
        "status": "success",
        "message": f"Successfully saved booking details for {customer_name}.",
        "booking": booking,
        "booking_id": booking_id,
    }


def _parse_checklist(
    checklist_json: str,
    status: str,
    assigned_workers: str = "",
    assigned_vehicle: str = "",
) -> dict:
    try:
        checklist = json.loads(checklist_json) if checklist_json else {}
    except Exception:
        checklist = {}

    if assigned_workers and str(assigned_workers).strip():
        checklist["workers_assigned"] = True
    if assigned_vehicle and str(assigned_vehicle).strip():
        checklist["vehicle_assigned"] = True

    # Enforce workflow consistency rules dynamically
    if status == "Confirmed":
        checklist["customer_confirmed"] = True

    return checklist


def get_booking(booking_id: int) -> dict:
    """Retrieves the details of a saved booking from the database.

    Args:
        booking_id: The unique ID of the booking to retrieve.

    Returns:
        A dictionary containing the status of the operation and the retrieved booking details.
    """
    db_path = _get_db_path()
    if not db_path.exists():
        return {
            "status": "error",
            "message": f"Database file not found at {db_path!s}. No bookings exist yet.",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, customer_name, phone_number, email, service_type, preferred_date,
                       photos, additional_notes, service_details, status, assigned_workers,
                       assigned_vehicle, task_checklist, created_at, payment_status, paid_at
                FROM bookings
                WHERE id = ?
            """,
                (booking_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return {
                    "status": "error",
                    "message": f"Booking with ID {booking_id} not found in database.",
                }

            booking = {
                "id": row[0],
                "customer_name": row[1],
                "phone_number": row[2],
                "email": row[3],
                "service_type": row[4],
                "preferred_date": row[5],
                "photos": json.loads(row[6]) if row[6] else [],
                "additional_notes": row[7],
                "service_details": json.loads(row[8]) if row[8] else {},
                "status": row[9],
                "assigned_workers": row[10] or "",
                "assigned_vehicle": row[11] or "",
                "task_checklist": _parse_checklist(row[12], row[9], row[10], row[11]),
                "created_at": row[13],
                "payment_status": row[14] if len(row) > 14 and row[14] else "Unpaid",
                "paid_at": row[15] if len(row) > 15 else None,
            }
            return {
                "status": "success",
                "booking": booking,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve booking from database: {e!s}",
        }


def get_booking_status(booking_id: int) -> dict:
    """Retrieves the status of a saved booking.

    Args:
        booking_id: The unique ID of the booking to retrieve.

    Returns:
        A dictionary containing the booking ID, customer name, and current status.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, customer_name, status
                FROM bookings
                WHERE id = ?
            """,
                (booking_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return {
                    "status": "error",
                    "message": f"Booking with ID {booking_id} not found in database.",
                }
            return {
                "status": "success",
                "booking_id": row[0],
                "customer_name": row[1],
                "current_status": row[2],
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve booking status from database: {e!s}",
        }


def update_booking(
    booking_id: int,
    customer_name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    preferred_date: str | None = None,
    additional_notes: str | None = None,
    photos: list[str] | None = None,
    from_address: str | None = None,
    to_address: str | None = None,
    property_address: str | None = None,
    installation_address: str | None = None,
    assembly_address: str | None = None,
    furniture_quantity: str | None = None,
    kitchen_dimensions: str | None = None,
    property_type: str | None = None,
    property_size: str | None = None,
    cleaning_type: str | None = None,
    problem_description: str | None = None,
) -> dict:
    """Updates selected fields of an existing booking.

    Args:
        booking_id: The ID of the booking to update.
        customer_name: Optional new customer name.
        phone: Optional new phone number.
        email: Optional new email address.
        preferred_date: Optional new preferred service date.
        additional_notes: Optional new additional notes.
        photos: Optional new photos list.
        from_address: Optional new starting address (Moving only).
        to_address: Optional new ending address (Moving only).
        property_address: Optional new property address (Cleaning, Painting, Plumbing, Electrical).
        installation_address: Optional new installation address (Kitchen Installation).
        assembly_address: Optional new assembly address (Furniture Assembly).
        furniture_quantity: Optional new furniture quantity (Moving, Furniture Assembly).
        kitchen_dimensions: Optional new kitchen dimensions (Kitchen Installation).
        property_type: Optional new property type (Cleaning).
        property_size: Optional new property size (Cleaning).
        cleaning_type: Optional new cleaning type (Cleaning).
        problem_description: Optional new problem description (Plumbing, Electrical).

    Returns:
        A dictionary with the updated booking or error status.
    """
    res = get_booking(booking_id)
    if res["status"] != "success":
        return res
    booking = res["booking"]
    service_type = booking["service_type"]

    updates = {}
    service_details_updates = {}

    # Validate and apply common fields
    if customer_name is not None:
        if not validate_name(customer_name):
            return {
                "status": "error",
                "message": "Invalid customer name format. Must contain at least 2 characters (letters, spaces, hyphens, or apostrophes).",
            }
        updates["customer_name"] = customer_name

    if phone is not None:
        if not validate_phone(phone):
            return {
                "status": "error",
                "message": "Invalid phone number. It must be a valid international or local number of 8-15 digits.",
            }
        updates["phone_number"] = phone

    if email is not None:
        if not validate_email(email):
            return {
                "status": "error",
                "message": "Invalid email address format.",
            }
        updates["email"] = email

    if preferred_date is not None:
        if not validate_date(preferred_date):
            return {
                "status": "error",
                "message": "Invalid preferred date. It must be natural language like 'Today'/'Tomorrow'/'Next Monday' or a valid date format.",
            }
        updates["preferred_date"] = preferred_date

    if additional_notes is not None:
        updates["additional_notes"] = additional_notes

    if photos is not None:
        updates["photos"] = json.dumps(photos)

    # Validate and apply service-specific fields
    if service_type == "Moving":
        if any(
            v is not None
            for v in [
                property_address,
                installation_address,
                assembly_address,
                kitchen_dimensions,
                property_type,
                property_size,
                cleaning_type,
                problem_description,
            ]
        ):
            return {
                "status": "error",
                "message": "Cannot update cleaning, kitchen, assembly, plumbing or electrical fields for a Moving booking.",
            }
        if from_address is not None:
            if not validate_address(from_address):
                return {
                    "status": "error",
                    "message": "Invalid from_address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["from_address"] = from_address
        if to_address is not None:
            if not validate_address(to_address):
                return {
                    "status": "error",
                    "message": "Invalid to_address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["to_address"] = to_address
        if furniture_quantity is not None:
            if not validate_furniture_quantity(furniture_quantity):
                return {
                    "status": "error",
                    "message": "Invalid furniture quantity. Please provide a meaningful description.",
                }
            service_details_updates["furniture_quantity"] = furniture_quantity

    elif service_type == "Cleaning":
        if any(
            v is not None
            for v in [
                from_address,
                to_address,
                installation_address,
                assembly_address,
                furniture_quantity,
                kitchen_dimensions,
                problem_description,
            ]
        ):
            return {
                "status": "error",
                "message": "Cannot update moving, kitchen, assembly, plumbing or electrical fields for a Cleaning booking.",
            }
        if property_address is not None:
            if not validate_address(property_address):
                return {
                    "status": "error",
                    "message": "Invalid property address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["property_address"] = property_address
        if property_type is not None:
            service_details_updates["property_type"] = property_type
        if property_size is not None:
            service_details_updates["property_size"] = property_size
        if cleaning_type is not None:
            service_details_updates["cleaning_type"] = cleaning_type

    elif service_type == "Kitchen Installation":
        if any(
            v is not None
            for v in [
                from_address,
                to_address,
                property_address,
                assembly_address,
                furniture_quantity,
                property_type,
                property_size,
                cleaning_type,
                problem_description,
            ]
        ):
            return {
                "status": "error",
                "message": "Cannot update moving, cleaning, assembly, plumbing or electrical fields for a Kitchen Installation booking.",
            }
        if installation_address is not None:
            if not validate_address(installation_address):
                return {
                    "status": "error",
                    "message": "Invalid installation address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["installation_address"] = installation_address
        if kitchen_dimensions is not None:
            if not validate_dimensions(kitchen_dimensions):
                return {
                    "status": "error",
                    "message": "Invalid kitchen dimensions. Please provide a meaningful measurement.",
                }
            service_details_updates["kitchen_dimensions"] = kitchen_dimensions

    elif service_type == "Furniture Assembly":
        if any(
            v is not None
            for v in [
                from_address,
                to_address,
                property_address,
                installation_address,
                kitchen_dimensions,
                property_type,
                property_size,
                cleaning_type,
                problem_description,
            ]
        ):
            return {
                "status": "error",
                "message": "Cannot update moving, cleaning, kitchen, plumbing or electrical fields for a Furniture Assembly booking.",
            }
        if assembly_address is not None:
            if not validate_address(assembly_address):
                return {
                    "status": "error",
                    "message": "Invalid assembly address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["assembly_address"] = assembly_address
        if furniture_quantity is not None:
            if not validate_furniture_quantity(furniture_quantity):
                return {
                    "status": "error",
                    "message": "Invalid furniture quantity. Please provide a meaningful description.",
                }
            service_details_updates["furniture_quantity"] = furniture_quantity

    elif service_type == "Painting":
        if any(
            v is not None
            for v in [
                from_address,
                to_address,
                installation_address,
                assembly_address,
                furniture_quantity,
                kitchen_dimensions,
                property_type,
                property_size,
                cleaning_type,
                problem_description,
            ]
        ):
            return {
                "status": "error",
                "message": "Cannot update moving, kitchen, assembly, cleaning, plumbing or electrical fields for a Painting booking.",
            }
        if property_address is not None:
            if not validate_address(property_address):
                return {
                    "status": "error",
                    "message": "Invalid property address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["property_address"] = property_address

    elif service_type in ["Plumbing", "Electrical"]:
        if any(
            v is not None
            for v in [
                from_address,
                to_address,
                installation_address,
                assembly_address,
                furniture_quantity,
                kitchen_dimensions,
                property_type,
                property_size,
                cleaning_type,
            ]
        ):
            return {
                "status": "error",
                "message": f"Cannot update moving, kitchen, assembly, or cleaning fields for a {service_type} booking.",
            }
        if property_address is not None:
            if not validate_address(property_address):
                return {
                    "status": "error",
                    "message": "Invalid property address. Please provide a valid location, city, or street address.",
                }
            service_details_updates["property_address"] = property_address
        if problem_description is not None:
            if not validate_problem_description(problem_description):
                return {
                    "status": "error",
                    "message": "Invalid problem description. Please provide a meaningful description of the issue.",
                }
            service_details_updates["problem_description"] = problem_description

    if service_details_updates:
        existing_details = booking.get("service_details", {})
        existing_details.update(service_details_updates)
        updates["service_details"] = json.dumps(existing_details)

    if updates:
        db_path = _get_db_path()
        enforce_db_safety(db_path)
        try:
            conn = sqlite3.connect(db_path)
            try:
                cursor = conn.cursor()
                set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
                params = [*updates.values(), booking_id]
                cursor.execute(
                    f"UPDATE bookings SET {set_clause} WHERE id = ?",
                    params,
                )
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error as e:
            return {
                "status": "error",
                "message": f"Failed to update booking in database: {e!s}",
            }

    updated_res = get_booking(booking_id)
    if updated_res["status"] == "success":
        return {
            "status": "success",
            "message": "Successfully updated booking.",
            "booking": updated_res["booking"],
        }
    return updated_res


def cancel_booking(booking_id: int) -> dict:
    """Cancels an existing booking by setting its status to 'Cancelled'.

    Args:
        booking_id: The unique ID of the booking to cancel.

    Returns:
        A dictionary indicating the result of the cancellation.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    res = get_booking(booking_id)
    if res["status"] != "success":
        return res

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE bookings SET status = 'Cancelled' WHERE id = ?",
                (booking_id,),
            )
            conn.commit()
            return {
                "status": "success",
                "message": f"Booking ID {booking_id} has been successfully cancelled.",
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to cancel booking in database: {e!s}",
        }


def get_all_bookings() -> dict:
    """Retrieves all bookings from the database.

    Returns:
        A dictionary containing the status and a list of all retrieved bookings.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, customer_name, phone_number, email, service_type, preferred_date,
                       photos, additional_notes, service_details, status, assigned_workers,
                       assigned_vehicle, task_checklist, created_at, payment_status, paid_at
                FROM bookings
                ORDER BY id ASC
            """
            )
            rows = cursor.fetchall()
            bookings = []
            for row in rows:
                bookings.append(
                    {
                        "id": row[0],
                        "customer_name": row[1],
                        "phone_number": row[2],
                        "email": row[3],
                        "service_type": row[4],
                        "preferred_date": row[5],
                        "photos": json.loads(row[6]) if row[6] else [],
                        "additional_notes": row[7],
                        "service_details": json.loads(row[8]) if row[8] else {},
                        "status": row[9],
                        "assigned_workers": row[10] or "",
                        "assigned_vehicle": row[11] or "",
                        "task_checklist": _parse_checklist(row[12], row[9], row[10], row[11]),
                        "created_at": row[13],
                        "payment_status": row[14] if len(row) > 14 and row[14] else "Unpaid",
                        "paid_at": row[15] if len(row) > 15 else None,
                    }
                )
            return {
                "status": "success",
                "bookings": bookings,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve bookings from database: {e!s}",
        }


def get_bookings_by_status(status: str) -> dict:
    """Retrieves bookings filtered by status.

    Args:
        status: The status to filter by (Pending, Confirmed, In Progress, Completed, Cancelled).

    Returns:
        A dictionary containing the status and a list of matching bookings.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, customer_name, phone_number, email, service_type, preferred_date,
                       photos, additional_notes, service_details, status, assigned_workers,
                       assigned_vehicle, task_checklist, created_at
                FROM bookings
                WHERE status = ?
                ORDER BY id ASC
            """,
                (status,),
            )
            rows = cursor.fetchall()
            bookings = []
            for row in rows:
                bookings.append(
                    {
                        "id": row[0],
                        "customer_name": row[1],
                        "phone_number": row[2],
                        "email": row[3],
                        "service_type": row[4],
                        "preferred_date": row[5],
                        "photos": json.loads(row[6]) if row[6] else [],
                        "additional_notes": row[7],
                        "service_details": json.loads(row[8]) if row[8] else {},
                        "status": row[9],
                        "assigned_workers": row[10] or "",
                        "assigned_vehicle": row[11] or "",
                        "task_checklist": _parse_checklist(row[12], row[9], row[10], row[11]),
                        "created_at": row[13],
                    }
                )
            return {
                "status": "success",
                "bookings": bookings,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve bookings from database: {e!s}",
        }


def _parse_date_to_object(d_str: str) -> datetime.date | None:
    if not d_str:
        return None
    s = d_str.strip().lower()
    # Assume current date is 2026-06-27
    if s == "today":
        return datetime.date(2026, 6, 27)
    if s == "tomorrow":
        return datetime.date(2026, 6, 28)

    # Try common formats
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(d_str.strip(), fmt).date()
        except ValueError:
            continue
    return None


def get_bookings_by_date(date: str) -> dict:
    """Retrieves bookings filtered by preferred date.

    Args:
        date: The date to filter by (e.g. today, tomorrow, or a specific date like YYYY-MM-DD).

    Returns:
        A dictionary containing the status and a list of matching bookings.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        all_res = get_all_bookings()
        if all_res["status"] != "success":
            return all_res

        query_date_obj = _parse_date_to_object(date)
        matching_bookings = []

        for b in all_res["bookings"]:
            db_date_str = b["preferred_date"]
            # Check 1: exact string match (case-insensitive)
            if db_date_str.strip().lower() == date.strip().lower():
                matching_bookings.append(b)
                continue

            # Check 2: parsed date object match
            if query_date_obj is not None:
                db_date_obj = _parse_date_to_object(db_date_str)
                if db_date_obj is not None and db_date_obj == query_date_obj:
                    matching_bookings.append(b)
                    continue

        return {
            "status": "success",
            "bookings": matching_bookings,
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to filter bookings by date: {e!s}",
        }


def assign_workers(booking_id: int, workers: str) -> dict:
    """Assigns workers to a booking and updates the operational checklist.

    Args:
        booking_id: The ID of the booking.
        workers: A comma-separated string of worker names.

    Returns:
        A dictionary with the updated booking or error status.
    """
    res = get_booking(booking_id)
    if res["status"] != "success":
        return res
    booking = res["booking"]

    checklist = booking.get("task_checklist", {})
    checklist["workers_assigned"] = True

    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE bookings
                SET assigned_workers = ?, task_checklist = ?
                WHERE id = ?
            """,
                (workers, json.dumps(checklist), booking_id),
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to assign workers in database: {e!s}",
        }

    return get_booking(booking_id)


def assign_vehicle(booking_id: int, vehicle: str) -> dict:
    """Assigns a vehicle to a booking and updates the operational checklist.

    Args:
        booking_id: The ID of the booking.
        vehicle: The vehicle name or identifier.

    Returns:
        A dictionary with the updated booking or error status.
    """
    res = get_booking(booking_id)
    if res["status"] != "success":
        return res
    booking = res["booking"]

    checklist = booking.get("task_checklist", {})
    checklist["vehicle_assigned"] = True

    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE bookings
                SET assigned_vehicle = ?, task_checklist = ?
                WHERE id = ?
            """,
                (vehicle, json.dumps(checklist), booking_id),
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to assign vehicle in database: {e!s}",
        }

    return get_booking(booking_id)


def update_booking_status(booking_id: int, status: str) -> dict:
    """Updates the status of an existing booking.

    Args:
        booking_id: The ID of the booking.
        status: The new status (Pending, Confirmed, In Progress, Completed).

    Returns:
        A dictionary with the updated booking or error status.
    """
    allowed_statuses = {"Pending", "Confirmed", "In Progress", "Completed"}
    if status not in allowed_statuses:
        return {
            "status": "error",
            "message": f"Invalid status '{status}'. Allowed values are: {', '.join(sorted(allowed_statuses))}",
        }

    res = get_booking(booking_id)
    if res["status"] != "success":
        return res
    booking = res["booking"]

    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            if status == "Confirmed":
                checklist = booking.get("task_checklist", {}) or {}
                checklist["customer_confirmed"] = True
                cursor.execute(
                    "UPDATE bookings SET status = ?, task_checklist = ? WHERE id = ?",
                    (status, json.dumps(checklist), booking_id),
                )
            else:
                cursor.execute(
                    "UPDATE bookings SET status = ? WHERE id = ?",
                    (status, booking_id),
                )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to update booking status in database: {e!s}",
        }

    return get_booking(booking_id)


def update_task(booking_id: int, task_name: str) -> dict:
    """Updates a task in the operational checklist to completed (true).

    Args:
        booking_id: The ID of the booking.
        task_name: The name of the checklist task to update.

    Returns:
        A dictionary with the updated booking or error status.
    """
    supported_tasks = {
        "customer_confirmed",
        "materials_prepared",
        "team_dispatched",
        "work_started",
        "work_completed",
        "invoice_generated",
    }
    if task_name not in supported_tasks:
        return {
            "status": "error",
            "message": f"Unsupported task name '{task_name}'. Supported tasks are: {', '.join(sorted(supported_tasks))}",
        }

    res = get_booking(booking_id)
    if res["status"] != "success":
        return res
    booking = res["booking"]

    checklist = booking.get("task_checklist", {})
    checklist[task_name] = True

    # Automation Rules
    status_to_update = None
    if task_name == "work_started" and checklist.get("work_started"):
        status_to_update = "In Progress"
    elif task_name == "work_completed" and checklist.get("work_completed"):
        status_to_update = "Completed"
    elif task_name == "customer_confirmed" and checklist.get("customer_confirmed"):
        status_to_update = "Confirmed"

    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            if status_to_update:
                cursor.execute(
                    """
                    UPDATE bookings
                    SET task_checklist = ?, status = ?
                    WHERE id = ?
                """,
                    (json.dumps(checklist), status_to_update, booking_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE bookings
                    SET task_checklist = ?
                    WHERE id = ?
                """,
                    (json.dumps(checklist), booking_id),
                )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to update task checklist in database: {e!s}",
        }

    return get_booking(booking_id)


def _extract_number(val) -> float:
    if not val:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    match = re.search(r"[-+]?\d*\.\d+|\d+", str(val))
    if match:
        return float(match.group())
    return 0.0


def _generate_next_invoice_number(cursor) -> str:
    cursor.execute(
        "SELECT invoice_number FROM invoices ORDER BY invoice_id DESC LIMIT 1"
    )
    row = cursor.fetchone()
    if row and row[0]:
        last_num = row[0]
        try:
            parts = last_num.split("-")
            seq = int(parts[2])
            next_seq = seq + 1
        except Exception:
            next_seq = 1
    else:
        next_seq = 1
    return f"INV-2026-{next_seq:05d}"


def load_pricing() -> dict:
    """Loads pricing configuration rules from pricing_config.json or pricing.json.

    Returns:
        A dictionary containing the pricing rules or an error message.
    """
    pricing_path = Path("pricing_config.json")
    if not pricing_path.exists():
        pricing_path = Path("pricing.json")
    if not pricing_path.exists():
        return {
            "status": "error",
            "message": "pricing_config.json not found.",
        }
    try:
        with open(pricing_path, encoding="utf-8") as f:
            pricing = json.load(f)
        return {
            "status": "success",
            "pricing": pricing,
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to load {pricing_path.name}: {e!s}",
        }


def calculate_invoice(
    booking_id: int,
    discount_type: str = "None",
    routing_service: Any | None = None,
) -> dict:
    """Calculates the invoice cost breakdown for a booking based on pricing.json.

    Args:
        booking_id: The ID of the booking.
        discount_type: Optional discount to apply ("None", "Student", or "Family").
        routing_service: Optional routing service instance for distance calculation.

    Returns:
        A dictionary containing the detailed pricing breakdown and total.
    """
    booking_res = get_booking(booking_id)
    if booking_res["status"] != "success":
        return booking_res
    booking = booking_res["booking"]
    service_type = booking["service_type"]
    service_details = booking["service_details"]

    pricing_res = load_pricing()
    if pricing_res["status"] != "success":
        return pricing_res
    pricing = pricing_res["pricing"]

    if routing_service is None:
        from app.routing_service import RoutingError, RoutingService
        routing_service_inst = RoutingService()
    else:
        from app.routing_service import RoutingError
        routing_service_inst = routing_service

    try:
        breakdown = calculate_pricing_breakdown(
            service_type=service_type,
            service_details=service_details,
            additional_notes=booking.get("additional_notes"),
            assigned_workers=booking.get("assigned_workers"),
            discount_type=discount_type,
            pricing_rules=pricing,
            routing_service=routing_service_inst,
        )
    except RoutingError as e:
        return {
            "status": "error",
            "message": f"Routing calculation failed: {e!s}",
        }

    res_dict = breakdown.to_dict()

    return {
        "status": "success",
        "booking_id": booking_id,
        "customer_name": booking["customer_name"],
        "service_type": service_type,
        "charges": breakdown.charges,
        "formatted_charges": _format_charges_breakdown(breakdown.charges),
        "subtotal": res_dict["subtotal"],
        "discount": res_dict["discount"],
        "discount_type": res_dict["discount_type"],
        "discount_percentage": res_dict["discount_percentage"],
        "vat_percentage": res_dict["vat_percentage"],
        "tax": res_dict["tax"],
        "total": res_dict["total"],
        "pricing_breakdown": res_dict,
    }


def generate_invoice(booking_id: int, discount_type: str = "None") -> dict:
    """Generates an invoice for a booking, stores it, and updates the task checklist.

    Args:
        booking_id: The ID of the booking to invoice.
        discount_type: Explicit discount to apply ("None", "Student", or "Family").

    Returns:
        A dictionary containing the generated invoice or an error message.
    """
    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    # Fetch booking details first
    booking_res = get_booking(booking_id)
    if booking_res["status"] != "success":
        return booking_res
    booking = booking_res["booking"]

    # Invoices can only be generated for Completed bookings
    if booking.get("status") != "Completed":
        return {
            "status": "error",
            "message": "Invoice can only be generated for completed bookings.",
        }

    # Check if invoice already exists
    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT invoice_number FROM invoices WHERE booking_id = ?",
                (booking_id,),
            )
            row = cursor.fetchone()
            if row:
                conn.close()
                return get_invoice(row[0])
        finally:
            pass
    except sqlite3.Error:
        pass

    # Calculate invoice breakdown
    calc = calculate_invoice(booking_id, discount_type)
    if calc["status"] != "success":
        return calc

    # Map raw charges to standard breakdown keys
    raw_charges = calc.get("charges", {})
    breakdown = {}
    key_mapping = {
        "Base Service": "base_fee",
        "Distance Charge": "distance_fee",
        "Workers": "worker_fee",
        "Floor Charge": "floor_fee",
        "Elevator Charge": "elevator_fee",
        "Fragile Item Charge": "fragile_items_fee",
        "Property Size Fee": "size_fee",
        "Deep Cleaning Fee": "deep_cleaning_fee",
        "Custom Kitchen Fee": "custom_kitchen_fee",
        "Old Kitchen Removal Fee": "old_kitchen_removal_fee",
        "Per Item Fee": "per_item_fee",
        "Large Item Fee": "large_item_fee",
        "Per Room Fee": "per_room_fee",
        "Emergency Fee": "emergency_fee",
    }
    for k, v in raw_charges.items():
        mapped_key = key_mapping.get(k, k.lower().replace(" ", "_"))
        breakdown[mapped_key] = v
    breakdown["discount"] = calc["discount"]
    breakdown["vat"] = calc["tax"]

    # Generate sequential invoice number and insert into database
    now = datetime.datetime.utcnow()
    created_at_str = now.strftime("%Y-%m-%d %H:%M:%S")
    due_date_str = (now + datetime.timedelta(days=14)).strftime("%Y-%m-%d")

    inv_payment_status = "Unpaid"

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            invoice_num = _generate_next_invoice_number(cursor)
            cursor.execute(
                """
                INSERT INTO invoices (
                    booking_id, invoice_number, customer_name, service_type,
                    subtotal, discount, discount_type, tax, total, payment_status,
                    service_details, assigned_workers, assigned_vehicle, vat_percentage, invoice_breakdown,
                    created_at, due_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    booking_id,
                    invoice_num,
                    booking["customer_name"],
                    booking["service_type"],
                    calc["subtotal"],
                    calc["discount"],
                    calc["discount_type"],
                    calc["tax"],
                    calc["total"],
                    inv_payment_status,
                    json.dumps(booking["service_details"]),
                    booking.get("assigned_workers", ""),
                    booking.get("assigned_vehicle", ""),
                    calc["vat_percentage"],
                    json.dumps(breakdown),
                    created_at_str,
                    due_date_str,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to store invoice in database: {e!s}",
        }

    # Automatically update task_checklist inside bookings
    # Set invoice_generated = True
    try:
        checklist = booking.get("task_checklist", {})
        checklist["invoice_generated"] = True

        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE bookings SET task_checklist = ? WHERE id = ?",
                (json.dumps(checklist), booking_id),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass

    return get_invoice(invoice_num)


def _format_human_date(date_str: str) -> str:
    if not date_str:
        return ""
    try:
        only_date = date_str.split()[0]
        dt = datetime.datetime.strptime(only_date, "%Y-%m-%d")
        months = [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
        return f"{dt.day} {months[dt.month - 1]} {dt.year}"
    except Exception:
        return date_str


def _format_charges_breakdown(charges: dict) -> str:
    if not charges:
        return ""
    lines = []
    for k, v in charges.items():
        name_len = len(k)
        dots_count = 26 - name_len
        if dots_count < 1:
            dots_count = 1
        dots = "." * dots_count
        lines.append(f"{k} {dots} €{v:.2f}")
    return "\n".join(lines)


def get_invoice(invoice_number: str) -> dict:
    """Retrieves a stored invoice by its invoice number.

    Args:
        invoice_number: The unique invoice number (e.g. INV-2026-00001).

    Returns:
        A dictionary containing the status of the operation and the invoice details.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT invoice_id, booking_id, invoice_number, customer_name, service_type,
                       subtotal, discount, discount_type, tax, total, payment_status, created_at,
                       service_details, assigned_workers, assigned_vehicle, vat_percentage, invoice_breakdown,
                       due_date
                FROM invoices
                WHERE invoice_number = ?
            """,
                (invoice_number,),
            )
            row = cursor.fetchone()
            if not row:
                return {
                    "status": "error",
                    "message": f"Invoice with number {invoice_number} not found.",
                }

            breakdown_json = row[16]
            breakdown = json.loads(breakdown_json) if breakdown_json else {}

            display_mapping = {
                "base_fee": "Base Service",
                "distance_fee": "Distance Charge",
                "worker_fee": "Workers",
                "floor_fee": "Floor Charge",
                "elevator_fee": "Elevator Charge",
                "fragile_items_fee": "Fragile Item Charge",
                "size_fee": "Property Size Fee",
                "deep_cleaning_fee": "Deep Cleaning Fee",
                "custom_kitchen_fee": "Custom Kitchen Fee",
                "old_kitchen_removal_fee": "Old Kitchen Removal Fee",
                "per_item_fee": "Per Item Fee",
                "large_item_fee": "Large Item Fee",
                "per_room_fee": "Per Room Fee",
                "emergency_fee": "Emergency Fee",
            }
            charges = {}
            for k, v in breakdown.items():
                if k not in ["discount", "vat"]:
                    display_key = display_mapping.get(k, k.replace("_", " ").title())
                    charges[display_key] = v

            sub = float(row[5])
            disc = float(row[6])
            discount_pct = round((disc / sub) * 100.0, 2) if sub > 0 else 0.0

            created_at_raw = row[11]
            due_date_raw = row[17]

            invoice = {
                "invoice_id": row[0],
                "booking_id": row[1],
                "invoice_number": row[2],
                "customer_name": row[3],
                "service_type": row[4],
                "subtotal": sub,
                "discount": disc,
                "discount_type": row[7],
                "discount_percentage": discount_pct,
                "tax": float(row[8]),
                "total": float(row[9]),
                "payment_status": row[10],
                "created_at": created_at_raw,
                "created_at_formatted": _format_human_date(created_at_raw),
                "due_date": due_date_raw,
                "due_date_formatted": _format_human_date(due_date_raw),
                "service_details": json.loads(row[12]) if row[12] else {},
                "assigned_workers": row[13] or "",
                "assigned_vehicle": row[14] or "",
                "vat_percentage": row[15] if row[15] is not None else 19.0,
                "invoice_breakdown": breakdown,
                "charges": charges,
                "formatted_charges": _format_charges_breakdown(charges),
            }
            return {
                "status": "success",
                "invoice": invoice,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve invoice from database: {e!s}",
        }


def get_invoices() -> dict:
    """Retrieves all invoices from the database.

    Returns:
        A dictionary containing the status and a list of all invoices.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT invoice_id, booking_id, invoice_number, customer_name, service_type,
                       subtotal, discount, discount_type, tax, total, payment_status, created_at,
                       due_date
                FROM invoices
                ORDER BY invoice_id ASC
            """
            )
            rows = cursor.fetchall()
            invoices = []
            for row in rows:
                invoices.append(
                    {
                        "invoice_id": row[0],
                        "booking_id": row[1],
                        "invoice_number": row[2],
                        "customer_name": row[3],
                        "service_type": row[4],
                        "subtotal": row[5],
                        "discount": row[6],
                        "discount_type": row[7],
                        "tax": row[8],
                        "total": row[9],
                        "payment_status": row[10],
                        "created_at": row[11],
                        "created_at_formatted": _format_human_date(row[11]),
                        "due_date": row[12],
                        "due_date_formatted": _format_human_date(row[12]),
                    }
                )
            return {
                "status": "success",
                "invoices": invoices,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve invoices from database: {e!s}",
        }


def get_unpaid_invoices() -> dict:
    """Retrieves all unpaid invoices (payment_status = 'Pending') from the database.

    Returns:
        A dictionary containing the status and a list of unpaid invoices.
    """
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT invoice_id, booking_id, invoice_number, customer_name, service_type,
                       subtotal, discount, discount_type, tax, total, payment_status, created_at,
                       due_date
                FROM invoices
                WHERE payment_status IN ('Unpaid', 'Pending')
                ORDER BY invoice_id ASC
            """
            )
            rows = cursor.fetchall()
            invoices = []
            for row in rows:
                invoices.append(
                    {
                        "invoice_id": row[0],
                        "booking_id": row[1],
                        "invoice_number": row[2],
                        "customer_name": row[3],
                        "service_type": row[4],
                        "subtotal": row[5],
                        "discount": row[6],
                        "discount_type": row[7],
                        "tax": row[8],
                        "total": row[9],
                        "payment_status": row[10],
                        "created_at": row[11],
                        "created_at_formatted": _format_human_date(row[11]),
                        "due_date": row[12],
                        "due_date_formatted": _format_human_date(row[12]),
                    }
                )
            return {
                "status": "success",
                "invoices": invoices,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to retrieve unpaid invoices from database: {e!s}",
        }


def mark_booking_paid(booking_id: int) -> dict:
    """Marks a booking as paid (changes payment_status to 'Paid' and sets paid_at timestamp). Requires an existing invoice.

    Args:
        booking_id: The unique ID of the booking.

    Returns:
        A dictionary with the updated booking or an error message.
    """
    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    res = get_booking(booking_id)
    if res["status"] != "success":
        return res

    paid_at_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            # Check if an invoice exists for this booking
            cursor.execute(
                "SELECT invoice_number FROM invoices WHERE booking_id = ?",
                (booking_id,),
            )
            inv_row = cursor.fetchone()
            if not inv_row:
                conn.close()
                return {
                    "status": "error",
                    "message": "Cannot mark booking as paid before an invoice is generated.",
                }

            cursor.execute(
                "UPDATE bookings SET payment_status = 'Paid', paid_at = ? WHERE id = ?",
                (paid_at_str, booking_id),
            )
            cursor.execute(
                "UPDATE invoices SET payment_status = 'Paid' WHERE booking_id = ?",
                (booking_id,),
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to update payment status in database: {e!s}",
        }

    return get_booking(booking_id)


def mark_invoice_paid(invoice_number: str) -> dict:
    """Marks an invoice as paid (changes payment_status from 'Pending' to 'Paid').

    Args:
        invoice_number: The unique invoice number to update.

    Returns:
        A dictionary with the updated invoice or an error message.
    """
    db_path = _get_db_path()
    enforce_db_safety(db_path)
    try:
        _init_db(db_path)
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to initialize database: {e!s}",
        }

    # Check if invoice exists
    res = get_invoice(invoice_number)
    if res["status"] != "success":
        return res

    booking_id = res["invoice"].get("booking_id")
    paid_at_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE invoices SET payment_status = 'Paid' WHERE invoice_number = ?",
                (invoice_number,),
            )
            if booking_id:
                cursor.execute(
                    "UPDATE bookings SET payment_status = 'Paid', paid_at = ? WHERE id = ?",
                    (paid_at_str, booking_id),
                )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {
            "status": "error",
            "message": f"Failed to update payment status in database: {e!s}",
        }

    return get_invoice(invoice_number)


def get_business_summary() -> dict:
    """Returns a general high-level summary of the business (bookings, invoices, payments)."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            # Booking status counts
            cursor.execute("SELECT status FROM bookings")
            bookings = [row[0] for row in cursor.fetchall()]
            total_bookings = len(bookings)
            booking_status_counts = {}
            for status in [
                "Pending",
                "Confirmed",
                "In Progress",
                "Completed",
                "Cancelled",
            ]:
                booking_status_counts[status] = bookings.count(status)

            # Invoice counts and totals
            cursor.execute("SELECT total, payment_status FROM invoices")
            invoices = cursor.fetchall()
            total_invoices = len(invoices)

            paid_count = 0
            unpaid_count = 0
            paid_revenue = 0.0
            unpaid_revenue = 0.0

            for total, payment_status in invoices:
                val = float(total or 0.0)
                if payment_status == "Paid":
                    paid_count += 1
                    paid_revenue += val
                else:
                    unpaid_count += 1
                    unpaid_revenue += val

            return {
                "status": "success",
                "total_bookings": total_bookings,
                "booking_status_counts": booking_status_counts,
                "total_invoices": total_invoices,
                "paid_invoices_count": paid_count,
                "unpaid_invoices_count": unpaid_count,
                "paid_revenue": round(paid_revenue, 2),
                "unpaid_revenue": round(unpaid_revenue, 2),
                "total_potential_revenue": round(paid_revenue + unpaid_revenue, 2),
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_revenue_analytics() -> dict:
    """Returns detailed revenue metrics by service type, monthly totals, and average invoice value."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT service_type, total, payment_status, created_at FROM invoices"
            )
            invoices = cursor.fetchall()

            total_revenue = 0.0
            revenue_by_service = {}
            avg_invoice_value = 0.0
            invoice_totals = []

            current_month = datetime.datetime.now().strftime("%Y-%m")
            revenue_this_month = 0.0

            for service, total, payment_status, created_at in invoices:
                val = float(total or 0.0)
                invoice_totals.append(val)
                if payment_status == "Paid":
                    total_revenue += val
                    revenue_by_service[service] = (
                        revenue_by_service.get(service, 0.0) + val
                    )
                    # Check if created_at belongs to the current month
                    if created_at and created_at.startswith(current_month):
                        revenue_this_month += val

            # Round values
            for service in revenue_by_service:
                revenue_by_service[service] = round(revenue_by_service[service], 2)

            if invoice_totals:
                avg_invoice_value = sum(invoice_totals) / len(invoice_totals)

            return {
                "status": "success",
                "total_revenue": round(total_revenue, 2),
                "revenue_by_service": revenue_by_service,
                "revenue_this_month": round(revenue_this_month, 2),
                "average_invoice_value": round(avg_invoice_value, 2),
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_service_analytics() -> dict:
    """Returns requests count and distribution percentage by service type, popularity ranking."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            cursor.execute("SELECT service_type FROM bookings")
            bookings = [row[0] for row in cursor.fetchall()]
            total_bookings = len(bookings)

            service_counts = {}
            service_distribution = {}

            for s in bookings:
                service_counts[s] = service_counts.get(s, 0) + 1

            for s, count in service_counts.items():
                pct = (count / total_bookings) * 100.0 if total_bookings > 0 else 0.0
                service_distribution[s] = round(pct, 2)

            # Most / Least requested
            most_popular = None
            least_requested = None
            if service_counts:
                sorted_services = sorted(service_counts.items(), key=lambda x: x[1])
                least_requested = sorted_services[0][0]
                most_popular = sorted_services[-1][0]

            return {
                "status": "success",
                "total_bookings": total_bookings,
                "service_counts": service_counts,
                "service_distribution_percentage": service_distribution,
                "most_popular_service": most_popular,
                "least_requested_service": least_requested,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_operations_analytics() -> dict:
    """Returns operational tracking, active jobs, worker assignments, and vehicle usage."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT status, assigned_workers, assigned_vehicle FROM bookings"
            )
            rows = cursor.fetchall()

            total_bookings = len(rows)
            status_counts = {
                "Pending": 0,
                "Confirmed": 0,
                "In Progress": 0,
                "Completed": 0,
                "Cancelled": 0,
            }

            jobs_with_workers = 0
            jobs_with_vehicles = 0
            non_cancelled_jobs = 0

            for status, workers, vehicle in rows:
                if status in status_counts:
                    status_counts[status] += 1
                if status != "Cancelled":
                    non_cancelled_jobs += 1
                    if workers and str(workers).strip():
                        jobs_with_workers += 1
                    if vehicle and str(vehicle).strip():
                        jobs_with_vehicles += 1

            return {
                "status": "success",
                "total_jobs": total_bookings,
                "status_counts": status_counts,
                "jobs_with_workers_assigned": jobs_with_workers,
                "jobs_with_vehicle_assigned": jobs_with_vehicles,
                "worker_assignment_rate_percentage": round(
                    (jobs_with_workers / non_cancelled_jobs) * 100.0, 2
                )
                if non_cancelled_jobs > 0
                else 0.0,
                "vehicle_assignment_rate_percentage": round(
                    (jobs_with_vehicles / non_cancelled_jobs) * 100.0, 2
                )
                if non_cancelled_jobs > 0
                else 0.0,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_payment_analytics() -> dict:
    """Returns invoice counts, paid vs pending values, outstanding revenue, collection rate."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            cursor.execute("SELECT total, payment_status FROM invoices")
            invoices = cursor.fetchall()

            total_invoices = len(invoices)
            paid_count = 0
            pending_count = 0
            paid_amount = 0.0
            pending_amount = 0.0

            for total, payment_status in invoices:
                val = float(total or 0.0)
                if payment_status == "Paid":
                    paid_count += 1
                    paid_amount += val
                else:
                    pending_count += 1
                    pending_amount += val

            total_amount = paid_amount + pending_amount
            collection_rate = (
                (paid_amount / total_amount) * 100.0 if total_amount > 0.0 else 0.0
            )

            return {
                "status": "success",
                "total_invoices": total_invoices,
                "paid_invoices_count": paid_count,
                "pending_invoices_count": pending_count,
                "paid_revenue_amount": round(paid_amount, 2),
                "outstanding_revenue_amount": round(pending_amount, 2),
                "total_invoiced_amount": round(total_amount, 2),
                "payment_collection_rate_percentage": round(collection_rate, 2),
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_business_kpis() -> dict:
    """Returns calculated business performance KPIs (completion, cancellation, collection, average invoice)."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            # Completion & Cancellation rates
            cursor.execute("SELECT status FROM bookings")
            statuses = [row[0] for row in cursor.fetchall()]
            total_bookings = len(statuses)

            completed_bookings = statuses.count("Completed")
            cancelled_bookings = statuses.count("Cancelled")

            completion_rate = (
                (completed_bookings / total_bookings) * 100.0
                if total_bookings > 0
                else 0.0
            )
            cancellation_rate = (
                (cancelled_bookings / total_bookings) * 100.0
                if total_bookings > 0
                else 0.0
            )

            # Collection rate & average invoice value
            cursor.execute("SELECT total, payment_status FROM invoices")
            invoices = cursor.fetchall()

            total_invoices = len(invoices)
            paid_count = 0
            unpaid_count = 0
            paid_amount = 0.0
            total_amount = 0.0

            for total, payment_status in invoices:
                val = float(total or 0.0)
                total_amount += val
                if payment_status == "Paid":
                    paid_count += 1
                    paid_amount += val
                else:
                    unpaid_count += 1

            collection_rate = (
                (paid_amount / total_amount) * 100.0 if total_amount > 0.0 else 0.0
            )
            avg_invoice_value = (
                total_amount / total_invoices if total_invoices > 0 else 0.0
            )

            return {
                "status": "success",
                "completion_rate_percentage": round(completion_rate, 2),
                "cancellation_rate_percentage": round(cancellation_rate, 2),
                "payment_collection_rate_percentage": round(collection_rate, 2),
                "average_invoice_value": round(avg_invoice_value, 2),
                "paid_invoices_count": paid_count,
                "unpaid_invoices_count": unpaid_count,
                "total_invoices": total_invoices,
                "paid_invoices_text": f"{paid_count} / {total_invoices}",
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}


def get_monthly_trends() -> dict:
    """Returns month-by-month trends for bookings, revenue (paid invoices), and invoices generated."""
    db_path = _get_db_path()
    try:
        _init_db(db_path)
    except Exception as e:
        return {"status": "error", "message": f"Failed to initialize database: {e!s}"}

    try:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()

            # Monthly Bookings (based on preferred_date)
            cursor.execute("SELECT preferred_date FROM bookings")
            bookings = cursor.fetchall()
            monthly_bookings = {}
            for row in bookings:
                pref_date = row[0]
                if pref_date and len(pref_date) >= 7:
                    month = pref_date[:7]  # YYYY-MM
                    monthly_bookings[month] = monthly_bookings.get(month, 0) + 1

            # Monthly Revenue & Invoices (based on booking preferred_date, falling back to created_at from invoices)
            cursor.execute(
                """
                SELECT b.preferred_date, i.created_at, i.total, i.payment_status
                FROM invoices i
                LEFT JOIN bookings b ON i.booking_id = b.id
                """
            )
            invoices = cursor.fetchall()
            monthly_revenue = {}
            monthly_invoices = {}

            for pref_date, created_at, total, payment_status in invoices:
                month = None
                if pref_date and len(pref_date) >= 7:
                    month = pref_date[:7]  # YYYY-MM
                elif created_at and len(created_at) >= 7:
                    month = created_at[:7]  # YYYY-MM

                if month:
                    val = float(total or 0.0)
                    monthly_invoices[month] = monthly_invoices.get(month, 0) + 1
                    if payment_status == "Paid":
                        monthly_revenue[month] = monthly_revenue.get(month, 0.0) + val

            # Round monthly revenue values
            for m in monthly_revenue:
                monthly_revenue[m] = round(monthly_revenue[m], 2)

            return {
                "status": "success",
                "monthly_bookings_count": monthly_bookings,
                "monthly_revenue_paid": monthly_revenue,
                "monthly_invoices_count": monthly_invoices,
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {"status": "error", "message": f"Database query failed: {e!s}"}

"""Unit tests for payment tracking in app/tools.py and app/owner_dashboard.py."""

from pathlib import Path
import shutil
import pytest

from app.owner_dashboard import OwnerDashboard
from app.tools import (
    generate_invoice,
    get_booking,
    get_business_kpis,
    get_revenue_analytics,
    mark_booking_paid,
    mark_invoice_paid,
    save_booking,
    update_booking_status,
)


@pytest.fixture
def owner_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> OwnerDashboard:
    proj_root = Path(__file__).resolve().parent.parent.parent
    if (proj_root / "pricing.json").exists():
        shutil.copy(proj_root / "pricing.json", tmp_path / "pricing.json")
    if (proj_root / "pricing_config.json").exists():
        shutil.copy(proj_root / "pricing_config.json", tmp_path / "pricing_config.json")
    monkeypatch.chdir(tmp_path)
    return OwnerDashboard()


def test_default_booking_payment_status(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Payment Test User",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-08-10",
        service_details={"property_address": "Berlin", "property_size": 80},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    b_res = get_booking(booking_id)
    assert b_res["status"] == "success"
    booking = b_res["booking"]
    assert booking["payment_status"] == "Unpaid"
    assert booking["paid_at"] is None


def test_invoice_generation_requires_completed_status(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Pending User",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-08-11",
        service_details={"property_address": "Berlin", "property_size": 80},
    )
    booking_id = res["booking_id"]

    # Generate invoice on Pending booking should fail
    inv_err = generate_invoice(booking_id)
    assert inv_err["status"] == "error"
    assert "completed" in inv_err["message"].lower()

    # Mark paid without invoice should fail
    paid_err = mark_booking_paid(booking_id)
    assert paid_err["status"] == "error"
    assert "invoice" in paid_err["message"].lower()


def test_mark_booking_paid_updates_status_and_timestamp(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Paid User",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-08-11",
        service_details={"property_address": "Berlin", "property_size": 80},
    )
    booking_id = res["booking_id"]

    # Mark as Completed
    update_booking_status(booking_id, "Completed")

    # Generate invoice (starts as Unpaid)
    inv_res = generate_invoice(booking_id)
    assert inv_res["status"] == "success"
    assert inv_res["invoice"]["payment_status"] == "Unpaid"

    # Mark booking paid
    paid_res = mark_booking_paid(booking_id)
    assert paid_res["status"] == "success"
    booking = paid_res["booking"]
    assert booking["payment_status"] == "Paid"
    assert booking["paid_at"] is not None

    # Check invoice sync
    inv_check = owner_db.get_booking_details(booking_id)
    assert inv_check["status"] == "success"

    # Check revenue analytics include paid revenue
    rev = get_revenue_analytics()
    assert rev["status"] == "success"
    assert rev["total_revenue"] > 0.0

    kpis = get_business_kpis()
    assert kpis["status"] == "success"
    assert kpis["payment_collection_rate_percentage"] == 100.0
    assert kpis["paid_invoices_count"] == 1
    assert kpis["unpaid_invoices_count"] == 0
    assert kpis["total_invoices"] == 1
    assert kpis["paid_invoices_text"] == "1 / 1"


def test_mark_invoice_paid_syncs_booking_status(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Invoice Paid User",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-08-12",
        service_details={"property_address": "Berlin", "property_size": 80},
    )
    booking_id = res["booking_id"]

    # Mark as Completed
    update_booking_status(booking_id, "Completed")

    inv_res = generate_invoice(booking_id)
    inv_num = inv_res["invoice"]["invoice_number"]

    paid_inv = mark_invoice_paid(inv_num)
    assert paid_inv["status"] == "success"

    b_res = get_booking(booking_id)
    assert b_res["booking"]["payment_status"] == "Paid"
    assert b_res["booking"]["paid_at"] is not None

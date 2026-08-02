"""Integration tests for Web UI router in app/web_ui.py."""

import os
from pathlib import Path
import shutil
import pytest
from fastapi.testclient import TestClient

from app.fast_api_app import app
from app.tools import save_booking


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    proj_root = Path(__file__).resolve().parent.parent.parent
    if (proj_root / "pricing.json").exists():
        shutil.copy(proj_root / "pricing.json", tmp_path / "pricing.json")
    monkeypatch.chdir(tmp_path)
    return TestClient(app)


def test_login_and_authentication(client: TestClient) -> None:
    # Unauthenticated dashboard access should redirect to login
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    # Login page
    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "NR Property Services Dashboard" in login_page.text

    # Invalid login
    bad_login = client.post("/login", data={"username": "wrong", "password": "bad"})
    assert bad_login.status_code == 400

    # Successful login using configured env credentials
    expected_user = os.getenv("OWNER_USERNAME", "owner")
    expected_pass = os.getenv("OWNER_PASSWORD", "password")
    valid_login = client.post(
        "/login",
        data={"username": expected_user, "password": expected_pass},
        follow_redirects=False,
    )
    assert valid_login.status_code == 303
    assert valid_login.headers["location"] == "/dashboard"


def test_dashboard_and_bookings_flow(client: TestClient) -> None:
    # Log in client
    client.cookies.set("owner_session", "authenticated")

    # Create a booking
    b_res = save_booking(
        customer_name="George Web",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-08-20",
        service_details={
            "from_address": "Berlin",
            "to_address": "Munich",
            "furniture_quantity": "2 bedrooms",
            "number_of_floors": 2,
            "elevator_available": True,
        },
    )
    assert b_res["status"] == "success"
    booking_id = b_res["booking_id"]

    # Dashboard page
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Executive Dashboard" in dash.text
    assert "George Web" in dash.text

    # Bookings list page
    b_list = client.get("/bookings?q=George")
    assert b_list.status_code == 200
    assert "George Web" in b_list.text

    # Booking details page
    b_detail = client.get(f"/bookings/{booking_id}")
    assert b_detail.status_code == 200
    assert "Booking #1 Details" in b_detail.text or f"Booking #{booking_id} Details" in b_detail.text

    # Assign workers via POST
    assign_res = client.post(f"/bookings/{booking_id}/assign_workers", data={"workers": "Worker A, Worker B"}, follow_redirects=False)
    assert assign_res.status_code == 303

    # Update job status to Completed
    status_res = client.post(f"/bookings/{booking_id}/update_status", data={"status": "Completed"}, follow_redirects=False)
    assert status_res.status_code == 303

    # Generate invoice via POST
    gen_inv = client.post(f"/bookings/{booking_id}/generate_invoice", data={"discount_type": "Student"}, follow_redirects=False)
    assert gen_inv.status_code == 303

    # Generate Quotation PDF
    q_pdf = client.post(f"/bookings/{booking_id}/pdf/quotation")
    assert q_pdf.status_code == 200
    assert q_pdf.headers["content-type"] == "application/pdf"


def test_analytics_and_documents_pages(client: TestClient) -> None:
    client.cookies.set("owner_session", "authenticated")

    # Analytics page
    analytics_resp = client.get("/analytics")
    assert analytics_resp.status_code == 200
    assert "Business Intelligence & Analytics" in analytics_resp.text

    # Generated documents page
    docs_resp = client.get("/documents")
    assert docs_resp.status_code == 200
    assert "Generated Documents" in docs_resp.text


def test_bookings_search_and_status_filters(client: TestClient) -> None:
    client.cookies.set("owner_session", "authenticated")

    # Create test bookings
    b1 = save_booking(
        customer_name="Dharani Reddy",
        phone_number="9876543210",
        service_type="Moving",
        preferred_date="2026-09-01",
        service_details={
            "from_address": "Berlin",
            "to_address": "Munich",
            "number_of_floors": 1,
            "elevator_available": True,
            "furniture_quantity": "2 beds",
        },
    )
    assert b1["status"] == "success"

    b2 = save_booking(
        customer_name="Alice Smith",
        phone_number="1112223333",
        service_type="Cleaning",
        preferred_date="2026-09-02",
        service_details={
            "property_address": "Hamburg",
            "property_size": "50 sqm",
        },
    )
    assert b2["status"] == "success"

    # 1. Partial case-insensitive search "Dha"
    res_partial = client.get("/bookings?q=Dha")
    assert res_partial.status_code == 200
    assert "Dharani Reddy" in res_partial.text
    assert "Alice Smith" not in res_partial.text

    # 2. Status filter "Pending"
    res_status = client.get("/bookings?status=Pending")
    assert res_status.status_code == 200
    assert "Dharani Reddy" in res_status.text
    assert "Alice Smith" in res_status.text

    # 3. Status filter "Confirmed" (should return no bookings initially)
    res_confirmed = client.get("/bookings?status=Confirmed")
    assert res_confirmed.status_code == 200
    assert "Dharani Reddy" not in res_confirmed.text

    # 4. Combined search and status filter
    res_combined = client.get("/bookings?q=Dha&status=Pending")
    assert res_combined.status_code == 200
    assert "Dharani Reddy" in res_combined.text
    assert "Alice Smith" not in res_combined.text


def test_mark_booking_paid_web_ui(client: TestClient) -> None:
    client.cookies.set("owner_session", "authenticated")

    b_res = save_booking(
        customer_name="Payment Web UI User",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-09-10",
        service_details={
            "property_address": "Munich",
            "property_size": "80 sqm",
        },
    )
    assert b_res["status"] == "success"
    booking_id = b_res["booking_id"]

    # Initial details page check (Pending status, no invoice)
    detail_page = client.get(f"/bookings/{booking_id}")
    assert detail_page.status_code == 200
    assert "Complete Booking to Invoice" in detail_page.text

    # Mark booking as Completed
    client.post(f"/bookings/{booking_id}/update_status", data={"status": "Completed"})

    # Generate invoice
    gen_res = client.post(f"/bookings/{booking_id}/generate_invoice", follow_redirects=False)
    assert gen_res.status_code == 303

    # Click Mark as Paid
    post_res = client.post(f"/bookings/{booking_id}/mark_paid", follow_redirects=False)
    assert post_res.status_code == 303
    assert post_res.headers["location"] == f"/bookings/{booking_id}"

    # Updated details page check
    paid_page = client.get(f"/bookings/{booking_id}")
    assert paid_page.status_code == 200
    assert "Paid" in paid_page.text


def test_full_mark_paid_flow_analytics_and_invoice_sync(client: TestClient) -> None:
    """Verifies workflow: Completed -> Generate Invoice -> Invoice Status Unpaid -> Mark as Paid."""
    import sqlite3
    from app.tools import get_booking, get_revenue_analytics, get_business_kpis, get_payment_analytics, update_booking_status

    client.cookies.set("owner_session", "authenticated")

    # 1. Create a booking
    b_res = save_booking(
        customer_name="Full Flow Customer",
        phone_number="9998887777",
        service_type="Cleaning",
        preferred_date="2026-10-15",
        service_details={
            "property_address": "Frankfurt",
            "property_size": "100 sqm",
        },
    )
    assert b_res["status"] == "success"
    booking_id = b_res["booking_id"]

    # 2. Check initial DB & Analytics state (Unpaid, 0 paid revenue)
    b_init = get_booking(booking_id)["booking"]
    assert b_init["payment_status"] == "Unpaid"
    assert b_init["paid_at"] is None

    rev_init = get_revenue_analytics()
    assert rev_init["total_revenue"] == 0.0

    # 3. Complete booking and generate invoice
    client.post(f"/bookings/{booking_id}/update_status", data={"status": "Completed"})
    gen_res = client.post(f"/bookings/{booking_id}/generate_invoice", follow_redirects=False)
    assert gen_res.status_code == 303

    # Check invoice created as Unpaid
    conn = sqlite3.connect("bookings.db")
    cursor = conn.cursor()
    cursor.execute("SELECT invoice_number, total, payment_status FROM invoices WHERE booking_id = ?", (booking_id,))
    inv_row = cursor.fetchone()
    assert inv_row is not None
    assert inv_row[2] == "Unpaid"
    inv_total = inv_row[1]
    conn.close()

    # 4. Post Mark as Paid via Web UI
    mark_res = client.post(f"/bookings/{booking_id}/mark_paid", follow_redirects=False)
    assert mark_res.status_code == 303

    # 5. Verify Database Persistence
    conn = sqlite3.connect("bookings.db")
    cursor = conn.cursor()
    cursor.execute("SELECT payment_status, paid_at FROM bookings WHERE id = ?", (booking_id,))
    b_row = cursor.fetchone()
    assert b_row[0] == "Paid"
    assert b_row[1] is not None

    cursor.execute("SELECT payment_status FROM invoices WHERE booking_id = ?", (booking_id,))
    inv_row_after = cursor.fetchone()
    assert inv_row_after[0] == "Paid"
    conn.close()

    # 6. Verify Booking Details Page reflects Paid booking & Paid invoice
    detail_resp = client.get(f"/bookings/{booking_id}")
    assert detail_resp.status_code == 200
    assert "Paid" in detail_resp.text

    # 7. Verify Dashboard & Analytics metrics
    rev_after = get_revenue_analytics()
    assert rev_after["total_revenue"] == round(inv_total, 2)

    kpi_after = get_business_kpis()
    assert kpi_after["payment_collection_rate_percentage"] == 100.0

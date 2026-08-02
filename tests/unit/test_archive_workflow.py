"""Unit tests for the safe Archive workflow for bookings."""

import pytest
from app.db import init_db
from app.owner_dashboard import OwnerDashboard
from app.tools import (
    archive_booking,
    delete_booking_permanently,
    get_all_bookings,
    get_booking,
    restore_booking,
    save_booking,
)
from fastapi.testclient import TestClient
from app.fast_api_app import app


@pytest.fixture(autouse=True)
def setup_database():
    """Ensure database schema is initialized before tests."""
    init_db()


def test_archive_and_restore_booking_flow():
    """Test archiving a booking and restoring it back to active status."""
    # 1. Create a new booking
    res = save_booking(
        customer_name="Test Archive Customer",
        phone_number="+491234567890",
        service_type="Moving",
        preferred_date="Tomorrow",
        service_details={"from_address": "Berlin A", "to_address": "Berlin B"},
        email="test_archive@example.com",
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Verify initial state: active (is_archived = False)
    b_res = get_booking(booking_id)
    assert b_res["status"] == "success"
    assert b_res["booking"]["is_archived"] is False

    # 2. Archive booking
    arc_res = archive_booking(booking_id)
    assert arc_res["status"] == "success"

    # Verify state after archive: is_archived = True
    b_res = get_booking(booking_id)
    assert b_res["status"] == "success"
    assert b_res["booking"]["is_archived"] is True
    # Ensure all original fields remain intact
    assert b_res["booking"]["customer_name"] == "Test Archive Customer"
    assert b_res["booking"]["service_type"] == "Moving"

    # 3. Restore booking
    rst_res = restore_booking(booking_id)
    assert rst_res["status"] == "success"

    # Verify state after restore: active (is_archived = False)
    b_res = get_booking(booking_id)
    assert b_res["status"] == "success"
    assert b_res["booking"]["is_archived"] is False


def test_cannot_delete_active_booking():
    """Test that active bookings CANNOT be permanently deleted."""
    res = save_booking(
        customer_name="Active Booking User",
        phone_number="+491234567891",
        service_type="Cleaning",
        preferred_date="Next Monday",
        service_details={"property_address": "Berlin C"},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Attempt to permanently delete active booking -> should fail
    del_res = delete_booking_permanently(booking_id, confirm_text="DELETE")
    assert del_res["status"] == "error"
    assert "Cannot delete active booking" in del_res["message"]

    # Verify booking still exists in DB
    b_res = get_booking(booking_id)
    assert b_res["status"] == "success"


def test_delete_permanently_requires_exact_confirmation():
    """Test that permanent deletion requires typing 'DELETE' exactly."""
    res = save_booking(
        customer_name="Archived Delete User",
        phone_number="+491234567892",
        service_type="Plumbing",
        preferred_date="Today",
        service_details={"property_address": "Berlin D"},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Archive the booking first
    archive_booking(booking_id)

    # Attempt deletion with incorrect text
    del_res_wrong = delete_booking_permanently(booking_id, confirm_text="delete")
    assert del_res_wrong["status"] == "error"
    assert "Confirmation text must be exactly 'DELETE'" in del_res_wrong["message"]

    # Attempt deletion with correct text
    del_res_correct = delete_booking_permanently(booking_id, confirm_text="DELETE")
    assert del_res_correct["status"] == "success"

    # Verify booking no longer exists
    b_res = get_booking(booking_id)
    assert b_res["status"] == "error"


def test_owner_dashboard_and_web_routes_archive():
    """Test owner dashboard service methods and web endpoints for archiving."""
    dashboard = OwnerDashboard()
    res = save_booking(
        customer_name="Owner Dashboard Test",
        phone_number="+491234567893",
        service_type="Painting",
        preferred_date="Tomorrow",
        service_details={"property_address": "Berlin E"},
    )
    booking_id = res["booking_id"]

    # Archive via dashboard service
    dashboard.archive_booking(booking_id)
    details = dashboard.get_booking_details(booking_id)
    assert details["booking"]["is_archived"] is True

    # Restore via dashboard service
    dashboard.restore_booking(booking_id)
    details = dashboard.get_booking_details(booking_id)
    assert details["booking"]["is_archived"] is False

    # HTTP client testing
    client = TestClient(app)
    # Authenticate cookie
    cookies = {"owner_session": "authenticated"}

    # Test Archive HTTP POST endpoint
    resp = client.post(f"/bookings/{booking_id}/archive", cookies=cookies, follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/bookings"

    # Verify status filter on /bookings
    active_page = client.get("/bookings?status=Active", cookies=cookies)
    assert active_page.status_code == 200
    assert f"#{booking_id}" not in active_page.text

    archived_page = client.get("/bookings?status=Archived", cookies=cookies)
    assert archived_page.status_code == 200
    assert f"#{booking_id}" in archived_page.text

    # Test Restore HTTP POST endpoint
    resp = client.post(f"/bookings/{booking_id}/restore", cookies=cookies, follow_redirects=False)
    assert resp.status_code == 303

    # Test Delete Permanent HTTP POST endpoint (after archiving again)
    client.post(f"/bookings/{booking_id}/archive", cookies=cookies)
    del_resp = client.post(
        f"/bookings/{booking_id}/delete_permanent",
        data={"confirm_text": "DELETE"},
        cookies=cookies,
        follow_redirects=False,
    )
    assert del_resp.status_code == 303
    assert del_resp.headers["location"] == "/bookings?status=Archived"

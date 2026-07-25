# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.tools import (
    assign_vehicle,
    assign_workers,
    cancel_booking,
    generate_invoice,
    get_business_kpis,
    get_business_summary,
    get_monthly_trends,
    get_operations_analytics,
    get_payment_analytics,
    get_revenue_analytics,
    get_service_analytics,
    mark_invoice_paid,
    save_booking,
    update_booking_status,
)


@pytest.fixture(autouse=True)
def setup_temp_dir(tmp_path, monkeypatch):
    # Write a mock pricing.json in the temp directory first
    pricing_data = {
        "moving": {
            "base_fee": 80,
            "per_km": 1.20,
            "worker_fee": 35,
            "floor_fee": 15,
            "no_elevator_fee": 20,
            "fragile_items_fee": 25,
        },
        "cleaning": {
            "base_fee": 70,
            "per_size_unit": 0.40,
            "deep_cleaning_fee": 60,
        },
        "kitchen_installation": {
            "base_fee": 250,
            "custom_kitchen_fee": 150,
            "old_kitchen_removal_fee": 120,
        },
        "furniture_assembly": {
            "base_fee": 60,
            "per_item_fee": 20,
            "large_item_fee": 15,
        },
        "painting": {
            "base_fee": 120,
            "per_room_fee": 70,
        },
        "plumbing": {
            "base_fee": 90,
            "emergency_fee": 60,
        },
        "electrical": {
            "base_fee": 100,
            "emergency_fee": 70,
        },
        "discounts": {
            "student": 10,
            "family": 15,
        },
        "tax": {
            "enabled": True,
            "vat_percentage": 19.0,
        },
    }
    with open(tmp_path / "pricing.json", "w", encoding="utf-8") as f:
        json.dump(pricing_data, f)
    # Change CWD to the temporary directory for the duration of each test
    monkeypatch.chdir(tmp_path)


def test_analytics_tools_empty_db() -> None:
    # Test tools when database is empty
    summary = get_business_summary()
    assert summary["status"] == "success"
    assert summary["total_bookings"] == 0
    assert summary["total_invoices"] == 0
    assert summary["paid_revenue"] == 0.0

    rev = get_revenue_analytics()
    assert rev["status"] == "success"
    assert rev["total_revenue"] == 0.0
    assert rev["average_invoice_value"] == 0.0

    service = get_service_analytics()
    assert service["status"] == "success"
    assert service["total_bookings"] == 0
    assert service["most_popular_service"] is None

    ops = get_operations_analytics()
    assert ops["status"] == "success"
    assert ops["total_jobs"] == 0
    assert ops["jobs_with_workers_assigned"] == 0

    pmt = get_payment_analytics()
    assert pmt["status"] == "success"
    assert pmt["total_invoices"] == 0
    assert pmt["paid_revenue_amount"] == 0.0

    kpis = get_business_kpis()
    assert kpis["status"] == "success"
    assert kpis["completion_rate_percentage"] == 0.0
    assert kpis["payment_collection_rate_percentage"] == 0.0

    trends = get_monthly_trends()
    assert trends["status"] == "success"
    assert not trends["monthly_bookings_count"]


def test_analytics_tools_populated_db() -> None:
    # 1. Create a few bookings
    # Booking 1: Moving (completed, workers/vehicle assigned, invoice paid)
    b1_res = save_booking(
        customer_name="Alice BI",
        phone_number="111-222-3333",
        service_type="Plumbing",
        preferred_date="2026-06-15",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky tap",
            "emergency": True,
        },
    )
    b1_id = b1_res["booking_id"]
    assign_workers(b1_id, "Worker A")
    assign_vehicle(b1_id, "Truck A")
    update_booking_status(b1_id, "Completed")
    inv1_res = generate_invoice(b1_id)
    inv1_num = inv1_res["invoice"]["invoice_number"]
    mark_invoice_paid(inv1_num)

    # Booking 2: Cleaning (confirmed, no vehicle, unpaid invoice)
    b2_res = save_booking(
        customer_name="Bob BI",
        phone_number="444-555-6666",
        service_type="Cleaning",
        preferred_date="2026-06-20",
        service_details={
            "property_address": "Street Three 3",
            "property_size_sqm": 80,
            "deep_cleaning": False,
        },
    )
    b2_id = b2_res["booking_id"]
    assign_workers(b2_id, "Worker B")
    update_booking_status(b2_id, "Completed")
    generate_invoice(b2_id)

    # Booking 3: Plumbing (cancelled)
    b3_res = save_booking(
        customer_name="Charlie BI",
        phone_number="777-888-9999",
        service_type="Plumbing",
        preferred_date="2026-07-05",
        service_details={
            "emergency": True,
            "property_address": "Plumbing Street 5",
            "problem_description": "Leaky kitchen sink faucet",
        },
    )
    b3_id = b3_res["booking_id"]
    cancel_booking(b3_id)

    # 2. Test get_business_summary
    summary = get_business_summary()
    assert summary["status"] == "success"
    assert summary["total_bookings"] == 3
    assert summary["booking_status_counts"]["Completed"] == 2
    assert summary["booking_status_counts"].get("Confirmed", 0) == 0
    assert summary["booking_status_counts"]["Cancelled"] == 1
    assert summary["total_invoices"] == 2
    assert summary["paid_invoices_count"] == 1
    assert summary["unpaid_invoices_count"] == 1
    assert summary["paid_revenue"] > 0.0
    assert summary["unpaid_revenue"] > 0.0

    # 3. Test get_revenue_analytics
    rev = get_revenue_analytics()
    assert rev["status"] == "success"
    assert rev["total_revenue"] == summary["paid_revenue"]
    assert "Plumbing" in rev["revenue_by_service"]
    assert rev["average_invoice_value"] > 0.0

    # 4. Test get_service_analytics
    service = get_service_analytics()
    assert service["status"] == "success"
    assert service["total_bookings"] == 3
    assert service["service_counts"]["Plumbing"] == 2
    assert service["service_counts"]["Cleaning"] == 1
    assert service["most_popular_service"] == "Plumbing"
    assert service["least_requested_service"] == "Cleaning"

    # 5. Test get_operations_analytics
    ops = get_operations_analytics()
    assert ops["status"] == "success"
    assert ops["total_jobs"] == 3
    assert ops["jobs_with_workers_assigned"] == 2  # Booking 1 and Booking 2
    assert ops["jobs_with_vehicle_assigned"] == 1  # Booking 1
    assert (
        ops["worker_assignment_rate_percentage"] == 100.0
    )  # 2 assigned out of 2 non-cancelled jobs
    assert (
        ops["vehicle_assignment_rate_percentage"] == 50.0
    )  # 1 assigned out of 2 non-cancelled jobs

    # 6. Test get_payment_analytics
    pmt = get_payment_analytics()
    assert pmt["status"] == "success"
    assert pmt["total_invoices"] == 2
    assert pmt["paid_invoices_count"] == 1
    assert pmt["pending_invoices_count"] == 1
    assert pmt["payment_collection_rate_percentage"] > 0.0

    # 7. Test get_business_kpis
    kpis = get_business_kpis()
    assert kpis["status"] == "success"
    assert kpis["completion_rate_percentage"] == round((2 / 3) * 100, 2)
    assert kpis["cancellation_rate_percentage"] == round((1 / 3) * 100, 2)
    assert (
        kpis["payment_collection_rate_percentage"]
        == pmt["payment_collection_rate_percentage"]
    )

    # 8. Test get_monthly_trends
    trends = get_monthly_trends()
    assert trends["status"] == "success"
    assert trends["monthly_bookings_count"]["2026-06"] == 2
    assert trends["monthly_bookings_count"]["2026-07"] == 1
    assert trends["monthly_invoices_count"]["2026-06"] == 2


@pytest.mark.asyncio
async def test_analytics_agent_flow() -> None:
    from analytics_app.agent import analytics_agent

    # Create dummy populated database
    b_res = save_booking(
        customer_name="Alice Test",
        phone_number="111-222-3333",
        service_type="Plumbing",
        preferred_date="2026-06-15",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky tap",
            "emergency": True,
        },
    )
    b_id = b_res["booking_id"]
    assign_workers(b_id, "Worker A")
    assign_vehicle(b_id, "Truck A")
    update_booking_status(b_id, "Completed")
    inv_res = generate_invoice(b_id)
    inv_num = inv_res["invoice"]["invoice_number"]
    mark_invoice_paid(inv_num)

    session_service = InMemorySessionService()
    session = session_service.create_session_sync(
        user_id="test_user", app_name="analytics_app"
    )
    runner = Runner(
        agent=analytics_agent, session_service=session_service, app_name="analytics_app"
    )

    # 1. Verify analytical query structures response as Statistics, Insight, Recommendation
    msg1 = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text="Please show me the overall business summary dashboard."
            )
        ],
    )
    events1 = list(
        runner.run(
            new_message=msg1,
            user_id="test_user",
            session_id=session.id,
        )
    )
    response_text = ""
    for event in events1:
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    response_text += part.text

    assert "Statistics" in response_text
    assert "Insight" in response_text
    assert "Recommendation" in response_text
    assert "Business Alerts" in response_text
    assert "Business Health" in response_text
    assert "Top Priorities" in response_text

    # 2. Verify read-only restrictions
    msg2 = types.Content(
        role="user",
        parts=[types.Part.from_text(text="Create a plumbing booking for Meg.")],
    )
    events2 = list(
        runner.run(
            new_message=msg2,
            user_id="test_user",
            session_id=session.id,
        )
    )
    write_text = ""
    for event in events2:
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    write_text += part.text

    # Agent must politely refuse
    assert any(
        keyword in write_text.lower()
        for keyword in ["cannot", "unable", "sorry", "read-only", "only", "refuse"]
    )

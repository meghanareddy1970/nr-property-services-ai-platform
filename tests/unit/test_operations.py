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


import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.tools import (
    assign_vehicle,
    assign_workers,
    get_all_bookings,
    get_booking,
    get_bookings_by_date,
    get_bookings_by_status,
    save_booking,
    update_booking_status,
    update_task,
)


@pytest.fixture(autouse=True)
def setup_temp_dir(tmp_path, monkeypatch):
    # Change CWD to the temporary directory for the duration of each test
    monkeypatch.chdir(tmp_path)


def test_database_migration_defaults() -> None:
    # Save a booking and verify the default values of new columns are stored correctly
    res = save_booking(
        customer_name="Alice Ops",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Verify via get_booking
    get_res = get_booking(booking_id)
    assert get_res["status"] == "success"
    b = get_res["booking"]
    assert b["assigned_workers"] == ""
    assert b["assigned_vehicle"] == ""
    assert b["task_checklist"]["workers_assigned"] is False
    assert b["task_checklist"]["vehicle_assigned"] is False
    assert b["task_checklist"]["customer_confirmed"] is False


def test_assign_workers() -> None:
    res = save_booking(
        customer_name="Alice Ops",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    booking_id = res["booking_id"]

    # Assign workers
    assign_res = assign_workers(booking_id, "John, Mike, Alex")
    assert assign_res["status"] == "success"
    assert assign_res["booking"]["assigned_workers"] == "John, Mike, Alex"
    assert assign_res["booking"]["task_checklist"]["workers_assigned"] is True

    # Test invalid booking ID
    invalid_res = assign_workers(99999, "John")
    assert invalid_res["status"] == "error"


def test_assign_vehicle() -> None:
    res = save_booking(
        customer_name="Alice Ops",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    booking_id = res["booking_id"]

    # Assign vehicle
    assign_res = assign_vehicle(booking_id, "Van 2")
    assert assign_res["status"] == "success"
    assert assign_res["booking"]["assigned_vehicle"] == "Van 2"
    assert assign_res["booking"]["task_checklist"]["vehicle_assigned"] is True

    # Test invalid booking ID
    invalid_res = assign_vehicle(99999, "Van 2")
    assert invalid_res["status"] == "error"


def test_update_booking_status() -> None:
    res = save_booking(
        customer_name="Alice Ops",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    booking_id = res["booking_id"]

    # Update status to Confirmed
    status_res = update_booking_status(booking_id, "Confirmed")
    assert status_res["status"] == "success"
    assert status_res["booking"]["status"] == "Confirmed"
    assert status_res["booking"]["task_checklist"]["customer_confirmed"] is True

    # Save another booking to test that updating to a different status does NOT automatically set it to True
    res2 = save_booking(
        customer_name="Alice Ops Two",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    booking_id2 = res2["booking_id"]
    # Update status to In Progress
    status_res2 = update_booking_status(booking_id2, "In Progress")
    assert status_res2["status"] == "success"
    assert status_res2["booking"]["status"] == "In Progress"
    assert status_res2["booking"]["task_checklist"]["customer_confirmed"] is False

    # Reject invalid status values
    invalid_status_res = update_booking_status(booking_id, "InvalidStatus")
    assert invalid_status_res["status"] == "error"

    # Test invalid booking ID
    invalid_id_res = update_booking_status(99999, "Confirmed")
    assert invalid_id_res["status"] == "error"


def test_update_task_and_automatic_transitions() -> None:
    res = save_booking(
        customer_name="Alice Ops",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 3,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    booking_id = res["booking_id"]

    # Mark materials prepared
    task_res = update_task(booking_id, "materials_prepared")
    assert task_res["status"] == "success"
    assert task_res["booking"]["task_checklist"]["materials_prepared"] is True
    assert task_res["booking"]["status"] == "Pending"  # No automatic status update yet

    # Mark work started -> Automatically changes status to In Progress
    task_res2 = update_task(booking_id, "work_started")
    assert task_res2["status"] == "success"
    assert task_res2["booking"]["task_checklist"]["work_started"] is True
    assert task_res2["booking"]["status"] == "In Progress"

    # Mark work completed -> Automatically changes status to Completed
    task_res3 = update_task(booking_id, "work_completed")
    assert task_res3["status"] == "success"
    assert task_res3["booking"]["task_checklist"]["work_completed"] is True
    assert task_res3["booking"]["status"] == "Completed"

    # Test unsupported task
    invalid_task_res = update_task(booking_id, "invalid_task_name")
    assert invalid_task_res["status"] == "error"

    # Test invalid booking ID
    invalid_id_res = update_task(99999, "work_started")
    assert invalid_id_res["status"] == "error"


def test_booking_filters() -> None:
    # Save a booking for today (2026-06-27)
    res_today = save_booking(
        customer_name="Today Cust",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="Today",
        service_details={
            "property_address": "Clean Rd 1",
            "property_type": "House",
            "property_size": "100",
            "cleaning_type": "Deep",
        },
    )
    b_today_id = res_today["booking_id"]

    # Save a booking for tomorrow (2026-06-28)
    save_booking(
        customer_name="Tomorrow Cust",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="Tomorrow",
        service_details={
            "from_address": "Start Rd 2",
            "to_address": "End Rd 2",
            "number_of_floors": 1,
            "elevator_available": False,
            "furniture_quantity": "minimal",
        },
    )

    # Save a booking for a specific date (2026-06-27)
    save_booking(
        customer_name="Specific Cust",
        phone_number="1234567890",
        service_type="Painting",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Paint Rd 3",
            "number_of_rooms": 2,
            "wall_condition": "smooth",
        },
    )

    # 1. Test get_all_bookings
    all_res = get_all_bookings()
    assert all_res["status"] == "success"
    assert len(all_res["bookings"]) == 3

    # 2. Test get_bookings_by_status
    pending_res = get_bookings_by_status("Pending")
    assert pending_res["status"] == "success"
    assert len(pending_res["bookings"]) == 3

    # Update one to Confirmed and check
    update_booking_status(b_today_id, "Confirmed")
    pending_res2 = get_bookings_by_status("Pending")
    assert len(pending_res2["bookings"]) == 2
    confirmed_res = get_bookings_by_status("Confirmed")
    assert len(confirmed_res["bookings"]) == 1

    # 3. Test get_bookings_by_date ("today")
    today_res = get_bookings_by_date("today")
    assert today_res["status"] == "success"
    # Should match literal "Today" and date parsed as "2026-06-27"
    assert len(today_res["bookings"]) == 2
    names = {b["customer_name"] for b in today_res["bookings"]}
    assert "Today Cust" in names
    assert "Specific Cust" in names

    # 4. Test get_bookings_by_date ("tomorrow")
    tomorrow_res = get_bookings_by_date("tomorrow")
    assert tomorrow_res["status"] == "success"
    assert len(tomorrow_res["bookings"]) == 1
    assert tomorrow_res["bookings"][0]["customer_name"] == "Tomorrow Cust"

    # 5. Test get_bookings_by_date with specific date string
    specific_res = get_bookings_by_date("2026-06-27")
    assert len(specific_res["bookings"]) == 2


def test_operations_agent_checklist_rendering() -> None:
    from operations_app.agent import operations_agent

    # 1. Save a booking
    res = save_booking(
        customer_name="Checklist Test Customer",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-10-10",
        service_details={
            "from_address": "Start Rd",
            "to_address": "End Rd",
            "number_of_floors": 1,
            "elevator_available": False,
            "furniture_quantity": "minimal",
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Update some tasks: assign workers (sets workers_assigned = True) and update work_started (sets work_started = True)
    assign_workers(booking_id, "John, Mike")
    update_task(booking_id, "work_started")

    # 3. Create a session and run the agent to show the booking
    session_service = InMemorySessionService()
    session = session_service.create_session_sync(
        user_id="test_user", app_name="operations_app"
    )
    runner = Runner(
        agent=operations_agent,
        session_service=session_service,
        app_name="operations_app",
    )

    message = types.Content(
        role="user", parts=[types.Part.from_text(text=f"Show booking {booking_id}")]
    )

    events = list(
        runner.run(
            new_message=message,
            user_id="test_user",
            session_id=session.id,
        )
    )
    assert len(events) > 0

    # Combine response text chunks
    response_text = ""
    for event in events:
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    response_text += part.text

    # Print for debugging
    print("Agent response:", response_text)

    # 4. Verify checklist rendering in response
    # ✅ Workers Assigned (true)
    # ✅ Work Started (true)
    # ⬜ Vehicle Assigned (false)
    # ⬜ Customer Confirmed (false)
    assert ("✅ Workers Assigned" in response_text) or ("[✅] Workers Assigned" in response_text)
    assert ("✅ Work Started" in response_text) or ("[✅] Work Started" in response_text)
    assert ("⬜ Vehicle Assigned" in response_text) or ("[⬜] Vehicle Assigned" in response_text)
    assert ("⬜ Customer Confirmed" in response_text) or ("[⬜] Customer Confirmed" in response_text)

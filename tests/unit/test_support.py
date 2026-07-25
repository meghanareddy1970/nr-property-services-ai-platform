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

from app.tools import (
    cancel_booking,
    get_booking,
    get_booking_status,
    save_booking,
    update_booking,
)


@pytest.fixture(autouse=True)
def setup_temp_dir(tmp_path, monkeypatch):
    # Change CWD to the temporary directory for the duration of each test
    # This prevents tests from reading/writing to the real bookings.db or bookings.json
    monkeypatch.chdir(tmp_path)


def test_booking_status_retrieval_and_migration() -> None:
    # 1. Create a booking
    res = save_booking(
        customer_name="Alice Support",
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
    assert res["booking"]["status"] == "Pending"

    # 2. Retrieve status using get_booking_status
    status_res = get_booking_status(booking_id)
    assert status_res["status"] == "success"
    assert status_res["booking_id"] == booking_id
    assert status_res["customer_name"] == "Alice Support"
    assert status_res["current_status"] == "Pending"


def test_booking_lookup_invalid_id() -> None:
    # Test get_booking with invalid ID
    res = get_booking(99999)
    assert res["status"] == "error"
    assert "not found" in res["message"]

    # Test get_booking_status with invalid ID
    status_res = get_booking_status(99999)
    assert status_res["status"] == "error"
    assert "not found" in status_res["message"]


def test_cancel_booking() -> None:
    # 1. Create a booking
    res = save_booking(
        customer_name="Bob Support",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="Tomorrow",
        service_details={
            "property_address": "Property Road 5",
            "property_type": "Apartment",
            "property_size": "80",
            "cleaning_type": "Regular",
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Cancel the booking
    cancel_res = cancel_booking(booking_id)
    assert cancel_res["status"] == "success"
    assert "successfully cancelled" in cancel_res["message"]

    # 3. Verify status in database is now Cancelled
    lookup_res = get_booking(booking_id)
    assert lookup_res["status"] == "success"
    assert lookup_res["booking"]["status"] == "Cancelled"

    status_res = get_booking_status(booking_id)
    assert status_res["status"] == "success"
    assert status_res["current_status"] == "Cancelled"


def test_cancel_booking_invalid_id() -> None:
    res = cancel_booking(99999)
    assert res["status"] == "error"
    assert "not found" in res["message"]


def test_update_booking_common_fields() -> None:
    # 1. Create a booking
    res = save_booking(
        customer_name="Charlie Support",
        phone_number="1234567890",
        service_type="Painting",
        preferred_date="2026-12-12",
        service_details={
            "property_address": "Paint St 10",
            "number_of_rooms": 3,
            "wall_condition": "good",
        },
        additional_notes="Original notes",
        photos=["original.jpg"],
        email="original@example.com",
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Update common fields
    update_res = update_booking(
        booking_id=booking_id,
        customer_name="Charlie Updated",
        phone="0987654321",
        email="updated@example.com",
        preferred_date="2026-12-25",
        additional_notes="Updated notes",
        photos=["updated1.jpg", "updated2.jpg"],
    )
    assert update_res["status"] == "success"
    booking = update_res["booking"]

    # 3. Assert values were updated
    assert booking["customer_name"] == "Charlie Updated"
    assert booking["phone_number"] == "0987654321"
    assert booking["email"] == "updated@example.com"
    assert booking["preferred_date"] == "2026-12-25"
    assert booking["additional_notes"] == "Updated notes"
    assert booking["photos"] == ["updated1.jpg", "updated2.jpg"]

    # 4. Verify in database using get_booking
    db_res = get_booking(booking_id)
    assert db_res["status"] == "success"
    assert db_res["booking"]["customer_name"] == "Charlie Updated"


def test_update_booking_service_specific_fields() -> None:
    # 1. Create a Moving booking
    res = save_booking(
        customer_name="Moving Customer",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="Today",
        service_details={
            "from_address": "Moving Start 1",
            "to_address": "Moving End 2",
            "number_of_floors": 2,
            "elevator_available": True,
            "furniture_quantity": "10 items",
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Update service-specific fields for Moving
    update_res = update_booking(
        booking_id=booking_id,
        from_address="New Moving Start 1",
        to_address="New Moving End 2",
        furniture_quantity="20 items",
    )
    assert update_res["status"] == "success"
    details = update_res["booking"]["service_details"]

    assert details["from_address"] == "New Moving Start 1"
    assert details["to_address"] == "New Moving End 2"
    assert details["furniture_quantity"] == "20 items"
    # Verify non-updated details remain the same
    assert details["number_of_floors"] == 2
    assert details["elevator_available"] is True


def test_update_booking_validation_errors() -> None:
    # 1. Create a booking
    res = save_booking(
        customer_name="Valid Name",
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
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Try updating customer_name with an invalid format (digits)
    update_res = update_booking(booking_id=booking_id, customer_name="12345")
    assert update_res["status"] == "error"
    assert "Invalid customer name format" in update_res["message"]

    # 3. Try updating phone with an invalid format
    update_res = update_booking(booking_id=booking_id, phone="abc")
    assert update_res["status"] == "error"
    assert "Invalid phone number" in update_res["message"]

    # 4. Try updating email with an invalid format
    update_res = update_booking(booking_id=booking_id, email="invalid-email")
    assert update_res["status"] == "error"
    assert "Invalid email address format" in update_res["message"]

    # 5. Try updating preferred_date with an invalid format
    update_res = update_booking(booking_id=booking_id, preferred_date="Banana")
    assert update_res["status"] == "error"
    assert "Invalid preferred date" in update_res["message"]

    # 6. Try updating address with nonsense
    update_res = update_booking(booking_id=booking_id, property_address="asd")
    assert update_res["status"] == "error"
    assert "Invalid property address" in update_res["message"]


def test_update_booking_invalid_fields_for_service() -> None:
    # 1. Create a Cleaning booking
    res = save_booking(
        customer_name="Cleaning Customer",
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
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Try to update a Moving-specific field (from_address)
    update_res = update_booking(booking_id=booking_id, from_address="Moving Address")
    assert update_res["status"] == "error"
    assert (
        "Cannot update moving, kitchen, assembly, plumbing or electrical fields"
        in update_res["message"]
    )

    # 3. Try to update a Kitchen-specific field (kitchen_dimensions)
    update_res = update_booking(booking_id=booking_id, kitchen_dimensions="3m x 2m")
    assert update_res["status"] == "error"
    assert (
        "Cannot update moving, kitchen, assembly, plumbing or electrical fields"
        in update_res["message"]
    )


def test_support_agent_rag_tool_registration() -> None:
    from support_app.agent import customer_support_agent
    from app.rag.tools import search_knowledge_base

    assert search_knowledge_base in customer_support_agent.tools
    assert "search_knowledge_base" in customer_support_agent.instruction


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
import sqlite3

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.tools import (
    assign_workers,
    calculate_invoice,
    generate_invoice,
    get_booking,
    get_invoice,
    get_invoices,
    get_unpaid_invoices,
    load_pricing,
    mark_invoice_paid,
    save_booking,
    update_booking_status,
)


@pytest.fixture(autouse=True)
def setup_temp_dir_with_pricing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pricing_data = {
        "moving": {
            "base_fee": 80,
            "per_km": 1.2,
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
    }
    with open(tmp_path / "pricing.json", "w", encoding="utf-8") as f:
        json.dump(pricing_data, f)


def test_load_pricing() -> None:
    res = load_pricing()
    assert res["status"] == "success"
    assert "moving" in res["pricing"]
    assert res["pricing"]["moving"]["base_fee"] == 80


def test_calculate_invoice_moving() -> None:
    # 1. Save a booking with Moving details
    res = save_booking(
        customer_name="John Doe",
        phone_number="1234567890",
        email="john@doe.edu",  # should trigger student discount
        service_type="Moving",
        preferred_date="2026-06-27",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "distance": 10.0,  # 10 km * 1.2 = 12
            "number_of_floors": 2,  # 2 floors * 15 = 30
            "elevator_available": False,  # no elevator fee = 20
            "furniture_quantity": "large quantity",
        },
        additional_notes="Fragile glass table.",  # fragile fee = 25
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Assign 2 workers
    assign_workers(booking_id, "Worker One, Worker Two")  # 2 workers * 35 = 70

    # Calculate:
    # Base Service: 80
    # Distance Charge: 18 (10 km * 1.2 * 1.5 return half)
    # Workers: 70
    # Floor Charge: 30
    # Elevator Charge: 20
    # Fragile Item Charge: 25
    # Subtotal = 80 + 18 + 70 + 30 + 20 + 25 = 243.0
    # Discount (Student: 10%) = 24.30
    # Tax (VAT: 19% of (243.0 - 24.30) = 218.70) = 41.553 -> 41.55
    # Total = 218.70 + 41.55 = 260.25

    # Calculate without discount (default: None)
    calc_none = calculate_invoice(booking_id)
    assert calc_none["status"] == "success"
    assert calc_none["subtotal"] == 243.0
    assert calc_none["discount"] == 0.0
    assert calc_none["discount_type"] == "None"

    # Calculate with student discount explicitly
    calc = calculate_invoice(booking_id, discount_type="Student")
    assert calc["status"] == "success"
    assert calc["subtotal"] == 243.0
    assert calc["discount"] == 24.3
    assert calc["discount_type"] == "Student"
    assert calc["discount_percentage"] == 10.0
    assert calc["tax"] == 41.55
    assert calc["total"] == 260.25


def test_calculate_invoice_other_services() -> None:
    # Cleaning
    b1 = save_booking(
        customer_name="Alice Cleaning",
        phone_number="1234567890",
        service_type="Cleaning",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Clean Road 1",
            "property_size": "100 sqm",  # 100 * 0.40 = 40
            "cleaning_type": "Deep",  # deep cleaning fee = 60
        },
    )
    assert b1["status"] == "success"

    # Base: 70 + 40 + 60 = 170.0. No discount. Tax = 170 * 19% = 32.3. Total = 202.3
    calc1 = calculate_invoice(b1["booking_id"])
    assert calc1["subtotal"] == 170.0
    assert calc1["total"] == 202.3

    # Kitchen Installation
    b2 = save_booking(
        customer_name="Bob Kitchen",
        phone_number="1234567890",
        service_type="Kitchen Installation",
        preferred_date="2026-06-27",
        service_details={
            "installation_address": "Kitchen Road 1",
            "kitchen_brand": "Custom Brand",  # custom fee = 150
            "kitchen_dimensions": "3m x 2.5m",
            "old_kitchen_removed": "Yes",  # removal fee = 120
        },
    )
    assert b2["status"] == "success"

    # Base: 250 + 150 + 120 = 520.0
    calc2 = calculate_invoice(b2["booking_id"])
    assert calc2["subtotal"] == 520.0

    # Furniture Assembly
    b3 = save_booking(
        customer_name="Charlie Assembly",
        phone_number="1234567890",
        service_type="Furniture Assembly",
        preferred_date="2026-06-27",
        service_details={
            "assembly_address": "Assemble Road 1",
            "furniture_quantity": "5 large chairs",  # 5 * 20 = 100 + large item fee = 15
        },
    )
    assert b3["status"] == "success"

    # Base: 60 + 100 + 15 = 175.0
    calc3 = calculate_invoice(b3["booking_id"])
    assert calc3["subtotal"] == 175.0


def test_generate_and_retrieve_invoice() -> None:
    res = save_booking(
        customer_name="Invoice User",
        phone_number="1234567890",
        service_type="Plumbing",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky tap",
            "emergency": True,  # emergency fee = 60
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Mark as Completed
    update_booking_status(booking_id, "Completed")

    # Generate invoice (Base: 90 + Emergency: 60 = 150, Student discount: 10%)
    gen = generate_invoice(booking_id, discount_type="Student")
    assert gen["status"] == "success"
    invoice = gen["invoice"]
    assert invoice["invoice_number"] == "INV-2026-00001"
    assert invoice["subtotal"] == 150.0
    assert invoice["discount"] == 15.0
    assert invoice["discount_type"] == "Student"
    assert invoice["total"] == 160.65
    assert invoice["payment_status"] == "Unpaid"

    # Verify task_checklist invoice_generated was set to True
    b_res = get_booking(booking_id)
    assert b_res["booking"]["task_checklist"]["invoice_generated"] is True

    # Generate a second invoice for a different booking
    res2 = save_booking(
        customer_name="Invoice User Two",
        phone_number="1234567890",
        service_type="Electrical",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Elect Road 1",
            "problem_description": "Fuse spark",
            "emergency": False,
        },
    )
    assert res2["status"] == "success"
    update_booking_status(res2["booking_id"], "Completed")
    gen2 = generate_invoice(res2["booking_id"])
    assert gen2["invoice"]["invoice_number"] == "INV-2026-00002"
    assert gen2["invoice"]["discount_type"] == "None"

    # Stored Invoice Retrieval
    single_res = get_invoice("INV-2026-00001")
    assert single_res["status"] == "success"
    assert single_res["invoice"]["invoice_number"] == "INV-2026-00001"
    assert single_res["invoice"]["discount_type"] == "Student"
    assert single_res["invoice"]["discount_percentage"] == 10.0

    # Retrieve all invoices
    all_res = get_invoices()
    assert all_res["status"] == "success"
    assert len(all_res["invoices"]) == 2

    # Unpaid invoices filtering
    unpaid_res = get_unpaid_invoices()
    assert len(unpaid_res["invoices"]) == 2

    # Mark paid
    pay_res = mark_invoice_paid("INV-2026-00001")
    assert pay_res["status"] == "success"
    assert pay_res["invoice"]["payment_status"] == "Paid"

    # Unpaid count should now be 1
    unpaid_res2 = get_unpaid_invoices()
    assert len(unpaid_res2["invoices"]) == 1


def test_billing_agent_flow() -> None:
    from billing_app.agent import billing_agent

    res = save_booking(
        customer_name="Alice Agent",
        phone_number="1234567890",
        service_type="Plumbing",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky pipe",
            "emergency": True,
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]
    update_booking_status(booking_id, "Completed")

    # Run agent flow to generate invoice
    session_service = InMemorySessionService()
    session = session_service.create_session_sync(
        user_id="test_user", app_name="billing_app"
    )
    runner = Runner(
        agent=billing_agent, session_service=session_service, app_name="billing_app"
    )

    message = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text=f"Generate invoice for booking {booking_id} with student discount"
            )
        ],
    )

    events = list(
        runner.run(
            new_message=message,
            user_id="test_user",
            session_id=session.id,
        )
    )
    assert len(events) > 0

    response_text = ""
    for event in events:
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    response_text += part.text

    print("Agent Response:", response_text)
    assert "INV-2026-00001" in response_text
    assert "Alice Agent" in response_text
    assert "Plumbing" in response_text
    assert "Emergency Fee" in response_text
    assert "Student (10%)" in response_text
    assert "Unpaid" in response_text
    assert "Berlin, Germany" in response_text
    assert "€160.65" in response_text
    assert "€150.00" in response_text
    assert "€25.65" in response_text


def test_configurable_vat(tmp_path) -> None:
    # 1. Save a booking
    res = save_booking(
        customer_name="Vat User",
        phone_number="1234567890",
        service_type="Plumbing",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky pipe",
            "emergency": True,
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # 2. Case A: Tax Disabled
    pricing_data_disabled = {
        "plumbing": {
            "base_fee": 90,
            "emergency_fee": 60,
        },
        "tax": {
            "enabled": False,
            "vat_percentage": 19,
        },
    }
    with open(tmp_path / "pricing.json", "w", encoding="utf-8") as f:
        json.dump(pricing_data_disabled, f)

    calc_disabled = calculate_invoice(booking_id)
    assert calc_disabled["status"] == "success"
    assert calc_disabled["subtotal"] == 150.0
    assert calc_disabled["tax"] == 0.0
    assert calc_disabled["total"] == 150.0

    # 3. Case B: Tax Enabled with custom percentage (10%)
    pricing_data_custom = {
        "plumbing": {
            "base_fee": 90,
            "emergency_fee": 60,
        },
        "tax": {
            "enabled": True,
            "vat_percentage": 10,
        },
    }
    with open(tmp_path / "pricing.json", "w", encoding="utf-8") as f:
        json.dump(pricing_data_custom, f)

    calc_custom = calculate_invoice(booking_id)
    assert calc_custom["status"] == "success"
    assert calc_custom["subtotal"] == 150.0
    assert calc_custom["tax"] == 15.0
    assert calc_custom["total"] == 165.0


def test_immutable_invoice_snapshots(tmp_path) -> None:
    # 1. Save booking
    res = save_booking(
        customer_name="Snapshot User",
        phone_number="1234567890",
        service_type="Plumbing",
        preferred_date="2026-06-27",
        service_details={
            "property_address": "Plumb Road 1",
            "problem_description": "Leaky tap",
            "emergency": True,
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]
    update_booking_status(booking_id, "Completed")

    # 2. Generate invoice
    gen = generate_invoice(booking_id, discount_type="Student")
    assert gen["status"] == "success"
    invoice_num = gen["invoice"]["invoice_number"]

    # Verify breakdown and percentage values in invoice snapshot
    assert gen["invoice"]["subtotal"] == 150.0
    assert gen["invoice"]["discount"] == 15.0
    assert gen["invoice"]["discount_type"] == "Student"
    assert gen["invoice"]["vat_percentage"] == 19.0
    assert gen["invoice"]["invoice_breakdown"]["base_fee"] == 90.0
    assert gen["invoice"]["invoice_breakdown"]["emergency_fee"] == 60.0
    assert gen["invoice"]["invoice_breakdown"]["discount"] == 15.0
    assert gen["invoice"]["invoice_breakdown"]["vat"] == 25.65
    assert (
        gen["invoice"]["formatted_charges"]
        == "Base Service .............. €90.00\nEmergency Fee ............. €60.00"
    )

    # 3. Modify the booking: change customer name and details
    db_path = tmp_path / "bookings.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE bookings SET customer_name = 'Modified Name', service_details = '{}' WHERE id = ?",
        (booking_id,),
    )
    conn.commit()
    conn.close()

    # 4. Modify pricing.json: change plumbing base fee and student discount
    pricing_data_modified = {
        "plumbing": {
            "base_fee": 1000.0,
            "emergency_fee": 600.0,
        },
        "tax": {
            "enabled": True,
            "vat_percentage": 50.0,
        },
        "discounts": {
            "student": 90.0,
        },
    }
    with open(tmp_path / "pricing.json", "w", encoding="utf-8") as f:
        json.dump(pricing_data_modified, f)

    # 5. Retrieve invoice and verify it is completely unchanged (immutable snapshot)
    retrieved = get_invoice(invoice_num)
    assert retrieved["status"] == "success"
    inv = retrieved["invoice"]
    assert inv["customer_name"] == "Snapshot User"
    assert inv["subtotal"] == 150.0
    assert inv["discount"] == 15.0
    assert inv["discount_type"] == "Student"
    assert inv["discount_percentage"] == 10.0
    assert inv["vat_percentage"] == 19.0
    assert inv["tax"] == 25.65
    assert inv["total"] == 160.65
    assert inv["invoice_breakdown"]["base_fee"] == 90.0
    assert inv["invoice_breakdown"]["emergency_fee"] == 60.0
    assert inv["due_date"] is not None
    assert inv["due_date_formatted"] is not None
    assert inv["created_at_formatted"] is not None

import pytest

from app.tools import calculate_invoice, get_booking, save_booking
from quotation_app.agent import quotation_agent


@pytest.fixture(autouse=True)
def setup_temp_dir(tmp_path, monkeypatch):
    # Change CWD to the temporary directory to isolate test database files
    monkeypatch.chdir(tmp_path)


def test_get_booking_not_found() -> None:
    # Database file doesn't exist
    res = get_booking(1)
    assert res["status"] == "error"
    assert "Database file not found" in res["message"]

    # Initialize database but no row with ID 99
    save_booking(
        customer_name="Alice Smith",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="today",
        service_details={
            "from_address": "Start Road 1",
            "to_address": "End Ave 2",
            "number_of_floors": 1,
            "elevator_available": True,
            "furniture_quantity": "large quantity",
        },
    )
    res = get_booking(99)
    assert res["status"] == "error"
    assert "not found" in res["message"]


def test_get_booking_success() -> None:
    # Save a booking to get ID 1
    save_res = save_booking(
        customer_name="Alice Smith",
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
        photos=["photo1.jpg"],
        additional_notes="Fragile items",
        email="alice@example.com",
    )
    assert save_res["status"] == "success"

    # Retrieve it
    res = get_booking(1)
    assert res["status"] == "success"
    booking = res["booking"]
    assert booking["id"] == 1
    assert booking["customer_name"] == "Alice Smith"
    assert booking["service_type"] == "Moving"
    assert booking["photos"] == ["photo1.jpg"]
    assert booking["additional_notes"] == "Fragile items"
    assert booking["email"] == "alice@example.com"
    assert booking["service_details"]["from_address"] == "Start Road 1"


def test_quotation_agent_instructions() -> None:
    # Simple check that the agent has the correct tools and configurations
    assert quotation_agent.name == "quotation_agent"
    assert get_booking in quotation_agent.tools
    assert calculate_invoice in quotation_agent.tools
    instruction = quotation_agent.instruction
    assert isinstance(instruction, str)
    assert "EverHome Service Quotation Agent" in instruction
    assert "Customer Information" in instruction
    assert "Booking Summary" in instruction
    assert "Recommended Team" in instruction
    assert "Typical Duration" in instruction
    assert "Pricing Breakdown" in instruction
    assert "Preparation / Recommendations" in instruction
    assert "Important Notes" in instruction
    assert "Customer Message" in instruction
    assert "Disclaimer" in instruction
    assert "calculate_invoice" in instruction

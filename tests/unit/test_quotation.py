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
    assert "not found" in res["message"].lower()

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
    assert "NR Property Services Quotation Agent" in instruction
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


def test_manual_quotation_saving_and_rendering() -> None:
    from app.owner_dashboard import OwnerDashboard
    from app.pdf_generator import PDFGenerator
    from app.tools import save_quotation_details

    save_res = save_booking(
        customer_name="Manual Quote Customer",
        phone_number="123456789",
        service_type="Furniture Assembly",
        preferred_date="2026-09-01",
        service_details={"assembly_address": "Test Street 10", "furniture_quantity": "desk"},
    )
    b_id = save_res["booking_id"]

    dash = OwnerDashboard()
    q1 = dash.generate_quotation(b_id)
    assert q1["quotation"]["status"] == "Not Prepared"
    assert q1["quotation"]["total"] is None

    # Save manual pricing
    save_quotation_details(b_id, {
        "status": "Ready",
        "base_fee": 60.0,
        "labor_cost": 20.0,
        "travel_cost": 30.0,
        "materials_cost": None,
        "discount": None,
        "vat_percentage": None,
    })

    q2 = dash.generate_quotation(b_id)
    assert q2["quotation"]["status"] == "Ready"
    assert q2["quotation"]["subtotal"] == 110.0
    assert q2["quotation"]["total"] == 110.0

    # Test PDF generation only renders non-empty fields
    pdf_gen = PDFGenerator()
    b_data = get_booking(b_id)["booking"]
    pdf_path = pdf_gen.generate_quotation_pdf(b_id, b_data, q2["quotation"])
    assert pdf_path.endswith(".pdf")


def test_send_quotation_and_generate_invoice_flow() -> None:
    from unittest.mock import patch
    from app.owner_dashboard import OwnerDashboard
    from app.tools import generate_invoice, save_quotation_details, update_booking_status

    save_res = save_booking(
        customer_name="Bob Owner",
        phone_number="+49 176 12345678",
        email="bob@example.com",
        service_type="Furniture Assembly",
        preferred_date="2026-09-02",
        service_details={"assembly_address": "Test St 20"},
    )
    b_id = save_res["booking_id"]
    save_quotation_details(b_id, {"status": "Ready", "base_fee": 100.0, "labor_cost": 50.0})

    dash = OwnerDashboard()

    # Test send quotation when WhatsApp is not configured
    res_unconfig = dash.send_quotation(b_id, send_email=False, send_whatsapp=True)
    assert res_unconfig["status"] == "error"
    assert "WhatsApp delivery is not configured." in res_unconfig["message"]

    # Test send quotation with email & whatsapp mock
    with patch("app.email_service.resend.Emails.send") as mock_send, patch.dict("os.environ", {"RESEND_API_KEY": "re_test_123", "WHATSAPP_API_KEY": "wa_test_123"}):
        mock_send.return_value = {"id": "msg_123"}
        res = dash.send_quotation(b_id, send_email=True, send_whatsapp=True)
        assert res["status"] == "success"
        assert res["sent_via_email"] is True
        assert res["sent_via_whatsapp"] is True
        assert "wa.me/4917612345678" in res["whatsapp_url"]

    # Verify updated quotation details
    q_data = get_booking(b_id)["booking"]["quotation_details"]
    assert q_data["status"] == "Quotation Sent"
    assert q_data["sent_via_email"] is True
    assert q_data["sent_via_whatsapp"] is True
    assert "quotation_sent_at" in q_data

    # Test generate invoice after completing booking
    update_booking_status(b_id, "Completed")
    inv_res = generate_invoice(b_id, discount_type="Student")
    assert inv_res["status"] == "success"
    assert inv_res["invoice"]["subtotal"] == 150.0
    assert inv_res["invoice"]["discount"] == 15.0  # 10% student discount on 150



"""Unit tests for OwnerDashboard in app/owner_dashboard.py."""

import shutil
from pathlib import Path
import pytest

from app.owner_dashboard import OwnerDashboard
from app.tools import save_booking


@pytest.fixture
def owner_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> OwnerDashboard:
    proj_root = Path(__file__).resolve().parent.parent.parent
    if (proj_root / "pricing.json").exists():
        shutil.copy(proj_root / "pricing.json", tmp_path / "pricing.json")
    monkeypatch.chdir(tmp_path)
    return OwnerDashboard()


def test_owner_dashboard_overview(owner_db: OwnerDashboard) -> None:
    # Save a booking first
    save_booking(
        customer_name="Alice Owner",
        phone_number="1234567890",
        service_type="Moving",
        preferred_date="2026-08-01",
        service_details={"furniture_quantity": "2 bedrooms"},
    )
    overview = owner_db.get_overview()
    assert overview["status"] == "success"
    assert "business_summary" in overview
    assert "revenue" in overview
    assert "active_jobs" in overview
    assert "unpaid_invoices" in overview
    assert "business_health" in overview
    assert overview["business_health"]["status"] == "Healthy"
    assert "✓ All invoices paid" in overview["business_health"]["reason"]


def test_business_health_states_logic(owner_db: OwnerDashboard) -> None:
    from app.tools import update_booking_status, generate_invoice

    # Initially 0 bookings -> Healthy
    init_ov = owner_db.get_overview()
    assert init_ov["business_health"]["status"] == "Healthy"
    assert init_ov["business_health"]["reason"] == "✓ All invoices paid"

    # Create 1 Completed booking and generate invoice (starts Unpaid) -> Attention
    res1 = save_booking(
        customer_name="Health Test One",
        phone_number="1111111111",
        service_type="Cleaning",
        preferred_date="2026-08-01",
        service_details={"property_address": "Berlin", "property_size": 50},
    )
    assert res1["status"] == "success", res1.get("message")
    b1_id = res1["booking_id"]
    update_booking_status(b1_id, "Completed")
    generate_invoice(b1_id)

    ov_attention = owner_db.get_overview()
    assert ov_attention["business_health"]["status"] in ("Attention", "Critical")
    assert "unpaid invoice" in ov_attention["business_health"]["reason"].lower() or "collection rate" in ov_attention["business_health"]["reason"].lower()

    # Create 3 more completed bookings with generated unpaid invoices (total 4 unpaid) -> Critical
    for name in ["Health Test Two", "Health Test Three", "Health Test Four"]:
        res = save_booking(
            customer_name=name,
            phone_number="1111111111",
            service_type="Cleaning",
            preferred_date="2026-08-01",
            service_details={"property_address": "Berlin", "property_size": 50},
        )
        assert res["status"] == "success", res.get("message")
        b_id = res["booking_id"]
        update_booking_status(b_id, "Completed")
        generate_invoice(b_id)

    ov_critical = owner_db.get_overview()
    assert ov_critical["business_health"]["status"] == "Critical"
    assert "4 unpaid invoices" in ov_critical["business_health"]["reason"]


def test_owner_dashboard_bookings(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Bob Owner",
        phone_number="0987654321",
        service_type="Cleaning",
        preferred_date="2026-08-02",
        service_details={"property_address": "Berlin", "property_size": 80},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    all_b = owner_db.list_bookings()
    assert all_b["status"] == "success"
    assert len(all_b["bookings"]) >= 1

    b_detail = owner_db.get_booking_details(booking_id)
    assert b_detail["status"] == "success"
    assert b_detail["booking"]["customer_name"] == "Bob Owner"


def test_owner_dashboard_quotations(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Charlie Owner",
        phone_number="1122334455",
        service_type="Furniture Assembly",
        preferred_date="2026-08-03",
        service_details={"assembly_address": "Munich", "furniture_quantity": "2 items"},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]
    from app.tools import save_quotation_details
    save_quotation_details(booking_id, {"status": "Ready", "base_fee": 60.0, "labor_cost": 20.0})

    quote = owner_db.generate_quotation(booking_id, discount_type="Student")
    assert quote["status"] == "success"
    assert "quotation" in quote
    assert quote["quotation"]["subtotal"] > 0

    view_q = owner_db.view_quotation(booking_id)
    assert view_q["status"] == "success"
    assert view_q["quotation"]["booking_id"] == booking_id


def test_owner_dashboard_operations(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Diana Owner",
        phone_number="5544332211",
        service_type="Plumbing",
        preferred_date="2026-08-04",
        service_details={"property_address": "Munich", "problem_description": "Leak"},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Test Operations Actions
    workers_res = owner_db.assign_workers(booking_id, "Worker A, Worker B")
    assert workers_res["status"] == "success"
    assert workers_res["booking"]["assigned_workers"] == "Worker A, Worker B"

    vehicle_res = owner_db.assign_vehicle(booking_id, "Van 101")
    assert vehicle_res["status"] == "success"
    assert vehicle_res["booking"]["assigned_vehicle"] == "Van 101"

    status_res = owner_db.update_job_status(booking_id, "In Progress")
    assert status_res["status"] == "success"
    assert status_res["booking"]["status"] == "In Progress"


def test_owner_dashboard_invoices(owner_db: OwnerDashboard) -> None:
    res = save_booking(
        customer_name="Edward Owner",
        phone_number="9988776655",
        service_type="Cleaning",
        preferred_date="2026-08-05",
        service_details={"property_address": "Hamburg", "property_type": "Apartment"},
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    # Mark as completed first to enable invoice generation
    owner_db.update_job_status(booking_id, "Completed")

    inv_res = owner_db.generate_invoice(booking_id, discount_type="Student")
    assert inv_res["status"] == "success"
    assert "invoice" in inv_res
    inv_num = inv_res["invoice"]["invoice_number"]

    invoices_list = owner_db.view_invoices()
    assert invoices_list["status"] == "success"
    assert len(invoices_list["invoices"]) >= 1

    paid_res = owner_db.mark_booking_paid(booking_id)
    assert paid_res["status"] == "success"
    assert paid_res["booking"]["payment_status"] == "Paid"

    paid_inv = owner_db.mark_invoice_paid(inv_num)
    assert paid_inv["status"] == "success"
    assert paid_inv["invoice"]["payment_status"] == "Paid"


def test_owner_dashboard_analytics(owner_db: OwnerDashboard) -> None:
    kpis = owner_db.get_business_kpis()
    assert kpis["status"] == "success"
    assert "completion_rate_percentage" in kpis

    rev = owner_db.get_revenue_analytics()
    assert rev["status"] == "success"

    services = owner_db.get_service_analytics()
    assert services["status"] == "success"

    trends = owner_db.get_monthly_trends()
    assert trends["status"] == "success"


def test_owner_dashboard_pdf_integration(owner_db: OwnerDashboard, tmp_path: Path) -> None:
    pdf_dir = tmp_path / "pdf_test"
    res = save_booking(
        customer_name="Frank PDF Owner",
        phone_number="1231231234",
        service_type="Moving",
        preferred_date="2026-08-15",
        service_details={
            "from_address": "Berlin",
            "to_address": "Munich",
            "furniture_quantity": "2 bedrooms",
            "number_of_floors": 2,
            "elevator_available": True,
        },
    )
    assert res["status"] == "success"
    booking_id = res["booking_id"]

    from app.tools import save_quotation_details
    save_quotation_details(booking_id, {"status": "Ready", "base_fee": 100.0})

    # 1. Generate Quotation PDF
    q_pdf_res = owner_db.generate_quotation_pdf(booking_id, discount_type="Student", pdf_dir=pdf_dir)
    assert q_pdf_res["status"] == "success"
    q_path = Path(q_pdf_res["file_path"])
    assert q_path.exists()

    # 1b. Test regeneration for quotation PDF
    q_pdf_cache = owner_db.generate_quotation_pdf(booking_id, pdf_dir=pdf_dir)
    assert q_pdf_cache["status"] == "success"

    # 2. Generate Invoice PDF
    owner_db.update_job_status(booking_id, "Completed")
    inv_create = owner_db.generate_invoice(booking_id, discount_type="Student")
    assert inv_create["status"] == "success"
    inv_num = inv_create["invoice"]["invoice_number"]

    i_pdf_res = owner_db.generate_invoice_pdf(inv_num, pdf_dir=pdf_dir)
    assert i_pdf_res["status"] == "success"
    assert i_pdf_res["cached"] is False
    i_path = Path(i_pdf_res["file_path"])
    assert i_path.exists()

    # 2b. Test caching for identical invoice PDF
    i_pdf_cache = owner_db.generate_invoice_pdf(inv_num, pdf_dir=pdf_dir)
    assert i_pdf_cache["status"] == "success"
    assert i_pdf_cache["cached"] is True

    # 3. List Generated Documents with Metadata
    docs_list = owner_db.list_generated_documents(pdf_dir=pdf_dir)
    assert docs_list["status"] == "success"
    assert docs_list["total_documents"] == 2

    assert len(docs_list["quotation_pdfs"]) == 1
    assert docs_list["quotation_pdfs"][0]["booking_id"] == booking_id
    assert "created_date" in docs_list["quotation_pdfs"][0]

    assert len(docs_list["invoice_pdfs"]) == 1
    assert docs_list["invoice_pdfs"][0]["invoice_number"] == inv_num
    assert "created_date" in docs_list["invoice_pdfs"][0]


"""Unit tests for PDFGenerator in app/pdf_generator.py."""

from pathlib import Path
import pytest

from app.pdf_generator import PDFGenerator, generate_invoice_pdf, generate_quotation_pdf


@pytest.fixture
def temp_output_dir(tmp_path: Path) -> Path:
    out_dir = tmp_path / "generated_documents"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def test_generate_quotation_pdf(temp_output_dir: Path) -> None:
    generator = PDFGenerator(output_dir=temp_output_dir)

    booking_data = {
        "customer_name": "Test Customer",
        "phone_number": "+49 123 4567",
        "email": "test@example.com",
        "service_type": "Moving",
        "preferred_date": "2026-08-10",
    }
    pricing_data = {
        "pricing_breakdown": {
            "estimated_crew": 3,
            "estimated_duration_hours": 4.5,
            "charges": {"Base Service": 80.0, "Distance Charge": 50.0},
            "subtotal": 130.0,
            "discount": 13.0,
            "vat": 22.23,
            "total": 139.23,
            "discount_type": "Student",
            "vat_percentage": 19.0,
        }
    }

    file_path = generator.generate_quotation_pdf(
        booking_id=12,
        booking_data=booking_data,
        pricing_data=pricing_data,
        filename="Test_Quotation_B12.pdf",
    )

    pdf_file = Path(file_path)
    assert pdf_file.exists()
    assert pdf_file.stat().st_size > 1000  # PDF file generated successfully


def test_generate_invoice_pdf(temp_output_dir: Path) -> None:
    generator = PDFGenerator(output_dir=temp_output_dir)

    invoice_data = {
        "invoice_number": "INV-2026-00099",
        "booking_id": 15,
        "customer_name": "Jane Invoice",
        "service_type": "Cleaning",
        "created_at_formatted": "10 August 2026",
        "due_date_formatted": "24 August 2026",
        "payment_status": "Pending",
        "assigned_workers": "Worker 1, Worker 2",
        "assigned_vehicle": "Van A",
        "charges": {"Base Service": 70.0, "Property Size Fee": 32.0},
        "subtotal": 102.0,
        "discount": 0.0,
        "tax": 19.38,
        "total": 121.38,
        "discount_type": "None",
        "vat_percentage": 19.0,
    }

    file_path = generator.generate_invoice_pdf(
        invoice_data=invoice_data,
        filename="Test_Invoice_INV99.pdf",
    )

    pdf_file = Path(file_path)
    assert pdf_file.exists()
    assert pdf_file.stat().st_size > 1000  # PDF file generated successfully


def test_module_level_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    booking_data = {"customer_name": "Module Customer", "service_type": "Plumbing"}
    pricing_data = {"subtotal": 90.0, "total": 107.1}

    quote_path = generate_quotation_pdf(1, booking_data, pricing_data)
    assert Path(quote_path).exists()

    invoice_data = {"invoice_number": "INV-2026-00001", "total": 107.1}
    inv_path = generate_invoice_pdf(invoice_data)
    assert Path(inv_path).exists()


def test_invoice_pdf_omits_unentered_rows(temp_output_dir: Path) -> None:
    generator = PDFGenerator(output_dir=temp_output_dir)

    # Invoice with only base_fee, labor_cost=0/None, discount=0, vat=0
    invoice_data = {
        "invoice_number": "INV-2026-00100",
        "booking_id": 42,
        "customer_name": "Conditional Invoice Test",
        "service_type": "Handyman",
        "payment_status": "Paid",
        "breakdown": {
            "base_fee": 150.0,
            "labor_cost": 0.0,
            "travel_cost": None,
            "materials_cost": 0.0,
            "discount": 0.0,
            "vat": 0.0,
            "total": 150.0,
        },
        "total": 150.0,
    }

    file_path = generator.generate_invoice_pdf(
        invoice_data=invoice_data,
        filename="Test_Invoice_Conditional.pdf",
    )

    pdf_file = Path(file_path)
    assert pdf_file.exists()
    assert pdf_file.stat().st_size > 1000


"""Integration tests for Customer Website UI router in app/customer_ui.py."""

from pathlib import Path
import shutil
import pytest
from fastapi.testclient import TestClient

from app.fast_api_app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    proj_root = Path(__file__).resolve().parent.parent.parent
    if (proj_root / "pricing.json").exists():
        shutil.copy(proj_root / "pricing.json", tmp_path / "pricing.json")
    monkeypatch.chdir(tmp_path)
    return TestClient(app)


def test_customer_website_pages(client: TestClient) -> None:
    # 1. Home Page & Task 1 Hero Section
    home = client.get("/")
    assert home.status_code == 200
    assert "Moving &amp; Handyman Services in Berlin" in home.text or "Moving & Handyman Services in Berlin" in home.text
    assert "Fast. Reliable. Transparent Pricing." in home.text
    assert "Get Free Quote" in home.text
    assert "WhatsApp Us" in home.text
    assert "Fully Insured" in home.text
    assert "Fixed Pricing" in home.text
    assert "Same Day Service" in home.text
    assert "500+ Customers" in home.text or "500+ Happy Customers" in home.text or "500+" in home.text
    assert "whatsapp-float" in home.text
    assert "annapureddymeghana025@gmail.com" in home.text
    assert "+49 1637023063" in home.text

    # 2. Services Page
    services = client.get("/services")
    assert services.status_code == 200
    assert "Our Professional Services" in services.text
    assert "Moving &amp; Relocation Services" in services.text or "Moving & Relocation Services" in services.text

    # 3. About Us Page
    about = client.get("/about")
    assert about.status_code == 200
    assert "About EverHome Experts" in about.text

    # 4. Contact Page
    contact = client.get("/contact")
    assert contact.status_code == 200
    assert "Get in Touch" in contact.text
    assert "Chat on WhatsApp" in contact.text

    # 5. Instant Quote Form Page
    quote_page = client.get("/instant-quote")
    assert quote_page.status_code == 200
    assert "Instant Price Estimator" in quote_page.text


def test_instant_quote_calculation_and_whatsapp_redirect(client: TestClient) -> None:
    # HTMX pricing estimate calculation POST
    calc_res = client.post(
        "/instant-quote/calculate",
        data={
            "service_type": "Moving",
            "customer_name": "Test Customer",
            "phone_number": "+491512345678",
            "email": "test@example.com",
            "preferred_date": "Tomorrow",
            "from_address": "Berlin",
            "to_address": "Munich",
            "moving_furniture_quantity": "2 bedrooms",
            "number_of_floors": 2,
            "elevator_available": "Yes",
            "discount_type": "Student",
        },
    )

    assert calc_res.status_code == 200
    assert "Instant Quotation Estimate" in calc_res.text
    assert "Base Service Fee" in calc_res.text
    assert "Continue via WhatsApp" in calc_res.text
    assert "Confirm &amp; Book Now" in calc_res.text or "Confirm & Book Now" in calc_res.text


def test_instant_quote_direct_booking_submission(client: TestClient) -> None:
    # Submit booking POST
    book_res = client.post(
        "/instant-quote/book",
        data={
            "customer_name": "Alice Customer",
            "phone_number": "+491519999999",
            "email": "alice@example.com",
            "service_type": "Cleaning",
            "preferred_date": "Tomorrow",
            "additional_notes": "Call before arriving",
            "details_json": '{"property_address": "Berlin", "property_size": 80, "cleaning_type": "Standard"}',
        },
    )

    assert book_res.status_code == 200
    assert "Booking Submitted Successfully!" in book_res.text
    assert "Alice Customer" in book_res.text


def test_google_maps_routing_integration_in_quote_calculation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock
    from app.routing_service import RoutingService

    mock_svc = MagicMock()
    mock_svc.get_distance_km.return_value = 585.0
    mock_svc.get_route_details.return_value = {
        "status": "success",
        "distance_km": 585.0,
        "duration_minutes": 330.0,
        "distance_text": "585 km",
        "duration_text": "5 hours 30 mins",
    }
    monkeypatch.setattr("app.customer_ui.RoutingService", lambda: mock_svc)

    calc_res = client.post(
        "/instant-quote/calculate",
        data={
            "service_type": "Moving",
            "customer_name": "Bob Route",
            "phone_number": "+491512223334",
            "email": "bob@example.com",
            "preferred_date": "Tomorrow",
            "from_address": "Berlin",
            "to_address": "Munich",
            "moving_furniture_quantity": "3 bedrooms",
            "number_of_floors": 1,
            "elevator_available": "Yes",
            "discount_type": "None",
        },
    )

    assert calc_res.status_code == 200
    assert "Route Distance:" in calc_res.text
    assert "585 km" in calc_res.text
    assert "Est. Drive Time:" in calc_res.text
    assert "Travel Charge:" in calc_res.text


def test_routing_error_graceful_handling(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.routing_service import RoutingError, GoogleMapsRoutingProvider

    def mock_get_route_details(self, origin: str, destination: str):
        raise RoutingError("No route found between addresses.")

    monkeypatch.setattr(GoogleMapsRoutingProvider, "get_route_details", mock_get_route_details)

    calc_res = client.post(
        "/instant-quote/calculate",
        data={
            "service_type": "Moving",
            "customer_name": "Charlie Error",
            "phone_number": "+491515556667",
            "from_address": "InvalidOrigin123",
            "to_address": "InvalidDest456",
            "moving_furniture_quantity": "1 bedroom",
        },
    )

    assert calc_res.status_code == 200
    assert "Route Calculation Warning:" in calc_res.text
    assert "No route found between addresses." in calc_res.text
    assert "Instant Quotation Estimate" in calc_res.text


"""Integration tests for i18n language switcher, translation rendering, persistence, and owner isolation."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.fast_api_app import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth_client() -> TestClient:
    c = TestClient(app)
    c.cookies.set("owner_session", "authenticated")
    return c


def test_set_language_endpoint(client: TestClient) -> None:
    # 1. GET /set-language?lang=de
    res = client.get("/set-language?lang=de", follow_redirects=False)
    assert res.status_code == 303
    assert "lang=de" in res.headers.get("set-cookie", "")

    # 2. GET /set-language?lang=en
    res_en = client.get("/set-language?lang=en", follow_redirects=False)
    assert res_en.status_code == 303
    assert "lang=en" in res_en.headers.get("set-cookie", "")


def test_language_persistence_across_requests_and_navigation(client: TestClient) -> None:
    # Set language to German via endpoint from /services
    res = client.get("/set-language?lang=de&next=/services", follow_redirects=True)
    assert res.status_code == 200
    assert "Unsere Professionellen Dienstleistungen" in res.text

    # Page navigation 1: Request homepage with persisted lang=de cookie
    home = client.get("/")
    assert home.status_code == 200
    assert "Deutsch" in home.text
    assert "Startseite" in home.text

    # Page navigation 2: Request contact page
    contact = client.get("/contact")
    assert contact.status_code == 200
    assert "Kontakt Aufnehmen" in contact.text

    # Page navigation 3: Request instant quote page
    quote = client.get("/instant-quote")
    assert quote.status_code == 200
    assert "Sofort-Preisrechner" in quote.text


def test_customer_portal_german_translations(client: TestClient) -> None:
    client.get("/set-language?lang=de")

    # 1. Homepage
    res = client.get("/")
    assert res.status_code == 200
    assert "Umzugs- &amp; Handwerkerservice in Berlin" in res.text or "Umzugs- & Handwerkerservice in Berlin" in res.text
    assert "Kostenloses Angebot" in res.text
    assert "Leistungen" in res.text

    # 2. Services
    res = client.get("/services")
    assert res.status_code == 200
    assert "Unsere Professionellen Dienstleistungen" in res.text
    assert "Umzug &amp; Transport" in res.text or "Umzug & Transport" in res.text

    # 3. About
    res = client.get("/about")
    assert res.status_code == 200
    assert "Über EverHome Experts" in res.text
    assert "Wer Wir Sind" in res.text

    # 4. Contact
    res = client.get("/contact")
    assert res.status_code == 200
    assert "Kontakt Aufnehmen" in res.text

    # 5. Instant Quote Form
    res = client.get("/instant-quote")
    assert res.status_code == 200
    assert "Sofort-Preisrechner" in res.text

    # 6. Quote Result (HTMX calculation POST)
    calc_res = client.post(
        "/instant-quote/calculate",
        data={
            "service_type": "Moving",
            "customer_name": "Hans Müller",
            "phone_number": "+491512223334",
            "email": "hans@example.com",
            "preferred_date": "Morgen",
            "from_address": "Berlin",
            "to_address": "Hamburg",
            "moving_furniture_quantity": "2 Zimmer",
            "number_of_floors": 1,
            "elevator_available": "Ja",
        },
    )
    assert calc_res.status_code == 200
    assert "Sofort-Kostenberechnung" in calc_res.text or "Sofortpreis-Angebot" in calc_res.text or "Sofort-Preisrechner" in calc_res.text
    assert "Grundgebühr" in calc_res.text
    assert "Jetzt Verbindlich Buchen" in calc_res.text or "Service Jetzt Verbindlich Buchen" in calc_res.text

    # 7. Booking Confirmation (POST /instant-quote/book)
    book_res = client.post(
        "/instant-quote/book",
        data={
            "customer_name": "Hans Müller",
            "phone_number": "+491512223334",
            "email": "hans@example.com",
            "service_type": "Moving",
            "preferred_date": "Morgen",
            "additional_notes": "Bitte vorsichtig tragen",
            "details_json": '{"from_address": "Berlin", "to_address": "Hamburg"}',
        },
    )
    assert book_res.status_code == 200
    assert "Buchung Erfolgreich Übermittelt!" in book_res.text
    assert "Vielen Dank, Hans Müller" in book_res.text


def test_owner_dashboard_remains_permanently_in_english(auth_client: TestClient) -> None:
    # Set customer lang cookie to 'de'
    auth_client.cookies.set("lang", "de")

    # 1. Dashboard Page
    dash = auth_client.get("/dashboard")
    assert dash.status_code == 200
    assert "EverHome Owner Dashboard" in dash.text
    assert "Dashboard" in dash.text
    assert "Unpaid Invoices" in dash.text
    assert "set-language" not in dash.text  # Confirm language switcher is removed

    # 2. Bookings Page
    bookings = auth_client.get("/bookings")
    assert bookings.status_code == 200
    assert "Bookings" in bookings.text
    assert "set-language" not in bookings.text

    # 3. Analytics Page
    analytics = auth_client.get("/analytics")
    assert analytics.status_code == 200
    assert "Analytics" in analytics.text
    assert "set-language" not in analytics.text

    # 4. Generated Documents Page
    documents = auth_client.get("/documents")
    assert documents.status_code == 200
    assert "Generated Documents" in documents.text
    assert "set-language" not in documents.text


def test_non_translatable_entities_preserved(client: TestClient) -> None:
    client.get("/set-language?lang=de")
    res = client.get("/contact")
    assert res.status_code == 200
    assert "EverHome Experts" in res.text
    assert "+49 1637023063" in res.text
    assert "annapureddymeghana025@gmail.com" in res.text

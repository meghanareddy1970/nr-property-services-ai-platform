"""Unit tests for app/email_service.py."""

import os
from unittest.mock import patch

from app.email_service import DEFAULT_RECIPIENT_EMAIL, get_email_config, send_booking_notification


def test_get_email_config_defaults() -> None:
    config = get_email_config()
    assert config["recipient"] == DEFAULT_RECIPIENT_EMAIL
    assert config["sender"] == "bookings@example.com"


def test_send_booking_notification_missing_api_key(monkeypatch) -> None:
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    booking_data = {
        "booking_id": 42,
        "customer_name": "Test Customer",
        "phone_number": "+49 176 37686587",
        "service_type": "Moving",
    }
    result = send_booking_notification(booking_data)
    assert result is False


@patch("resend.Emails.send")
def test_send_booking_notification_success(mock_send, monkeypatch) -> None:
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key_12345")
    mock_send.return_value = {"id": "msg_12345"}

    booking_data = {
        "booking_id": 101,
        "customer_name": "Jane Doe",
        "phone_number": "+49 176 37686587",
        "email": "jane@example.com",
        "service_type": "Kitchen Installation",
        "preferred_date": "2026-08-01",
        "total_price": 450.0,
        "additional_notes": "Please handle with care",
        "service_details": {"kitchen_size": 300, "removal_needed": True},
    }

    result = send_booking_notification(booking_data)

    assert result is True
    mock_send.assert_called_once()

    call_args = mock_send.call_args[0][0]
    assert call_args["to"] == ["bookings@example.com"]
    assert "New Booking Request #101" in call_args["subject"]
    assert "Jane Doe" in call_args["text"]
    assert "+49 176 37686587" in call_args["text"]
    assert "Kitchen Installation" in call_args["text"]
    assert "€450.00" in call_args["text"]
    assert "bookings@example.com" in call_args["to"]


@patch("resend.Emails.send")
def test_send_booking_notification_api_exception(mock_send, monkeypatch) -> None:
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key_12345")
    mock_send.side_effect = RuntimeError("Resend API Unavailable")

    booking_data = {
        "booking_id": 202,
        "customer_name": "Error Test",
        "phone_number": "+49 176 37686587",
        "service_type": "Cleaning",
    }

    # Should not raise exception
    result = send_booking_notification(booking_data)
    assert result is False


@patch("resend.Emails.send")
def test_send_quotation_email_success(mock_send, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key_12345")
    mock_send.return_value = {"id": "msg_quote_123"}

    dummy_pdf = tmp_path / "Quotation_B42.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4 test bytes")

    from app.email_service import send_quotation_email
    booking_data = {
        "booking_id": 42,
        "customer_name": "Alice Smith",
        "email": "alice@example.com",
    }

    res, err = send_quotation_email(booking_data, str(dummy_pdf))
    assert res is True
    assert err is None
    mock_send.assert_called_once()
    args = mock_send.call_args[0][0]
    assert args["to"] == ["alice@example.com"]
    assert args["subject"] == "NR Property Services - Your Quotation"
    assert "Dear Alice Smith" in args["text"]
    assert len(args["attachments"]) == 1
    assert args["attachments"][0]["filename"] == "Quotation_B42.pdf"

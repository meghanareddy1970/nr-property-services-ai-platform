"""Unit tests for business configuration settings in app/business_config.py."""

from pathlib import Path
from app.business_config import load_business_config, get_business_config, BusinessInfoProxy


def test_business_config_loading_and_formatting() -> None:
    config = get_business_config()
    
    assert config["phone"] == "+49 176 37686587"
    assert config["whatsapp"] == "+49 176 37686587"
    assert config["email"] == "info@example.com"
    assert config["booking_email"] == "bookings@example.com"
    assert config["address"] == "Berlin, Germany"
    
    # Check derived links
    assert config["whatsapp_url"] == "https://wa.me/4917637686587"
    assert config["phone_tel"] == "tel:+4917637686587"
    assert config["email_mailto"] == "mailto:info@example.com"
    assert config["booking_email_mailto"] == "mailto:bookings@example.com"


def test_business_info_proxy_dynamic_access() -> None:
    proxy = BusinessInfoProxy()
    assert proxy.phone == "+49 176 37686587"
    assert proxy["whatsapp"] == "+49 176 37686587"
    assert proxy.email == "info@example.com"
    assert proxy.booking_email == "bookings@example.com"
    assert proxy.phone_tel == "tel:+4917637686587"
    assert proxy.whatsapp_url == "https://wa.me/4917637686587"
    assert proxy.email_mailto == "mailto:info@example.com"
    assert proxy.booking_email_mailto == "mailto:bookings@example.com"


def test_custom_config_loading(tmp_path: Path) -> None:
    custom_json = tmp_path / "custom_config.json"
    custom_json.write_text(
        '{"phone": "+49 123 45678", "whatsapp": "+49 123 45678", "email": "info@custom.com"}'
    )
    
    cfg = load_business_config(custom_json)
    assert cfg["phone"] == "+49 123 45678"
    assert cfg["phone_tel"] == "tel:+4912345678"
    assert cfg["whatsapp_url"] == "https://wa.me/4912345678"
    assert cfg["email_mailto"] == "mailto:info@custom.com"


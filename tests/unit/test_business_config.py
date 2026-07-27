"""Unit tests for business configuration settings in app/business_config.py."""

from pathlib import Path
from app.business_config import load_business_config, get_business_config


def test_business_config_loading_and_formatting() -> None:
    config = get_business_config()
    
    assert config["phone"] == "+49 XXX XXX XXXX"
    assert config["whatsapp"] == "+49 XXX XXX XXXX"
    assert config["email"] == "support@everhome-experts.com"
    assert config["address"] == "Berlin, Germany"
    
    # Check derived links
    assert config["whatsapp_url"] == "https://wa.me/49XXXXXXXXXX"
    assert config["phone_tel"] == "tel:+49 XXX XXX XXXX"
    assert config["email_mailto"] == "mailto:support@everhome-experts.com"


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

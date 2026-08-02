"""Business Contact Settings Loader and Helper Utilities."""

import json
from pathlib import Path
import re
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_business_config(config_path: Path | None = None) -> dict[str, Any]:
    """Loads business configuration settings from JSON file.

    Defaults to project_root / business_config.json.
    """
    if config_path is None:
        config_path = _PROJECT_ROOT / "business_config.json"

    default_config = {
        "business_name": "NR Property Services",
        "phone": "+49 176 37686587",
        "whatsapp": "+49 176 37686587",
        "email": "info@example.com",
        "booking_email": "bookings@example.com",
        "address": "Berlin, Germany",
        "opening_hours": "Mon - Sun: 07:00 - 20:00",
    }

    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                default_config.update(data)
        except Exception:
            pass

    # Extract digits for WhatsApp wa.me link (remove +, spaces, hyphens)
    wa_num = default_config.get("whatsapp", "")
    wa_digits = re.sub(r"\D", "", wa_num)

    # Extract digits for tel: link (keep leading + if present)
    phone_num = default_config.get("phone", "")
    phone_clean = re.sub(r"[^\d+]", "", phone_num)

    default_config.update({
        "whatsapp_digits": wa_digits,
        "whatsapp_url": f"https://wa.me/{wa_digits}" if wa_digits else "#",
        "phone_tel": f"tel:{phone_clean}" if phone_clean else "#",
        "email_mailto": f"mailto:{default_config.get('email', '')}",
        "booking_email_mailto": f"mailto:{default_config.get('booking_email', '')}",
    })

    return default_config


def get_business_config() -> dict[str, Any]:
    """Convenience function returning processed business contact settings."""
    return load_business_config()


class BusinessInfoProxy(dict):
    """Dynamic dict proxy so Jinja templates always evaluate fresh business config on render."""

    def __getitem__(self, key: str) -> Any:
        return get_business_config().get(key)

    def get(self, key: str, default: Any = None) -> Any:
        return get_business_config().get(key, default)

    def __getattr__(self, key: str) -> Any:
        cfg = get_business_config()
        if key in cfg:
            return cfg[key]
        raise AttributeError(f"'BusinessInfoProxy' object has no attribute '{key}'")

    def __iter__(self):
        return iter(get_business_config())

    def keys(self):
        return get_business_config().keys()

    def values(self):
        return get_business_config().values()

    def items(self):
        return get_business_config().items()


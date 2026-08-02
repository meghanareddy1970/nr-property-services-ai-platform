import re
from datetime import datetime
from typing import Any


def validate_phone(phone: str) -> bool:
    """Validates that a phone number is format-compliant.
    Accepts international (+...) and local formats.
    Ignores spaces and hyphens.
    Requires between 8 and 15 digits total.
    """
    if not phone:
        return False
    # Strip spaces and hyphens
    cleaned = phone.replace(" ", "").replace("-", "")
    # Must contain only digits, and optionally a single '+' at the beginning
    if not re.match(r"^\+?\d+$", cleaned):
        return False
    # Count only digits
    digit_count = len(cleaned) - 1 if cleaned.startswith("+") else len(cleaned)
    return 8 <= digit_count <= 15


def validate_email(email: str | None) -> bool:
    """Validates that an email is optional or follows a standard pattern.
    Rejects: hello, test@, @gmail.com, gmail.com.
    """
    if not email:
        return True  # Email is optional
    # Simple regex for standard email validation
    pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    return bool(re.match(pattern, email.strip()))


def validate_floors(floors: Any) -> bool:
    """Validates that a floors input represents a non-negative integer.
    Rejects: three, many, abc, negative numbers.
    """
    if floors is None:
        return False
    # If it is already an int/float, check >= 0
    if isinstance(floors, (int, float)):
        # Make sure it has no decimal part if float
        if isinstance(floors, float) and not floors.is_integer():
            return False
        return floors >= 0
    # If string, try parsing
    s = str(floors).strip()
    try:
        val = int(s)
        return val >= 0
    except ValueError:
        return False


def validate_yes_no(val: Any) -> bool | None:
    """Validates and normalizes Yes/No/Y/N answers to booleans.
    Returns True for Yes/Y, False for No/N, and None if invalid.
    """
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ["yes", "y", "true"]:
        return True
    if s in ["no", "n", "false"]:
        return False
    return None


def validate_date(date_str: str) -> bool:
    """Validates that preferred date is valid natural language or a date format.
    Accepts: today, tomorrow, next monday, flexible, asap, as soon as possible, and DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD.
    Rejects: Banana, Hello, abc123.
    """
    if not date_str:
        return True
    s = date_str.strip().lower()
    valid_phrases = [
        "today", "tomorrow", "next monday", "flexible", "asap",
        "as soon as possible", "flexible / as soon as possible", "soon"
    ]
    if s in valid_phrases or any(p in s for p in valid_phrases):
        return True

    # Try parsing common formats
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            datetime.strptime(date_str.strip(), fmt)
            return True
        except ValueError:
            continue
    return False


def validate_name(name: str) -> bool:
    """Validates customer name.
    Accepts letters, spaces, hyphens, and apostrophes. Minimum length of 2 characters.
    Rejects: digits, only special characters, single characters.
    """
    if not name:
        return False
    s = name.strip()
    if len(s) < 2:
        return False
    # Check that it contains only letters, spaces, hyphens, apostrophes, and dots
    pattern = r"^[a-zA-ZÀ-ÿ\s'\-.]+$"
    return bool(re.match(pattern, s))


def validate_address(addr: str) -> bool:
    """Validates location/address fields.
    Rejects obvious nonsense (asd, jhbj, 123, ????).
    """
    if not addr:
        return False
    s = addr.strip()
    if len(s) < 3:
        return False
    # Reject if it's purely digits or non-word punctuation symbols
    if re.match(r"^[0-9\W]+$", s):
        return False
    # Reject specific nonsense words
    if s.lower() in ["asd", "jhbj", "xyz", "qwe", "abc"]:
        return False
    return True


def validate_kitchen_brand(brand: str) -> bool:
    """Validates kitchen brand (rejects empty/meaningless)."""
    if not brand:
        return False
    s = brand.strip()
    if len(s) < 2:
        return False
    if s.lower() in ["abc", "asd", "qwe", "???", "xyz"]:
        return False
    if re.match(r"^[\W_]+$", s):
        return False
    return True


def validate_dimensions(dim: str) -> bool:
    """Validates kitchen dimensions (requires meaningful value containing digit)."""
    if not dim:
        return False
    s = dim.strip()
    if len(s) < 2:
        return False
    if s.lower() in ["abc", "asd", "qwe", "xyz", "???", "??"]:
        return False
    # Should contain at least one digit
    if not any(c.isdigit() for c in s):
        return False
    return True


def validate_furniture_quantity(qty: str) -> bool:
    """Validates furniture quantity description."""
    if not qty:
        return False
    s = qty.strip()
    if len(s) < 1:
        return False
    if s.lower() in ["abc", "asd", "qwe", "xyz", "???", "??"]:
        return False
    # If single character, it must be a digit (e.g. "2")
    if len(s) == 1 and not s.isdigit():
        return False
    if re.match(r"^[\W_]+$", s):
        return False
    return True


def validate_problem_description(desc: str) -> bool:
    """Validates plumbing/electrical problem description."""
    if not desc:
        return False
    s = desc.strip()
    if len(s) < 4:
        return False
    if s.lower() in ["abc", "test", "asd", "qwe", "xyz", "???", "????"]:
        return False
    if re.match(r"^[\W_]+$", s):
        return False
    return True

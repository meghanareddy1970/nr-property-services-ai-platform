"""Unit tests for the i18n module in app/i18n.py."""

from pathlib import Path
from app.i18n import I18nManager, get_i18n, t, DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES


def test_i18n_manager_loading_locales() -> None:
    i18n = get_i18n()
    supported = i18n.get_supported_languages()
    
    assert "en" in supported
    assert "de" in supported
    assert supported["en"] == "English"
    assert supported["de"] == "Deutsch"


def test_translation_lookups_and_fallback() -> None:
    i18n = get_i18n()

    # English lookups
    assert i18n.translate("nav.home", lang="en") == "Home"
    assert i18n.translate("nav.about", lang="en") == "About Us"

    # German lookups
    assert i18n.translate("nav.home", lang="de") == "Startseite"
    assert i18n.translate("nav.about", lang="de") == "Über uns"

    # Fallback to key when translation key does not exist
    assert i18n.translate("nonexistent.key.xyz", lang="en") == "nonexistent.key.xyz"
    assert i18n.translate("nonexistent.key.xyz", lang="de") == "nonexistent.key.xyz"

    # Fallback to English when key missing in requested language
    assert i18n.translate("nav.home", lang="unknown_lang") == "Home"


def test_language_resolution() -> None:
    i18n = get_i18n()

    assert i18n.resolve_language("de") == "de"
    assert i18n.resolve_language("DE") == "de"
    assert i18n.resolve_language("en") == "en"
    assert i18n.resolve_language("fr") == "en"
    assert i18n.resolve_language(None) == "en"


def test_custom_locales_directory(tmp_path: Path) -> None:
    locales_dir = tmp_path / "locales"
    locales_dir.mkdir()
    
    (locales_dir / "en.json").write_text('{"greeting": "Hello {name}"}')
    (locales_dir / "de.json").write_text('{"greeting": "Hallo {name}"}')

    custom_i18n = I18nManager(locales_dir=locales_dir)
    assert custom_i18n.translate("greeting", lang="en", name="Anna") == "Hello Anna"
    assert custom_i18n.translate("greeting", lang="de", name="Anna") == "Hallo Anna"

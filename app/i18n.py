"""Internationalization (i18n) Foundation Module for NR Property Services."""

import json
from pathlib import Path
from typing import Any
import jinja2
from fastapi import Request

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCALES_DIR = _PROJECT_ROOT / "locales"

DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = {
    "en": "English",
    "de": "Deutsch",
}

OWNER_ROUTE_PREFIXES = (
    "/dashboard",
    "/bookings",
    "/analytics",
    "/documents",
    "/login",
    "/logout",
    "/invoices",
    "/quotes",
    "/mark-as-paid",
)


class I18nManager:
    """Manages translation loading, language resolution, and translation lookups."""

    def __init__(self, locales_dir: Path = LOCALES_DIR):
        self.locales_dir = Path(locales_dir)
        self.translations: dict[str, dict[str, Any]] = {}
        self.load_translations()

    def load_translations(self) -> None:
        """Loads all JSON translation files present in the locales directory."""
        self.translations.clear()
        if not self.locales_dir.exists():
            return

        for file_path in self.locales_dir.glob("*.json"):
            lang = file_path.stem
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    self.translations[lang] = json.load(f)
            except Exception:
                self.translations[lang] = {}

    def get_supported_languages(self) -> dict[str, str]:
        """Returns map of supported language codes to display names."""
        return dict(SUPPORTED_LANGUAGES)

    def resolve_language(self, lang: str | None) -> str:
        """Validates and resolves requested language code to a supported code."""
        if lang and lang.lower() in SUPPORTED_LANGUAGES:
            return lang.lower()
        return DEFAULT_LANGUAGE

    def translate(self, key: str, lang: str = DEFAULT_LANGUAGE, **kwargs: Any) -> str:
        """Looks up translation string by dot-notation key.

        Falls back to default language ('en') or key string if missing.
        """
        resolved_lang = self.resolve_language(lang)
        val = self._lookup_key(self.translations.get(resolved_lang, {}), key)

        if val is None and resolved_lang != DEFAULT_LANGUAGE:
            val = self._lookup_key(self.translations.get(DEFAULT_LANGUAGE, {}), key)

        if val is None:
            return key

        if isinstance(val, str) and kwargs:
            try:
                return val.format(**kwargs)
            except KeyError:
                return val

        return str(val) if val is not None else key

    def _lookup_key(self, data: dict[str, Any], key: str) -> Any | None:
        """Navigates nested dictionaries using dot notation (e.g. 'nav.home')."""
        parts = key.split(".")
        current = data
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current


_i18n_instance = I18nManager()


def get_i18n() -> I18nManager:
    """Returns singleton I18nManager instance."""
    return _i18n_instance


def t(key: str, lang: str = DEFAULT_LANGUAGE, **kwargs: Any) -> str:
    """Convenience translation function."""
    return _i18n_instance.translate(key, lang=lang, **kwargs)


@jinja2.pass_context
def jinja_t(context: dict[str, Any], key: str, **kwargs: Any) -> str:
    """Jinja helper function to lookup translations in templates."""
    req: Request | None = context.get("request")
    i18n = get_i18n()
    if req:
        path = req.url.path
        if path.startswith(OWNER_ROUTE_PREFIXES):
            return i18n.translate(key, lang="en", **kwargs)
        lang = req.query_params.get("lang") or req.cookies.get("lang")
        resolved = i18n.resolve_language(lang)
        return i18n.translate(key, lang=resolved, **kwargs)
    return i18n.translate(key, lang="en", **kwargs)


@jinja2.pass_context
def jinja_current_lang(context: dict[str, Any]) -> str:
    """Jinja helper function to return active resolved language code."""
    req: Request | None = context.get("request")
    i18n = get_i18n()
    if req:
        path = req.url.path
        if path.startswith(OWNER_ROUTE_PREFIXES):
            return "en"
        lang = req.query_params.get("lang") or req.cookies.get("lang")
        return i18n.resolve_language(lang)
    return "en"


@jinja2.pass_context
def jinja_supported_languages(context: dict[str, Any]) -> dict[str, str]:
    return get_i18n().get_supported_languages()

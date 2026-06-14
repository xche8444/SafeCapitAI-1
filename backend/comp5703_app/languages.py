from __future__ import annotations

from dataclasses import dataclass


DEFAULT_LANGUAGE = "en"


@dataclass(frozen=True)
class SupportedLanguage:
    code: str
    name: str


SUPPORTED_LANGUAGES: tuple[SupportedLanguage, ...] = (
    SupportedLanguage(code="en", name="English"),
    SupportedLanguage(code="tr", name="Turkish"),
    SupportedLanguage(code="zh", name="Chinese"),
    SupportedLanguage(code="ar", name="Arabic"),
    SupportedLanguage(code="ru", name="Russian"),
    SupportedLanguage(code="de", name="German"),
    SupportedLanguage(code="es", name="Spanish"),
    SupportedLanguage(code="pt", name="Portuguese"),
)

_LANGUAGE_ALIASES = {
    option.code: option.code
    for option in SUPPORTED_LANGUAGES
}
_LANGUAGE_ALIASES.update(
    {
        option.name.lower(): option.code
        for option in SUPPORTED_LANGUAGES
    }
)
_LANGUAGE_ALIASES.update(
    {
        "cn": "zh",
        "zh-cn": "zh",
        "zh_cn": "zh",
        "chinese-simplified": "zh",
        "portuguese-br": "pt",
        "pt-br": "pt",
        "pt_br": "pt",
    }
)


class UnsupportedLanguageError(ValueError):
    pass


def normalize_language(language: str | None) -> str:
    if language is None or not language.strip():
        return DEFAULT_LANGUAGE
    key = language.strip().lower()
    normalized = _LANGUAGE_ALIASES.get(key)
    if normalized is None:
        supported = ", ".join(language_names())
        raise UnsupportedLanguageError(
            f"Unsupported language '{language}'. Supported languages: {supported}."
        )
    return normalized


def language_options() -> list[dict[str, str]]:
    return [
        {"code": option.code, "name": option.name}
        for option in SUPPORTED_LANGUAGES
    ]


def language_names() -> list[str]:
    return [option.name for option in SUPPORTED_LANGUAGES]

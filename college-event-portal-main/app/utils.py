from datetime import date
import re


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "item"


def normalize_name(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().split()).title()


def normalize_code(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", "", value.strip().upper())


def normalize_roll(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"\s+", "", value.strip().upper()) or None


def semester_from_date(event_date: date) -> str:
    """Return an academic semester label.

    Jan-Jun is treated as Even semester. Jul-Dec is treated as Odd semester.
    """
    if event_date.month <= 6:
        return f"{event_date.year - 1}-{str(event_date.year)[-2:]} Even"
    return f"{event_date.year}-{str(event_date.year + 1)[-2:]} Odd"

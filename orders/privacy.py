"""Mask personal data before it reaches a log (NFR-SE-04, PDPA)."""


def mask_email(email: str | None) -> str:
    if not email or "@" not in email:
        return "-"
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


def mask_phone(phone: str | None) -> str:
    digits = "".join(c for c in phone or "" if c.isdigit())
    return f"****{digits[-4:]}" if digits else "-"


def mask(to: str, channel: str) -> str:
    return mask_email(to) if channel == "EMAIL" else mask_phone(to)

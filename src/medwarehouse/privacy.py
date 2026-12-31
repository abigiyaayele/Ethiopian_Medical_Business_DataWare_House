"""Remove personal contact details from post text before anything is written to disk.

Businesses publish these numbers themselves, but the analysis never needs them, and some belong
to named individuals. Names inside free text are not detected; see the README limitations.
"""

import re

PHONE_TOKEN = "[phone]"
EMAIL_TOKEN = "[email]"
ACCOUNT_TOKEN = "[account]"

_SEPARATOR = r"[\s\-.()]{0,2}"
# Ethiopian numbers have nine digits after the prefix: mobiles start with 9 or 7, landlines 1-5.
# With a 0 or +251 prefix any of those is accepted. Without a prefix only an unbroken mobile
# number is, because nine arbitrary digits could be anything.
_PHONE = re.compile(
    rf"(?<!\d)(?:(?:\+?251{_SEPARATOR}0?|0)[1-579](?:{_SEPARATOR}\d){{8}}|9\d{{8}})(?!\d)"
)
# Commercial Bank of Ethiopia accounts have 13 digits and start with 1000.
_BANK_ACCOUNT = re.compile(r"(?<!\d)1000\d{9}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def redact(text: str) -> str:
    """Replace phone numbers, bank accounts and email addresses with fixed tokens."""
    text = _EMAIL.sub(EMAIL_TOKEN, text)
    text = _BANK_ACCOUNT.sub(ACCOUNT_TOKEN, text)
    return _PHONE.sub(PHONE_TOKEN, text)

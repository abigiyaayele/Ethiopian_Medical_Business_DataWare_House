import pytest

from medwarehouse.privacy import redact


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("call 0911000000/0911000001", "call [phone]/[phone]"),
        ("+251 91 100 0000", "[phone]"),
        ("+251-911-000-000", "[phone]"),
        ("09 11 00 00 00", "[phone]"),
        ("landline 0462000000", "landline [phone]"),
        ("911000000", "[phone]"),
        ("write to someone.else@example.com now", "write to [email] now"),
        ("CBE 1000000000000", "CBE [account]"),
    ],
)
def test_contact_details_are_removed(text, expected):
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Price 5700 birr",
        "CPD course 18-22/2015",
        "Open 8am until midnight",
        "short code 9798",
        "https://www.facebook.com/206404490256/posts",
        "ከጧቱ 2:00 ስዓት",
    ],
)
def test_other_numbers_are_kept(text):
    assert redact(text) == text


def test_redacting_twice_changes_nothing():
    once = redact("call 0911000000 or a@example.com")
    assert redact(once) == once

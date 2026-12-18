"""Product barcodes: UPC-A and UPC-E in North America, EAN-13 and EAN-8 elsewhere."""
from typing import Optional


def check_digit_is_right(digits: str) -> bool:
    """Whether a barcode's last digit matches the others. It catches misread and mistyped numbers."""
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(digits)))
    return total % 10 == 0


def expand_upc_e(digits: str) -> Optional[str]:
    """The full 12-digit UPC-A for a short 8-digit UPC-E."""
    if len(digits) != 8 or digits[0] not in "01":
        return None
    system, body, check = digits[0], digits[1:7], digits[7]
    last = body[5]
    if last in "012":
        middle = body[:2] + last + "0000" + body[2:5]
    elif last == "3":
        middle = body[:3] + "00000" + body[3:5]
    elif last == "4":
        middle = body[:4] + "00000" + body[4]
    else:
        middle = body[:5] + "0000" + last
    full = system + middle + check
    return full if check_digit_is_right(full) else None


def normalize_barcode(code: str) -> Optional[str]:
    """
    A barcode the way Open Food Facts stores it, or None if it isn't valid.

    The same product can be scanned with or without leading zeros, so short
    codes are filled up to 13 digits, or to 8 for EAN-8.
    """
    digits = "".join(c for c in code if c not in " -")
    if not digits.isdigit() or not digits.isascii() or not 6 <= len(digits) <= 14:
        return None
    if len(digits) == 8 and (digits[0] == "0" or not check_digit_is_right(digits)):
        # EAN-8 codes that start with 0 aren't used on products sold everywhere,
        # so this is most likely a UPC-E
        digits = expand_upc_e(digits) or digits
    if not digits or not check_digit_is_right(digits) or not digits.strip("0"):
        return None
    short = digits.lstrip("0")
    if len(short) <= 8:
        return short.zfill(8)
    return short.zfill(13) if len(short) <= 13 else short

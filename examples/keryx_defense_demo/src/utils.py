"""Amount helpers used by the refund demo."""

from decimal import Decimal, InvalidOperation


def parse_amount(value) -> Decimal:
    """Convert a number or numeric string to Decimal.

    The conversion is deliberately explicit: silently coercing arbitrary
    values hides API-boundary errors.
    """
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("amount must be numeric") from exc


def format_money(amount, currency: str = "CNY") -> str:
    """Format an amount for display, without changing the stored value."""
    return f"{Decimal(str(amount)):.2f} {currency}"

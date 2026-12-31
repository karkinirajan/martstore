"""Countries, currencies and phone rules for the places a store can open in."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Currency:
    symbol: str
    locale: str  # for the browser's own number formatting
    lakh: bool = False  # group as 12,34,567 instead of 1,234,567


CURRENCIES = {
    "NPR": Currency("Rs. ", "en-IN", lakh=True),
    "INR": Currency("₹", "en-IN", lakh=True),
    "BDT": Currency("৳", "en-IN", lakh=True),
    "BTN": Currency("Nu. ", "en-IN", lakh=True),
    "PKR": Currency("PKR ", "en-IN", lakh=True),
    "LKR": Currency("LKR ", "en-US"),
    "AED": Currency("AED ", "en-US"),
    "QAR": Currency("QAR ", "en-US"),
    "SAR": Currency("SAR ", "en-US"),
    "MYR": Currency("RM ", "en-US"),
    "SGD": Currency("S$", "en-US"),
    "AUD": Currency("A$", "en-US"),
    "CAD": Currency("C$", "en-US"),
    "USD": Currency("$", "en-US"),
    "GBP": Currency("£", "en-US"),
    "EUR": Currency("€", "en-US"),
}


@dataclass(frozen=True)
class Country:
    name: str
    currency: str
    time_zone: str


COUNTRIES = {
    "NP": Country("Nepal", "NPR", "Asia/Kathmandu"),
    "IN": Country("India", "INR", "Asia/Kolkata"),
    "BD": Country("Bangladesh", "BDT", "Asia/Dhaka"),
    "BT": Country("Bhutan", "BTN", "Asia/Thimphu"),
    "LK": Country("Sri Lanka", "LKR", "Asia/Colombo"),
    "PK": Country("Pakistan", "PKR", "Asia/Karachi"),
    "AE": Country("United Arab Emirates", "AED", "Asia/Dubai"),
    "QA": Country("Qatar", "QAR", "Asia/Qatar"),
    "SA": Country("Saudi Arabia", "SAR", "Asia/Riyadh"),
    "MY": Country("Malaysia", "MYR", "Asia/Kuala_Lumpur"),
    "SG": Country("Singapore", "SGD", "Asia/Singapore"),
    "AU": Country("Australia", "AUD", "Australia/Sydney"),
    "GB": Country("United Kingdom", "GBP", "Europe/London"),
    "IE": Country("Ireland", "EUR", "Europe/Dublin"),
    "DE": Country("Germany", "EUR", "Europe/Berlin"),
    "US": Country("United States", "USD", "America/New_York"),
    "CA": Country("Canada", "CAD", "America/Toronto"),
}


def format_money(amount, code="NPR"):
    """``1234567.5`` is ``Rs. 12,34,567.50`` in NPR and ``$1,234,567.50`` in USD."""
    currency = CURRENCIES[code]
    amount = Decimal(amount or 0).quantize(Decimal("0.01"))
    sign = "-" if amount < 0 else ""
    whole, cents = f"{abs(amount):.2f}".split(".")
    head, tail, step = whole[:-3], whole[-3:], 2 if currency.lakh else 3
    groups = []
    while head:
        groups.insert(0, head[-step:])
        head = head[:-step]
    text = ",".join([*groups, tail])
    return f"{currency.symbol}{sign}{text}" + (f".{cents}" if cents != "00" else "")

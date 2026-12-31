import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

RESERVED_NAMES = {
    *("www", "admin", "api", "app", "apps", "assets", "auth", "billing", "blog", "cdn"),
    *("dashboard", "docs", "ftp", "help", "host", "imap", "login", "mail", "martsummit"),
    *("media", "mx", "ns1", "ns2", "pay", "payments", "platform", "pop", "root", "shop"),
    *("signup", "smtp", "staff", "static", "status", "store", "stores", "support", "test"),
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIDE = 6000
IMAGE_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}

hex_colour = RegexValidator(r"^#[0-9a-fA-F]{6}\Z", "Enter a colour such as #c8103f.")
google_token = RegexValidator(
    r"^[A-Za-z0-9_-]{20,100}\Z", "Paste only the content value from Google's meta tag."
)


def web_name(value):
    """A name that can stand in front of the platform's domain."""
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])", value) or "--" in value:
        raise ValidationError(
            "Use 3 to 40 small letters, digits and single hyphens, such as himal-mart."
        )
    if value in RESERVED_NAMES:
        raise ValidationError("That web address is reserved. Choose another.")


def domain_name(value):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(value) > 253 or not re.fullmatch(rf"(?:{label}\.)+[a-z][a-z0-9-]*[a-z0-9]", value):
        raise ValidationError("Enter a domain such as shop.example.com, without https://.")


def _luminance(colour):
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def dark_enough_for_white_text(colour):
    """Buttons print white on this colour, so it must pass WCAG AA (4.5 to 1)."""
    hex_colour(colour)
    if 1.05 / (_luminance(colour) + 0.05) < 4.5:
        raise ValidationError("White text is hard to read on that colour. Choose a darker one.")


def reasonable_image(file):
    if getattr(file, "_committed", False):  # already stored, so checked when it was uploaded
        return
    if file.size > MAX_IMAGE_BYTES:
        raise ValidationError("Choose a picture under 5 MB.")
    # The form field leaves the opened picture on the upload, which the model wraps.
    picture = getattr(getattr(file, "file", file), "image", None)
    if picture and picture.format not in IMAGE_FORMATS:
        raise ValidationError("Choose a PNG, JPEG, WebP or GIF picture.")
    if picture and max(picture.size) > MAX_IMAGE_SIDE:
        raise ValidationError(f"Choose a picture no larger than {MAX_IMAGE_SIDE} pixels a side.")

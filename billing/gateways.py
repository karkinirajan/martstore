"""eSewa ePay v2 and Khalti KPG-2.

Both work the same way for us: send the owner to the gateway, and when they come back ask the
gateway's server what happened. Nothing in the visitor's browser is ever taken as proof.

Docs: https://developer.esewa.com.np/pages/Epay and https://docs.khalti.com/khalti-epayment/
"""

import base64
import hashlib
import hmac
import json
import logging
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

log = logging.getLogger(__name__)
TIMEOUT = 15

ESEWA_FORM = {
    True: "https://epay.esewa.com.np/api/epay/main/v2/form",
    False: "https://rc-epay.esewa.com.np/api/epay/main/v2/form",
}
ESEWA_STATUS = {
    True: "https://epay.esewa.com.np/api/epay/transaction/status/",
    False: "https://rc.esewa.com.np/api/epay/transaction/status/",
}
KHALTI = {True: "https://khalti.com/api/v2/", False: "https://dev.khalti.com/api/v2/"}


class GatewayError(Exception):
    """The gateway could not be reached or gave an answer we cannot use. Try again later."""


@dataclass(frozen=True)
class Answer:
    """``paid`` is True, False, or None while the gateway has not decided."""

    paid: bool | None
    transaction_id: str = ""


def available():
    """The gateways whose keys are set."""
    found = []
    if settings.ESEWA_PRODUCT_CODE and settings.ESEWA_SECRET_KEY:
        found.append("esewa")
    if settings.KHALTI_SECRET_KEY:
        found.append("khalti")
    return found


def call(request):
    """Return the JSON object a gateway answers with. Khalti also uses 400 for real answers."""
    try:
        with urlopen(request, timeout=TIMEOUT) as reply:  # noqa: S310  (fixed https addresses)
            body = reply.read()
    except HTTPError as error:
        body = error.read()
        if error.code != 400:
            log.warning("Payment gateway answered %s", error.code)
            raise GatewayError(f"HTTP {error.code}") from error
    except (OSError, HTTPException) as error:
        raise GatewayError("The payment service could not be reached.") from error
    try:
        data = json.loads(body)
    except ValueError as error:
        raise GatewayError("The payment service gave an unreadable answer.") from error
    if not isinstance(data, dict):
        raise GatewayError("The payment service gave an unexpected answer.")
    return data


# eSewa


def esewa_signature(total_amount, reference, product_code, key):
    message = (
        f"total_amount={total_amount},transaction_uuid={reference},product_code={product_code}"
    )
    digest = hmac.new(key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def esewa_form(payment, success_url, failure_url):
    """The address and hidden fields of the form that takes the owner to eSewa."""
    amount, reference = str(payment.amount), str(payment.reference)
    return ESEWA_FORM[settings.PAYMENTS_LIVE], {
        "amount": amount,
        "tax_amount": "0",
        "total_amount": amount,
        "transaction_uuid": reference,
        "product_code": settings.ESEWA_PRODUCT_CODE,
        "product_service_charge": "0",
        "product_delivery_charge": "0",
        "success_url": success_url,
        "failure_url": failure_url,
        "signed_field_names": "total_amount,transaction_uuid,product_code",
        "signature": esewa_signature(
            amount, reference, settings.ESEWA_PRODUCT_CODE, settings.ESEWA_SECRET_KEY
        ),
    }


def _same_amount(value, expected):
    try:
        return Decimal(str(value).replace(",", "")) == expected
    except InvalidOperation:
        return False


def esewa_check(payment):
    query = urlencode(
        {
            "product_code": settings.ESEWA_PRODUCT_CODE,
            "total_amount": str(payment.amount),
            "transaction_uuid": str(payment.reference),
        }
    )
    data = call(Request(f"{ESEWA_STATUS[settings.PAYMENTS_LIVE]}?{query}"))
    status = data.get("status")
    if status == "COMPLETE":
        # eSewa's documentation shows both sets of names.
        reference = data.get("transaction_uuid") or data.get("pid")
        amount = data.get("total_amount") or data.get("totalAmount")
        if reference != str(payment.reference) or not _same_amount(amount, payment.amount):
            raise GatewayError("eSewa's answer does not match this payment.")
        return Answer(True, str(data.get("ref_id") or data.get("refId") or ""))
    if status in ("CANCELED", "NOT_FOUND", "FULL_REFUND", "PARTIAL_REFUND"):
        return Answer(False)
    return Answer(None)  # PENDING, AMBIGUOUS or something new: ask again later


# Khalti


def _khalti(path, data):
    return call(
        Request(
            KHALTI[settings.PAYMENTS_LIVE] + path,
            data=json.dumps(data).encode(),
            headers={
                "Authorization": f"Key {settings.KHALTI_SECRET_KEY}",
                "Content-Type": "application/json",
            },
        )
    )


def khalti_start(payment, return_url, website_url):
    """Return ``(Khalti's payment id, the address to send the owner to)``."""
    data = _khalti(
        "epayment/initiate/",
        {
            "return_url": return_url,
            "website_url": website_url,
            "amount": payment.amount * 100,  # in paisa
            "purchase_order_id": str(payment.reference),
            "purchase_order_name": f"MartSummit {payment.plan.name}",
        },
    )
    address = str(data.get("payment_url", ""))
    if not data.get("pidx") or not address.startswith("https://"):
        log.warning("Khalti refused to start a payment: %s", data.get("error_key"))
        raise GatewayError("Khalti could not start the payment.")
    return data["pidx"], address


def khalti_check(payment):
    if not payment.gateway_id:
        return Answer(False)  # it never got as far as Khalti
    data = _khalti("epayment/lookup/", {"pidx": payment.gateway_id})
    status = data.get("status")
    if status == "Completed":
        if data.get("total_amount") != payment.amount * 100:
            raise GatewayError("Khalti's answer does not match this payment.")
        return Answer(True, str(data.get("transaction_id") or ""))
    if status in ("Expired", "User canceled", "Refunded", "Partially Refunded"):
        return Answer(False)
    return Answer(None)  # Pending or Initiated


CHECKS = {"esewa": esewa_check, "khalti": khalti_check}


def check(payment):
    return CHECKS[payment.gateway](payment)

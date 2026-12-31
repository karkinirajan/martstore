import logging

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

log = logging.getLogger(__name__)


def send(subject, template, context, to, reply_to=None):
    """Send a text and HTML email. A mail failure is logged and never undoes the work done."""
    message = EmailMultiAlternatives(
        subject=" ".join(subject.split()),
        body=render_to_string(f"emails/{template}.txt", context),
        to=[to],
        reply_to=[reply_to] if reply_to else None,
    )
    message.attach_alternative(render_to_string(f"emails/{template}.html", context), "text/html")
    try:
        message.send()
    except OSError:  # covers SMTP errors, timeouts and refused connections
        log.exception("Could not send the %s email", template)
        return False
    return True

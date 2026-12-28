"""One shared, branded layout for every email MailForge itself sends.

This is only for MailForge's own account emails (invitations and similar).
It never touches customer mailboxes, Stalwart or mail delivery settings.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from urllib.parse import urljoin

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone


def public_origin() -> str:
    return (getattr(settings, "MAILFORGE_PUBLIC_WEB_ORIGIN", "") or "").rstrip("/")


def absolute_url(url: str, *, request=None) -> str:
    """Return an absolute https link, preferring the configured public origin."""
    if url.startswith(("https://", "http://")):
        return url
    origin = public_origin()
    if origin:
        return urljoin(origin + "/", url.lstrip("/"))
    if request is not None:
        return request.build_absolute_uri(url)
    raise ValueError("Set MAILFORGE_PUBLIC_WEB_ORIGIN to build links for emails.")


def brand_initials(name: str) -> str:
    letters = [ch for ch in name if ch.isupper()]
    if len(letters) >= 2:
        return "".join(letters[:2])
    return (name[:2] or "MF").upper()


def build_email_context(
    *,
    heading: str,
    paragraphs: Sequence[str] = (),
    button: tuple[str, str] | None = None,
    rows: Iterable[tuple[str, str]] = (),
    steps: Sequence[str] = (),
    code: str = "",
    code_note: str = "",
    note: str = "",
    reason: str = "",
    preheader: str = "",
    request=None,
) -> dict:
    brand = getattr(settings, "MAILFORGE_BRAND_NAME", "MailForge") or "MailForge"
    origin = public_origin()
    site_url = origin + "/" if origin else ""
    button_ctx = None
    if button:
        label, url = button
        button_ctx = {"label": label, "url": absolute_url(url, request=request)}
    clean_rows = [(label, value) for label, value in rows if value not in (None, "")]
    return {
        "brand_name": brand,
        "brand_initials": brand_initials(brand),
        "brand_color": getattr(settings, "MAILFORGE_BRAND_COLOR", "#3457d5"),
        "site_url": site_url,
        "support_email": getattr(settings, "MAILFORGE_SUPPORT_EMAIL", ""),
        "year": timezone.now().year,
        "heading": heading,
        "paragraphs": list(paragraphs),
        "button": button_ctx,
        "rows": clean_rows,
        "steps": list(steps),
        "code": code,
        "code_note": code_note,
        "note": note,
        "reason": reason,
        "preheader": preheader or (paragraphs[0] if paragraphs else heading),
    }


def render_branded_email(**kwargs) -> tuple[str, str]:
    """Return (text, html) bodies built from the same content."""
    context = build_email_context(**kwargs)
    html = render_to_string("emails/base.html", context)
    text = render_to_string("emails/base.txt", context)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip() + "\n", html


def send_branded_email(
    subject: str,
    to: Sequence[str],
    *,
    from_email: str | None = None,
    fail_silently: bool = False,
    **content,
) -> int:
    text, html = render_branded_email(**content)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text,
        from_email=from_email or settings.DEFAULT_FROM_EMAIL,
        to=list(to),
    )
    message.attach_alternative(html, "text/html")
    return message.send(fail_silently=fail_silently)

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone

from apps.tenants.models import Tenant, TenantInvitation, TenantMembership
from apps.tenants.services import send_tenant_invitation_email
from mailforge.emails import absolute_url, render_branded_email, send_branded_email

User = get_user_model()


def _html(message):
    assert message.alternatives, "email has no HTML part"
    body, mimetype = message.alternatives[0]
    assert mimetype == "text/html"
    return body


def test_shared_layout_sends_html_and_text(settings):
    settings.MAILFORGE_PUBLIC_WEB_ORIGIN = "https://portal.example.com"
    settings.MAILFORGE_SUPPORT_EMAIL = "help@example.com"
    send_branded_email(
        "Your code",
        ["a@example.com"],
        heading="Your sign-in code",
        paragraphs=["Use this code to sign in."],
        code="123 456",
        rows=[("Account", "a@example.com"), ("Empty", "")],
        steps=["Open the page", "Enter the code"],
        button=("Open MailForge", "/accounts/login/"),
        note="If you did not ask for this, ignore this email.",
    )
    message = mail.outbox[0]
    html = _html(message)
    assert message.subject == "Your code"
    assert "https://portal.example.com/accounts/login/" in html
    assert "https://portal.example.com/accounts/login/" in message.body
    assert "Account  a@example.com" in message.body
    assert "Empty" not in message.body and ">Empty<" not in html
    assert "1. Open the page" in message.body
    assert "help@example.com" in message.body and "mailto:help@example.com" in html
    assert 'name="color-scheme" content="light"' in html
    assert "localhost" not in html


def test_user_values_are_escaped_in_html_but_readable_in_text():
    text, html = render_branded_email(
        heading="Hello <b>Eve</b>",
        paragraphs=["<script>alert(1)</script> & co"],
        button=("Go", "https://portal.example.com/x"),
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script> & co" in text


def test_absolute_url_prefers_public_origin(settings, rf):
    settings.MAILFORGE_PUBLIC_WEB_ORIGIN = "https://portal.example.com/"
    request = rf.get("/", HTTP_HOST="localhost")
    assert absolute_url("/invitations/x/", request=request) == (
        "https://portal.example.com/invitations/x/"
    )
    settings.MAILFORGE_PUBLIC_WEB_ORIGIN = ""
    assert absolute_url("/invitations/x/", request=request) == "http://localhost/invitations/x/"


@pytest.mark.django_db
def test_invitation_email_is_branded_and_escaped():
    owner = User.objects.create_user(
        username="owner", email="owner@example.com", first_name="Ann <i>", last_name="Lee"
    )
    tenant = Tenant.objects.create(name="Acme & <Co>", slug="acme")
    TenantMembership.objects.create(tenant=tenant, user=owner, role=TenantMembership.Role.OWNER)
    invitation = TenantInvitation.objects.create(
        tenant=tenant,
        email="new@example.com",
        role=TenantMembership.Role.VIEWER,
        token_hash="x" * 64,
        invited_by=owner,
        expires_at=timezone.now() + timedelta(hours=72),
    )
    send_tenant_invitation_email(
        invitation, accept_url="https://portal.example.com/invitations/tok/"
    )
    message = mail.outbox[0]
    html = _html(message)
    assert message.to == ["new@example.com"]
    assert message.subject == "You're invited to join Acme & <Co> on MailForge"
    assert "https://portal.example.com/invitations/tok/" in message.body
    assert 'href="https://portal.example.com/invitations/tok/"' in html
    assert "Acme &amp; &lt;Co&gt;" in html and "<Co>" not in html
    assert "Ann &lt;i&gt; Lee" in html
    assert "x" * 64 not in message.body

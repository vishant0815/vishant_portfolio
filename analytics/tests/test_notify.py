"""Tests for the optional contact email alert (Amazon SES), with SES replaced by fakes."""

import asyncio
import sys
import types

import pytest

from app import notify
from app.config import get_settings
from app.models import ContactMessage
from app.routers import contact

from .test_api import VALID_MESSAGE, rows


@pytest.fixture()
def email_on(monkeypatch):
    monkeypatch.setenv("ANALYTICS_CONTACT_NOTIFY_EMAIL", "me@example.com")
    monkeypatch.setenv("ANALYTICS_SES_FROM_EMAIL", "site@example.com")
    monkeypatch.setenv("ANALYTICS_AWS_REGION", "eu-west-2")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def fake_boto3(monkeypatch):
    """Stands in for boto3 and records every SES call."""
    calls = []

    class FakeSes:
        def send_email(self, **kwargs):
            calls.append(kwargs)

    module = types.ModuleType("boto3")
    module.client = lambda service, region_name: calls.append({"service": service, "region": region_name}) or FakeSes()
    monkeypatch.setitem(sys.modules, "boto3", module)
    return calls


def send(name="Recruiter", email="recruiter@example.com", message="Hello, are you free for a chat?"):
    return asyncio.run(notify.notify_new_message(name, email, message))


def test_email_is_off_until_both_addresses_are_set(monkeypatch):
    monkeypatch.setenv("ANALYTICS_CONTACT_NOTIFY_EMAIL", "me@example.com")
    monkeypatch.setenv("ANALYTICS_SES_FROM_EMAIL", "")
    get_settings.cache_clear()
    monkeypatch.setattr(notify, "_send_with_ses", lambda *a: pytest.fail("SES must not be called"))

    try:
        assert send() is False
    finally:
        get_settings.cache_clear()


def test_the_ses_request_goes_to_me_and_replies_go_to_the_visitor(email_on, fake_boto3):
    assert send(name="Ada", email="ada@example.org", message="Can we talk about a role?") is True

    client_call, email = fake_boto3
    assert client_call == {"service": "ses", "region": "eu-west-2"}
    assert email["Source"] == "site@example.com"
    assert email["Destination"] == {"ToAddresses": ["me@example.com"]}
    assert email["ReplyToAddresses"] == ["ada@example.org"]
    assert email["Message"]["Subject"]["Data"] == "Portfolio message from Ada"
    assert email["Message"]["Body"]["Text"]["Data"] == "From: Ada <ada@example.org>\n\nCan we talk about a role?"


def test_an_ses_failure_is_logged_and_never_raised(email_on, monkeypatch, caplog):
    def broken(*_):
        raise RuntimeError("SES is down")

    monkeypatch.setattr(notify, "_send_with_ses", broken)

    assert send() is False
    assert "Could not send contact notification email" in caplog.text


def test_the_saved_message_records_when_the_alert_was_sent(client, monkeypatch):
    sent = []

    async def fake_notify(name, email, message):
        sent.append((name, email, message))
        return True

    monkeypatch.setattr(contact, "notify_new_message", fake_notify)

    assert client.post("/api/v1/contact", json=VALID_MESSAGE).status_code == 202
    assert sent == [("Recruiter", "recruiter@example.com", "Hello, are you free for a chat?")]
    assert rows(ContactMessage)[0].email_sent is True


def test_a_failed_alert_still_keeps_the_message(client, monkeypatch):
    async def failed_notify(*_):
        return False

    monkeypatch.setattr(contact, "notify_new_message", failed_notify)

    assert client.post("/api/v1/contact", json=VALID_MESSAGE).status_code == 202
    saved = rows(ContactMessage)
    assert len(saved) == 1
    assert saved[0].email_sent is False


def test_honeypot_submissions_never_trigger_an_alert(client, monkeypatch):
    async def must_not_run(*_):
        pytest.fail("bots must not trigger an alert")

    monkeypatch.setattr(contact, "notify_new_message", must_not_run)

    response = client.post("/api/v1/contact", json={**VALID_MESSAGE, "website": "http://spam.example"})
    assert response.status_code == 202
    assert rows(ContactMessage) == []

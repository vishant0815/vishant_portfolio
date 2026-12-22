"""Edge cases of the request schemas and settings, checked directly rather than through HTTP."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.schemas import ContactIn, PageViewIn

CONTACT = {"name": "Priya", "email": "priya@example.com", "message": "Hello, I'd like to talk about a role."}


def contact(**changes) -> ContactIn:
    return ContactIn(**(CONTACT | changes))


def failed_fields(error: pytest.ExceptionInfo) -> set[str]:
    return {".".join(str(part) for part in e["loc"]) for e in error.value.errors()}


class TestContactIn:
    def test_name_and_message_are_trimmed(self):
        message = contact(name="  Priya  ", message="\n  Hello, I'd like to talk.  \n")
        assert (message.name, message.message) == ("Priya", "Hello, I'd like to talk.")

    def test_a_whitespace_only_message_is_blank_even_when_long_enough(self):
        with pytest.raises(ValidationError) as error:
            contact(message=" " * 20)
        assert failed_fields(error) == {"message"}
        assert "can't be blank" in str(error.value)

    @pytest.mark.parametrize(
        ("field", "value"),
        [("name", "x" * 101), ("message", "x" * 5001), ("message", "too short"), ("website", "x" * 201)],
    )
    def test_length_limits(self, field, value):
        with pytest.raises(ValidationError) as error:
            contact(**{field: value})
        assert failed_fields(error) == {field}

    def test_the_longest_allowed_values_pass(self):
        message = contact(name="x" * 100, message="x" * 5000, website="x" * 200)
        assert len(message.message) == 5000

    @pytest.mark.parametrize("email", ["not-an-email", "priya@", "@example.com", "priya example@example.com"])
    def test_malformed_emails_are_rejected(self, email):
        with pytest.raises(ValidationError) as error:
            contact(email=email)
        assert failed_fields(error) == {"email"}

    def test_the_honeypot_is_empty_by_default(self):
        assert contact().website == ""


class TestPageViewIn:
    @pytest.mark.parametrize("path", ["/", "/projects", "/projects/shopverse?tab=stack#demo"])
    def test_site_paths_are_accepted(self, path):
        assert PageViewIn(path=path).path == path

    @pytest.mark.parametrize("path", ["", "projects", "https://evil.example/", "/two words", "/tab\there", "/" + "x" * 300])
    def test_anything_that_isnt_a_site_path_is_rejected(self, path):
        with pytest.raises(ValidationError) as error:
            PageViewIn(path=path)
        assert failed_fields(error) == {"path"}

    def test_the_referrer_is_optional_but_capped(self):
        assert PageViewIn(path="/").referrer == ""
        with pytest.raises(ValidationError):
            PageViewIn(path="/", referrer="https://example.com/" + "x" * 2000)


class TestSettings:
    @pytest.fixture(autouse=True)
    def clean_env(self, monkeypatch):
        for name in ("ANALYTICS_SECRET_KEY", "ANALYTICS_CORS_ALLOWED_ORIGINS", "ANALYTICS_TRUST_PROXY_HEADERS",
                     "ANALYTICS_CONTACT_NOTIFY_EMAIL", "ANALYTICS_SES_FROM_EMAIL"):
            monkeypatch.delenv(name, raising=False)

    def test_the_service_refuses_to_start_without_a_strong_secret(self, monkeypatch):
        with pytest.raises(ValidationError):
            Settings()
        monkeypatch.setenv("ANALYTICS_SECRET_KEY", "too-short")
        with pytest.raises(ValidationError):
            Settings()

    def test_safe_defaults(self, monkeypatch):
        monkeypatch.setenv("ANALYTICS_SECRET_KEY", "a" * 16)
        settings = Settings()
        assert settings.cors_allowed_origins == ["http://localhost:3000"]
        assert settings.trust_proxy_headers is False
        assert settings.email_enabled is False

    def test_blank_entries_in_the_origin_list_are_dropped(self, monkeypatch):
        monkeypatch.setenv("ANALYTICS_SECRET_KEY", "a" * 16)
        monkeypatch.setenv("ANALYTICS_CORS_ALLOWED_ORIGINS", " https://vishant.dev, ,https://www.vishant.dev,")
        assert Settings().cors_allowed_origins == ["https://vishant.dev", "https://www.vishant.dev"]

    @pytest.mark.parametrize(
        ("notify", "sender", "enabled"),
        [("me@example.com", "", False), ("", "site@example.com", False), ("me@example.com", "site@example.com", True)],
    )
    def test_email_alerts_need_both_addresses(self, monkeypatch, notify, sender, enabled):
        monkeypatch.setenv("ANALYTICS_SECRET_KEY", "a" * 16)
        monkeypatch.setenv("ANALYTICS_CONTACT_NOTIFY_EMAIL", notify)
        monkeypatch.setenv("ANALYTICS_SES_FROM_EMAIL", sender)
        assert Settings().email_enabled is enabled

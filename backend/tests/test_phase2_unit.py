"""Unit tests for Phase 2 telephony, TwiML, signature security, rules, and status transitions.

These tests run completely offline without PostgreSQL or Twilio credentials.
They do NOT constitute live Twilio integration verification.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError
from starlette.requests import Request
from twilio.request_validator import RequestValidator

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.integrations.telephony.exceptions import (
    AmbiguousProviderOutcomeError,
    PermanentProviderError,
    RetryableProviderError,
)
from app.integrations.telephony.factory import build_telephony_provider
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.integrations.telephony.schemas import OutboundCallRequest, OutboundSmsRequest
from app.models.enums import CallStatus, MessageDeliveryStatus
from app.models.lead import Lead
from app.services.consent_service import (
    OutreachBlockedError,
    authorize_outreach,
    is_opt_out_message,
)
from app.services.idempotency_service import compute_request_hash
from app.services.ivr_service import IVR_GREETING_PROMPT, IVR_NO_INPUT_MESSAGE
from app.services.rule_engine import ENGINE_ID, generate_rule_based_reply
from app.services.status_normalization import (
    build_status_event_fingerprint,
    can_transition_call_status,
    can_transition_message_status,
    normalize_call_status,
    normalize_message_status,
)
from app.services.webhook_security import (
    enforce_webhook_signature,
    resolve_webhook_url,
    validate_twilio_signature,
)
from app.workers.outbox_worker import compute_backoff_seconds


def _make_request(
    *,
    scheme: str = "http",
    host: str = "internal:8000",
    path: str = "/api/v1/webhooks/twilio/sms/inbound",
    query: str = "",
    headers: dict[str, str] | None = None,
) -> Request:
    raw_headers = [(b"host", host.encode("latin-1"))]
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    scope = {
        "type": "http",
        "method": "POST",
        "scheme": scheme,
        "path": path,
        "query_string": query.encode("latin-1"),
        "headers": raw_headers,
    }
    return Request(scope)


# --- Configuration & Live/Demo isolation ---


def test_conflicting_demo_and_twilio_config_rejected() -> None:
    with pytest.raises(ValidationError, match="Conflicting configuration"):
        Settings(_env_file=None, demo_mode=True, telephony_provider="twilio")


def test_conflicting_demo_and_live_outreach_rejected() -> None:
    with pytest.raises(ValidationError, match="LIVE_OUTREACH_ENABLED"):
        Settings(_env_file=None, demo_mode=True, live_outreach_enabled=True)


def test_live_twilio_requires_https_webhook_and_credentials() -> None:
    with pytest.raises(ValidationError, match="TWILIO_ACCOUNT_SID"):
        Settings(_env_file=None, demo_mode=False, telephony_provider="twilio")

    with pytest.raises(ValidationError, match="WEBHOOK_SIGNATURE_VALIDATION"):
        Settings(
            _env_file=None,
            demo_mode=False,
            telephony_provider="twilio",
            webhook_signature_validation=False,
            twilio_account_sid="AC" + "0" * 32,
            twilio_auth_token="test-auth-token",
            twilio_phone_number="+15005550006",
            public_webhook_base_url="https://hooks.example.com",
        )


def test_provider_factory_returns_mock_in_demo_mode() -> None:
    settings = Settings(_env_file=None, demo_mode=True, telephony_provider="mock")
    provider = build_telephony_provider(settings)
    assert isinstance(provider, MockTelephonyProvider)
    assert provider.is_simulated is True


# --- TwiML generation ---


def test_ivr_greeting_twiml_is_valid_xml_with_gather() -> None:
    provider = MockTelephonyProvider()
    xml_text = provider.build_ivr_greeting_xml(
        action_url="https://hooks.example.com/api/v1/webhooks/twilio/voice/menu",
        prompt_text=IVR_GREETING_PROMPT,
        no_input_message=IVR_NO_INPUT_MESSAGE,
        attempt=1,
    )
    root = ET.fromstring(xml_text)
    assert root.tag == "Response"
    gather = root.find("Gather")
    assert gather is not None
    assert gather.attrib["numDigits"] == "1"
    assert "attempt=1" in gather.attrib["action"]
    assert root.find("Hangup") is not None


def test_empty_sms_ack_twiml_is_valid_xml() -> None:
    provider = MockTelephonyProvider()
    xml_text = provider.build_empty_sms_ack_xml()
    root = ET.fromstring(xml_text)
    assert root.tag == "Response"
    assert len(list(root)) == 0


# --- Mock provider simulated failures ---


def test_mock_provider_simulated_error_taxonomy() -> None:
    provider = MockTelephonyProvider()
    sms_req = OutboundSmsRequest(to_number="+14155550101", body="hello")
    call_req = OutboundCallRequest(
        to_number="+14155550101",
        from_number="+15005550006",
        callback_url="http://localhost/voice",
        status_callback_url="http://localhost/status",
        internal_call_id="call-1",
        purpose="demo",
    )

    res = provider.send_sms(sms_req)
    assert res.is_simulated is True
    assert res.provider_message_id.startswith("MOCKSM")

    provider.set_failure_mode("permanent")
    with pytest.raises(PermanentProviderError):
        provider.send_sms(sms_req)

    provider.set_failure_mode("retryable")
    with pytest.raises(RetryableProviderError):
        provider.initiate_call(call_req)

    provider.set_failure_mode("ambiguous")
    with pytest.raises(AmbiguousProviderOutcomeError):
        provider.send_sms(sms_req)


# --- Webhook signature validation & proxy header safety ---


def test_twilio_signature_validation_accepts_valid_and_rejects_invalid() -> None:
    auth_token = "unit-test-twilio-auth-token"
    url = "https://hooks.example.com/api/v1/webhooks/twilio/sms/inbound"
    params = {"MessageSid": "SM123", "From": "+14155550101", "Body": "auto"}
    sig = RequestValidator(auth_token).compute_signature(url, params)

    assert validate_twilio_signature(url=url, params=params, signature=sig, auth_token=auth_token)
    assert not validate_twilio_signature(
        url=url, params=params, signature="bad-sig", auth_token=auth_token
    )
    assert not validate_twilio_signature(
        url=url, params=params, signature=None, auth_token=auth_token
    )
    assert not validate_twilio_signature(
        url="https://wrong.example.com/api/v1/webhooks/twilio/sms/inbound",
        params=params,
        signature=sig,
        auth_token=auth_token,
    )


def test_untrusted_forwarded_headers_are_ignored() -> None:
    settings = Settings(_env_file=None, trusted_proxy_headers=False, public_webhook_base_url=None)
    req = _make_request(
        scheme="http",
        host="internal:8000",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "evil.example.com"},
    )
    assert resolve_webhook_url(req, settings) == (
        "http://internal:8000/api/v1/webhooks/twilio/sms/inbound"
    )

    trusted = Settings(_env_file=None, trusted_proxy_headers=True, public_webhook_base_url=None)
    assert resolve_webhook_url(req, trusted) == (
        "https://evil.example.com/api/v1/webhooks/twilio/sms/inbound"
    )


def test_enforce_webhook_signature_rejects_missing_and_invalid() -> None:
    token = "unit-test-auth-token-123"
    settings = Settings(
        _env_file=None,
        demo_mode=False,
        telephony_provider="twilio",
        webhook_signature_validation=True,
        twilio_account_sid="AC" + "1" * 32,
        twilio_auth_token=token,
        twilio_phone_number="+15005550006",
        public_webhook_base_url="https://hooks.example.com",
    )
    params = {"MessageSid": "SM999", "From": "+14155550101", "Body": "Hi"}
    req_missing = _make_request()
    with pytest.raises(AuthenticationError, match="Missing"):
        enforce_webhook_signature(request=req_missing, form_params=params, settings=settings)

    req_bad = _make_request(headers={"X-Twilio-Signature": "invalid"})
    with pytest.raises(AuthenticationError, match="Invalid"):
        enforce_webhook_signature(request=req_bad, form_params=params, settings=settings)

    full_url = "https://hooks.example.com/api/v1/webhooks/twilio/sms/inbound"
    valid_sig = RequestValidator(token).compute_signature(full_url, params)
    req_ok = _make_request(headers={"X-Twilio-Signature": valid_sig})
    assert enforce_webhook_signature(request=req_ok, form_params=params, settings=settings) is True


# --- Consent, opt-out & allowlist ---


def test_opt_out_keywords_detected() -> None:
    assert is_opt_out_message("STOP")
    assert is_opt_out_message("  stop! ")
    assert is_opt_out_message("unsubscribe")
    assert not is_opt_out_message("Please don't stop my auto quote")


def test_authorize_outreach_enforces_consent_opt_out_and_allowlist() -> None:
    live_settings = Settings(
        _env_file=None,
        demo_mode=False,
        telephony_provider="twilio",
        twilio_account_sid="AC" + "2" * 32,
        twilio_auth_token="test-token",
        twilio_phone_number="+15005550006",
        public_webhook_base_url="https://hooks.example.com",
        live_outreach_enabled=True,
        authorized_test_numbers="+14155550101",
    )

    no_consent = Lead(phone_number="+14155550101", outreach_consent=False, opted_out=False)
    with pytest.raises(OutreachBlockedError, match="consent"):
        authorize_outreach(lead=no_consent, settings=live_settings, channel="sms")

    opted_out = Lead(phone_number="+14155550101", outreach_consent=True, opted_out=True)
    with pytest.raises(OutreachBlockedError, match="opted out"):
        authorize_outreach(lead=opted_out, settings=live_settings, channel="sms")

    unauthorized = Lead(phone_number="+14155550199", outreach_consent=True, opted_out=False)
    with pytest.raises(OutreachBlockedError, match="AUTHORIZED_TEST_NUMBERS"):
        authorize_outreach(lead=unauthorized, settings=live_settings, channel="voice")

    allowed = Lead(phone_number="+14155550101", outreach_consent=True, opted_out=False)
    authorize_outreach(lead=allowed, settings=live_settings, channel="sms")


# --- Rule-based SMS engine ---


def test_rule_based_engine_labels_and_matches_intents() -> None:
    auto = generate_rule_based_reply("I need car insurance.")
    assert auto.engine == ENGINE_ID
    assert "auto insurance" in auto.reply_text.lower()
    assert auto.intent == "auto_insurance"

    stop = generate_rule_based_reply("STOP")
    assert stop.intent == "opt_out"
    assert stop.suppress_reply is True


# --- Status normalization, monotonicity, and fingerprinting ---


def test_call_and_message_status_monotonicity() -> None:
    assert normalize_call_status("in-progress") == CallStatus.IN_PROGRESS
    assert normalize_message_status("undelivered") == MessageDeliveryStatus.UNDELIVERED
    assert normalize_call_status("weird-unknown") == CallStatus.DELIVERY_UNKNOWN

    assert can_transition_call_status(CallStatus.QUEUED, CallStatus.RINGING)[0] is True
    assert can_transition_call_status(CallStatus.COMPLETED, CallStatus.RINGING) == (
        False,
        "terminal_state_immutable",
    )
    assert can_transition_call_status(CallStatus.IN_PROGRESS, CallStatus.QUEUED) == (
        False,
        "out_of_order_regression",
    )
    assert can_transition_message_status(
        MessageDeliveryStatus.DELIVERED,
        MessageDeliveryStatus.SENT,
    ) == (False, "terminal_state_immutable")


def test_status_event_fingerprint_distinguishes_distinct_transitions() -> None:
    fp_ringing = build_status_event_fingerprint(
        provider="twilio",
        entity_type="call",
        provider_entity_id="CA123",
        raw_status="ringing",
    )
    fp_completed = build_status_event_fingerprint(
        provider="twilio",
        entity_type="call",
        provider_entity_id="CA123",
        raw_status="completed",
        duration_seconds=90,
    )
    assert fp_ringing != fp_completed


def test_backoff_is_bounded_and_request_hash_is_canonical() -> None:
    assert compute_backoff_seconds(1, base_seconds=2.0) == 2.0
    assert compute_backoff_seconds(3, base_seconds=2.0) == 8.0
    assert compute_backoff_seconds(20, base_seconds=2.0) == 300.0
    assert compute_request_hash({"a": 1, "b": 2}) == compute_request_hash({"b": 2, "a": 1})

"""AX-R3-001: provider failures keep their exact code and reach the server log."""
import logging

from algoxray.v4_api import provider_failure
from algoxray.v4_provider import ProviderError


def test_provider_failure_logs_and_keeps_the_code(caplog):
    with caplog.at_level(logging.WARNING, logger="algoxray.provider"):
        exc = provider_failure(ProviderError("gemini_timeout_or_network"))
    assert exc.status_code == 422 and exc.detail == "gemini_timeout_or_network"
    assert "gemini_timeout_or_network" in caplog.text


def test_consent_failure_stays_403():
    assert provider_failure(ProviderError("cloud_consent_required"), 403).status_code == 403

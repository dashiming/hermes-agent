"""A context-window PIN yields to the window the SERVER reports (endpoint /models, probes,
persistent cache, live provider catalogs) with one advisory warning, unless
``model.context_length_force: true`` keeps the pin. Static catalogs (models.dev, OpenRouter
metadata, DEFAULT_CONTEXT_LENGTHS, the 256K fallback) never override a pin."""
import logging
from unittest.mock import MagicMock, patch

import pytest

import agent.model_metadata as mm
from agent.model_metadata import get_model_context_length

BASE = "http://127.0.0.1:9/v1"
PIN = 262_144
SERVER = 1_048_576


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    """No config (force off), no persistent cache, no disk writes; fresh dedupe set per test."""
    monkeypatch.setattr(mm, "_PIN_OVERRIDE_WARNED", set())
    monkeypatch.setattr(mm, "get_cached_context_length", lambda *a, **k: None)
    monkeypatch.setattr(mm, "save_context_length", lambda *a, **k: None)
    monkeypatch.setattr(mm, "_get_context_cache_path", lambda: tmp_path / "context_length_cache.yaml")


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records
            if r.name == "agent.model_metadata" and r.levelno >= logging.WARNING]


def test_stale_pin_yields_to_the_server_reported_window_with_one_warning(monkeypatch, caplog):
    monkeypatch.setattr(mm, "_resolve_custom_endpoint_context_length",
                        lambda model, base_url, api_key, provider, **kw: SERVER)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        ctx = get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN)
        assert ctx == SERVER
        # Second resolution in the same process: the advisory is deduped, the value stays.
        ctx = get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN)
    assert ctx == SERVER
    warnings = _warnings(caplog)
    assert len(warnings) == 1
    assert f"{PIN:,}" in warnings[0] and f"{SERVER:,}" in warnings[0]
    assert "model.context_length_force" in warnings[0]


def test_force_keeps_the_pin_silently(monkeypatch, caplog):
    monkeypatch.setattr(mm, "_context_length_force", lambda config=None: True)
    monkeypatch.setattr(mm, "_resolve_custom_endpoint_context_length",
                        lambda model, base_url, api_key, provider, **kw: SERVER)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        assert get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN) == PIN
    assert _warnings(caplog) == []


def test_pin_equal_to_the_server_window_never_warns(monkeypatch, caplog):
    monkeypatch.setattr(mm, "_resolve_custom_endpoint_context_length",
                        lambda model, base_url, api_key, provider, **kw: PIN)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        assert get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN) == PIN
    assert _warnings(caplog) == []


def test_unreachable_endpoint_keeps_the_pin(monkeypatch, caplog):
    """A probe that cannot reach the server reports nothing; the pin stands, no exception."""
    def _unreachable(model, base_url, api_key, provider, **kw):
        raise OSError("connection refused")
    monkeypatch.setattr(mm, "_resolve_custom_endpoint_context_length", _unreachable)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        assert get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN) == PIN
    assert _warnings(caplog) == []


def test_static_catalog_value_never_overrides_the_pin(monkeypatch, caplog):
    """The server silent: a DEFAULT_CONTEXT_LENGTHS name match and the 256K fallback are table
    guesses, never a pin override. The pin also silences the pin-free chain's fallback warning."""
    monkeypatch.setattr(mm, "validate_cached_context_length", lambda model, base_url, cached, **k: cached)
    # The real resolver answers None when the endpoint's /models knows nothing about the model.
    monkeypatch.setattr(mm, "_resolve_custom_endpoint_context_length",
                        lambda model, base_url, api_key, provider, **kw: None)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        # Unknown model: no endpoint answer, no catalog hit — the pin-free chain would warn and
        # default; the pin suppresses both.
        assert get_model_context_length("mystery-model", base_url=BASE, config_context_length=PIN) == PIN
        # DEFAULT_CONTEXT_LENGTHS name match ("claude*" → 1M): a table guess for the route, marked
        # unconfirmed by the real chain — it never overrides the pin.
        assert get_model_context_length("claude-sonnet-4.6", base_url=BASE, config_context_length=PIN) == PIN
    assert _warnings(caplog) == []


def test_endpoint_cached_window_also_overrides_the_pin(monkeypatch, caplog):
    """The persistent cache is a server-reported source: a value learned on THIS endpoint wins."""
    monkeypatch.setattr(mm, "get_cached_context_length", lambda *a, **k: SERVER)
    monkeypatch.setattr(mm, "validate_cached_context_length", lambda model, base_url, cached, **k: cached)
    with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
        assert get_model_context_length("stale-model", base_url=BASE, config_context_length=PIN) == SERVER
    assert len(_warnings(caplog)) == 1


def test_custom_provider_per_model_pin_is_overridden(monkeypatch, caplog):
    """The custom_providers per-model pin path (step 0c) is a pin like any other."""
    fake_cp = MagicMock(return_value=PIN)
    with patch("hermes_cli.config.get_custom_provider_context_length", fake_cp), \
         patch("agent.model_metadata._resolve_custom_endpoint_context_length",
               lambda model, base_url, api_key, provider, **kw: SERVER):
        with caplog.at_level(logging.WARNING, logger="agent.model_metadata"):
            assert get_model_context_length("cp-model", base_url=BASE) == SERVER
    assert fake_cp.called
    assert len(_warnings(caplog)) == 1


def test_gateway_labels_an_overridden_pin_as_detected(monkeypatch):
    from gateway import run as gateway_run
    monkeypatch.setattr(gateway_run, "_resolve_gateway_model", lambda config=None: "stale-model")
    monkeypatch.setattr(gateway_run, "_resolve_runtime_agent_kwargs", lambda target=None: {})
    monkeypatch.setattr(gateway_run, "_load_gateway_config",
                        lambda config_path=None: {"model": {"context_length": PIN}})
    monkeypatch.setattr("hermes_cli.config.get_compatible_custom_providers", lambda data: [])
    monkeypatch.setattr("agent.compaction.context_accounting.is_fallback_context_length",
                        lambda *a, **k: False)
    monkeypatch.setattr("agent.model_metadata.get_model_context_length",
                        lambda *a, **k: SERVER)  # the pin was overridden by the server window
    context = gateway_run._resolve_gateway_model_context()
    assert (context.context_length, context.context_source) == (SERVER, "detected")


def test_gateway_labels_an_applied_pin_as_config(monkeypatch):
    from gateway import run as gateway_run
    monkeypatch.setattr(gateway_run, "_resolve_gateway_model", lambda config=None: "stale-model")
    monkeypatch.setattr(gateway_run, "_resolve_runtime_agent_kwargs", lambda target=None: {})
    monkeypatch.setattr(gateway_run, "_load_gateway_config",
                        lambda config_path=None: {"model": {"context_length": PIN}})
    monkeypatch.setattr("hermes_cli.config.get_compatible_custom_providers", lambda data: [])
    monkeypatch.setattr("agent.model_metadata.get_model_context_length",
                        lambda *a, **k: PIN)  # the pin applied
    context = gateway_run._resolve_gateway_model_context()
    assert (context.context_length, context.context_source) == (PIN, "config")
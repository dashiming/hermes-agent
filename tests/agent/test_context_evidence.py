"""Tests for agent.context_evidence — RFC #174427 PR-A discovery layer."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

from agent.context_evidence import (
    EMISSION_BUFFER_LIMIT,
    EXPLICIT_OVERFLOW,
    IMPLIED_OVERFLOW,
    REJECTED_OTHER,
    SILENT_CLIP,
    STATUS_CANDIDATE,
    STATUS_CONFIRMED,
    STATUS_REJECTED,
    SUCCESS,
    ContextEvidence,
    classify_provider_error,
    classify_usage,
    emit_context_evidence,
    emit_error_evidence,
)
from agent.error_classifier import FailoverReason, classify_api_error

FIXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "context_evidence")


# ── Helper: mock API errors (mirrors tests/agent/test_error_classifier.py) ──

class MockAPIError(Exception):
    def __init__(self, message, status_code=None, body=None, headers=None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body or {}
        self.response = SimpleNamespace(headers=headers or {})


def _load_fixtures():
    items = []
    for root, _dirs, files in os.walk(FIXTURE_DIR):
        for name in sorted(files):
            if name.endswith(".json"):
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as fh:
                    items.append((os.path.relpath(path, FIXTURE_DIR), json.load(fh)))
    return sorted(items)


FIXTURES = _load_fixtures()


def _nested_code(body):
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict) and isinstance(err.get("code"), str):
        return err["code"]
    if isinstance(body, dict) and isinstance(body.get("code"), str):
        return body["code"]
    return None


# ── Registry / classification ────────────────────────────────────────────────

@pytest.mark.parametrize("rel,fixture", FIXTURES, ids=[item[0] for item in FIXTURES])
def test_provider_error_fixture_classification(rel, fixture):
    body = fixture["body"]
    ev = classify_provider_error(
        json.dumps(body, ensure_ascii=False),
        status_code=fixture.get("status"),
        error_code=_nested_code(body),
        requested_tokens=fixture.get("requested_tokens"),
    )
    exp = fixture["expected"]
    assert ev.evidence_type == exp["evidence_type"], f"{rel}: {ev.to_dict()}"
    assert ev.verdict == exp["verdict"], f"{rel}: {ev.to_dict()}"
    assert ev.limit == exp["limit"], f"{rel}: {ev.to_dict()}"
    if exp["evidence_type"] == REJECTED_OTHER:
        assert ev.status == STATUS_REJECTED
    else:
        assert ev.status in (STATUS_CONFIRMED, STATUS_CANDIDATE)


def test_fixture_corpus_covers_required_providers():
    names = {rel.split(os.sep)[0] for rel, _ in FIXTURES}
    for required in ("sglang", "vllm", "ollama", "llama_cpp", "minimax"):
        assert required in names


def test_minimax_excess_only_is_implied_bound():
    ev = classify_provider_error(
        "context window exceeds limit (12345)", status_code=400, requested_tokens=450_000,
    )
    assert ev.evidence_type == IMPLIED_OVERFLOW
    assert ev.overflow_tokens == 12345
    assert ev.limit == 437_655


def test_implied_overflow_without_request_size_has_no_bound():
    ev = classify_provider_error("the input length exceeds the context length", status_code=400)
    assert ev.evidence_type == IMPLIED_OVERFLOW
    assert ev.limit is None


def test_quoted_limit_outside_sanity_window_is_not_explicit():
    # 1000 < SANITY_MIN(1024): cannot be an explicit limit -> implied from the measured prompt
    ev = classify_provider_error(
        "Input length (50000 tokens) exceeds the maximum allowed length (1000 tokens).",
        status_code=400, requested_tokens=50_000,
    )
    assert ev.evidence_type == IMPLIED_OVERFLOW
    assert ev.limit == 50_000

    # 20,000,000 > SANITY_MAX(10,000,000): not trusted; no usable bound
    ev2 = classify_provider_error(
        "Input length (20000000 tokens) exceeds the maximum allowed length (20000000 tokens).",
        status_code=400, requested_tokens=None,
    )
    assert ev2.evidence_type == IMPLIED_OVERFLOW
    assert ev2.limit is None


@pytest.mark.parametrize("message,status,verdict", [
    ("max_tokens is too large: 65536. This model supports at most 32768 completion tokens.", 400, "output_cap"),
    ("Rate limit reached for model in organization: tokens per minute (TPM): Limit 200000", 429, "rate_limit"),
    ("PrefillDoesNotFit: prefill would require 120000 tokens, memory ceiling is 65536", 400, "memory_ceiling"),
    ("KV cache capacity temporarily limited to 180000 tokens (concurrency admission)", 429, "admission"),
    ("Incorrect API key provided", 400, "auth"),
    ("messages: at least one message is required", 400, "format_error"),
    ("Bad Request: upstream request failed", 400, "unknown"),
])
def test_negative_patterns_never_yield_a_limit(message, status, verdict):
    ev = classify_provider_error(message, status_code=status, requested_tokens=100_000)
    assert ev.evidence_type == REJECTED_OTHER
    assert ev.verdict == verdict
    assert ev.limit is None
    assert ev.status == STATUS_REJECTED
    assert not ev.is_overflow


def test_structured_error_code_names_overflow_even_under_generic_wording():
    ev = classify_provider_error(
        "Bad Request: invalid request body", status_code=400, error_code="context_length_exceeded",
        requested_tokens=140_000,
    )
    assert ev.evidence_type == IMPLIED_OVERFLOW
    assert ev.limit == 140_000
    assert ev.verdict == "context_overflow"


# ── Usage-based evidence ─────────────────────────────────────────────────────

def test_usage_success_is_a_verified_lower_bound():
    ev = classify_usage(199_500, requested_tokens=200_000)
    assert ev is not None
    assert ev.evidence_type == SUCCESS
    assert ev.status == STATUS_CONFIRMED
    assert ev.measured_tokens == 199_500


def test_usage_mismatch_is_only_a_candidate():
    ev = classify_usage(100_000, requested_tokens=200_000)
    assert ev is not None
    assert ev.evidence_type == SILENT_CLIP
    assert ev.status == STATUS_CANDIDATE
    assert ev.verdict == "silent_clip_suspected"


def test_usage_calibration_absorbs_systematic_offset():
    calibration = {"estimate_ratio": 0.9, "tolerance_ratio": 0.05}
    # consistent 0.9x accounting offset: within calibrated expectation, not a clip
    ok = classify_usage(90_000, requested_tokens=100_000, calibration=calibration)
    assert ok.evidence_type == SUCCESS
    # a real clip below the calibrated expectation still reads as a candidate
    clipped = classify_usage(60_000, requested_tokens=100_000, calibration=calibration)
    assert clipped.evidence_type == SILENT_CLIP


def test_usage_without_measurements_returns_none():
    assert classify_usage(None, requested_tokens=1000) is None
    assert classify_usage(1000, requested_tokens=0) is None


# ── Emitter ──────────────────────────────────────────────────────────────────

def test_emitter_is_bounded_and_safe():
    agent = SimpleNamespace()
    for i in range(EMISSION_BUFFER_LIMIT + 10):
        ev = ContextEvidence(
            evidence_type=SUCCESS, source="usage_anchor", verdict="ok",
            measured_tokens=100 + i, requested_tokens=100 + i, observed_ts=1_700_000_000.0 + i,
        )
        emit_context_evidence(agent, ev)
    assert len(agent._context_evidence) == EMISSION_BUFFER_LIMIT
    assert all(isinstance(e, dict) and "evidence_type" in e for e in agent._context_evidence)

    bucket = {}
    emit_context_evidence(bucket, ev)
    assert len(bucket["context_evidence"]) == 1

    # never raises even on an unusable target
    emit_context_evidence(object(), ev)
    emit_context_evidence(None, ev)


def test_emit_error_evidence_only_emits_overflow_records():
    agent = SimpleNamespace()
    emitted = emit_error_evidence(
        agent, "Input length (294579 tokens) exceeds the maximum allowed length (294329 tokens).",
        requested_tokens=294_579,
    )
    assert emitted is not None and emitted.evidence_type == EXPLICIT_OVERFLOW
    assert len(agent._context_evidence) == 1
    assert agent._context_evidence[0]["limit"] == 294_329

    skipped = emit_error_evidence(agent, "max_tokens is too large: 65536.", requested_tokens=1000)
    assert skipped is None
    assert len(agent._context_evidence) == 1


# ── Integration: classifier attaches evidence without changing the verdict ──

def test_classifier_attaches_evidence_for_context_overflow():
    err = MockAPIError(
        "Input length (294579 tokens) exceeds the maximum allowed length (294329 tokens).",
        status_code=400,
    )
    result = classify_api_error(err, provider="custom", model="m", approx_tokens=294_579)
    assert result.reason == FailoverReason.context_overflow
    evidence = result.error_context.get("context_evidence")
    assert evidence is not None
    assert evidence["evidence_type"] == EXPLICIT_OVERFLOW
    assert evidence["verdict"] == "context_overflow"
    assert evidence["limit"] == 294_329
    assert evidence["measured_tokens"] == 294_579


def test_classifier_implied_overflow_attaches_evidence():
    err = MockAPIError("prompt is too long: 250000 tokens > 200000 maximum", status_code=400)
    result = classify_api_error(err, provider="anthropic", model="claude-test", approx_tokens=250_000)
    assert result.reason == FailoverReason.context_overflow
    evidence = result.error_context.get("context_evidence")
    assert evidence is not None
    assert evidence["evidence_type"] == EXPLICIT_OVERFLOW
    assert evidence["limit"] == 200_000


def test_classifier_non_overflow_errors_carry_no_evidence():
    auth = MockAPIError("Incorrect API key provided", status_code=401)
    assert classify_api_error(auth, provider="openai", model="m").reason is FailoverReason.auth
    assert "context_evidence" not in classify_api_error(auth, provider="openai", model="m").error_context

    rate = MockAPIError("Rate limit reached: tokens per minute (TPM): limit 200000", status_code=429)
    assert classify_api_error(rate, provider="openai", model="m").reason is FailoverReason.rate_limit
    assert "context_evidence" not in classify_api_error(rate, provider="openai", model="m").error_context


# ── Integration: overflow adoption emits evidence, decision unchanged ────────

def test_adopt_provider_context_limit_emits_implied_evidence():
    from agent.turn_overflow import _adopt_provider_context_limit

    class _FakeAgent:
        provider = "custom"
        base_url = "http://localhost:8082/v1"
        model = "qwen-test"
        api_mode = "chat_completions"
        api_key = ""
        context_compressor = SimpleNamespace(update_model=lambda **kw: None)

        def __init__(self):
            self.messages = []

        def _buffer_vprint(self, *args, **kwargs):
            pass

    agent = _FakeAgent()
    st = SimpleNamespace(agent=agent, request_tokens=lambda: 40_000)
    adopted = _adopt_provider_context_limit(
        st, "the input length exceeds the context length", 32_768,
    )
    assert adopted is None  # no quoted max -> adoption decision unchanged
    log = getattr(agent, "_context_evidence", [])
    assert len(log) == 1
    assert log[0]["evidence_type"] == IMPLIED_OVERFLOW
    assert log[0]["limit"] == 40_000
    assert log[0]["requested_tokens"] == 40_000

"""Structured context-window evidence (RFC #174427, PR-A: discovery layer).

This module owns the *discovery contract* only:

* a single registry of provider error wordings -> parsed limit (with negative
  patterns that must never be read as a context-window bound: memory ceilings,
  output caps, TPM/rate limits, auth, malformed-transcript rejections);
* structured :class:`ContextEvidence` records for the four evidence signals:
  ``explicit_overflow`` (quoted maximum), ``implied_overflow`` (no/partial number),
  ``silent_clip`` (usage mismatch candidate) and ``success`` (verified lower bound);
* an in-memory emitter that hands evidence records to a coordinator.

It intentionally does **not** persist a ledger, choose between bounds, or change
recovery behaviour. Those belong to later implementation stages (ledger / recovery);
existing classifiers and recovery paths keep their current decisions.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Iterable, Optional, Pattern

logger = logging.getLogger(__name__)

# Evidence types (RFC #174427 §2.2 vocabulary).
EXPLICIT_OVERFLOW = "explicit_overflow"
IMPLIED_OVERFLOW = "implied_overflow"
SILENT_CLIP = "silent_clip"
SUCCESS = "success"
REJECTED_OTHER = "rejected_other"

# Evidence states (RFC #174427 §2.3).
STATUS_CANDIDATE = "candidate"
STATUS_CONFIRMED = "confirmed"
STATUS_REJECTED = "rejected"

# Verdict labels (independent of FailoverReason; documented mapping in docstrings).
VERDICT_CONTEXT_OVERFLOW = "context_overflow"
VERDICT_MEMORY_CEILING = "memory_ceiling"
VERDICT_ADMISSION = "admission"
VERDICT_OUTPUT_CAP = "output_cap"
VERDICT_RATE_LIMIT = "rate_limit"
VERDICT_AUTH = "auth"
VERDICT_FORMAT_ERROR = "format_error"
VERDICT_UNKNOWN = "unknown"
VERDICT_OK = "ok"
VERDICT_SILENT_CLIP_SUSPECTED = "silent_clip_suspected"

# Plausibility window for a quoted context limit (same bounds the existing
# parse_context_limit_from_error applies).
SANITY_MIN = 1024
SANITY_MAX = 10_000_000

# Default calibration until a route has measured history (RFC #174427 §2.5).
DEFAULT_ESTIMATE_RATIO = 1.0
DEFAULT_TOLERANCE_RATIO = 0.10

# In-memory emission buffer cap per target (agent object or error_context dict).
EMISSION_BUFFER_LIMIT = 50


@dataclass(frozen=True)
class LimitPattern:
    """One entry of the provider error-wording registry."""

    name: str
    provider: str
    regex: Pattern[str]


# Quoted context-limit wordings, most specific first."""
LIMIT_PATTERNS: tuple[LimitPattern, ...] = (
    LimitPattern("sglang.maximum_allowed_length", "sglang",
                 re.compile(r"maximum allowed length\s*\((\d{4,})\s*tokens?\)")),
    LimitPattern("vllm.max_model_len", "vllm",
                 re.compile(r"max_model_len\s*(?:is\s*)?[:=(]?\s*(\d{4,})")),
    LimitPattern("vllm.maximum_model_length", "vllm",
                 re.compile(r"maximum model length\s*(?:is\s*)?[:=(]?\s*(\d{4,})")),
    LimitPattern("openai.maximum_context_length", "openai-compatible",
                 re.compile(r"maximum context length is\s*(\d{4,})")),
    LimitPattern("anthropic.prompt_too_long", "anthropic",
                 re.compile(r"prompt is too long:\s*\d+\s*tokens?\s*>\s*(\d{4,})\s+maximum")),
    LimitPattern("together.maximum_allowed_input_length", "together/fireworks",
                 re.compile(r"maximum allowed input length(?: of)?\s*(\d{4,})")),
    LimitPattern("deepinfra.maximum_input_length", "deepinfra",
                 re.compile(r"exceeds maximum input length\s*(\d{4,})")),
    LimitPattern("siliconflow.max_seq_len", "siliconflow",
                 re.compile(r"max_seq_len\s*\((\d{4,})\)")),
    LimitPattern("gemini.supports_up_to", "gemini",
                 re.compile(r"supports?\s+(?:only\s+)?up\s+to\s+(\d{4,})")),
    LimitPattern("llama_cpp.available_context_size", "llama.cpp",
                 re.compile(r"available context size\s*\((\d{4,})\s*tokens?\)")),
    LimitPattern("dashscope.input_length_range", "dashscope",
                 re.compile(r"range of input length should be\s*\[\s*\d+\s*,\s*(\d{4,})\s*\]")),
    LimitPattern("tgi.inputs_less_than", "tgi",
                 re.compile(r"`?inputs`?\s+must have less than\s+(\d{4,})")),
    LimitPattern("generic.maximum", "generic",
                 re.compile(r"(\d{4,})\s*(?:tokens?\s+)?maximum\b")),
    LimitPattern("generic.maximum_or_limit_value", "generic",
                 re.compile(r"(?:max(?:imum)?|limit)\s*(?:context\s*)?(?:length|size|window)?\s*(?:is|of|:)\s*(\d{4,})")),
    LimitPattern("generic.context_value", "generic",
                 re.compile(r"context\s*(?:length|size|window)\s*(?:is|of|:)\s*(\d{4,})")),
)

# Wordings that report only the overflow amount ("context window exceeds limit (12345)").
EXCESS_PATTERNS: tuple[LimitPattern, ...] = (
    LimitPattern("minimax.context_window_exceeds_limit", "minimax",
                 re.compile(r"context window exceeds limit\s*\((\d+)\)")),
)

# Prompt measurement wordings ("Input length (294579 tokens) exceeds ...").
MEASURED_PATTERNS: tuple[LimitPattern, ...] = (
    LimitPattern("sglang.input_length", "sglang",
                 re.compile(r"input length\s*\((\d+)\s*tokens?\)")),
    LimitPattern("anthropic.prompt_tokens", "anthropic",
                 re.compile(r"prompt is too long:\s*(\d+)\s*tokens")),
    LimitPattern("openai.requested_tokens", "openai-compatible",
                 re.compile(r"you requested\s+(\d+)\s+tokens")),
    LimitPattern("openai.request_input_tokens", "openai-compatible",
                 re.compile(r"request has\s+(\d+)\s+input tokens")),
    LimitPattern("gemini.input_token_count", "gemini",
                 re.compile(r"input token count is\s*(\d+)")),
    LimitPattern("together.input_length", "together/fireworks",
                 re.compile(r"input length\s+(\d+)")),
    LimitPattern("siliconflow.prompt_tokens", "siliconflow",
                 re.compile(r"length of prompt_tokens\s*\((\d+)\)")),
    LimitPattern("generic.parenthesized_tokens", "generic",
                 re.compile(r"\((\d+)\s+tokens?\)")),
)

# Structured error codes naming an overflow (OpenAI; gateways that flatten wording).
CONTEXT_OVERFLOW_ERROR_CODES = frozenset({
    "context_length_exceeded", "context_window_exceeded", "max_tokens_exceeded",
})
MEMORY_CEILING_ERROR_CODES = frozenset({
    "prefill_memory_exceeded", "prefill_memory_aborted", "omlx_prefill_memory_exceeded",
})

# Wordings that mean "the prompt does not fit" even without a parseable number.
OVERFLOW_SIGNALS: tuple[str, ...] = (
    "context length", "context size", "maximum context", "maximum allowed length",
    "maximum allowed input length", "context window", "prompt is too long",
    "prompt too long", "input is too long", "max_model_len", "maximum model length",
    "max_seq_len", "exceeds the maximum", "context length exceeded", "supports up to",
    "token limit", "too many tokens", "available context size", "exceeds limit",
    "exceeds maximum input length", "range of input length should be",
    "must have less than", "input length and `max_tokens` exceed context limit",
)

# Negative patterns: these must NEVER be emitted as a context-window bound.
NEGATIVE_PATTERNS: dict[str, tuple[str, ...]] = {
    VERDICT_MEMORY_CEILING: (
        "memory guard", "memory limit exceeded", "memory_guard_tier", "dynamic ceiling",
        "memory ceiling", "available memory", "out of memory", "insufficient memory",
        "prefill would require", "predicted peak would", "prefill safety cap", "metal_cap",
        "prefilldoesnotfit", "prefill does not fit",
    ),
    VERDICT_ADMISSION: (
        "capacity temporarily limited", "capacity_admission", "kv cache capacity",
        "concurrency admission",
    ),
    VERDICT_OUTPUT_CAP: (
        "max_tokens is too large", "supports at most", "maximum allowed number of output tokens",
        "max_completion_tokens is limited to", "maximum output tokens", "completion tokens",
        "exceeds model's maximum output tokens", "output limit",
    ),
    VERDICT_RATE_LIMIT: (
        "rate limit", "tokens per minute", "(tpm)", "tokens/min", "too many requests",
    ),
    VERDICT_AUTH: (
        "incorrect api key", "invalid api key", "unauthorized", "api_key_invalid", "authentication",
    ),
    VERDICT_FORMAT_ERROR: (
        "at least one message is required", "invalid_request_body", "no user query found",
        "messages must have non-empty", "text content blocks must be non-empty",
    ),
}


@dataclass
class ContextEvidence:
    """One structured observation about a route's context window (RFC #174427 §2.1).

    ``evidence_type`` — ``explicit_overflow`` | ``implied_overflow`` | ``silent_clip``
    | ``success`` | ``rejected_other``. Only the first two are emitted by
    :func:`classify_provider_error`; :func:`classify_usage` emits the last two prior
    to ``rejected_other``.
    """

    evidence_type: str
    source: str
    verdict: str
    limit: Optional[int] = None
    measured_tokens: Optional[int] = None
    overflow_tokens: Optional[int] = None
    requested_tokens: Optional[int] = None
    confidence: float = 0.5
    status: str = STATUS_CANDIDATE
    provider_pattern: str = ""
    evidence_ref: str = ""
    observed_ts: float = field(default_factory=time.time)
    observed_at: str = ""
    id: str = ""

    def __post_init__(self) -> None:
        if not self.observed_at:
            self.observed_at = datetime.fromtimestamp(
                self.observed_ts, UTC
            ).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not self.id:
            raw = "|".join([
                self.evidence_type, self.source, str(self.limit), str(self.measured_tokens),
                str(self.overflow_tokens), str(self.requested_tokens),
                self.observed_at, repr(round(float(self.observed_ts), 6)),
            ])
            self.id = "ce-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "evidence_type": self.evidence_type,
            "source": self.source,
            "verdict": self.verdict,
            "limit": self.limit,
            "measured_tokens": self.measured_tokens,
            "overflow_tokens": self.overflow_tokens,
            "requested_tokens": self.requested_tokens,
            "confidence": float(self.confidence),
            "status": self.status,
            "provider_pattern": self.provider_pattern,
            "evidence_ref": self.evidence_ref,
            "observed_at": self.observed_at,
            "observed_ts": float(self.observed_ts),
        }

    @property
    def is_overflow(self) -> bool:
        return self.evidence_type in (EXPLICIT_OVERFLOW, IMPLIED_OVERFLOW)


def _bounded_ref(message: str, limit: int = 200) -> str:
    text = " ".join(str(message or "").split())
    return text[:limit]


def _match_first(patterns: Iterable[LimitPattern], text: str) -> tuple[Optional[int], str]:
    for pat in patterns:
        match = pat.regex.search(text)
        if match:
            try:
                return int(match.group(1)), pat.name
            except (TypeError, ValueError, IndexError):
                continue
    return None, ""


def _verdict_by_negative(text: str, status_code: Optional[int], error_code: str) -> Optional[str]:
    """Return the negative verdict this error belongs to, if any (checked before overflow)."""
    if error_code in MEMORY_CEILING_ERROR_CODES:
        return VERDICT_MEMORY_CEILING
    for verdict in (VERDICT_MEMORY_CEILING, VERDICT_ADMISSION):
        if any(sig in text for sig in NEGATIVE_PATTERNS[verdict]):
            return verdict
    # Output cap only when the error is not also naming a context window.
    if any(sig in text for sig in NEGATIVE_PATTERNS[VERDICT_OUTPUT_CAP]) and "context" not in text:
        return VERDICT_OUTPUT_CAP
    if status_code == 429 or any(sig in text for sig in NEGATIVE_PATTERNS[VERDICT_RATE_LIMIT]):
        return VERDICT_RATE_LIMIT
    if status_code in (401, 403) or any(sig in text for sig in NEGATIVE_PATTERNS[VERDICT_AUTH]):
        return VERDICT_AUTH
    if any(sig in text for sig in NEGATIVE_PATTERNS[VERDICT_FORMAT_ERROR]):
        return VERDICT_FORMAT_ERROR
    return None


def classify_provider_error(
    message: str,
    *,
    status_code: Optional[int] = None,
    error_code: Optional[str] = None,
    requested_tokens: Optional[int] = None,
    timestamp: Optional[float] = None,
) -> ContextEvidence:
    """Classify a provider error into structured context-window evidence.

    Always returns a :class:`ContextEvidence`:

    * overflow with a quoted in-range maximum -> ``explicit_overflow`` (``limit``);
    * overflow-amount-only wording -> ``implied_overflow`` with
      ``limit = requested_tokens - overflow_tokens`` when the request size is known;
    * overflow without a number -> ``implied_overflow`` with ``limit`` set to the
      measured prompt (when quoted) or the requested size — a strict upper bound;
    * negatives (memory ceiling, admission, output cap, TPM, auth, format) and
      unrecognised errors -> ``rejected_other`` with the verdict in ``verdict``.

    A quoted limit outside the plausibility window (``SANITY_MIN..SANITY_MAX``) is
    never trusted as an explicit bound.
    """
    text = (message or "").lower()
    code = (error_code or "").strip().lower()
    ts = time.time() if timestamp is None else timestamp
    ref = _bounded_ref(message)

    def rejected(verdict: str) -> ContextEvidence:
        return ContextEvidence(
            evidence_type=REJECTED_OTHER, source="provider_error", verdict=verdict,
            confidence=0.9, status=STATUS_REJECTED, evidence_ref=ref, observed_ts=ts,
        )

    # 1. Structured error code naming an overflow decides even under generic wording.
    code_overflow = code in CONTEXT_OVERFLOW_ERROR_CODES

    # 2. Negative patterns first: these must never produce a bound.
    negative = _verdict_by_negative(text, status_code, code)
    if negative is not None and not code_overflow:
        return rejected(negative)

    # 3. Overflow detection.
    limit, limit_pattern = _match_first(LIMIT_PATTERNS, text)
    excess, excess_pattern = _match_first(EXCESS_PATTERNS, text)
    measured, measured_pattern = _match_first(MEASURED_PATTERNS, text)
    overflow_wording = code_overflow or excess is not None or any(s in text for s in OVERFLOW_SIGNALS)
    if limit is not None and not any(s in text for s in OVERFLOW_SIGNALS) and not code_overflow:
        # A numeric "maximum" alone is not proof of an overflow error unless a
        # context wording or an overflow verdict accompanies it.
        overflow_wording = False
    if not overflow_wording:
        return rejected(VERDICT_UNKNOWN)

    # 4. Explicit vs implied bound.
    if limit is not None and SANITY_MIN <= limit <= SANITY_MAX:
        return ContextEvidence(
            evidence_type=EXPLICIT_OVERFLOW, source="provider_error",
            verdict=VERDICT_CONTEXT_OVERFLOW,
            limit=int(limit), measured_tokens=measured, overflow_tokens=excess,
            requested_tokens=requested_tokens, confidence=0.95, status=STATUS_CONFIRMED,
            provider_pattern=limit_pattern, evidence_ref=ref, observed_ts=ts,
        )
    if excess is not None:
        implied = (int(requested_tokens) - int(excess)) if requested_tokens else None
        if implied is not None and implied < SANITY_MIN:
            implied = None
        return ContextEvidence(
            evidence_type=IMPLIED_OVERFLOW, source="provider_error",
            verdict=VERDICT_CONTEXT_OVERFLOW,
            limit=implied, measured_tokens=measured, overflow_tokens=int(excess),
            requested_tokens=requested_tokens, confidence=0.9, status=STATUS_CANDIDATE,
            provider_pattern=excess_pattern, evidence_ref=ref, observed_ts=ts,
        )
    bound = measured if measured is not None else (int(requested_tokens) if requested_tokens else None)
    if bound is not None and bound > SANITY_MAX:
        bound = None
    return ContextEvidence(
        evidence_type=IMPLIED_OVERFLOW, source="provider_error",
        verdict=VERDICT_CONTEXT_OVERFLOW,
        limit=bound, measured_tokens=measured, overflow_tokens=None,
        requested_tokens=requested_tokens, confidence=0.8 if measured is not None else 0.6,
        status=STATUS_CANDIDATE,
        provider_pattern=limit_pattern or measured_pattern or "", evidence_ref=ref,
        observed_ts=ts,
    )


def classify_usage(
    observed_prompt_tokens: Optional[int],
    *,
    requested_tokens: Optional[int],
    calibration: Optional[dict[str, Any]] = None,
    timestamp: Optional[float] = None,
) -> Optional[ContextEvidence]:
    """Classify a successful response's usage into a lower bound or a silent-clip candidate.

    A provider count below ``estimate_ratio * requested_tokens * (1 - tolerance)``
    is a ``silent_clip`` **candidate** (never confirmed from a single observation);
    otherwise the response is a ``success`` record — a verified lower bound. The
    ratio normalization keeps a systematic provider-side accounting offset
    (tokenizer / multimodal / cached-token conventions) from reading as a clip.
    """
    if not observed_prompt_tokens or not requested_tokens or requested_tokens <= 0:
        return None
    cal = calibration or {}
    est_ratio = float(cal.get("estimate_ratio", DEFAULT_ESTIMATE_RATIO) or DEFAULT_ESTIMATE_RATIO)
    tolerance = float(cal.get("tolerance_ratio", DEFAULT_TOLERANCE_RATIO) or DEFAULT_TOLERANCE_RATIO)
    expected = est_ratio * float(requested_tokens)
    ts = time.time() if timestamp is None else timestamp
    if float(observed_prompt_tokens) < expected * (1.0 - tolerance):
        return ContextEvidence(
            evidence_type=SILENT_CLIP, source="usage_observation",
            verdict=VERDICT_SILENT_CLIP_SUSPECTED,
            measured_tokens=int(observed_prompt_tokens), requested_tokens=int(requested_tokens),
            confidence=0.6, status=STATUS_CANDIDATE, evidence_ref="usage.prompt_tokens",
            observed_ts=ts,
        )
    return ContextEvidence(
        evidence_type=SUCCESS, source="usage_anchor", verdict=VERDICT_OK,
        measured_tokens=int(observed_prompt_tokens), requested_tokens=int(requested_tokens),
        confidence=0.99, status=STATUS_CONFIRMED, evidence_ref="usage.prompt_tokens",
        observed_ts=ts,
    )


def emit_context_evidence(target: Any, evidence: ContextEvidence) -> None:
    """Best-effort in-memory emission of one evidence record.

    ``target`` may be an agent-like object (record appended to ``_context_evidence``)
    or a dict (appended to ``context_evidence``; used by ``ClassifiedError.error_context``).
    The buffer is bounded; nothing is persisted and no recovery decision is taken.
    Never raises.
    """
    try:
        if isinstance(target, dict):
            log = target.setdefault("context_evidence", [])
        else:
            log = getattr(target, "_context_evidence", None)
            if log is None:
                log = []
                target._context_evidence = log
        if not isinstance(log, list):
            return
        log.append(evidence.to_dict())
        if len(log) > EMISSION_BUFFER_LIMIT:
            del log[: len(log) - EMISSION_BUFFER_LIMIT]
        logger.debug(
            "context evidence: type=%s verdict=%s limit=%s",
            evidence.evidence_type, evidence.verdict, evidence.limit,
        )
    except Exception:  # pragma: no cover - emission must never break a turn
        logger.debug("context evidence emission failed", exc_info=True)


def emit_error_evidence(
    agent: Any,
    error_msg: str,
    *,
    status_code: Optional[int] = None,
    requested_tokens: Optional[int] = None,
) -> Optional[ContextEvidence]:
    """Classify a provider error and emit it to ``agent`` when it is an overflow record."""
    evidence = classify_provider_error(
        error_msg, status_code=status_code, error_code=None,
        requested_tokens=requested_tokens,
    )
    if evidence.is_overflow:
        emit_context_evidence(agent, evidence)
        return evidence
    return None

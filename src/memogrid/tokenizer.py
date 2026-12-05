"""Deterministic token counting and USD cost estimation utilities."""

from __future__ import annotations

import os
import re
from typing import Iterable

_TOKEN_PATTERN = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def count_tokens(text: str) -> int:
    """Estimate LLM subword token count deterministically without external deps.

    Approximates BPE/cl100k_base tokenization (~1.3 tokens per word/punctuation
    cluster for technical logs and English prose).
    """
    if not text:
        return 0
    pieces = _TOKEN_PATTERN.findall(text)
    if not pieces:
        return 0
    # Technical identifiers and long tokens split into ~1.25 subword tokens
    extra = sum(max(0, (len(p) - 6) // 4) for p in pieces)
    return int(round(len(pieces) * 1.15 + extra))


def count_tokens_many(texts: Iterable[str]) -> int:
    return sum(count_tokens(t) for t in texts)


def estimate_cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    input_per_1m: float | None = None,
    output_per_1m: float | None = None,
) -> float:
    """Compute estimated USD cost using standard frontier-model API pricing."""
    in_rate = (
        input_per_1m
        if input_per_1m is not None
        else float(os.getenv("MEMOGRID_INPUT_COST_PER_1M", "3.00"))
    )
    out_rate = (
        output_per_1m
        if output_per_1m is not None
        else float(os.getenv("MEMOGRID_OUTPUT_COST_PER_1M", "15.00"))
    )
    cost = (prompt_tokens / 1_000_000.0) * in_rate + (
        completion_tokens / 1_000_000.0
    ) * out_rate
    return round(cost, 6)

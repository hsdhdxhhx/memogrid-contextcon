"""Core domain models for MemoGrid multi-agent shared memory and auditability."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SupportTask:
    """An enterprise support or engineering incident task."""

    task_id: str
    round_num: int
    cluster: str
    severity: str
    service: str
    title: str
    description: str
    error_signature: str
    expected_root_cause: str
    expected_actions: List[str]
    tags: List[str] = field(default_factory=list)
    raw_log_excerpt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class KnowledgeDoc:
    """Runbook or architecture document stored in a Meko Datapack."""

    doc_id: str
    title: str
    category: str
    content: str
    tags: List[str] = field(default_factory=list)
    source: str = "enterprise-runbooks"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MemoryRecord:
    """A discrete shared memory item stored in a Meko Datapack."""

    memory_id: str
    datapack_id: str
    agent_name: str
    category: str
    content: str
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LearningRecord:
    """A verified cross-agent learning distilled from a resolved task."""

    learning_id: str
    datapack_id: str
    cluster: str
    error_signature: str
    root_cause: str
    verified_fix: List[str]
    authored_by: str
    confidence: float
    source_task_id: str
    reuse_count: int = 0
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ArtifactRecord:
    """A versioned output artifact (e.g., incident resolution report, patch plan)."""

    artifact_id: str
    datapack_id: str
    task_id: str
    title: str
    artifact_type: str
    content: str
    created_by: str
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentStepTrace:
    """Auditable execution trace for a single agent turn."""

    step_index: int
    agent_name: str
    role: str
    action: str
    query: str
    retrieved_ids: List[str]
    retrieved_summary: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    decision_rationale: str
    written_ids: List[str] = field(default_factory=list)
    cache_or_learning_hit: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DecisionTrace:
    """Full end-to-end human-auditable decision trace for a task."""

    trace_id: str
    datapack_id: str
    task_id: str
    task_title: str
    cluster: str
    mode: str  # "baseline" or "meko"
    round_num: int
    started_at: str
    completed_at: str
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    total_latency_ms: float
    quality_score: float
    root_cause_identified: str
    recommended_actions: List[str]
    reused_learning_ids: List[str]
    created_learning_id: Optional[str]
    artifact_id: Optional[str]
    explanation_60s: str
    steps: List[AgentStepTrace] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ModeSummary:
    """Aggregated benchmark metrics for one execution mode."""

    mode: str
    task_count: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    avg_tokens_per_task: float
    total_latency_ms: float
    avg_latency_ms: float
    total_cost_usd: float
    avg_quality_score: float
    learning_reuse_hits: int
    unique_learnings_created: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkReport:
    """Complete deterministic benchmark report comparing Baseline vs. Meko."""

    generated_at: str
    engine_mode: str
    datapack_id: str
    task_count: int
    agent_roster: List[Dict[str, str]]
    baseline_summary: ModeSummary
    meko_summary: ModeSummary
    token_reduction_pct: float
    prompt_token_reduction_pct: float
    cost_savings_usd: float
    cost_reduction_pct: float
    latency_reduction_pct: float
    quality_delta: float
    round_breakdown: List[Dict[str, Any]]
    per_task_comparison: List[Dict[str, Any]]
    datapack_snapshot: Dict[str, Any]
    decision_traces: List[DecisionTrace]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

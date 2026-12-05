"""Reproducible 15-task Baseline vs. Meko Shared-Memory benchmark runner."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .agents import AGENT_ROSTER, MultiAgentPipeline
from .dataset import get_benchmark_tasks, get_enterprise_knowledge_docs
from .meko_client import MekoClient, MekoConfig
from .models import BenchmarkReport, DecisionTrace, ModeSummary


def _summarize_mode(mode: str, traces: List[DecisionTrace]) -> ModeSummary:
    n = max(1, len(traces))
    total_prompt = sum(t.total_prompt_tokens for t in traces)
    total_completion = sum(t.total_completion_tokens for t in traces)
    total_tokens = sum(t.total_tokens for t in traces)
    total_latency = round(sum(t.total_latency_ms for t in traces), 2)
    total_cost = round(sum(t.estimated_cost_usd for t in traces), 6)
    avg_quality = round(sum(t.quality_score for t in traces) / n, 4)
    reuse_hits = sum(1 for t in traces if t.reused_learning_ids)
    created = sum(1 for t in traces if t.created_learning_id)
    return ModeSummary(
        mode=mode,
        task_count=len(traces),
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_tokens=total_tokens,
        avg_tokens_per_task=round(total_tokens / n, 1),
        total_latency_ms=total_latency,
        avg_latency_ms=round(total_latency / n, 2),
        total_cost_usd=total_cost,
        avg_quality_score=avg_quality,
        learning_reuse_hits=reuse_hits,
        unique_learnings_created=created,
    )


class BenchmarkRunner:
    """Executes the deterministic 15-task benchmark and exports JSON/MD/Web artifacts."""

    def __init__(self, config: Optional[MekoConfig] = None) -> None:
        self.config = config or MekoConfig.from_env()

    def run(
        self,
        results_dir: Optional[Path] = None,
        web_dir: Optional[Path] = None,
    ) -> BenchmarkReport:
        meko = MekoClient(self.config)
        try:
            datapack_id = self.config.datapack_id
            meko.ensure_datapack(
                datapack_id=datapack_id,
                name="MemoGrid Enterprise Ops Datapack",
                description="Shared multi-agent memory, runbooks, learnings, artifacts, and decision traces.",
            )
            meko.reset_datapack(datapack_id)

            docs = get_enterprise_knowledge_docs()
            for doc in docs:
                meko.knowledge_upsert(datapack_id, doc)

            tasks = get_benchmark_tasks()
            pipeline = MultiAgentPipeline(
                meko=meko, datapack_id=datapack_id, knowledge_docs=docs
            )

            # 1) Baseline mode (stateless full-context replay)
            pipeline.reset_baseline_history()
            baseline_traces: List[DecisionTrace] = [
                pipeline.run_task(task, mode="baseline") for task in tasks
            ]

            # 2) Meko Shared-Memory mode (datapack hybrid retrieval + learning reuse)
            meko_traces: List[DecisionTrace] = [
                pipeline.run_task(task, mode="meko") for task in tasks
            ]

            b_sum = _summarize_mode("baseline", baseline_traces)
            m_sum = _summarize_mode("meko", meko_traces)

            token_reduction_pct = round(
                (1.0 - m_sum.total_tokens / max(1, b_sum.total_tokens)) * 100.0, 2
            )
            prompt_reduction_pct = round(
                (
                    1.0
                    - m_sum.total_prompt_tokens / max(1, b_sum.total_prompt_tokens)
                )
                * 100.0,
                2,
            )
            cost_savings_usd = round(b_sum.total_cost_usd - m_sum.total_cost_usd, 6)
            cost_reduction_pct = round(
                (1.0 - m_sum.total_cost_usd / max(1e-9, b_sum.total_cost_usd)) * 100.0,
                2,
            )
            latency_reduction_pct = round(
                (1.0 - m_sum.total_latency_ms / max(1e-9, b_sum.total_latency_ms))
                * 100.0,
                2,
            )
            quality_delta = round(
                m_sum.avg_quality_score - b_sum.avg_quality_score, 4
            )

            # Round-by-round breakdown
            round_breakdown: List[Dict[str, Any]] = []
            for r in sorted({t.round_num for t in tasks}):
                rb = [t for t in baseline_traces if t.round_num == r]
                rm = [t for t in meko_traces if t.round_num == r]
                b_tok = sum(x.total_tokens for x in rb)
                m_tok = sum(x.total_tokens for x in rm)
                round_breakdown.append(
                    {
                        "round": r,
                        "label": {
                            1: "Round 1 (Cold Start — Hybrid Runbook Retrieval)",
                            2: "Round 2 (Warm Memory — First Learning Reuse)",
                            3: "Round 3 (Mature Memory — Compounded Savings)",
                        }.get(r, f"Round {r}"),
                        "baseline_tokens": b_tok,
                        "meko_tokens": m_tok,
                        "token_reduction_pct": round(
                            (1.0 - m_tok / max(1, b_tok)) * 100.0, 2
                        ),
                        "baseline_avg_quality": round(
                            sum(x.quality_score for x in rb) / max(1, len(rb)), 4
                        ),
                        "meko_avg_quality": round(
                            sum(x.quality_score for x in rm) / max(1, len(rm)), 4
                        ),
                        "learning_hits": sum(1 for x in rm if x.reused_learning_ids),
                    }
                )

            # Per-task side-by-side comparison
            per_task: List[Dict[str, Any]] = []
            for bt, mt in zip(baseline_traces, meko_traces):
                red = round(
                    (1.0 - mt.total_tokens / max(1, bt.total_tokens)) * 100.0, 2
                )
                per_task.append(
                    {
                        "task_id": bt.task_id,
                        "round_num": bt.round_num,
                        "cluster": bt.cluster,
                        "title": bt.task_title,
                        "baseline_tokens": bt.total_tokens,
                        "meko_tokens": mt.total_tokens,
                        "token_reduction_pct": red,
                        "baseline_latency_ms": bt.total_latency_ms,
                        "meko_latency_ms": mt.total_latency_ms,
                        "baseline_cost_usd": bt.estimated_cost_usd,
                        "meko_cost_usd": mt.estimated_cost_usd,
                        "baseline_quality": bt.quality_score,
                        "meko_quality": mt.quality_score,
                        "reused_learning_ids": mt.reused_learning_ids,
                        "created_learning_id": mt.created_learning_id,
                        "artifact_id": mt.artifact_id,
                    }
                )

            snapshot = meko.get_datapack_snapshot(datapack_id)
            report = BenchmarkReport(
                generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                engine_mode=self.config.mode,
                datapack_id=datapack_id,
                task_count=len(tasks),
                agent_roster=AGENT_ROSTER,
                baseline_summary=b_sum,
                meko_summary=m_sum,
                token_reduction_pct=token_reduction_pct,
                prompt_token_reduction_pct=prompt_reduction_pct,
                cost_savings_usd=cost_savings_usd,
                cost_reduction_pct=cost_reduction_pct,
                latency_reduction_pct=latency_reduction_pct,
                quality_delta=quality_delta,
                round_breakdown=round_breakdown,
                per_task_comparison=per_task,
                datapack_snapshot=snapshot,
                decision_traces=meko_traces + baseline_traces,
            )

            if results_dir is not None:
                self._export_reports(report, results_dir, web_dir)
            return report
        finally:
            meko.close()

    def _export_reports(
        self,
        report: BenchmarkReport,
        results_dir: Path,
        web_dir: Optional[Path] = None,
    ) -> None:
        results_dir.mkdir(parents=True, exist_ok=True)
        report_dict = report.to_dict()

        json_path = results_dir / "benchmark_report.json"
        json_path.write_text(json.dumps(report_dict, indent=2), encoding="utf-8")

        md_path = results_dir / "benchmark_report.md"
        md_path.write_text(self._render_markdown(report), encoding="utf-8")

        if web_dir is not None:
            web_dir.mkdir(parents=True, exist_ok=True)
            js_path = web_dir / "data.js"
            js_path.write_text(
                "// Auto-generated by `python -m memogrid benchmark`\n"
                f"window.MEMOGRID_REPORT = {json.dumps(report_dict, indent=2)};\n",
                encoding="utf-8",
            )

    def _render_markdown(self, r: BenchmarkReport) -> str:
        b = r.baseline_summary
        m = r.meko_summary
        lines = [
            "# MemoGrid Benchmark Report — Baseline vs. YugabyteDB Meko Shared Memory",
            "",
            f"- **Generated (UTC):** `{r.generated_at}`",
            f"- **Engine Mode:** `{r.engine_mode}` (`{r.datapack_id}`)",
            f"- **Tasks Evaluated:** `{r.task_count}` enterprise SRE/support incidents (3 rounds x 5 recurring root-cause clusters)",
            f"- **Collaborative Agents:** `4` (`TriageAgent`, `InvestigatorAgent`, `ResolverAgent`, `AuditorAgent`)",
            f"- **Recorded Decision Traces:** `{len(r.decision_traces)}` ({r.task_count} Meko + {r.task_count} Baseline)",
            "",
            "## Executive Summary",
            "",
            "| Metric | Baseline (Stateless Replay) | Meko Shared-Memory Mode | Delta / Improvement |",
            "| :--- | ---: | ---: | ---: |",
            f"| **Total Tokens (15 tasks)** | {b.total_tokens:,} | {m.total_tokens:,} | **-{r.token_reduction_pct:.2f}%** |",
            f"| **Prompt Tokens** | {b.total_prompt_tokens:,} | {m.total_prompt_tokens:,} | **-{r.prompt_token_reduction_pct:.2f}%** |",
            f"| **Avg Tokens / Task** | {b.avg_tokens_per_task:,.1f} | {m.avg_tokens_per_task:,.1f} | **-{r.token_reduction_pct:.2f}%** |",
            f"| **Total Latency (ms)** | {b.total_latency_ms:,.1f} | {m.total_latency_ms:,.1f} | **-{r.latency_reduction_pct:.2f}%** |",
            f"| **Estimated Cost (USD)** | ${b.total_cost_usd:.4f} | ${m.total_cost_usd:.4f} | **-${r.cost_savings_usd:.4f} (-{r.cost_reduction_pct:.2f}%)** |",
            f"| **Avg Quality Score (0-1)** | {b.avg_quality_score:.4f} | {m.avg_quality_score:.4f} | **+{r.quality_delta:.4f}** |",
            f"| **Cross-Agent Learning Hits** | {b.learning_reuse_hits} / 15 | {m.learning_reuse_hits} / 15 | **+{m.learning_reuse_hits} reuses** |",
            "",
            "## Round-by-Round Compounding Efficiency",
            "",
            "| Round | Baseline Tokens | Meko Tokens | Token Reduction | Learning Reuse Hits | Baseline Quality | Meko Quality |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for rb in r.round_breakdown:
            lines.append(
                f"| {rb['label']} | {rb['baseline_tokens']:,} | {rb['meko_tokens']:,} | "
                f"**-{rb['token_reduction_pct']:.2f}%** | {rb['learning_hits']} / 5 | "
                f"{rb['baseline_avg_quality']:.3f} | {rb['meko_avg_quality']:.3f} |"
            )

        lines.extend(
            [
                "",
                "## Per-Task Comparison (15 Tasks)",
                "",
                "| Task | Round | Cluster | Baseline Tokens | Meko Tokens | Reduction | Quality (B -> M) | Reused Learning |",
                "| :--- | :---: | :--- | ---: | ---: | ---: | :---: | :--- |",
            ]
        )
        for row in r.per_task_comparison:
            reused = ", ".join(row["reused_learning_ids"]) or "*(distilled new)*"
            lines.append(
                f"| `{row['task_id']}` | R{row['round_num']} | `{row['cluster']}` | "
                f"{row['baseline_tokens']:,} | {row['meko_tokens']:,} | "
                f"**-{row['token_reduction_pct']:.1f}%** | "
                f"{row['baseline_quality']:.2f} -> {row['meko_quality']:.2f} | {reused} |"
            )

        sample_meko = next(
            (t for t in r.decision_traces if t.mode == "meko" and t.reused_learning_ids),
            r.decision_traces[0],
        )
        lines.extend(
            [
                "",
                "## Sample 60-Second Auditable Decision Trace",
                "",
                f"- **Trace ID:** `{sample_meko.trace_id}` (`{sample_meko.task_id}` — {sample_meko.task_title})",
                f"- **Summary:** {sample_meko.explanation_60s}",
                "",
                "| Step | Agent | Action | Retrieved IDs | Prompt Tokens | Completion Tokens | Latency (ms) |",
                "| :---: | :--- | :--- | :--- | ---: | ---: | ---: |",
            ]
        )
        for s in sample_meko.steps:
            refs = ", ".join(s.retrieved_ids) if s.retrieved_ids else "-"
            lines.append(
                f"| {s.step_index} | `{s.agent_name}` | `{s.action}` | `{refs}` | "
                f"{s.prompt_tokens:,} | {s.completion_tokens:,} | {s.latency_ms:.1f} |"
            )
        lines.append("")
        return "\n".join(lines)

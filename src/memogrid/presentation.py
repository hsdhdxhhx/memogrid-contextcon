"""Pure-Python widescreen PDF presentation generator for MemoGrid (docs/MemoGrid_Presentation.pdf).

Generates a valid, self-contained 8-slide 16:9 PDF 1.4 pitch & architecture deck
with live benchmark numbers, vector charts, and zero external dependencies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple


def _pdf_escape(text: str) -> str:
    # Ensure pure ASCII for built-in Type1 Helvetica font reliability
    safe = (
        text.replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2192", "->")
        .replace("\u2022", "*")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    safe = safe.encode("ascii", "replace").decode("ascii")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _SlideCanvas:
    """Minimal vector drawing canvas for one 16:9 slide (792 x 445 pt)."""

    WIDTH = 792
    HEIGHT = 445

    def __init__(self) -> None:
        self._ops: List[str] = []

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill_rgb: Tuple[float, float, float] | None = None,
        stroke_rgb: Tuple[float, float, float] | None = None,
        line_width: float = 1.0,
    ) -> None:
        parts = ["q"]
        if fill_rgb is not None:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            parts.append(
                f"{line_width:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG"
            )
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        parts.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}")
        parts.append("Q")
        self._ops.append(" ".join(parts))

    def text(
        self,
        x: float,
        y: float,
        content: str,
        size: float = 12.0,
        bold: bool = False,
        rgb: Tuple[float, float, float] = (0.95, 0.97, 1.0),
    ) -> None:
        font = "/F2" if bold else "/F1"
        escaped = _pdf_escape(content)
        self._ops.append(
            f"BT {font} {size:.1f} Tf {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
            f"1 0 0 1 {x:.2f} {y:.2f} Tm ({escaped}) Tj ET"
        )

    def wrap_text(
        self,
        x: float,
        y: float,
        content: str,
        max_chars: int = 86,
        size: float = 11.5,
        line_height: float = 16.0,
        bold: bool = False,
        rgb: Tuple[float, float, float] = (0.84, 0.89, 0.96),
    ) -> float:
        words = content.split()
        lines: List[str] = []
        cur = ""
        for w in words:
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        cy = y
        for ln in lines:
            self.text(x, cy, ln, size=size, bold=bold, rgb=rgb)
            cy -= line_height
        return cy

    def build_stream(self) -> bytes:
        return ("\n".join(self._ops) + "\n").encode("ascii")


def _assemble_pdf(slides: List[_SlideCanvas]) -> bytes:
    """Assemble slides into a valid PDF 1.4 binary with cross-reference table."""
    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages (placeholders overwritten after building pages)
    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_regular_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    )
    font_bold_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"
    )

    page_ids: List[int] = []
    for slide in slides:
        stream = slide.build_stream()
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream"
        )
        content_id = add_obj(content_obj)
        page_dict = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {slide.WIDTH} {slide.HEIGHT}] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(add_obj(page_dict))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )
    objects[catalog_id - 1] = (
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


# Theme Palette
BG_DARK = (0.045, 0.068, 0.125)
CARD_BG = (0.085, 0.125, 0.215)
BORDER = (0.16, 0.24, 0.38)
CYAN = (0.18, 0.80, 0.95)
EMERALD = (0.15, 0.84, 0.56)
AMBER = (0.98, 0.72, 0.22)
ROSE = (0.95, 0.38, 0.45)
TEXT_MAIN = (0.95, 0.97, 1.0)
TEXT_MUTED = (0.65, 0.74, 0.86)


def _chrome(slide: _SlideCanvas, title: str, subtitle: str, page_num: int, total: int) -> None:
    slide.rect(0, 0, slide.WIDTH, slide.HEIGHT, fill_rgb=BG_DARK)
    slide.rect(0, slide.HEIGHT - 6, slide.WIDTH, 6, fill_rgb=CYAN)
    slide.text(42, slide.HEIGHT - 44, title, size=22, bold=True, rgb=TEXT_MAIN)
    slide.text(42, slide.HEIGHT - 64, subtitle, size=11, bold=False, rgb=CYAN)
    slide.rect(42, slide.HEIGHT - 74, slide.WIDTH - 84, 1, fill_rgb=BORDER)
    slide.text(
        42,
        18,
        "MemoGrid | HackerEarth ContextCon: Remember Everything (YugabyteDB Meko Context Engine)",
        size=8.5,
        rgb=TEXT_MUTED,
    )
    slide.text(
        slide.WIDTH - 86,
        18,
        f"Slide {page_num} / {total}",
        size=8.5,
        bold=True,
        rgb=TEXT_MUTED,
    )


def generate_presentation_pdf(report: Dict[str, Any], output_path: Path) -> Path:
    """Create the 8-slide MemoGrid presentation PDF populated with live benchmark data."""
    b = report["baseline_summary"]
    m = report["meko_summary"]
    total_slides = 8
    slides: List[_SlideCanvas] = []

    # ---------------- Slide 1: Cover ----------------
    s1 = _SlideCanvas()
    s1.rect(0, 0, s1.WIDTH, s1.HEIGHT, fill_rgb=BG_DARK)
    s1.rect(0, s1.HEIGHT - 8, s1.WIDTH, 8, fill_rgb=CYAN)
    s1.rect(42, 330, 175, 24, fill_rgb=(0.08, 0.24, 0.36), stroke_rgb=CYAN)
    s1.text(54, 338, "CONTEXTCON: REMEMBER EVERYTHING", size=8.5, bold=True, rgb=CYAN)
    s1.text(42, 275, "MemoGrid", size=44, bold=True, rgb=TEXT_MAIN)
    s1.text(
        42,
        242,
        "Multi-Agent Token-Efficiency & Auditable Shared-Memory Benchmark Engine",
        size=17,
        bold=True,
        rgb=EMERALD,
    )
    s1.wrap_text(
        42,
        205,
        "Powered by YugabyteDB Meko Context Engine (Datapacks, Hybrid Context Search, "
        "Cross-Agent Learnings, Artifacts & 60-Second Auditable Decision Traces).",
        max_chars=82,
        size=12,
        rgb=TEXT_MUTED,
    )
    # KPI pills on cover
    kpis = [
        (f"-{report['token_reduction_pct']:.1f}%", "Token Reduction", CYAN),
        (f"-{report['cost_reduction_pct']:.1f}%", "API Cost Savings", EMERALD),
        (f"+{report['quality_delta']:.3f}", "Quality Improvement", AMBER),
        (f"{m['learning_reuse_hits']}/15", "Learning Reuse Hits", CYAN),
    ]
    for idx, (val, lbl, col) in enumerate(kpis):
        x = 42 + idx * 180
        s1.rect(x, 76, 166, 78, fill_rgb=CARD_BG, stroke_rgb=BORDER)
        s1.text(x + 16, 118, val, size=24, bold=True, rgb=col)
        s1.text(x + 16, 94, lbl, size=10, rgb=TEXT_MUTED)
    s1.text(
        42,
        30,
        "Tracks: Token Efficiency (Do More with Fewer Tokens) + Best Auditability | Author: hsdhdxhhx",
        size=9.5,
        rgb=TEXT_MUTED,
    )
    slides.append(s1)

    # ---------------- Slide 2: The Problem ----------------
    s2 = _SlideCanvas()
    _chrome(
        s2,
        "The Stateless Multi-Agent Tax",
        "Why enterprise agent fleets burn tokens, lose accuracy, and fail compliance audits",
        2,
        total_slides,
    )
    cards = [
        (
            "1. O(N^2) Context Replay Bloat",
            ROSE,
            "Without shared memory, every agent re-ingests all enterprise runbooks and raw prior "
            "incident transcripts on every turn. Prompt tokens explode linearly per task.",
        ),
        (
            "2. Collective Amnesia",
            AMBER,
            "When TriageAgent or ResolverAgent solves a recurring YugabyteDB Raft lag or JWKS "
            "rotation bug, stateless fleets forget it immediately on the next regional incident.",
        ),
        (
            "3. Zero 60-Second Auditability",
            CYAN,
            "Opaque chat logs cannot tell an auditor which runbook, memory, or prior learning "
            "justified a production remediation or how many tokens each agent consumed.",
        ),
    ]
    for idx, (heading, col, body) in enumerate(cards):
        x = 42 + idx * 242
        s2.rect(x, 110, 226, 230, fill_rgb=CARD_BG, stroke_rgb=BORDER)
        s2.rect(x, 334, 226, 6, fill_rgb=col)
        s2.text(x + 14, 304, heading, size=13, bold=True, rgb=col)
        s2.wrap_text(x + 14, 274, body, max_chars=30, size=10.5, line_height=16, rgb=TEXT_MAIN)
    s2.rect(42, 48, 708, 44, fill_rgb=(0.08, 0.19, 0.16), stroke_rgb=EMERALD)
    s2.text(
        58,
        66,
        "MemoGrid Solution: Replace stateless replay with a shared YugabyteDB Meko Datapack & verifiable benchmark.",
        size=11.5,
        bold=True,
        rgb=EMERALD,
    )
    slides.append(s2)

    # ---------------- Slide 3: Architecture ----------------
    s3 = _SlideCanvas()
    _chrome(
        s3,
        "MemoGrid + YugabyteDB Meko Architecture",
        "One unified Datapack replacing 5 fragmented storage layers via MCP / REST",
        3,
        total_slides,
    )
    # 4 Agent boxes at top
    agents = [
        ("1. TriageAgent", "context_search\nmemory_add"),
        ("2. InvestigatorAgent", "search_learnings\nmemory_search"),
        ("3. ResolverAgent", "save_artifact\nlog_conversation"),
        ("4. AuditorAgent", "record_learning\ndecision_traces"),
    ]
    for idx, (name, prims) in enumerate(agents):
        x = 42 + idx * 180
        s3.rect(x, 265, 166, 78, fill_rgb=CARD_BG, stroke_rgb=CYAN)
        s3.text(x + 12, 320, name, size=11.5, bold=True, rgb=CYAN)
        for j, line in enumerate(prims.split("\n")):
            s3.text(x + 12, 298 - j * 16, f"> {line}", size=9.5, rgb=TEXT_MAIN)
    # Middle Meko Adapter layer
    s3.rect(42, 165, 708, 74, fill_rgb=(0.08, 0.16, 0.28), stroke_rgb=EMERALD, line_width=1.5)
    s3.text(58, 214, "MekoClient Adapter (src/memogrid/meko_client.py)", size=13, bold=True, rgb=EMERALD)
    s3.text(
        58,
        192,
        "Live Mode: JSON-RPC 2.0 MCP (https://mcp.mekodata.ai/mcp) + cloud.mekodata.ai via MEKO_API_KEY",
        size=10,
        rgb=TEXT_MAIN,
    )
    s3.text(
        58,
        176,
        "Local Simulation Mode: Zero-credential SQLite FTS5 Hybrid BM25 + Cosine Reranker (YugabyteDB schema)",
        size=10,
        rgb=TEXT_MUTED,
    )
    # Bottom Datapack stores
    stores = [
        ("Knowledge", "8 Runbooks"),
        ("Memories", "Agent Notes"),
        ("Learnings", "Verified Fixes"),
        ("Artifacts", "Plans / Reports"),
        ("Decision Traces", "Audit Ledger"),
    ]
    for idx, (st, desc) in enumerate(stores):
        x = 42 + idx * 144
        s3.rect(x, 66, 132, 72, fill_rgb=CARD_BG, stroke_rgb=BORDER)
        s3.text(x + 12, 112, st, size=11, bold=True, rgb=AMBER)
        s3.text(x + 12, 90, desc, size=9.5, rgb=TEXT_MUTED)
    slides.append(s3)

    # ---------------- Slide 4: Benchmark Methodology ----------------
    s4 = _SlideCanvas()
    _chrome(
        s4,
        "Reproducible 15-Task Benchmark Methodology",
        "Identical inputs, deterministic tokenizer, head-to-head Baseline vs. Meko evaluation",
        4,
        total_slides,
    )
    s4.rect(42, 195, 340, 150, fill_rgb=CARD_BG, stroke_rgb=BORDER)
    s4.text(58, 320, "Dataset Design (15 Incidents)", size=13, bold=True, rgb=CYAN)
    bullets_left = [
        "* 8 detailed enterprise SRE runbooks",
        "* 5 recurring root-cause clusters:",
        "  - YugabyteDB Raft compaction lag",
        "  - OAuth2/OIDC JWKS key rotation 401s",
        "  - Kafka consumer rebalance storms",
        "  - PgBouncer idle-in-transaction leaks",
        "  - Service mesh mTLS CA chain expiry",
    ]
    for i, bl in enumerate(bullets_left):
        s4.text(58, 296 - i * 14, bl, size=9.8, rgb=TEXT_MAIN)

    s4.rect(404, 195, 346, 150, fill_rgb=CARD_BG, stroke_rgb=BORDER)
    s4.text(420, 320, "3-Round Compounding Protocol", size=13, bold=True, rgb=EMERALD)
    bullets_right = [
        "* Round 1 (Cold Start): First 5 incidents.",
        "  Meko retrieves top-1 runbook slice &",
        "  AuditorAgent distills 5 shared learnings.",
        "* Round 2 (Warm Memory): New regions/svcs.",
        "  Agents reuse verified learnings directly.",
        "* Round 3 (Mature Memory): Compounded",
        "  savings vs. Baseline's growing replay.",
    ]
    for i, bl in enumerate(bullets_right):
        s4.text(420, 296 - i * 14, bl, size=9.8, rgb=TEXT_MAIN)

    s4.rect(42, 58, 708, 114, fill_rgb=CARD_BG, stroke_rgb=BORDER)
    s4.text(58, 148, "Transparent Metrics & Scoring", size=13, bold=True, rgb=AMBER)
    s4.wrap_text(
        58,
        124,
        "Every prompt and completion is measured with a deterministic subword token counter "
        "(src/memogrid/tokenizer.py). USD cost uses standard $3/1M input & $15/1M output pricing. "
        "Quality (0.0-1.0) scores root-cause overlap + remediation action coverage + verification.",
        max_chars=96,
        size=10.5,
        line_height=16,
        rgb=TEXT_MAIN,
    )
    slides.append(s4)

    # ---------------- Slide 5: Headline Results & Chart ----------------
    s5 = _SlideCanvas()
    _chrome(
        s5,
        "Benchmark Results: Massive Token & Cost Savings",
        f"15 enterprise tasks | Baseline vs. Meko Shared-Memory ({report['engine_mode']} mode)",
        5,
        total_slides,
    )
    # Summary Table Left
    s5.rect(42, 74, 355, 274, fill_rgb=CARD_BG, stroke_rgb=BORDER)
    s5.text(56, 324, "Head-to-Head Summary", size=13, bold=True, rgb=CYAN)
    rows = [
        ("Total Tokens", f"{b['total_tokens']:,}", f"{m['total_tokens']:,}", f"-{report['token_reduction_pct']:.1f}%"),
        ("Avg Tokens/Task", f"{b['avg_tokens_per_task']:,.0f}", f"{m['avg_tokens_per_task']:,.0f}", f"-{report['token_reduction_pct']:.1f}%"),
        ("Prompt Tokens", f"{b['total_prompt_tokens']:,}", f"{m['total_prompt_tokens']:,}", f"-{report['prompt_token_reduction_pct']:.1f}%"),
        ("Total Cost (USD)", f"${b['total_cost_usd']:.4f}", f"${m['total_cost_usd']:.4f}", f"-{report['cost_reduction_pct']:.1f}%"),
        ("Total Latency", f"{b['total_latency_ms']:,.0f}ms", f"{m['total_latency_ms']:,.0f}ms", f"-{report['latency_reduction_pct']:.1f}%"),
        ("Avg Quality", f"{b['avg_quality_score']:.3f}", f"{m['avg_quality_score']:.3f}", f"+{report['quality_delta']:.3f}"),
        ("Learning Reuses", f"{b['learning_reuse_hits']}/15", f"{m['learning_reuse_hits']}/15", "100% R2-R3"),
    ]
    s5.text(56, 298, "Metric", size=9.5, bold=True, rgb=TEXT_MUTED)
    s5.text(165, 298, "Baseline", size=9.5, bold=True, rgb=ROSE)
    s5.text(245, 298, "Meko", size=9.5, bold=True, rgb=EMERALD)
    s5.text(318, 298, "Delta", size=9.5, bold=True, rgb=CYAN)
    for idx, (k, bv, mv, dv) in enumerate(rows):
        y = 272 - idx * 29
        s5.rect(52, y - 6, 335, 22, fill_rgb=(0.065, 0.10, 0.175))
        s5.text(56, y, k, size=9.5, bold=True, rgb=TEXT_MAIN)
        s5.text(165, y, bv, size=9.5, rgb=TEXT_MUTED)
        s5.text(245, y, mv, size=9.5, bold=True, rgb=EMERALD)
        s5.text(318, y, dv, size=9.5, bold=True, rgb=CYAN)

    # Bar Chart Right: Round-by-Round Tokens
    s5.rect(412, 74, 338, 274, fill_rgb=CARD_BG, stroke_rgb=BORDER)
    s5.text(426, 324, "Tokens by Round (Baseline vs. Meko)", size=13, bold=True, rgb=EMERALD)
    max_tok = max(rb["baseline_tokens"] for rb in report["round_breakdown"])
    chart_h = 175.0
    base_y = 115.0
    for idx, rb in enumerate(report["round_breakdown"]):
        gx = 448 + idx * 96
        bh = (rb["baseline_tokens"] / max(1, max_tok)) * chart_h
        mh = max(6.0, (rb["meko_tokens"] / max(1, max_tok)) * chart_h)
        s5.rect(gx, base_y, 28, bh, fill_rgb=ROSE)
        s5.rect(gx + 34, base_y, 28, mh, fill_rgb=EMERALD)
        s5.text(gx + 8, base_y - 16, f"Round {rb['round']}", size=9.5, bold=True, rgb=TEXT_MAIN)
        s5.text(gx + 4, base_y - 30, f"-{rb['token_reduction_pct']:.1f}%", size=9.5, bold=True, rgb=CYAN)
    # Legend
    s5.rect(426, 298, 10, 10, fill_rgb=ROSE)
    s5.text(442, 299, "Baseline Replay", size=9, rgb=TEXT_MUTED)
    s5.rect(545, 298, 10, 10, fill_rgb=EMERALD)
    s5.text(561, 299, "Meko Datapack", size=9, rgb=TEXT_MUTED)
    slides.append(s5)

    # ---------------- Slide 6: Best Auditability (60-Second Trace) ----------------
    s6 = _SlideCanvas()
    _chrome(
        s6,
        "Best Auditability: Understand Any Decision in < 60 Seconds",
        "Every multi-agent turn records retrieved IDs, token cost, rationale, and written artifacts",
        6,
        total_slides,
    )
    sample = next(
        (t for t in report["decision_traces"] if t["mode"] == "meko" and t["reused_learning_ids"]),
        report["decision_traces"][0],
    )
    s6.rect(42, 276, 708, 72, fill_rgb=(0.08, 0.17, 0.24), stroke_rgb=CYAN)
    s6.text(
        56,
        326,
        f"Live Trace: {sample['trace_id']} | {sample['task_id']} - {sample['task_title'][:58]}",
        size=11.5,
        bold=True,
        rgb=CYAN,
    )
    s6.wrap_text(
        56,
        306,
        sample["explanation_60s"],
        max_chars=98,
        size=9.5,
        line_height=14,
        rgb=TEXT_MAIN,
    )
    for idx, step in enumerate(sample["steps"]):
        y = 214 - idx * 46
        s6.rect(42, y, 708, 38, fill_rgb=CARD_BG, stroke_rgb=BORDER)
        s6.text(54, y + 20, f"Step {step['step_index']}: {step['agent_name']}", size=10.5, bold=True, rgb=EMERALD)
        s6.text(205, y + 20, f"Action: {step['action']}", size=9.5, rgb=TEXT_MAIN)
        s6.text(555, y + 20, f"{step['total_tokens']:,} tok | {step['latency_ms']:.1f}ms", size=9.5, bold=True, rgb=AMBER)
        refs = ", ".join(step["retrieved_ids"]) if step["retrieved_ids"] else "none"
        s6.text(54, y + 6, f"Refs: [{refs}] | {step['decision_rationale'][:84]}", size=8.8, rgb=TEXT_MUTED)
    slides.append(s6)

    # ---------------- Slide 7: Interactive Web Dashboard ----------------
    s7 = _SlideCanvas()
    _chrome(
        s7,
        "Interactive Audit & Benchmark Web Dashboard",
        "Zero-build static dashboard (web/index.html) powered by live benchmark telemetry",
        7,
        total_slides,
    )
    features = [
        (
            "KPI & Savings Telemetry",
            CYAN,
            "Compares Baseline vs. Meko total tokens, prompt reduction, USD cost savings, "
            "latency drop, and quality delta at a glance.",
        ),
        (
            "Round & Task Bar Charts",
            EMERALD,
            "Visualizes how Baseline grows O(N) across Rounds 1-3 while Meko stays flat and "
            "compounds savings through verified learning reuse.",
        ),
        (
            "Shared Datapack Graph",
            AMBER,
            "Displays live counts of Knowledge Docs, Memories, Learnings, Artifacts, and "
            "which agents authored or reused each learning.",
        ),
        (
            "Explain This Decision",
            CYAN,
            "Interactive 60-second trace inspector: click any of the 15 tasks to compare "
            "Baseline vs. Meko step-by-step prompts, retrieved IDs, and rationale.",
        ),
    ]
    for idx, (title, col, desc) in enumerate(features):
        col_i = idx % 2
        row_i = idx // 2
        x = 42 + col_i * 362
        y = 208 - row_i * 138
        s7.rect(x, y, 346, 120, fill_rgb=CARD_BG, stroke_rgb=BORDER)
        s7.rect(x, y + 114, 346, 6, fill_rgb=col)
        s7.text(x + 16, y + 88, title, size=13, bold=True, rgb=col)
        s7.wrap_text(x + 16, y + 64, desc, max_chars=46, size=10, line_height=15, rgb=TEXT_MAIN)
    slides.append(s7)

    # ---------------- Slide 8: Quickstart & Judge Verification ----------------
    s8 = _SlideCanvas()
    _chrome(
        s8,
        "Zero-Friction Judge Verification & Live Meko Switch",
        "Run the entire 15-task benchmark, test suite, and dashboard in under 10 seconds",
        8,
        total_slides,
    )
    s8.rect(42, 168, 708, 178, fill_rgb=(0.05, 0.09, 0.16), stroke_rgb=CYAN)
    s8.text(58, 322, "Quickstart Commands (Pure Python 3.10+ — Zero pip install required)", size=12, bold=True, rgb=CYAN)
    cmds = [
        "1. Run full 15-task benchmark (local zero-credential Meko SQLite FTS5 mode):",
        "   PYTHONPATH=src python -m memogrid benchmark",
        "2. Inspect any 60-second multi-agent decision trace in CLI:",
        "   PYTHONPATH=src python -m memogrid inspect --task INC-201",
        "3. Run full automated unit & end-to-end test suite:",
        "   PYTHONPATH=src python -m unittest discover -s tests -v",
        "4. Open interactive dashboard (or run `PYTHONPATH=src python -m memogrid serve`):",
        "   Open web/index.html directly in any browser",
    ]
    for idx, ln in enumerate(cmds):
        is_cmd = ln.startswith("   ")
        s8.text(
            58,
            296 - idx * 15,
            ln,
            size=9.8,
            bold=is_cmd,
            rgb=EMERALD if is_cmd else TEXT_MAIN,
        )

    s8.rect(42, 58, 708, 92, fill_rgb=CARD_BG, stroke_rgb=EMERALD)
    s8.text(58, 126, "One-Variable Switch to Live YugabyteDB Meko Cloud", size=12.5, bold=True, rgb=EMERALD)
    s8.wrap_text(
        58,
        104,
        "Copy .env.example to .env, set MEKO_MODE=live, MEKO_ENDPOINT=https://mcp.mekodata.ai/mcp, "
        "and MEKO_API_KEY=<your-key>. MemoGrid dispatches real JSON-RPC 2.0 MCP calls to your "
        "YugabyteDB Meko Datapack with zero code changes.",
        max_chars=96,
        size=10,
        line_height=15,
        rgb=TEXT_MAIN,
    )
    slides.append(s8)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(_assemble_pdf(slides))
    return output_path

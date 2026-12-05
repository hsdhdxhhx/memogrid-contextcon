# MemoGrid — Multi-Agent Token-Efficiency & Auditable Shared-Memory Benchmark Engine

> **HackerEarth ContextCon: Remember Everything** | Powered by **YugabyteDB Meko Context Engine**  
> **Target Tracks:** *Token Efficiency — Do More with Fewer Tokens* & *Best Auditability*

**MemoGrid** is a reproducible multi-agent engineering operations engine and benchmark suite that proves how replacing stateless full-context replay with a shared **YugabyteDB Meko Datapack** slashes token consumption by **92.88%**, reduces API costs by **87.18%**, cuts latency by **49.72%**, and improves resolution quality (**+0.0884**) — while giving auditors a complete, human-readable **60-second decision trace** for every single task.

---

## Key Benchmark Results (15 Enterprise Incidents)

Evaluated deterministically on identical inputs across **3 rounds x 5 recurring root-cause clusters** using **4 collaborative agents** (`TriageAgent`, `InvestigatorAgent`, `ResolverAgent`, `AuditorAgent`):

| Metric | Baseline (Stateless Replay) | Meko Shared-Memory Mode | Improvement |
| :--- | ---: | ---: | ---: |
| **Total Tokens (15 tasks)** | 184,575 | 13,147 | **-92.88%** |
| **Prompt Tokens** | 181,050 | 10,064 | **-94.44%** |
| **Avg Tokens / Task** | 12,305.0 | 876.5 | **-92.88%** |
| **Total Latency (ms)** | 19,711.5 | 9,910.7 | **-49.72%** |
| **Estimated Cost (USD)** | \$0.5960 | \$0.0764 | **-\$0.5196 (-87.18%)** |
| **Avg Quality Score (0–1)** | 0.8983 | 0.9867 | **+0.0884** |
| **Cross-Agent Learning Reuses** | 0 / 15 | 10 / 15 | **100% reuse in Rounds 2–3** |

### Round-by-Round Compounding Efficiency

| Round | Baseline Tokens | Meko Tokens | Token Reduction | Learning Hits | Quality (B &rarr; M) |
| :--- | ---: | ---: | ---: | :---: | :---: |
| **Round 1** (Cold Start — Hybrid Runbook Retrieval) | 39,903 | 4,708 | **-88.20%** | 0 / 5 | 0.972 &rarr; **0.980** |
| **Round 2** (Warm Memory — First Learning Reuse) | 61,794 | 4,224 | **-93.16%** | 5 / 5 | 0.873 &rarr; **0.990** |
| **Round 3** (Mature Memory — Compounded Savings) | 82,878 | 4,215 | **-94.91%** | 5 / 5 | 0.850 &rarr; **0.990** |

Full verifiable reports: [`results/benchmark_report.md`](results/benchmark_report.md) and [`results/benchmark_report.json`](results/benchmark_report.json).

---

## Architecture

```mermaid
flowchart TB
    subgraph Agents["4 Specialized Collaborative Agents"]
        T["1. TriageAgent\n(context_search, memory_add)"]
        I["2. InvestigatorAgent\n(search_learnings, memory_search)"]
        R["3. ResolverAgent\n(save_artifact, log_conversation)"]
        A["4. AuditorAgent\n(record_learning, decision_traces, track_token_usage)"]
        T --> I --> R --> A
    end

    subgraph Adapter["MekoClient Adapter (src/memogrid/meko_client.py)"]
        MCP["Live Mode: JSON-RPC 2.0 MCP\nhttps://mcp.mekodata.ai/mcp"]
        SIM["Local Mode: SQLite FTS5 Hybrid\nBM25 + Semantic Reranker"]
    end

    subgraph Datapack["YugabyteDB Meko Datapack (memogrid-enterprise-ops)"]
        KB["Knowledge (8 Runbooks)"]
        MEM["Shared Memories"]
        LRN["Verified Learnings"]
        ART["Versioned Artifacts"]
        TR["Decision Traces & Token Ledger"]
    end

    Agents <--> Adapter
    Adapter <--> Datapack
    TR --> UI["Interactive Audit Dashboard\n(web/index.html)"]
```

### Why 4 Specialized Agents?
1. **`TriageAgent`** — Classifies incoming SRE incidents and queries `context_search` in the shared Meko Datapack *before* invoking LLM reasoning, pulling only the top-1 relevant runbook slice or verified learning instead of dumping all 8 enterprise runbooks.
2. **`InvestigatorAgent`** — Correlates incident logs against `search_learnings` and `memory_search`, incrementing reuse counters whenever a verified cross-agent learning matches a recurring root cause in a new region or service.
3. **`ResolverAgent`** — Synthesizes a compact, verified remediation plan and persists it as a versioned `ArtifactRecord` (`save_artifact`) without replaying raw multi-turn transcripts.
4. **`AuditorAgent`** — Scores resolution quality against an objective rubric, writes a structured 60-second `DecisionTrace` + `track_token_usage` telemetry, and distills new `LearningRecord` entries back into the shared datapack so future agents never solve the same root cause twice.

---

## Zero-Friction Quickstart (Pure Python 3.10+, Zero `pip install`)

Judges can verify every number, run all tests, inspect any 60-second trace, and open the interactive web dashboard in under 10 seconds with zero credentials:

```bash
# 1. Run the full 15-task Baseline vs. Meko benchmark + regenerate reports & PDF deck
PYTHONPATH=src python -m memogrid benchmark

# 2. Inspect any 60-second multi-agent decision trace in the terminal
PYTHONPATH=src python -m memogrid inspect --task INC-201

# 3. Run the complete unit & end-to-end test suite
PYTHONPATH=src python -m unittest discover -s tests -v

# 4. Serve the interactive Audit & Benchmark Web Dashboard (or open web/index.html directly)
PYTHONPATH=src python -m memogrid serve --port 8080
```

> **Windows PowerShell note:** Set `$env:PYTHONPATH="src"` before running `python -m ...`.

---

## Switching to Live YugabyteDB Meko Cloud

`MekoClient` (`src/memogrid/meko_client.py`) reads credentials strictly from environment variables or a local untracked `.env` file (never hardcoded):

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set your live YugabyteDB Meko credentials:
   ```env
   MEKO_MODE=live
   MEKO_ENDPOINT=https://mcp.mekodata.ai/mcp
   MEKO_REST_URL=https://cloud.mekodata.ai/api/v1
   MEKO_API_KEY=<your-meko-api-key>
   MEKO_DATAPACK_ID=memogrid-enterprise-ops
   ```
3. Re-run `PYTHONPATH=src python -m memogrid benchmark`. MemoGrid dispatches real JSON-RPC 2.0 MCP tool calls (`datapacks`, `context_search`, `memory_search`, `memory_add`, `knowledge`, `learnings`, `artifacts`, `decision_traces`, `track_token_usage`) while mirroring to the local audit database for resilience.

---

## Methodology & Reproducibility Note

- **Dataset (`src/memogrid/dataset.py`):** 8 detailed enterprise SRE runbooks + 15 realistic incidents spanning 5 recurring root-cause clusters (*YugabyteDB Raft compaction lag*, *OAuth2/OIDC JWKS key rotation 401 bursts*, *Kafka consumer rebalance storms*, *PgBouncer idle-in-transaction pool exhaustion*, and *Service Mesh mTLS CA chain expiry*) across 3 sequential rounds.
- **Deterministic Token & Cost Accounting (`src/memogrid/tokenizer.py`):** Measures exact prompt and completion payloads for every agent turn using a deterministic subword token estimator and standard frontier-model pricing (\$3.00 / 1M input tokens, \$15.00 / 1M output tokens).
- **Objective Quality Rubric (`src/memogrid/agents.py`):** Evaluates root-cause accuracy, remediation action coverage, verified-learning consistency, and long-context "lost-in-the-middle" degradation.
- **Interactive Dashboard (`web/index.html`):** Visualizes KPI deltas, round-by-round token bar charts, the shared Meko Datapack memory graph, and an interactive **"Explain This Decision"** 60-second trace inspector with Meko vs. Baseline mode toggle.
- **Presentation Deck:** Auto-generated 8-slide widescreen PDF pitch & architecture deck at [`docs/MemoGrid_Presentation.pdf`](docs/MemoGrid_Presentation.pdf).

---

## Repository Layout

```text
contextcon-meko-project/
├── .env.example                    # Safe credential template (local vs. live Meko Cloud)
├── LICENSE                         # MIT License
├── pyproject.toml                  # Python package metadata & CLI script
├── README.md                       # Project documentation & results
├── docs/
│   └── MemoGrid_Presentation.pdf   # 8-slide widescreen architecture & benchmark deck
├── results/
│   ├── benchmark_report.json       # Full machine-readable benchmark & 30 decision traces
│   └── benchmark_report.md         # Human-readable benchmark comparison report
├── src/memogrid/
│   ├── __main__.py                 # CLI: benchmark, inspect, generate-deck, serve
│   ├── agents.py                   # 4 collaborative agents (Baseline & Meko modes)
│   ├── benchmark.py                # 15-task reproducible benchmark runner
│   ├── dataset.py                  # 8 runbooks + 15 enterprise incident tasks
│   ├── meko_client.py              # Live Meko MCP/REST + Local SQLite FTS5 adapter
│   ├── models.py                   # Core domain dataclasses
│   ├── presentation.py             # Pure-Python 8-slide PDF 1.4 deck generator
│   └── tokenizer.py                # Deterministic token counter & USD cost estimator
├── tests/                          # Unit & end-to-end verification tests
└── web/                            # Static Interactive Audit & Benchmark Dashboard
    ├── index.html
    ├── styles.css
    ├── app.js
    └── data.js
```

## License

MIT License — see [`LICENSE`](LICENSE).

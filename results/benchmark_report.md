# MemoGrid Benchmark Report — Baseline vs. YugabyteDB Meko Shared Memory

- **Generated (UTC):** `2026-12-05T09:53:17Z`
- **Engine Mode:** `local` (`memogrid-enterprise-ops`)
- **Tasks Evaluated:** `15` enterprise SRE/support incidents (3 rounds x 5 recurring root-cause clusters)
- **Collaborative Agents:** `4` (`TriageAgent`, `InvestigatorAgent`, `ResolverAgent`, `AuditorAgent`)
- **Recorded Decision Traces:** `30` (15 Meko + 15 Baseline)

## Executive Summary

| Metric | Baseline (Stateless Replay) | Meko Shared-Memory Mode | Delta / Improvement |
| :--- | ---: | ---: | ---: |
| **Total Tokens (15 tasks)** | 184,575 | 13,147 | **-92.88%** |
| **Prompt Tokens** | 181,050 | 10,064 | **-94.44%** |
| **Avg Tokens / Task** | 12,305.0 | 876.5 | **-92.88%** |
| **Total Latency (ms)** | 19,711.5 | 9,910.7 | **-49.72%** |
| **Estimated Cost (USD)** | $0.5960 | $0.0764 | **-$0.5196 (-87.18%)** |
| **Avg Quality Score (0-1)** | 0.8983 | 0.9867 | **+0.0884** |
| **Cross-Agent Learning Hits** | 0 / 15 | 10 / 15 | **+10 reuses** |

## Round-by-Round Compounding Efficiency

| Round | Baseline Tokens | Meko Tokens | Token Reduction | Learning Reuse Hits | Baseline Quality | Meko Quality |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Round 1 (Cold Start — Hybrid Runbook Retrieval) | 39,903 | 4,708 | **-88.20%** | 0 / 5 | 0.972 | 0.980 |
| Round 2 (Warm Memory — First Learning Reuse) | 61,794 | 4,224 | **-93.16%** | 5 / 5 | 0.873 | 0.990 |
| Round 3 (Mature Memory — Compounded Savings) | 82,878 | 4,215 | **-94.91%** | 5 / 5 | 0.850 | 0.990 |

## Per-Task Comparison (15 Tasks)

| Task | Round | Cluster | Baseline Tokens | Meko Tokens | Reduction | Quality (B -> M) | Reused Learning |
| :--- | :---: | :--- | ---: | ---: | ---: | :---: | :--- |
| `INC-101` | R1 | `yb-tserver-raft-lag` | 6,193 | 1,067 | **-82.8%** | 0.98 -> 0.98 | *(distilled new)* |
| `INC-102` | R1 | `oauth-jwks-rotation` | 7,101 | 980 | **-86.2%** | 0.98 -> 0.98 | *(distilled new)* |
| `INC-103` | R1 | `kafka-rebalance-storm` | 7,991 | 851 | **-89.3%** | 0.97 -> 0.98 | *(distilled new)* |
| `INC-104` | R1 | `pg-pool-exhaustion` | 8,886 | 962 | **-89.2%** | 0.97 -> 0.98 | *(distilled new)* |
| `INC-105` | R1 | `tls-mtls-chain-expiry` | 9,732 | 848 | **-91.3%** | 0.96 -> 0.98 | *(distilled new)* |
| `INC-201` | R2 | `yb-tserver-raft-lag` | 10,677 | 873 | **-91.8%** | 0.96 -> 0.99 | lrn-da071730 |
| `INC-202` | R2 | `oauth-jwks-rotation` | 11,522 | 822 | **-92.9%** | 0.83 -> 0.99 | lrn-d644ad73 |
| `INC-203` | R2 | `kafka-rebalance-storm` | 12,363 | 846 | **-93.2%** | 0.82 -> 0.99 | lrn-2727dfa8 |
| `INC-204` | R2 | `pg-pool-exhaustion` | 13,218 | 861 | **-93.5%** | 0.94 -> 0.99 | lrn-c0995b9e |
| `INC-205` | R2 | `tls-mtls-chain-expiry` | 14,014 | 822 | **-94.1%** | 0.81 -> 0.99 | lrn-9e9b6782 |
| `INC-301` | R3 | `yb-tserver-raft-lag` | 14,914 | 872 | **-94.2%** | 0.93 -> 0.99 | lrn-da071730 |
| `INC-302` | R3 | `oauth-jwks-rotation` | 15,747 | 812 | **-94.8%** | 0.80 -> 0.99 | lrn-d644ad73 |
| `INC-303` | R3 | `kafka-rebalance-storm` | 16,582 | 850 | **-94.9%** | 0.80 -> 0.99 | lrn-2727dfa8 |
| `INC-304` | R3 | `pg-pool-exhaustion` | 17,428 | 859 | **-95.1%** | 0.92 -> 0.99 | lrn-c0995b9e |
| `INC-305` | R3 | `tls-mtls-chain-expiry` | 18,207 | 822 | **-95.5%** | 0.80 -> 0.99 | lrn-9e9b6782 |

## Sample 60-Second Auditable Decision Trace

- **Trace ID:** `tr-meko-inc-201` (`INC-201` — Inventory YugabyteDB cluster experiencing leader step-downs in ap-south-1)
- **Summary:** [Meko Mode — Learning Reuse] TriageAgent & InvestigatorAgent queried Meko Datapack `memogrid-enterprise-ops` and immediately matched verified learning `lrn-da071730` (originally solved in INC-101). ResolverAgent produced a 4-step plan (`art-inc-201`) and AuditorAgent verified quality 0.99 in just 873 total tokens ($0.0051).

| Step | Agent | Action | Retrieved IDs | Prompt Tokens | Completion Tokens | Latency (ms) |
| :---: | :--- | :--- | :--- | ---: | ---: | ---: |
| 1 | `TriageAgent` | `meko_context_search_triage` | `lrn-da071730` | 131 | 42 | 162.4 |
| 2 | `InvestigatorAgent` | `meko_learning_reuse_diagnosis` | `lrn-da071730, mem-56bd14d386` | 218 | 47 | 165.4 |
| 3 | `ResolverAgent` | `meko_compact_resolution_and_artifact` | `lrn-da071730, mem-56bd14d386` | 143 | 92 | 208.7 |
| 4 | `AuditorAgent` | `meko_audit_and_learning_writeback` | `lrn-da071730` | 177 | 23 | 131.2 |

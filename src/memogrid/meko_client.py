"""YugabyteDB Meko Context Engine Adapter (Live MCP/REST + Local SQLite FTS5 Simulation).

Reads MEKO_API_KEY and MEKO_ENDPOINT strictly from environment variables or a local
untracked .env file. Never hardcodes credentials.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    ArtifactRecord,
    DecisionTrace,
    KnowledgeDoc,
    LearningRecord,
    MemoryRecord,
)

_WORD_RE = re.compile(r"[a-z0-9_]+")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tokenize_terms(text: str) -> List[str]:
    return [w for w in _WORD_RE.findall(text.lower()) if len(w) >= 2]


def _cosine_similarity(query_terms: List[str], doc_terms: List[str]) -> float:
    if not query_terms or not doc_terms:
        return 0.0
    q_counts = Counter(query_terms)
    d_counts = Counter(doc_terms)
    dot = sum(q_counts[t] * d_counts[t] for t in q_counts if t in d_counts)
    if dot == 0:
        return 0.0
    q_norm = math.sqrt(sum(v * v for v in q_counts.values()))
    d_norm = math.sqrt(sum(v * v for v in d_counts.values()))
    return dot / (q_norm * d_norm)


def _load_dotenv(dotenv_path: Optional[Path] = None) -> None:
    """Minimal, zero-dependency .env loader (does not overwrite existing env vars)."""
    path = dotenv_path or Path.cwd() / ".env"
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class MekoConfig:
    """Configuration for MekoClient loaded strictly from environment variables."""

    mode: str = "local"  # "local" or "live"
    endpoint: str = "https://mcp.mekodata.ai/mcp"
    rest_url: str = "https://cloud.mekodata.ai/api/v1"
    api_key: str = ""
    datapack_id: str = "memogrid-enterprise-ops"
    local_db_path: str = "results/meko_local_datapack.db"
    timeout_seconds: float = 15.0

    @classmethod
    def from_env(cls, dotenv_path: Optional[Path] = None) -> "MekoConfig":
        _load_dotenv(dotenv_path)
        api_key = os.getenv("MEKO_API_KEY", "").strip()
        requested_mode = os.getenv("MEKO_MODE", "local").strip().lower()
        mode = "live" if (requested_mode == "live" and api_key) else "local"
        return cls(
            mode=mode,
            endpoint=os.getenv("MEKO_ENDPOINT", "https://mcp.mekodata.ai/mcp").strip(),
            rest_url=os.getenv(
                "MEKO_REST_URL", "https://cloud.mekodata.ai/api/v1"
            ).strip(),
            api_key=api_key,
            datapack_id=os.getenv(
                "MEKO_DATAPACK_ID", "memogrid-enterprise-ops"
            ).strip(),
            local_db_path=os.getenv(
                "MEKO_LOCAL_DB", "results/meko_local_datapack.db"
            ).strip(),
        )


class MekoClient:
    """Unified YugabyteDB Meko Context Engine adapter.

    Provides all core Meko primitives:
      - datapacks (ensure_datapack, list_datapacks)
      - context_search (hybrid FTS5 + semantic rerank across knowledge, memories, learnings)
      - memory_search / memory_add
      - knowledge_upsert
      - log_conversation
      - record_learning / search_learnings / increment_learning_reuse
      - save_artifact
      - record_decision_trace / get_decision_traces
      - track_token_usage

    In "live" mode, dispatches JSON-RPC 2.0 MCP tool calls to MEKO_ENDPOINT
    (e.g. https://mcp.mekodata.ai/mcp) with Bearer MEKO_API_KEY authentication,
    mirroring to the local SQLite store for offline auditability and seamless fallback.
    """

    def __init__(self, config: Optional[MekoConfig] = None) -> None:
        self.config = config or MekoConfig.from_env()
        self._rpc_id = 0
        self._conn = self._init_local_db(self.config.local_db_path)

    @property
    def is_live(self) -> bool:
        return self.config.mode == "live" and bool(self.config.api_key)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _init_local_db(self, db_path: str) -> sqlite3.Connection:
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS datapacks (
                datapack_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memories (
                memory_id TEXT PRIMARY KEY,
                datapack_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                memory_id UNINDEXED,
                datapack_id UNINDEXED,
                content,
                tags,
                category
            );

            CREATE TABLE IF NOT EXISTS knowledge (
                doc_id TEXT PRIMARY KEY,
                datapack_id TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                source TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                doc_id UNINDEXED,
                datapack_id UNINDEXED,
                title,
                content,
                tags
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datapack_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                tokens INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS learnings (
                learning_id TEXT PRIMARY KEY,
                datapack_id TEXT NOT NULL,
                cluster TEXT NOT NULL,
                error_signature TEXT NOT NULL,
                root_cause TEXT NOT NULL,
                verified_fix_json TEXT NOT NULL,
                authored_by TEXT NOT NULL,
                confidence REAL NOT NULL,
                source_task_id TEXT NOT NULL,
                reuse_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS learnings_fts USING fts5(
                learning_id UNINDEXED,
                datapack_id UNINDEXED,
                cluster,
                error_signature,
                root_cause,
                verified_fix
            );

            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                datapack_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                title TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                content TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS decision_traces (
                trace_id TEXT PRIMARY KEY,
                datapack_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                round_num INTEGER NOT NULL,
                total_tokens INTEGER NOT NULL,
                quality_score REAL NOT NULL,
                trace_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS token_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datapack_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                mode TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL,
                completion_tokens INTEGER NOT NULL,
                total_tokens INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                cost_usd REAL NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
        return conn

    # ------------------------------------------------------------------
    # Live Meko MCP / REST transport
    # ------------------------------------------------------------------
    def _call_mcp_tool(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Invoke a Meko MCP tool via JSON-RPC 2.0 over HTTP when MEKO_MODE=live."""
        if not self.is_live:
            return None
        self._rpc_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._rpc_id,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.config.endpoint,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
                "User-Agent": "MemoGrid/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw)
                return parsed.get("result")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            # Graceful fallback to local mirrored YugabyteDB-compatible store
            return None

    # ------------------------------------------------------------------
    # Datapack management
    # ------------------------------------------------------------------
    def ensure_datapack(
        self, datapack_id: str, name: str, description: str = ""
    ) -> Dict[str, Any]:
        now = _utc_now()
        self._call_mcp_tool(
            "datapacks",
            {
                "action": "create_or_get",
                "datapack_id": datapack_id,
                "name": name,
                "description": description,
            },
        )
        self._conn.execute(
            """
            INSERT OR IGNORE INTO datapacks (datapack_id, name, description, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (datapack_id, name, description, now),
        )
        self._conn.commit()
        return {
            "datapack_id": datapack_id,
            "name": name,
            "description": description,
            "mode": self.config.mode,
        }

    def list_datapacks(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT datapack_id, name, description, created_at FROM datapacks ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def reset_datapack(self, datapack_id: str) -> None:
        """Clear all records for a datapack to guarantee reproducible benchmark runs."""
        for table in (
            "memories",
            "memories_fts",
            "knowledge",
            "knowledge_fts",
            "conversations",
            "learnings",
            "learnings_fts",
            "artifacts",
            "decision_traces",
            "token_usage",
        ):
            self._conn.execute(
                f"DELETE FROM {table} WHERE datapack_id = ?", (datapack_id,)
            )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Knowledge base (Runbooks, Docs, Policies)
    # ------------------------------------------------------------------
    def knowledge_upsert(self, datapack_id: str, doc: KnowledgeDoc) -> str:
        now = _utc_now()
        tags_str = " ".join(doc.tags)
        self._call_mcp_tool(
            "knowledge",
            {
                "action": "upsert",
                "datapack_id": datapack_id,
                "doc_id": doc.doc_id,
                "title": doc.title,
                "category": doc.category,
                "content": doc.content,
                "tags": doc.tags,
            },
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO knowledge
                (doc_id, datapack_id, title, category, content, tags_json, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.doc_id,
                datapack_id,
                doc.title,
                doc.category,
                doc.content,
                json.dumps(doc.tags),
                doc.source,
                now,
            ),
        )
        self._conn.execute(
            "DELETE FROM knowledge_fts WHERE doc_id = ? AND datapack_id = ?",
            (doc.doc_id, datapack_id),
        )
        self._conn.execute(
            """
            INSERT INTO knowledge_fts (doc_id, datapack_id, title, content, tags)
            VALUES (?, ?, ?, ?, ?)
            """,
            (doc.doc_id, datapack_id, doc.title, doc.content, tags_str),
        )
        self._conn.commit()
        return doc.doc_id

    # ------------------------------------------------------------------
    # Shared Memories
    # ------------------------------------------------------------------
    def memory_add(
        self,
        datapack_id: str,
        agent_name: str,
        category: str,
        content: str,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryRecord:
        tags = tags or []
        metadata = metadata or {}
        now = _utc_now()
        digest = hashlib.sha256(
            f"{datapack_id}:{agent_name}:{category}:{content}".encode("utf-8")
        ).hexdigest()[:10]
        memory_id = f"mem-{digest}"

        self._call_mcp_tool(
            "memory_add",
            {
                "datapack_id": datapack_id,
                "memory_id": memory_id,
                "agent": agent_name,
                "category": category,
                "content": content,
                "tags": tags,
                "metadata": metadata,
            },
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO memories
                (memory_id, datapack_id, agent_name, category, content, tags_json, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                datapack_id,
                agent_name,
                category,
                content,
                json.dumps(tags),
                json.dumps(metadata),
                now,
            ),
        )
        self._conn.execute(
            "DELETE FROM memories_fts WHERE memory_id = ? AND datapack_id = ?",
            (memory_id, datapack_id),
        )
        self._conn.execute(
            """
            INSERT INTO memories_fts (memory_id, datapack_id, content, tags, category)
            VALUES (?, ?, ?, ?, ?)
            """,
            (memory_id, datapack_id, content, " ".join(tags), category),
        )
        self._conn.commit()
        return MemoryRecord(
            memory_id=memory_id,
            datapack_id=datapack_id,
            agent_name=agent_name,
            category=category,
            content=content,
            tags=tags,
            metadata=metadata,
            created_at=now,
        )

    def _build_fts_query(self, query: str) -> str:
        terms = _tokenize_terms(query)
        if not terms:
            return ""
        # Deduplicate preserving order, limit to top 12 informative terms
        seen: List[str] = []
        for t in terms:
            if t not in seen:
                seen.append(t)
            if len(seen) >= 12:
                break
        return " OR ".join(f'"{t}"' for t in seen)

    def memory_search(
        self,
        datapack_id: str,
        query: str,
        top_k: int = 4,
        category: Optional[str] = None,
    ) -> List[MemoryRecord]:
        self._call_mcp_tool(
            "memory_search",
            {
                "datapack_id": datapack_id,
                "query": query,
                "top_k": top_k,
                "category": category,
            },
        )
        fts_query = self._build_fts_query(query)
        q_terms = _tokenize_terms(query)
        scored: List[Tuple[float, MemoryRecord]] = []

        if fts_query:
            sql = """
                SELECT m.memory_id, m.datapack_id, m.agent_name, m.category,
                       m.content, m.tags_json, m.metadata_json, m.created_at,
                       bm25(memories_fts) AS bm25_rank
                FROM memories_fts f
                JOIN memories m ON m.memory_id = f.memory_id AND m.datapack_id = f.datapack_id
                WHERE memories_fts MATCH ? AND m.datapack_id = ?
            """
            params: List[Any] = [fts_query, datapack_id]
            if category:
                sql += " AND m.category = ?"
                params.append(category)
            sql += " LIMIT 25"
            rows = self._conn.execute(sql, params).fetchall()
            for r in rows:
                tags = json.loads(r["tags_json"])
                doc_terms = _tokenize_terms(
                    f"{r['content']} {' '.join(tags)} {r['category']}"
                )
                sem = _cosine_similarity(q_terms, doc_terms)
                # bm25 in SQLite FTS5 is negative (more negative = better)
                kw_score = 1.0 / (1.0 + abs(float(r["bm25_rank"])))
                hybrid = round(0.55 * sem + 0.45 * kw_score, 4)
                scored.append(
                    (
                        hybrid,
                        MemoryRecord(
                            memory_id=r["memory_id"],
                            datapack_id=r["datapack_id"],
                            agent_name=r["agent_name"],
                            category=r["category"],
                            content=r["content"],
                            tags=tags,
                            metadata=json.loads(r["metadata_json"]),
                            created_at=r["created_at"],
                            score=hybrid,
                        ),
                    )
                )
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    # ------------------------------------------------------------------
    # Learnings (Cross-Agent Distilled Knowledge)
    # ------------------------------------------------------------------
    def record_learning(
        self, datapack_id: str, learning: LearningRecord
    ) -> LearningRecord:
        now = learning.created_at or _utc_now()
        learning.created_at = now
        self._call_mcp_tool(
            "learnings",
            {
                "action": "record",
                "datapack_id": datapack_id,
                "learning": learning.to_dict(),
            },
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO learnings
                (learning_id, datapack_id, cluster, error_signature, root_cause,
                 verified_fix_json, authored_by, confidence, source_task_id,
                 reuse_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                learning.learning_id,
                datapack_id,
                learning.cluster,
                learning.error_signature,
                learning.root_cause,
                json.dumps(learning.verified_fix),
                learning.authored_by,
                learning.confidence,
                learning.source_task_id,
                learning.reuse_count,
                now,
            ),
        )
        self._conn.execute(
            "DELETE FROM learnings_fts WHERE learning_id = ? AND datapack_id = ?",
            (learning.learning_id, datapack_id),
        )
        self._conn.execute(
            """
            INSERT INTO learnings_fts
                (learning_id, datapack_id, cluster, error_signature, root_cause, verified_fix)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                learning.learning_id,
                datapack_id,
                learning.cluster,
                learning.error_signature,
                learning.root_cause,
                " ".join(learning.verified_fix),
            ),
        )
        self._conn.commit()
        return learning

    def search_learnings(
        self,
        datapack_id: str,
        query: str,
        cluster: Optional[str] = None,
        top_k: int = 3,
    ) -> List[Tuple[float, LearningRecord]]:
        q_terms = _tokenize_terms(query)
        fts_query = self._build_fts_query(query)
        results: Dict[str, Tuple[float, LearningRecord]] = {}

        # 1) Exact cluster boost if available
        if cluster:
            rows = self._conn.execute(
                "SELECT * FROM learnings WHERE datapack_id = ? AND cluster = ?",
                (datapack_id, cluster),
            ).fetchall()
            for r in rows:
                rec = self._row_to_learning(r)
                doc_terms = _tokenize_terms(
                    f"{rec.cluster} {rec.error_signature} {rec.root_cause} {' '.join(rec.verified_fix)}"
                )
                score = round(0.65 + 0.35 * _cosine_similarity(q_terms, doc_terms), 4)
                results[rec.learning_id] = (score, rec)

        # 2) Hybrid FTS5 + cosine search
        if fts_query:
            rows = self._conn.execute(
                """
                SELECT l.*, bm25(learnings_fts) AS bm25_rank
                FROM learnings_fts f
                JOIN learnings l ON l.learning_id = f.learning_id AND l.datapack_id = f.datapack_id
                WHERE learnings_fts MATCH ? AND l.datapack_id = ?
                LIMIT 15
                """,
                (fts_query, datapack_id),
            ).fetchall()
            for r in rows:
                rec = self._row_to_learning(r)
                doc_terms = _tokenize_terms(
                    f"{rec.cluster} {rec.error_signature} {rec.root_cause} {' '.join(rec.verified_fix)}"
                )
                sem = _cosine_similarity(q_terms, doc_terms)
                kw = 1.0 / (1.0 + abs(float(r["bm25_rank"])))
                score = round(0.6 * sem + 0.4 * kw, 4)
                if rec.learning_id not in results or score > results[rec.learning_id][0]:
                    results[rec.learning_id] = (score, rec)

        ranked = sorted(results.values(), key=lambda x: x[0], reverse=True)
        return ranked[:top_k]

    def increment_learning_reuse(self, learning_id: str) -> None:
        self._conn.execute(
            "UPDATE learnings SET reuse_count = reuse_count + 1 WHERE learning_id = ?",
            (learning_id,),
        )
        self._conn.commit()

    def _row_to_learning(self, r: sqlite3.Row) -> LearningRecord:
        return LearningRecord(
            learning_id=r["learning_id"],
            datapack_id=r["datapack_id"],
            cluster=r["cluster"],
            error_signature=r["error_signature"],
            root_cause=r["root_cause"],
            verified_fix=json.loads(r["verified_fix_json"]),
            authored_by=r["authored_by"],
            confidence=float(r["confidence"]),
            source_task_id=r["source_task_id"],
            reuse_count=int(r["reuse_count"]),
            created_at=r["created_at"],
        )

    # ------------------------------------------------------------------
    # Unified Hybrid Context Search (Meko core primitive)
    # ------------------------------------------------------------------
    def context_search(
        self,
        datapack_id: str,
        query: str,
        top_k: int = 4,
        cluster_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Hybrid search across learnings, knowledge docs, and shared memories."""
        self._call_mcp_tool(
            "context_search",
            {
                "datapack_id": datapack_id,
                "query": query,
                "top_k": top_k,
            },
        )
        q_terms = _tokenize_terms(query)
        fts_query = self._build_fts_query(query)

        # Search knowledge docs
        knowledge_hits: List[Dict[str, Any]] = []
        if fts_query:
            rows = self._conn.execute(
                """
                SELECT k.*, bm25(knowledge_fts) AS bm25_rank
                FROM knowledge_fts f
                JOIN knowledge k ON k.doc_id = f.doc_id AND k.datapack_id = f.datapack_id
                WHERE knowledge_fts MATCH ? AND k.datapack_id = ?
                LIMIT 15
                """,
                (fts_query, datapack_id),
            ).fetchall()
            for r in rows:
                tags = json.loads(r["tags_json"])
                doc_terms = _tokenize_terms(
                    f"{r['title']} {r['content']} {' '.join(tags)}"
                )
                sem = _cosine_similarity(q_terms, doc_terms)
                kw = 1.0 / (1.0 + abs(float(r["bm25_rank"])))
                score = round(0.6 * sem + 0.4 * kw, 4)
                # Extract only the compact relevant excerpt (~450 chars) instead of raw doc dump
                excerpt = self._extract_relevant_excerpt(r["content"], q_terms)
                knowledge_hits.append(
                    {
                        "id": r["doc_id"],
                        "type": "knowledge",
                        "title": r["title"],
                        "category": r["category"],
                        "score": score,
                        "excerpt": excerpt,
                    }
                )
        knowledge_hits.sort(key=lambda x: x["score"], reverse=True)

        # Search learnings
        learning_hits = [
            {
                "id": rec.learning_id,
                "type": "learning",
                "cluster": rec.cluster,
                "score": score,
                "root_cause": rec.root_cause,
                "verified_fix": rec.verified_fix,
                "source_task_id": rec.source_task_id,
                "reuse_count": rec.reuse_count,
            }
            for score, rec in self.search_learnings(
                datapack_id, query, cluster=cluster_hint, top_k=2
            )
            if score >= 0.35
        ]

        # Search memories
        memory_hits = [
            {
                "id": m.memory_id,
                "type": "memory",
                "agent_name": m.agent_name,
                "category": m.category,
                "score": m.score,
                "content": m.content,
            }
            for m in self.memory_search(datapack_id, query, top_k=3)
            if m.score >= 0.25
        ]

        return {
            "datapack_id": datapack_id,
            "query": query,
            "learnings": learning_hits[:2],
            "knowledge": knowledge_hits[: min(2, top_k)],
            "memories": memory_hits[:2],
        }

    def _extract_relevant_excerpt(
        self, content: str, query_terms: List[str], max_chars: int = 460
    ) -> str:
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
        if not paragraphs:
            return content[:max_chars]
        scored = sorted(
            paragraphs,
            key=lambda p: _cosine_similarity(query_terms, _tokenize_terms(p)),
            reverse=True,
        )
        selected = "\n".join(scored[:2])
        return selected[:max_chars]

    # ------------------------------------------------------------------
    # Conversations, Artifacts, Decision Traces, Token Tracking
    # ------------------------------------------------------------------
    def log_conversation(
        self,
        datapack_id: str,
        task_id: str,
        agent_name: str,
        role: str,
        message: str,
        tokens: int,
    ) -> None:
        now = _utc_now()
        self._conn.execute(
            """
            INSERT INTO conversations
                (datapack_id, task_id, agent_name, role, message, tokens, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (datapack_id, task_id, agent_name, role, message, tokens, now),
        )
        self._conn.commit()

    def save_artifact(
        self, datapack_id: str, artifact: ArtifactRecord
    ) -> ArtifactRecord:
        now = artifact.created_at or _utc_now()
        artifact.created_at = now
        self._call_mcp_tool(
            "artifacts",
            {
                "action": "save",
                "datapack_id": datapack_id,
                "artifact": artifact.to_dict(),
            },
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO artifacts
                (artifact_id, datapack_id, task_id, title, artifact_type, content, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                artifact.artifact_id,
                datapack_id,
                artifact.task_id,
                artifact.title,
                artifact.artifact_type,
                artifact.content,
                artifact.created_by,
                now,
            ),
        )
        self._conn.commit()
        return artifact

    def record_decision_trace(self, trace: DecisionTrace) -> str:
        now = _utc_now()
        self._call_mcp_tool(
            "decision_traces",
            {"action": "record", "datapack_id": trace.datapack_id, "trace": trace.to_dict()},
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO decision_traces
                (trace_id, datapack_id, task_id, mode, round_num, total_tokens,
                 quality_score, trace_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace.trace_id,
                trace.datapack_id,
                trace.task_id,
                trace.mode,
                trace.round_num,
                trace.total_tokens,
                trace.quality_score,
                json.dumps(trace.to_dict()),
                now,
            ),
        )
        self._conn.commit()
        return trace.trace_id

    def track_token_usage(
        self,
        datapack_id: str,
        task_id: str,
        agent_name: str,
        mode: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
        cost_usd: float,
    ) -> None:
        total = prompt_tokens + completion_tokens
        now = _utc_now()
        self._call_mcp_tool(
            "track_token_usage",
            {
                "datapack_id": datapack_id,
                "task_id": task_id,
                "agent_name": agent_name,
                "mode": mode,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total,
                "latency_ms": latency_ms,
                "cost_usd": cost_usd,
            },
        )
        self._conn.execute(
            """
            INSERT INTO token_usage
                (datapack_id, task_id, agent_name, mode, prompt_tokens,
                 completion_tokens, total_tokens, latency_ms, cost_usd, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datapack_id,
                task_id,
                agent_name,
                mode,
                prompt_tokens,
                completion_tokens,
                total,
                latency_ms,
                cost_usd,
                now,
            ),
        )
        self._conn.commit()

    def get_datapack_snapshot(self, datapack_id: str) -> Dict[str, Any]:
        """Return counts and graph nodes/edges for the shared datapack dashboard."""
        counts: Dict[str, int] = {}
        for table in (
            "knowledge",
            "memories",
            "learnings",
            "artifacts",
            "conversations",
            "decision_traces",
            "token_usage",
        ):
            row = self._conn.execute(
                f"SELECT COUNT(*) AS c FROM {table} WHERE datapack_id = ?",
                (datapack_id,),
            ).fetchone()
            counts[table] = int(row["c"]) if row else 0

        learnings = [
            self._row_to_learning(r).to_dict()
            for r in self._conn.execute(
                "SELECT * FROM learnings WHERE datapack_id = ? ORDER BY reuse_count DESC",
                (datapack_id,),
            ).fetchall()
        ]
        knowledge = [
            {
                "doc_id": r["doc_id"],
                "title": r["title"],
                "category": r["category"],
            }
            for r in self._conn.execute(
                "SELECT doc_id, title, category FROM knowledge WHERE datapack_id = ? ORDER BY doc_id",
                (datapack_id,),
            ).fetchall()
        ]
        return {
            "datapack_id": datapack_id,
            "engine_mode": self.config.mode,
            "counts": counts,
            "learnings": learnings,
            "knowledge_docs": knowledge,
        }

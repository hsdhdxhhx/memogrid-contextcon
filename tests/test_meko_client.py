"""Unit tests for the YugabyteDB Meko Context Engine adapter."""

from __future__ import annotations

import os
import unittest

from memogrid.meko_client import MekoClient, MekoConfig
from memogrid.models import ArtifactRecord, KnowledgeDoc, LearningRecord


class TestMekoClient(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = MekoConfig(
            mode="local",
            datapack_id="test-dp",
            local_db_path=":memory:",
        )
        self.client = MekoClient(self.cfg)
        self.client.ensure_datapack("test-dp", "Test Datapack", "Unit test workspace")

    def tearDown(self) -> None:
        self.client.close()

    def test_datapack_listing(self) -> None:
        dps = self.client.list_datapacks()
        self.assertEqual(len(dps), 1)
        self.assertEqual(dps[0]["datapack_id"], "test-dp")

    def test_knowledge_and_hybrid_context_search(self) -> None:
        doc = KnowledgeDoc(
            doc_id="kb-1",
            title="YugabyteDB Raft Compaction Lag",
            category="database",
            tags=["yugabytedb", "raft", "compaction"],
            content=(
                "RocksDB SST compaction backpressure saturating NVMe IOPS causes "
                "RaftGroup::AppendEntries timeout > 1500ms on yb-tserver nodes."
            ),
        )
        self.client.knowledge_upsert("test-dp", doc)
        res = self.client.context_search("test-dp", "RaftGroup AppendEntries compaction", top_k=2)
        self.assertEqual(len(res["knowledge"]), 1)
        self.assertEqual(res["knowledge"][0]["id"], "kb-1")
        self.assertGreater(res["knowledge"][0]["score"], 0.2)

    def test_memory_add_and_search(self) -> None:
        rec = self.client.memory_add(
            datapack_id="test-dp",
            agent_name="TriageAgent",
            category="triage",
            content="JWTVerificationError unknown kid rsa-2026-q4 on eu-west gateway",
            tags=["oauth2", "jwks", "401"],
        )
        self.assertTrue(rec.memory_id.startswith("mem-"))
        hits = self.client.memory_search("test-dp", "unknown kid jwks", top_k=3)
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0].memory_id, rec.memory_id)

    def test_learning_record_search_and_reuse(self) -> None:
        lrn = LearningRecord(
            learning_id="lrn-test01",
            datapack_id="test-dp",
            cluster="kafka-rebalance-storm",
            error_signature="CommitFailedException max.poll.interval.ms exceeded",
            root_cause="Slow webhook HTTP handlers exceeding max.poll.interval.ms",
            verified_fix=["Use CooperativeStickyAssignor", "Lower max.poll.records"],
            authored_by="AuditorAgent",
            confidence=0.96,
            source_task_id="INC-103",
        )
        self.client.record_learning("test-dp", lrn)
        hits = self.client.search_learnings(
            "test-dp", "CommitFailedException max.poll.interval.ms", cluster="kafka-rebalance-storm"
        )
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][1].learning_id, "lrn-test01")

        self.client.increment_learning_reuse("lrn-test01")
        snap = self.client.get_datapack_snapshot("test-dp")
        self.assertEqual(snap["counts"]["learnings"], 1)
        self.assertEqual(snap["learnings"][0]["reuse_count"], 1)

    def test_artifact_and_token_tracking(self) -> None:
        art = ArtifactRecord(
            artifact_id="art-inc-101",
            datapack_id="test-dp",
            task_id="INC-101",
            title="Remediation Plan",
            artifact_type="remediation_plan",
            content="1. Throttle compaction",
            created_by="ResolverAgent",
        )
        self.client.save_artifact("test-dp", art)
        self.client.track_token_usage(
            datapack_id="test-dp",
            task_id="INC-101",
            agent_name="ResolverAgent",
            mode="meko",
            prompt_tokens=120,
            completion_tokens=45,
            latency_ms=150.0,
            cost_usd=0.001035,
        )
        snap = self.client.get_datapack_snapshot("test-dp")
        self.assertEqual(snap["counts"]["artifacts"], 1)
        self.assertEqual(snap["counts"]["token_usage"], 1)

    def test_config_defaults_to_local_without_api_key(self) -> None:
        prev_mode = os.environ.pop("MEKO_MODE", None)
        prev_key = os.environ.pop("MEKO_API_KEY", None)
        try:
            cfg = MekoConfig.from_env()
            self.assertEqual(cfg.mode, "local")
            self.assertEqual(cfg.api_key, "")
        finally:
            if prev_mode is not None:
                os.environ["MEKO_MODE"] = prev_mode
            if prev_key is not None:
                os.environ["MEKO_API_KEY"] = prev_key


if __name__ == "__main__":
    unittest.main()

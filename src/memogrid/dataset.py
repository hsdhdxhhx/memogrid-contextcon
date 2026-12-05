"""Realistic synthetic enterprise SRE/support dataset (15 tasks + 8 runbooks).

Designed for deterministic, reproducible benchmarking of stateless context replay
(Baseline) versus YugabyteDB Meko shared-memory retrieval (Meko Mode).
"""

from __future__ import annotations

from typing import List

from .models import KnowledgeDoc, SupportTask


def get_enterprise_knowledge_docs() -> List[KnowledgeDoc]:
    """Return 8 detailed enterprise runbooks stored in the Meko Datapack."""
    return [
        KnowledgeDoc(
            doc_id="kb-yb-raft-01",
            title="YugabyteDB Raft Consensus Lag & Tablet Compaction Runbook",
            category="database",
            tags=["yugabytedb", "raft", "tserver", "compaction", "latency", "p99"],
            content=(
                "Overview: YugabyteDB clusters experiencing elevated p99 read/write latency "
                "accompanied by Raft append-entries timeout warnings on yb-tserver nodes "
                "are typically caused by RocksDB SST compaction backpressure saturating NVMe IOPS.\n\n"
                "Root Cause Signature: Error `RaftGroup::AppendEntries timeout > 1500ms` combined "
                "with `rocksdb_pending_compaction_bytes` exceeding 32GB and leader lease step-downs "
                "across availability zones.\n\n"
                "Verified Remediation Steps:\n"
                "1. Inspect yb-tserver `/metrics` for `rocksdb_num_files_at_level0` > 12 and NVMe queue depth.\n"
                "2. Temporarily throttle background compaction via `yb-ts-cli set_flag rocksdb_max_background_compactions 4`.\n"
                "3. Rebalance tablet leaders away from the saturated AZ using `yb-admin set_preferred_zones`.\n"
                "4. Schedule permanent storage IOPS tier upgrade or increase tablet splitting threshold.\n\n"
                "Post-Incident Verification: Confirm p99 write latency drops below 25ms and zero "
                "leader elections occur over a 15-minute observation window. Archive metrics snapshot "
                "to the incident datapack for future multi-agent recall."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-auth-jwks-02",
            title="OAuth2 / OIDC JWKS Key Rotation & 401 Burst Mitigation",
            category="security-auth",
            tags=["oauth2", "jwks", "jwt", "401", "kid", "gateway", "cache"],
            content=(
                "Overview: Sudden spikes in HTTP 401 Unauthorized responses across API Gateway "
                "instances immediately following an Identity Provider signing-key rotation are caused "
                "by stale in-memory JWKS caches rejecting tokens signed with the newly published `kid`.\n\n"
                "Root Cause Signature: Log pattern `JWTVerificationError: unknown kid` or "
                "`JWKS key lookup miss` on edge gateway pods while IdP `/well-known/jwks.json` "
                "already serves the rotated RSA/ECDSA public key.\n\n"
                "Verified Remediation Steps:\n"
                "1. Verify the new `kid` is present at the IdP `.well-known/jwks.json` endpoint.\n"
                "2. Trigger immediate JWKS cache invalidation across gateway pods via admin refresh hook.\n"
                "3. Enable stale-while-revalidate and unknown-kid eager refetch with 60s rate-limit guard.\n"
                "4. Configure dual-key overlap window (>= 24h) in IdP rotation policy before retiring old keys.\n\n"
                "Post-Incident Verification: Verify 401 error rate returns below 0.05% across all edge "
                "regions and record the cache TTL configuration in the shared engineering datapack."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-kafka-rebalance-03",
            title="Kafka Consumer Group Rebalance Storm & Duplicate Webhook Prevention",
            category="messaging",
            tags=["kafka", "rebalance", "consumer", "poll", "webhook", "idempotency"],
            content=(
                "Overview: Payment and order-fulfillment pipelines suffer consumer lag spikes and "
                "duplicate downstream webhook deliveries when slow batch handlers exceed "
                "`max.poll.interval.ms`, forcing continuous Kafka consumer group rebalances.\n\n"
                "Root Cause Signature: `CommitFailedException: member revoked` and "
                "`Leaving group due to max.poll.interval.ms exceeded` accompanied by repeated "
                "offset resets and duplicate delivery alerts.\n\n"
                "Verified Remediation Steps:\n"
                "1. Switch partition assignment strategy to `CooperativeStickyAssignor` to eliminate stop-the-world pauses.\n"
                "2. Reduce `max.poll.records` from 500 to 100 and raise `max.poll.interval.ms` to 600000ms.\n"
                "3. Enforce idempotency keys (`event_id` unique constraint) in the webhook sink table.\n"
                "4. Offload blocking third-party HTTP calls to an async worker queue with dead-letter retry.\n\n"
                "Post-Incident Verification: Confirm consumer group state stays `Stable` for 30 minutes "
                "and zero duplicate webhook deliveries appear in audit logs."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-pg-pool-04",
            title="PostgreSQL / YSQL Connection Pool Exhaustion & Idle-in-Transaction Leaks",
            category="database",
            tags=["postgres", "ysql", "pgbouncer", "pool", "idle-in-transaction", "timeout"],
            content=(
                "Overview: Microservices throwing `PoolTimeoutError: connection pool exhausted` "
                "under moderate traffic are frequently caused by ORM sessions left `idle in transaction` "
                "after unhandled exceptions or slow external HTTP calls inside a DB transaction block.\n\n"
                "Root Cause Signature: `pg_stat_activity` shows >80% of connections in state "
                "`idle in transaction` for >60s while `PgBouncer` wait queue grows monotonically.\n\n"
                "Verified Remediation Steps:\n"
                "1. Terminate leaked sessions older than 120s using `pg_terminate_backend` on idle-in-transaction PIDs.\n"
                "2. Set database-level `idle_in_transaction_session_timeout = '30s'` as a hard guardrail.\n"
                "3. Refactor application code to move external HTTP/RPC calls outside open SQL transactions.\n"
                "4. Switch PgBouncer pool_mode to `transaction` and cap per-service `max_client_conn`.\n\n"
                "Post-Incident Verification: Confirm active pool utilization drops below 40% and "
                "zero `idle in transaction` sessions persist longer than 5 seconds."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-tls-mtls-05",
            title="Service Mesh mTLS Intermediate CA Expiry & Handshake Failures",
            category="networking-security",
            tags=["mtls", "tls", "x509", "certificate", "istio", "envoy", "handshake"],
            content=(
                "Overview: Inter-service RPC failures with `x509: certificate signed by unknown authority` "
                "or `SSL_ERROR_SSL: certificate verify failed` occur when an intermediate mTLS CA "
                "rotates without propagating the updated trust bundle to legacy sidecar proxies.\n\n"
                "Root Cause Signature: Envoy/sidecar logs emit `TLS error: 268435581 CERTIFICATE_VERIFY_FAILED` "
                "only between workloads on different trust-bundle generations.\n\n"
                "Verified Remediation Steps:\n"
                "1. Inspect leaf and intermediate cert chains with `openssl s_client -showcerts` to confirm CA mismatch.\n"
                "2. Publish dual-root trust bundle containing both old and new intermediate CAs to all namespaces.\n"
                "3. Trigger rolling restart of stale sidecar proxies so SDS reloads the merged trust store.\n"
                "4. Add automated Prometheus alert for certificate expiry < 14 days and trust-bundle drift.\n\n"
                "Post-Incident Verification: Confirm 100% mTLS handshake success across mesh telemetry "
                "and validate certificate chain parity across all clusters."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-cdn-cache-06",
            title="Edge CDN Cache Stampede & Origin Shield Configuration Guide",
            category="edge-networking",
            tags=["cdn", "cache", "stampede", "origin-shield", "502", "stale-while-revalidate"],
            content=(
                "Overview: High-traffic product launches can trigger cache stampedes when popular "
                "edge keys expire simultaneously, overwhelming origin servers with identical misses.\n\n"
                "Remediation: Enable request coalescing (collapsed forwarding), configure Origin Shield "
                "in the primary POP, add jitter to TTLs, and serve `stale-while-revalidate` responses "
                "during background refresh windows."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-k8s-oom-07",
            title="Kubernetes Pod OOMKilled & JVM Heap Ergonomics Runbook",
            category="infrastructure",
            tags=["kubernetes", "oomkilled", "exit-137", "jvm", "cgroup", "memory"],
            content=(
                "Overview: Containers terminating with Exit Code 137 (`OOMKilled`) under cgroup v2 "
                "often allocate off-heap buffers or set `-Xmx` too close to the pod memory limit.\n\n"
                "Remediation: Cap `-XX:MaxRAMPercentage=70.0`, reserve 30% headroom for metaspace "
                "and direct buffers, enable heap dump on OOM to ephemeral volume, and tune HPA memory targets."
            ),
        ),
        KnowledgeDoc(
            doc_id="kb-dns-ndots-08",
            title="Kubernetes CoreDNS Latency & ndots:5 Resolution Amplification",
            category="networking",
            tags=["coredns", "dns", "ndots", "udp", "conntrack", "latency"],
            content=(
                "Overview: Default Kubernetes `ndots:5` causes external domain lookups to traverse "
                "four cluster search domains before querying upstream, multiplying CoreDNS QPS by 5x "
                "and exhausting node `nf_conntrack` tables.\n\n"
                "Remediation: Set `dnsConfig.options: [{name: ndots, value: '2'}]`, deploy NodeLocal "
                "DNSCache, and use trailing dots for high-QPS external endpoints."
            ),
        ),
    ]


def get_benchmark_tasks() -> List[SupportTask]:
    """Return 15 realistic enterprise incident tasks across 3 rounds & 5 recurring clusters."""
    return [
        # ---------------- ROUND 1 (Cold Start — 5 distinct root causes) ----------------
        SupportTask(
            task_id="INC-101",
            round_num=1,
            cluster="yb-tserver-raft-lag",
            severity="SEV-1",
            service="ledger-db-us-east",
            title="Ledger YugabyteDB p99 write latency spiked to 2.4s in us-east-1",
            description=(
                "Core ledger writes in us-east-1 crossed 2400ms p99. yb-tserver nodes in az-b "
                "report RaftGroup::AppendEntries timeout > 1500ms while rocksdb_pending_compaction_bytes "
                "climbed past 44GB and NVMe write utilization hit 99%."
            ),
            error_signature="RaftGroup::AppendEntries timeout > 1500ms | rocksdb_pending_compaction_bytes=44GB",
            expected_root_cause="RocksDB SST compaction backpressure saturating NVMe IOPS causing Raft leader lease timeouts",
            expected_actions=[
                "Inspect yb-tserver /metrics for rocksdb_num_files_at_level0 and NVMe queue depth",
                "Throttle rocksdb_max_background_compactions via yb-ts-cli",
                "Rebalance tablet leaders away from saturated AZ using yb-admin set_preferred_zones",
                "Upgrade storage IOPS tier or tune tablet splitting threshold",
            ],
            tags=["yugabytedb", "raft", "compaction", "tserver", "latency"],
            raw_log_excerpt=(
                "2026-12-01T08:11:02Z WARN yb-tserver-azb-03 RaftGroup::AppendEntries timeout > 1500ms "
                "peer=azc-01 term=194 rocksdb_pending_compaction_bytes=47244640256 level0_files=18 "
                "nvme_queue_depth=128 leader_lease_expired=true"
            ),
        ),
        SupportTask(
            task_id="INC-102",
            round_num=1,
            cluster="oauth-jwks-rotation",
            severity="SEV-1",
            service="api-gateway-eu-west",
            title="API Gateway returning 14% HTTP 401 errors after IdP key rotation",
            description=(
                "Ten minutes after the scheduled OIDC signing key rotation, edge API Gateway pods "
                "in eu-west started rejecting valid customer bearer tokens with HTTP 401. "
                "Logs show JWTVerificationError: unknown kid='rsa-2026-q4'."
            ),
            error_signature="JWTVerificationError: unknown kid='rsa-2026-q4' | HTTP 401 burst",
            expected_root_cause="Stale in-memory JWKS cache on API Gateway pods missing newly rotated IdP signing kid",
            expected_actions=[
                "Verify new kid is live at IdP .well-known/jwks.json",
                "Trigger immediate JWKS cache invalidation on gateway pods",
                "Enable unknown-kid eager refetch with rate-limit guard",
                "Enforce 24h dual-key overlap window in IdP rotation policy",
            ],
            tags=["oauth2", "jwks", "jwt", "401", "gateway"],
            raw_log_excerpt=(
                "2026-12-01T09:05:19Z ERROR edge-gw-eu-14 JWTVerificationError: unknown kid=rsa-2026-q4 "
                "jwks_cache_age_sec=3412 status=401 path=/v2/accounts/balance"
            ),
        ),
        SupportTask(
            task_id="INC-103",
            round_num=1,
            cluster="kafka-rebalance-storm",
            severity="SEV-1",
            service="payments-webhook-consumer",
            title="Payments Kafka consumer group stuck in rebalance loop with duplicate webhooks",
            description=(
                "Merchants report receiving duplicate settlement webhooks while Kafka consumer lag "
                "on topic payments.settled jumped to 180k messages. Workers log CommitFailedException "
                "and Leaving group due to max.poll.interval.ms exceeded."
            ),
            error_signature="CommitFailedException: member revoked | max.poll.interval.ms exceeded",
            expected_root_cause="Slow synchronous webhook HTTP handlers exceeding max.poll.interval.ms causing Kafka rebalance storms and duplicate deliveries",
            expected_actions=[
                "Switch partition assignor to CooperativeStickyAssignor",
                "Lower max.poll.records to 100 and raise max.poll.interval.ms to 600000ms",
                "Enforce event_id idempotency key constraint in webhook sink",
                "Offload blocking webhook HTTP calls to async worker queue",
            ],
            tags=["kafka", "rebalance", "consumer", "webhook", "idempotency"],
            raw_log_excerpt=(
                "2026-12-01T10:22:41Z ERROR consumer-pay-07 CommitFailedException: member revoked "
                "reason=max.poll.interval.ms_exceeded(300000) topic=payments.settled lag=184220"
            ),
        ),
        SupportTask(
            task_id="INC-104",
            round_num=1,
            cluster="pg-pool-exhaustion",
            severity="SEV-2",
            service="checkout-orders-api",
            title="Checkout API throwing PoolTimeoutError despite low CPU on YSQL primary",
            description=(
                "Checkout requests fail with PoolTimeoutError: connection pool exhausted. "
                "Database CPU is only 18%, yet pg_stat_activity shows 184 of 200 connections stuck "
                "in state 'idle in transaction' for more than 90 seconds."
            ),
            error_signature="PoolTimeoutError: connection pool exhausted | 92% idle in transaction",
            expected_root_cause="Leaked ORM transactions left idle in transaction during external HTTP calls exhausting PgBouncer connection pool",
            expected_actions=[
                "Terminate leaked idle-in-transaction sessions via pg_terminate_backend",
                "Set idle_in_transaction_session_timeout = '30s' at DB level",
                "Move external HTTP/RPC calls outside open SQL transaction blocks",
                "Configure PgBouncer transaction pooling and per-service connection caps",
            ],
            tags=["postgres", "ysql", "pgbouncer", "pool", "idle-in-transaction"],
            raw_log_excerpt=(
                "2026-12-01T11:40:09Z ERROR checkout-api-11 PoolTimeoutError: connection pool exhausted "
                "pgbouncer_waiting=94 active_idle_in_tx=184 max_pool=200 oldest_tx_sec=142"
            ),
        ),
        SupportTask(
            task_id="INC-105",
            round_num=1,
            cluster="tls-mtls-chain-expiry",
            severity="SEV-1",
            service="billing-grpc-mesh",
            title="gRPC inter-service calls failing with CERTIFICATE_VERIFY_FAILED after CA rotation",
            description=(
                "Billing-to-invoicing gRPC calls fail at 42% error rate after the security team "
                "rotated the intermediate mTLS CA. Envoy sidecars emit TLS error 268435581 "
                "CERTIFICATE_VERIFY_FAILED on pods older than 7 days."
            ),
            error_signature="TLS error: 268435581 CERTIFICATE_VERIFY_FAILED | unknown authority",
            expected_root_cause="Intermediate mTLS CA rotation did not propagate dual-root trust bundle to older Envoy sidecars",
            expected_actions=[
                "Verify leaf and intermediate cert chain mismatch using openssl s_client",
                "Publish dual-root trust bundle with old and new intermediate CAs",
                "Rolling restart stale sidecar proxies to reload merged SDS trust store",
                "Add Prometheus alerting for certificate expiry and trust-bundle drift",
            ],
            tags=["mtls", "tls", "x509", "envoy", "certificate"],
            raw_log_excerpt=(
                "2026-12-01T13:15:54Z ERROR envoy-sidecar-billing-04 TLS error: 268435581 "
                "CERTIFICATE_VERIFY_FAILED peer=invoicing-svc x509=unknown_authority"
            ),
        ),
        # ---------------- ROUND 2 (Warm Memory — Recurring Root Causes in New Regions/Services) ----------------
        SupportTask(
            task_id="INC-201",
            round_num=2,
            cluster="yb-tserver-raft-lag",
            severity="SEV-1",
            service="inventory-db-ap-south",
            title="Inventory YugabyteDB cluster experiencing leader step-downs in ap-south-1",
            description=(
                "During flash-sale ingestion in ap-south-1, inventory-db p99 writes jumped to 1.9s. "
                "yb-tserver logs show RaftGroup::AppendEntries timeout > 1500ms and "
                "rocksdb_pending_compaction_bytes at 39GB on az-a."
            ),
            error_signature="RaftGroup::AppendEntries timeout > 1500ms | rocksdb_pending_compaction_bytes=39GB",
            expected_root_cause="RocksDB SST compaction backpressure saturating NVMe IOPS causing Raft leader lease timeouts",
            expected_actions=[
                "Inspect yb-tserver /metrics for rocksdb_num_files_at_level0 and NVMe queue depth",
                "Throttle rocksdb_max_background_compactions via yb-ts-cli",
                "Rebalance tablet leaders away from saturated AZ using yb-admin set_preferred_zones",
                "Upgrade storage IOPS tier or tune tablet splitting threshold",
            ],
            tags=["yugabytedb", "raft", "compaction", "tserver", "ap-south"],
            raw_log_excerpt=(
                "2026-12-02T04:18:30Z WARN yb-tserver-aps-01 RaftGroup::AppendEntries timeout > 1500ms "
                "rocksdb_pending_compaction_bytes=41875931136 level0_files=16 nvme_util=98%"
            ),
        ),
        SupportTask(
            task_id="INC-202",
            round_num=2,
            cluster="oauth-jwks-rotation",
            severity="SEV-1",
            service="mobile-bff-us-west",
            title="Mobile BFF returning 401 Unauthorized spike following Okta signing key rollover",
            description=(
                "iOS and Android clients in us-west report sudden logouts. Mobile BFF telemetry "
                "logs JWKS key lookup miss for kid='ec-2026-dec' even though Okta metadata URL "
                "already publishes the new key."
            ),
            error_signature="JWKS key lookup miss kid='ec-2026-dec' | HTTP 401 spike",
            expected_root_cause="Stale in-memory JWKS cache on gateway/BFF pods missing newly rotated IdP signing kid",
            expected_actions=[
                "Verify new kid is live at IdP .well-known/jwks.json",
                "Trigger immediate JWKS cache invalidation on gateway pods",
                "Enable unknown-kid eager refetch with rate-limit guard",
                "Enforce 24h dual-key overlap window in IdP rotation policy",
            ],
            tags=["oauth2", "jwks", "jwt", "401", "mobile-bff"],
            raw_log_excerpt=(
                "2026-12-02T06:42:11Z ERROR mobile-bff-usw-09 JWKS key lookup miss kid=ec-2026-dec "
                "cache_ttl_remaining=2890s status=401"
            ),
        ),
        SupportTask(
            task_id="INC-203",
            round_num=2,
            cluster="kafka-rebalance-storm",
            severity="SEV-2",
            service="notifications-dispatcher",
            title="Notification Kafka consumers flapping with duplicate email/SMS alerts",
            description=(
                "Customers received 3x duplicate order confirmation alerts. Kafka group "
                "notif-dispatchers is continuously rebalancing with CommitFailedException and "
                "max.poll.interval.ms exceeded during SMTP provider slowdown."
            ),
            error_signature="CommitFailedException: member revoked | max.poll.interval.ms exceeded",
            expected_root_cause="Slow synchronous downstream calls exceeding max.poll.interval.ms causing Kafka rebalance storms and duplicate deliveries",
            expected_actions=[
                "Switch partition assignor to CooperativeStickyAssignor",
                "Lower max.poll.records to 100 and raise max.poll.interval.ms to 600000ms",
                "Enforce event_id idempotency key constraint in webhook sink",
                "Offload blocking HTTP/SMTP calls to async worker queue",
            ],
            tags=["kafka", "rebalance", "consumer", "idempotency", "notifications"],
            raw_log_excerpt=(
                "2026-12-02T09:14:03Z ERROR notif-worker-12 CommitFailedException: member revoked "
                "max.poll.interval.ms exceeded topic=orders.confirmed lag=95400"
            ),
        ),
        SupportTask(
            task_id="INC-204",
            round_num=2,
            cluster="pg-pool-exhaustion",
            severity="SEV-2",
            service="subscriptions-renewal-svc",
            title="Subscription renewal service hitting PgBouncer pool timeout during tax API calls",
            description=(
                "Batch renewal workers are failing with PoolTimeoutError: connection pool exhausted. "
                "pg_stat_activity reveals 160 sessions stuck 'idle in transaction' waiting on an "
                "external tax-calculation HTTP call opened inside a SQL transaction."
            ),
            error_signature="PoolTimeoutError: connection pool exhausted | idle in transaction > 60s",
            expected_root_cause="Leaked ORM transactions left idle in transaction during external HTTP calls exhausting PgBouncer connection pool",
            expected_actions=[
                "Terminate leaked idle-in-transaction sessions via pg_terminate_backend",
                "Set idle_in_transaction_session_timeout = '30s' at DB level",
                "Move external HTTP/RPC calls outside open SQL transaction blocks",
                "Configure PgBouncer transaction pooling and per-service connection caps",
            ],
            tags=["postgres", "ysql", "pgbouncer", "pool", "idle-in-transaction"],
            raw_log_excerpt=(
                "2026-12-02T12:03:48Z ERROR renewal-svc-05 PoolTimeoutError: connection pool exhausted "
                "idle_in_transaction=160 pool_limit=180 wait_queue=72"
            ),
        ),
        SupportTask(
            task_id="INC-205",
            round_num=2,
            cluster="tls-mtls-chain-expiry",
            severity="SEV-1",
            service="fraud-scoring-mesh",
            title="Fraud scoring sidecars rejecting checkout calls with x509 unknown authority",
            description=(
                "Post-rotation mTLS handshakes between checkout and fraud-scoring fail with "
                "x509: certificate signed by unknown authority. Newly scaled fraud pods use the "
                "new intermediate CA while older checkout proxies still carry the legacy bundle."
            ),
            error_signature="x509: certificate signed by unknown authority | CERTIFICATE_VERIFY_FAILED",
            expected_root_cause="Intermediate mTLS CA rotation did not propagate dual-root trust bundle to older Envoy sidecars",
            expected_actions=[
                "Verify leaf and intermediate cert chain mismatch using openssl s_client",
                "Publish dual-root trust bundle with old and new intermediate CAs",
                "Rolling restart stale sidecar proxies to reload merged SDS trust store",
                "Add Prometheus alerting for certificate expiry and trust-bundle drift",
            ],
            tags=["mtls", "tls", "x509", "envoy", "fraud"],
            raw_log_excerpt=(
                "2026-12-02T15:31:22Z ERROR envoy-fraud-02 TLS error: 268435581 "
                "CERTIFICATE_VERIFY_FAILED x509: certificate signed by unknown authority"
            ),
        ),
        # ---------------- ROUND 3 (Mature Shared Memory — High-Speed Learning Reuse) ----------------
        SupportTask(
            task_id="INC-301",
            round_num=3,
            cluster="yb-tserver-raft-lag",
            severity="SEV-1",
            service="analytics-ingest-eu-central",
            title="Analytics YugabyteDB write stall in eu-central-1 during nightly ETL",
            description=(
                "Nightly ETL batch caused p99 write latency to breach 2.1s on analytics-ingest. "
                "yb-tserver az-c reports RaftGroup::AppendEntries timeout > 1500ms and "
                "rocksdb_pending_compaction_bytes climbing past 52GB."
            ),
            error_signature="RaftGroup::AppendEntries timeout > 1500ms | rocksdb_pending_compaction_bytes=52GB",
            expected_root_cause="RocksDB SST compaction backpressure saturating NVMe IOPS causing Raft leader lease timeouts",
            expected_actions=[
                "Inspect yb-tserver /metrics for rocksdb_num_files_at_level0 and NVMe queue depth",
                "Throttle rocksdb_max_background_compactions via yb-ts-cli",
                "Rebalance tablet leaders away from saturated AZ using yb-admin set_preferred_zones",
                "Upgrade storage IOPS tier or tune tablet splitting threshold",
            ],
            tags=["yugabytedb", "raft", "compaction", "etl", "eu-central"],
            raw_log_excerpt=(
                "2026-12-03T01:45:10Z WARN yb-tserver-euc-06 RaftGroup::AppendEntries timeout > 1500ms "
                "rocksdb_pending_compaction_bytes=55834574848 level0_files=21 nvme_queue_depth=144"
            ),
        ),
        SupportTask(
            task_id="INC-302",
            round_num=3,
            cluster="oauth-jwks-rotation",
            severity="SEV-2",
            service="partner-graphql-gateway",
            title="Partner GraphQL Gateway failing auth with unknown kid after emergency key roll",
            description=(
                "Enterprise partner API calls hit 401 errors right after an emergency OIDC key roll. "
                "Gateway pods log JWTVerificationError: unknown kid='rsa-emerg-09' due to cached JWKS."
            ),
            error_signature="JWTVerificationError: unknown kid='rsa-emerg-09' | HTTP 401",
            expected_root_cause="Stale in-memory JWKS cache on gateway pods missing newly rotated IdP signing kid",
            expected_actions=[
                "Verify new kid is live at IdP .well-known/jwks.json",
                "Trigger immediate JWKS cache invalidation on gateway pods",
                "Enable unknown-kid eager refetch with rate-limit guard",
                "Enforce 24h dual-key overlap window in IdP rotation policy",
            ],
            tags=["oauth2", "jwks", "jwt", "401", "graphql"],
            raw_log_excerpt=(
                "2026-12-03T05:19:44Z ERROR gql-gw-03 JWTVerificationError: unknown kid=rsa-emerg-09 "
                "status=401 partner_tier=enterprise"
            ),
        ),
        SupportTask(
            task_id="INC-303",
            round_num=3,
            cluster="kafka-rebalance-storm",
            severity="SEV-1",
            service="shipping-label-worker",
            title="Shipping label Kafka group rebalancing continuously with duplicate carrier bookings",
            description=(
                "Carrier API latency spikes caused shipping-label-worker to breach max.poll.interval.ms, "
                "triggering CommitFailedException rebalance loops and duplicate shipping labels."
            ),
            error_signature="CommitFailedException: member revoked | max.poll.interval.ms exceeded",
            expected_root_cause="Slow synchronous carrier HTTP calls exceeding max.poll.interval.ms causing Kafka rebalance storms and duplicate deliveries",
            expected_actions=[
                "Switch partition assignor to CooperativeStickyAssignor",
                "Lower max.poll.records to 100 and raise max.poll.interval.ms to 600000ms",
                "Enforce event_id idempotency key constraint in webhook sink",
                "Offload blocking carrier HTTP calls to async worker queue",
            ],
            tags=["kafka", "rebalance", "consumer", "idempotency", "shipping"],
            raw_log_excerpt=(
                "2026-12-03T08:50:12Z ERROR ship-worker-19 CommitFailedException: member revoked "
                "max.poll.interval.ms exceeded topic=fulfillment.labels lag=112000"
            ),
        ),
        SupportTask(
            task_id="INC-304",
            round_num=3,
            cluster="pg-pool-exhaustion",
            severity="SEV-1",
            service="payouts-ledger-api",
            title="Payouts API saturating YSQL PgBouncer pool with idle-in-transaction sessions",
            description=(
                "Payout disbursements stalled with PoolTimeoutError: connection pool exhausted. "
                "190 of 200 PgBouncer connections are idle in transaction for >80s while awaiting "
                "KYC compliance webhook responses."
            ),
            error_signature="PoolTimeoutError: connection pool exhausted | 95% idle in transaction",
            expected_root_cause="Leaked ORM transactions left idle in transaction during external HTTP calls exhausting PgBouncer connection pool",
            expected_actions=[
                "Terminate leaked idle-in-transaction sessions via pg_terminate_backend",
                "Set idle_in_transaction_session_timeout = '30s' at DB level",
                "Move external HTTP/RPC calls outside open SQL transaction blocks",
                "Configure PgBouncer transaction pooling and per-service connection caps",
            ],
            tags=["postgres", "ysql", "pgbouncer", "pool", "payouts"],
            raw_log_excerpt=(
                "2026-12-03T11:27:05Z ERROR payouts-api-08 PoolTimeoutError: connection pool exhausted "
                "idle_in_transaction=190 max_pool=200 kyc_wait_ms=84000"
            ),
        ),
        SupportTask(
            task_id="INC-305",
            round_num=3,
            cluster="tls-mtls-chain-expiry",
            severity="SEV-1",
            service="reporting-export-mesh",
            title="Reporting mesh mTLS failures after regional intermediate CA rollover",
            description=(
                "Export-worker pods cannot connect to data-vault over gRPC after intermediate CA "
                "rollover. Sidecar telemetry logs TLS error 268435581 CERTIFICATE_VERIFY_FAILED."
            ),
            error_signature="TLS error: 268435581 CERTIFICATE_VERIFY_FAILED | CA rollover",
            expected_root_cause="Intermediate mTLS CA rotation did not propagate dual-root trust bundle to older Envoy sidecars",
            expected_actions=[
                "Verify leaf and intermediate cert chain mismatch using openssl s_client",
                "Publish dual-root trust bundle with old and new intermediate CAs",
                "Rolling restart stale sidecar proxies to reload merged SDS trust store",
                "Add Prometheus alerting for certificate expiry and trust-bundle drift",
            ],
            tags=["mtls", "tls", "x509", "envoy", "reporting"],
            raw_log_excerpt=(
                "2026-12-03T14:09:33Z ERROR envoy-export-11 TLS error: 268435581 "
                "CERTIFICATE_VERIFY_FAILED peer=data-vault x509=unknown_authority"
            ),
        ),
    ]

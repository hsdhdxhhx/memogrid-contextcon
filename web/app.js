(function () {
  const report = window.MEMOGRID_REPORT;
  if (!report) {
    document.body.innerHTML =
      '<div style="padding:2rem;color:#eef4ff;font-family:sans-serif;">' +
      '<h2>No benchmark data found</h2>' +
      '<p>Run <code>PYTHONPATH=src python -m memogrid benchmark</code> to generate <code>web/data.js</code>.</p>' +
      '</div>';
    return;
  }

  let selectedTaskId =
    (report.per_task_comparison.find((t) => t.round_num === 2) || report.per_task_comparison[0]).task_id;
  let selectedMode = "meko";

  const fmt = (n) => Number(n).toLocaleString();

  function renderHeader() {
    const pills = document.getElementById("metaPills");
    pills.innerHTML = [
      `<span class="meta-pill">Mode: <strong>${report.engine_mode}</strong></span>`,
      `<span class="meta-pill">Tasks: <strong>${report.task_count}</strong></span>`,
      `<span class="meta-pill">Agents: <strong>${report.agent_roster.length}</strong></span>`,
      `<span class="meta-pill">Traces: <strong>${report.decision_traces.length}</strong></span>`,
    ].join("");
    document.getElementById("generatedAt").textContent = `Generated: ${report.generated_at}`;
  }

  function renderKpis() {
    const b = report.baseline_summary;
    const m = report.meko_summary;
    const cards = [
      {
        label: "Token Reduction",
        value: `-${report.token_reduction_pct.toFixed(1)}%`,
        sub: `${fmt(b.total_tokens)} -> ${fmt(m.total_tokens)} tokens`,
        accent: "var(--cyan)",
      },
      {
        label: "API Cost Savings",
        value: `-${report.cost_reduction_pct.toFixed(1)}%`,
        sub: `$${b.total_cost_usd.toFixed(4)} -> $${m.total_cost_usd.toFixed(4)} (-$${report.cost_savings_usd.toFixed(4)})`,
        accent: "var(--emerald)",
      },
      {
        label: "Latency Reduction",
        value: `-${report.latency_reduction_pct.toFixed(1)}%`,
        sub: `${fmt(Math.round(b.avg_latency_ms))}ms -> ${fmt(Math.round(m.avg_latency_ms))}ms / task`,
        accent: "var(--amber)",
      },
      {
        label: "Quality Score",
        value: `${m.avg_quality_score.toFixed(3)}`,
        sub: `+${report.quality_delta.toFixed(3)} vs Baseline (${b.avg_quality_score.toFixed(3)})`,
        accent: "var(--emerald)",
      },
      {
        label: "Cross-Agent Reuse",
        value: `${m.learning_reuse_hits} / ${report.task_count}`,
        sub: `${m.unique_learnings_created} learnings distilled & shared`,
        accent: "var(--cyan)",
      },
    ];
    document.getElementById("kpiGrid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card" style="--accent:${c.accent}">
        <div class="kpi-label">${c.label}</div>
        <div class="kpi-value">${c.value}</div>
        <div class="kpi-sub">${c.sub}</div>
      </div>`
      )
      .join("");
  }

  function renderRoundChart() {
    const maxTok = Math.max(...report.round_breakdown.map((r) => r.baseline_tokens));
    const el = document.getElementById("roundChart");
    el.innerHTML = report.round_breakdown
      .map((r) => {
        const bw = (r.baseline_tokens / maxTok) * 100;
        const mw = Math.max(3, (r.meko_tokens / maxTok) * 100);
        return `
        <div class="round-row">
          <div class="round-meta">
            <strong>${r.label}</strong>
            <span class="pos">-${r.token_reduction_pct.toFixed(1)}% tokens (${r.learning_hits}/5 learning hits)</span>
          </div>
          <div class="bar-track" title="Baseline: ${fmt(r.baseline_tokens)} tokens">
            <div class="bar-fill rose" style="width:${bw.toFixed(1)}%"></div>
          </div>
          <div class="bar-track" title="Meko: ${fmt(r.meko_tokens)} tokens">
            <div class="bar-fill emerald" style="width:${mw.toFixed(1)}%"></div>
          </div>
          <div class="round-meta muted">
            <span>Baseline: ${fmt(r.baseline_tokens)} tok</span>
            <span>Meko: ${fmt(r.meko_tokens)} tok</span>
          </div>
        </div>`;
      })
      .join("");
  }

  function renderMemoryGraph() {
    const snap = report.datapack_snapshot;
    document.getElementById("datapackBadge").textContent = snap.datapack_id;
    const c = snap.counts;
    const el = document.getElementById("memoryGraph");
    el.innerHTML = `
      <div class="agent-row">
        ${report.agent_roster
          .map(
            (a) => `
          <div class="agent-node">
            <strong>${a.name}</strong>
            <span>${a.role}</span><br/>
            <span class="code-tag">${a.meko_primitives}</span>
          </div>`
          )
          .join("")}
      </div>
      <div class="datapack-hub">
        <strong>YugabyteDB Meko Datapack &mdash; Shared Context Store</strong>
        <div class="hub-counts">
          <span class="hub-chip"><b>${c.knowledge}</b> Knowledge Docs</span>
          <span class="hub-chip"><b>${c.memories}</b> Memories</span>
          <span class="hub-chip"><b>${c.learnings}</b> Learnings</span>
          <span class="hub-chip"><b>${c.artifacts}</b> Artifacts</span>
          <span class="hub-chip"><b>${c.decision_traces}</b> Decision Traces</span>
        </div>
      </div>
      <div class="learning-list">
        ${snap.learnings
          .map(
            (l) => `
          <div class="learning-item">
            <div>
              <span class="code-tag">${l.learning_id}</span>
              <strong>${l.cluster}</strong>
              <span class="muted">(from ${l.source_task_id})</span>
            </div>
            <span class="reuse-badge">Reused ${l.reuse_count}x</span>
          </div>`
          )
          .join("")}
      </div>
    `;
  }

  function renderTaskSelect() {
    const sel = document.getElementById("taskSelect");
    sel.innerHTML = report.per_task_comparison
      .map(
        (t) =>
          `<option value="${t.task_id}" ${t.task_id === selectedTaskId ? "selected" : ""}>${t.task_id} (R${t.round_num}) — ${t.title}</option>`
      )
      .join("");
    sel.onchange = () => {
      selectedTaskId = sel.value;
      renderTraceInspector();
      renderTaskTable();
    };
  }

  function renderTraceInspector() {
    const trace = report.decision_traces.find(
      (t) => t.task_id === selectedTaskId && t.mode === selectedMode
    );
    const peer = report.decision_traces.find(
      (t) => t.task_id === selectedTaskId && t.mode !== selectedMode
    );
    if (!trace) return;

    const saved =
      selectedMode === "meko" && peer
        ? `Saved ${fmt(peer.total_tokens - trace.total_tokens)} tokens (-${((1 - trace.total_tokens / peer.total_tokens) * 100).toFixed(1)}%) vs Baseline`
        : peer
        ? `Used ${fmt(trace.total_tokens - peer.total_tokens)} MORE tokens than Meko Mode`
        : "";

    document.getElementById("traceSummary").innerHTML = `
      <p><strong>${trace.trace_id}</strong> &mdash; ${trace.explanation_60s}</p>
      <div class="trace-metrics">
        <span class="trace-pill">Tokens: <strong>${fmt(trace.total_tokens)}</strong> (Prompt: ${fmt(trace.total_prompt_tokens)})</span>
        <span class="trace-pill">Cost: <strong>$${trace.estimated_cost_usd.toFixed(5)}</strong></span>
        <span class="trace-pill">Latency: <strong>${trace.total_latency_ms.toFixed(1)} ms</strong></span>
        <span class="trace-pill">Quality: <strong>${trace.quality_score.toFixed(3)}</strong></span>
        ${saved ? `<span class="trace-pill pos">${saved}</span>` : ""}
      </div>
    `;

    document.getElementById("traceSteps").innerHTML = trace.steps
      .map((s) => {
        const refs = s.retrieved_ids.length ? s.retrieved_ids.join(", ") : "none";
        const writes = s.written_ids.length ? s.written_ids.join(", ") : "none";
        return `
        <div class="step-card">
          <div class="step-head">
            <span class="step-agent">${s.step_index}. ${s.agent_name}</span>
            ${s.cache_or_learning_hit ? '<span class="step-hit">LEARNING HIT</span>' : ""}
          </div>
          <div class="step-action">${s.action}</div>
          <div class="step-rationale">${s.decision_rationale}</div>
          <div class="step-refs"><strong>Retrieved:</strong> ${refs}<br/><strong>Written:</strong> ${writes}</div>
          <div class="step-foot">
            <span>${fmt(s.total_tokens)} tok (${fmt(s.prompt_tokens)}p / ${fmt(s.completion_tokens)}c)</span>
            <span>${s.latency_ms.toFixed(1)} ms</span>
          </div>
        </div>`;
      })
      .join("");
  }

  function renderTaskTable() {
    const tbody = document.getElementById("taskTableBody");
    tbody.innerHTML = report.per_task_comparison
      .map((t) => {
        const reused = t.reused_learning_ids.length
          ? `<span class="reuse-badge">${t.reused_learning_ids.join(", ")}</span>`
          : `<span class="muted">Distilled ${t.created_learning_id || "-"}</span>`;
        return `
        <tr class="${t.task_id === selectedTaskId ? "selected" : ""}" data-task="${t.task_id}">
          <td><span class="code-tag">${t.task_id}</span></td>
          <td>R${t.round_num}</td>
          <td><span class="code-tag">${t.cluster}</span></td>
          <td>${t.title}</td>
          <td class="num">${fmt(t.baseline_tokens)}</td>
          <td class="num pos">${fmt(t.meko_tokens)}</td>
          <td class="num pos">-${t.token_reduction_pct.toFixed(1)}%</td>
          <td class="num">${t.baseline_quality.toFixed(2)} &rarr; <strong>${t.meko_quality.toFixed(2)}</strong></td>
          <td>${reused}</td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.onclick = () => {
        selectedTaskId = tr.dataset.task;
        document.getElementById("taskSelect").value = selectedTaskId;
        renderTraceInspector();
        renderTaskTable();
      };
    });
  }

  document.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.onclick = () => {
      selectedMode = btn.dataset.mode;
      document.querySelectorAll(".toggle-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderTraceInspector();
    };
  });

  renderHeader();
  renderKpis();
  renderRoundChart();
  renderMemoryGraph();
  renderTaskSelect();
  renderTraceInspector();
  renderTaskTable();
})();

let currentState = null;

async function api(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

function populateSelect(el, items, selectedValue) {
  el.innerHTML = "";
  for (const item of items) {
    const opt = document.createElement("option");
    opt.value = item.id;
    opt.textContent = item.label;
    if (item.id === selectedValue) opt.selected = true;
    el.appendChild(opt);
  }
}

function renderState(state) {
  currentState = state;
  const active = state.active_profile;

  // Topbar badges
  const modeBadge = document.getElementById("badge-mode");
  modeBadge.textContent = `EXECUTION: ${state.execution_mode}`;
  modeBadge.className = `badge ${state.execution_mode === "DRY_RUN" ? "badge-dry" : "badge-live"}`;

  const ramBadge = document.getElementById("badge-ram");
  ramBadge.textContent = `Daemon RAM: ${state.host_metrics.local_daemon_ram_mb} MB / ${state.host_metrics.ram_budget_mb} MB`;

  const cocBadge = document.getElementById("badge-coc");
  cocBadge.textContent = `CoC Ledger: ${state.coc_summary.verified ? "VERIFIED" : "FAILED"} (${state.coc_summary.total_entries})`;

  document.getElementById("active-profile-pill").textContent = `Aktiv: ${active.profile_id}`;

  // 4 Pre-Configured Profile Cards
  const cardsEl = document.getElementById("profile-cards");
  cardsEl.innerHTML = "";
  for (const p of state.all_profiles) {
    const card = document.createElement("div");
    card.className = `profile-card ${p.profile_id === active.profile_id ? "active" : ""}`;
    card.innerHTML = `
      <div class="p-title">
        <span>${p.profile_id}</span>
        <span class="p-cost">${p.estimated_hourly_cost_eur.toFixed(2)} EUR/h</span>
      </div>
      <div class="p-desc">${p.description}</div>
      <div class="p-tags">
        <span class="tag">${p.storage_backend}</span>
        <span class="tag">${p.compute_backend}</span>
        <span class="tag">${p.vcpu}vCPU/${p.ram_gb}GB</span>
        <span class="tag">${p.tunnel_backend}</span>
        <span class="tag">${p.examine_mode}</span>
      </div>
    `;
    card.addEventListener("click", () => switchProfile(p.profile_id));
    cardsEl.appendChild(card);
  }

  // CUSTOM_FLEX Matrix
  const cfPanel = document.getElementById("custom-flex-panel");
  if (active.profile_id === "CUSTOM_FLEX") {
    cfPanel.classList.remove("hidden");
    const cat = state.component_catalog;
    const cf = state.custom_flex;
    populateSelect(document.getElementById("cf-storage"), cat.storage_backend, cf.storage_backend);
    populateSelect(document.getElementById("cf-compute"), cat.compute_backend, cf.compute_backend);
    populateSelect(document.getElementById("cf-vmtier"), cat.vm_size_tier, cf.vm_size_tier);
    populateSelect(document.getElementById("cf-tunnel"), cat.tunnel_backend, cf.tunnel_backend);
    populateSelect(document.getElementById("cf-examine"), cat.examine_mode, cf.examine_mode);
    populateSelect(document.getElementById("cf-license"), cat.license_mode, cf.license_mode);
  } else {
    cfPanel.classList.add("hidden");
  }

  // Worker Details
  const w = state.worker;
  document.getElementById("worker-details").innerHTML = `
    <div class="kv-row"><span>Status</span><strong>${w.state}</strong></div>
    <div class="kv-row"><span>Instance ID</span><code>${w.instance_id}</code></div>
    <div class="kv-row"><span>Compute Backend</span><span>${w.compute_backend}</span></div>
    <div class="kv-row"><span>Zero-Trust Mesh IP</span><code>${w.mesh_ip}</code></div>
    <div class="kv-row"><span>Ressourcen</span><span>${w.vcpu} vCPU / ${w.ram_gb} GB RAM</span></div>
    <div class="kv-row"><span>Persistent Storage</span><span>${w.persistent_storage_preserved ? "Preserved (E:\\AXIOM_Cases)" : "Ephemeral"}</span></div>
  `;

  // Quota Guard
  const q = state.quota;
  document.getElementById("quota-threshold").textContent = `${q.warning_threshold_pct}% / ${q.pre_limit_minutes}m`;
  document.getElementById("quota-pct-text").textContent = `${q.utilization_pct}%`;
  const bar = document.getElementById("quota-bar");
  bar.style.width = `${Math.min(100, q.utilization_pct)}%`;
  bar.className = `progress-fill ${q.status === "TRIGGER_PAUSE" ? "danger" : q.status === "WARNING" ? "warn" : ""}`;
  const qPill = document.getElementById("quota-status-pill");
  qPill.textContent = q.status;
  qPill.className = `pill ${q.status === "TRIGGER_PAUSE" ? "pill-danger" : q.status === "WARNING" ? "pill-warn" : "pill-ok"}`;

  document.getElementById("quota-details").innerHTML = `
    <div class="kv-row"><span>Session Restzeit</span><strong>${q.remaining_session_minutes} / ${q.max_session_minutes} min</strong></div>
    <div class="kv-row"><span>Tages-Restzeit</span><span>${q.remaining_daily_minutes} / ${q.daily_quota_minutes} min</span></div>
    <div class="kv-row"><span>Budget verbraucht</span><span>${q.spent_budget_eur.toFixed(4)} / ${q.budget_cap_eur.toFixed(2)} EUR</span></div>
    <div class="kv-row"><span>Spot Eviction</span><span>${q.spot_eviction_active ? "ACTIVE WARNING" : "Clear"}</span></div>
  `;

  // Cost Estimator
  document.getElementById("cost-hourly").textContent = `${active.estimated_hourly_cost_eur.toFixed(2)} EUR/h`;
  document.getElementById("cost-details").innerHTML = `
    <div class="kv-row"><span>Storage Backend</span><span>${active.storage_backend}</span></div>
    <div class="kv-row"><span>Egress Preis</span><span>${active.estimated_egress_per_gb_eur.toFixed(3)} EUR/GB</span></div>
    <div class="kv-row"><span>WORM Object Lock</span><span>${active.immutable_worm_enabled ? "AKTIV (Gerichtsfest)" : "Deaktiviert"}</span></div>
    <div class="kv-row"><span>Lizenz-Modus</span><span>${active.license_mode}</span></div>
    <div class="kv-row"><span>IaC Template</span><code>${active.iac_path}</code></div>
  `;

  // Staging Files Select
  const evSelect = document.getElementById("select-evidence");
  const prevVal = evSelect.value;
  evSelect.innerHTML = "";
  if (state.staging_files.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "(Auto-Sample erstellen)";
    evSelect.appendChild(opt);
  } else {
    for (const f of state.staging_files) {
      const opt = document.createElement("option");
      opt.value = f.filename;
      opt.textContent = `${f.filename} (${Math.round(f.size_bytes / 1024)} KB)`;
      if (f.filename === prevVal) opt.selected = true;
      evSelect.appendChild(opt);
    }
  }

  // Paused Checkpoint Banner
  const pausedBanner = document.getElementById("paused-banner");
  if (state.paused_cases.length > 0) {
    const cp = state.paused_cases[0];
    pausedBanner.classList.remove("hidden");
    document.getElementById("paused-banner-text").textContent =
      `Case ${cp.case_id} sicher pausiert (${cp.pause_reason}). Abgeschlossen: ${cp.completed_stages.length} Stages, Offen: ${cp.remaining_stages.length} Stages. SQLite WAL Check: ${cp.mfdb_integrity_check}.`;
    document.getElementById("btn-resume-paused").dataset.caseId = cp.case_id;
  } else {
    pausedBanner.classList.add("hidden");
  }

  // Active Case Status
  const statusBox = document.getElementById("case-status-box");
  if (state.cases.length > 0) {
    const latest = state.cases[state.cases.length - 1];
    statusBox.innerHTML = `
      <div class="kv-list">
        <div class="kv-row"><span>Aktueller Fall</span><strong>${latest.case_id} &mdash; ${latest.status}</strong></div>
        <div class="kv-row"><span>Evidence / Profil</span><span>${latest.evidence_filename} (${latest.processing_profile} auf ${latest.deployment_profile})</span></div>
        <div class="kv-row"><span>Upload &amp; SHA-256 Verify</span><span>${latest.upload_progress_pct}% | ${latest.sha256_verified ? "MATCH VERIFIED" : "PENDING"} <code>${latest.local_sha256.slice(0, 24)}...</code></span></div>
        <div class="kv-row"><span>Abgeschlossene Stages</span><span>${latest.completed_stages.join(", ") || "-"}</span></div>
        <div class="kv-row"><span>Verbleibende Stages</span><span>${latest.remaining_stages.join(", ") || "Keine (Fertig)"}</span></div>
        <div class="kv-row"><span>Fall-Kosten</span><strong>${latest.compute_cost_eur.toFixed(4)} EUR</strong></div>
      </div>
    `;
  }

  // CoC Table
  const tbody = document.getElementById("coc-tbody");
  tbody.innerHTML = "";
  for (const ev of state.coc_summary.recent_events) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${ev.id}</td>
      <td><code>${ev.timestamp_utc}</code></td>
      <td><code>${ev.case_id}</code></td>
      <td><strong>${ev.event_type}</strong></td>
      <td>${ev.active_profile}</td>
      <td>${ev.evidence_filename || "-"}<br/><code>${ev.local_sha256 ? ev.local_sha256.slice(0, 16) + "…" : ""}</code></td>
      <td>${ev.worker_instance_id || "-"}<br/>${ev.pause_resume_event || ""}</td>
      <td>${ev.compute_cost_eur.toFixed(4)}</td>
    `;
    tbody.appendChild(tr);
  }
}

async function refreshState() {
  const state = await api("/api/state");
  renderState(state);
}

async function switchProfile(profileId, customFlex = null) {
  const payload = { profile_id: profileId };
  if (customFlex) payload.custom_flex = customFlex;
  const res = await api("/api/profile/switch", "POST", payload);
  renderState(res.state);
}

document.getElementById("btn-apply-custom").addEventListener("click", async () => {
  await switchProfile("CUSTOM_FLEX", {
    storage_backend: document.getElementById("cf-storage").value,
    compute_backend: document.getElementById("cf-compute").value,
    vm_size_tier: document.getElementById("cf-vmtier").value,
    tunnel_backend: document.getElementById("cf-tunnel").value,
    examine_mode: document.getElementById("cf-examine").value,
    license_mode: document.getElementById("cf-license").value,
  });
});

document.getElementById("btn-create-sample").addEventListener("click", async () => {
  const cid = document.getElementById("input-case-id").value.trim() || "CASE-2026-001";
  await api("/api/staging/sample", "POST", { filename: `${cid}_DiskImage.E01`, size_kb: 256 });
  await refreshState();
});

async function startProcessing(procProfile, simulateQuota = false) {
  const cid = document.getElementById("input-case-id").value.trim() || "CASE-2026-001";
  const evFile = document.getElementById("select-evidence").value || null;
  const res = await api("/api/jobs/start", "POST", {
    case_id: cid,
    evidence_filename: evFile,
    processing_profile: procProfile,
    simulate_quota_trigger: simulateQuota,
  });
  renderState(res.state);
}

document.getElementById("btn-start-triage").addEventListener("click", () => startProcessing("TRIAGE_FAST", false));
document.getElementById("btn-start-deep").addEventListener("click", () => startProcessing("DEEP_FULL", false));
document.getElementById("btn-sim-quota").addEventListener("click", () => startProcessing("DEEP_FULL", true));

document.getElementById("btn-pause-now").addEventListener("click", async () => {
  const res = await api("/api/jobs/pause", "POST");
  renderState(res.state);
});

document.getElementById("btn-resume-paused").addEventListener("click", async (e) => {
  const cid = e.target.dataset.caseId || document.getElementById("input-case-id").value.trim();
  const res = await api("/api/jobs/resume", "POST", { case_id: cid, reset_session_quota: true });
  renderState(res.state);
});

document.getElementById("btn-reset-quota").addEventListener("click", async () => {
  const res = await api("/api/quota/reset", "POST");
  renderState(res.state);
});

document.getElementById("btn-open-examine").addEventListener("click", async () => {
  const cid = document.getElementById("input-case-id").value.trim() || "CASE-2026-001";
  const res = await api("/api/examine/open", "POST", { case_id: cid });
  renderState(res.state);
  const box = document.getElementById("examine-output");
  box.classList.remove("hidden");
  box.textContent =
    `[AXIOM Examine Bridge — ${res.plan.examine_mode} | Status: ${res.plan.status}]\n` +
    `Zero-Trust Tunnel (${res.plan.tunnel_backend}): ${res.plan.tunnel_command}\n` +
    `License Hook (${res.plan.license_mode}): ${res.plan.license_hook_command}\n` +
    `Launch Command: ${res.plan.launch_command}\n` +
    `Public RDP 3389 Exposed: ${res.plan.public_rdp_exposed}`;
});

document.getElementById("btn-export-html").addEventListener("click", () => {
  const cid = document.getElementById("input-case-id").value.trim() || "CASE-2026-001";
  window.open(`/api/coc/report/${encodeURIComponent(cid)}?fmt=html`, "_blank");
});

document.getElementById("btn-export-md").addEventListener("click", () => {
  const cid = document.getElementById("input-case-id").value.trim() || "CASE-2026-001";
  window.open(`/api/coc/report/${encodeURIComponent(cid)}?fmt=md`, "_blank");
});

refreshState();

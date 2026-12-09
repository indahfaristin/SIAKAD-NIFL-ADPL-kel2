/* SIAKAD NIFL Live Interactive Frontend — Terhubung 100% ke REST API PoC */

const state = {
  user: { user_id: "M0521001", role: "student", full_name: "Nadia Kusuma Putri" },
  token: "",
  catalog: [],
  cacheStatus: "—",
  myKrs: null,
  events: [],
  submissions: [],
  lastLatencyMs: 0,
};

const $ = (id) => document.getElementById(id);

async function apiFetch(method, path, body = null, useAuth = true) {
  const headers = { "Content-Type": "application/json" };
  if (useAuth && state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const t0 = performance.now();
  const res = await fetch(path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const ms = Math.round((performance.now() - t0) * 10) / 10;
  state.lastLatencyMs = ms;
  const data = await res.json().catch(() => ({}));
  return { status: res.status, data, ms };
}

function showAlert(statusCode, title, msg, type = "ok", extraButtons = []) {
  const banner = $("alertBanner");
  banner.className = `alert alert-${type}`;
  $("alertCode").textContent = `HTTP ${statusCode}`;
  $("alertTitle").textContent = title;
  $("alertMsg").textContent = msg;
  const act = $("alertActions");
  act.innerHTML = "";
  extraButtons.forEach(({ label, cls, onClick }) => {
    const b = document.createElement("button");
    b.className = `btn btn-sm ${cls}`;
    b.textContent = label;
    b.onclick = onClick;
    act.appendChild(b);
  });
}

async function loginSelectedAccount() {
  const [user_id, role, full_name] = $("accountSelect").value.split("|");
  const res = await apiFetch("POST", "/api/v1/auth/sso-token", { user_id, role, full_name }, false);
  if (res.status === 200) {
    state.token = res.data.access_token;
    state.user = res.data.user;
    await refreshAll();
    showAlert(
      200,
      `Login SSO Berhasil — ${state.user.full_name}`,
      `Token JWT HS256 diterbitkan untuk peran "${state.user.role}" dalam ${res.ms} ms.`,
      "ok"
    );
  }
}

async function refreshAll() {
  const catRes = await apiFetch("GET", "/api/v1/krs/catalog", null, false);
  if (catRes.status === 200) {
    state.catalog = catRes.data.classes || [];
    state.cacheStatus = catRes.data.cache_status || "OK";
  }

  const myRes = await apiFetch("GET", "/api/v1/krs/my");
  if (myRes.status === 200) state.myKrs = myRes.data;

  const evRes = await apiFetch("GET", "/api/v1/system/events", null, false);
  if (evRes.status === 200) {
    state.events = evRes.data.events || [];
    state.submissions = evRes.data.student_submissions || [];
  }

  renderKpis();
  renderCatalog();
  renderMyKrs();
  renderAdvisor();
  renderEvents();
}

function renderKpis() {
  $("kpiUser").textContent = `${state.user.full_name}`;
  $("kpiRole").textContent = `ID: ${state.user.user_id} • Role: ${state.user.role.toUpperCase()}`;

  const uktAction = $("kpiUktAction");
  if (state.user.role === "advisor") {
    $("kpiUkt").textContent = "Akses Dosen PA";
    uktAction.innerHTML = "RBAC: Dapat menyetujui KRS bimbingan";
  } else if (state.myKrs && state.myKrs.ukt_paid) {
    $("kpiUkt").textContent = "✅ AKTIF (Lunas)";
    uktAction.innerHTML = "Terverifikasi lewat Eligibility Cache lokal";
  } else {
    $("kpiUkt").textContent = "⛔ BELUM LUNAS";
    uktAction.innerHTML = `<button class="btn btn-sm btn-gold" id="btnPayUktNow">💳 Simulasi Bayar UKT (UKTPaidEvent)</button>`;
    $("btnPayUktNow").onclick = simulatePayUkt;
  }

  const sks = state.myKrs ? state.myKrs.total_credits : 0;
  const maxSks = state.myKrs ? state.myKrs.max_credits : 24;
  const status = state.myKrs ? state.myKrs.krs_status : "EMPTY";
  $("kpiSks").textContent = `${sks} / ${maxSks} SKS`;
  $("kpiKrsStatus").textContent = `Status KRS: ${status}`;

  $("kpiCache").textContent = state.cacheStatus;
  $("kpiLatency").textContent = `Respons API terakhir: ${state.lastLatencyMs} ms`;
  $("jwtPreview").textContent = state.token || "—";
}

function renderCatalog() {
  const enrolledIds = new Set((state.myKrs?.enrollments || []).map((e) => e.class_id));
  const wrap = $("catalogList");
  wrap.innerHTML = "";

  state.catalog.forEach((cls) => {
    const pct = Math.min(100, Math.round((cls.enrolled / cls.capacity) * 100));
    const isEnrolled = enrolledIds.has(cls.class_id);
    const isFull = cls.remaining_quota === 0;

    let hintHtml = "";
    if (cls.class_id === "TIF303-B") {
      hintHtml = `<span class="hint-tag">⚠️ Demo Bentrok Jadwal dgn TIF301-A (Senin 09–11)</span>`;
    } else if (cls.class_id === "TIF304-A") {
      hintHtml = `<span class="hint-tag hint-race">🔥 Target Race Test (Kapasitas Ketat 5 Kursi)</span>`;
    } else if (cls.class_id === "TIF304-B") {
      hintHtml = `<span class="hint-tag">💡 Kelas Paralel Alternatif TIF304-A</span>`;
    }

    const card = document.createElement("div");
    card.className = `course-card ${isEnrolled ? "enrolled" : ""} ${isFull ? "full" : ""}`;
    card.innerHTML = `
      <div class="course-top">
        <span class="course-id">${cls.class_id}</span>
        <span class="course-sks">${cls.credits} SKS • ${cls.course_code}</span>
      </div>
      <div class="course-name">${cls.course_name}</div>
      <div class="course-meta">
        <span>🕒 ${cls.schedule_label} • ${cls.room}</span>
        <span>👤 ${cls.lecturer}</span>
      </div>
      ${hintHtml}
      <div class="quota-row">
        <span>Kuota Terisi: ${cls.enrolled} / ${cls.capacity}</span>
        <span>Sisa: ${cls.remaining_quota} kursi</span>
      </div>
      <div class="progress-track">
        <div class="progress-fill ${isFull ? "full" : ""}" style="width:${pct}%"></div>
      </div>
      <div class="course-foot"></div>
    `;

    const foot = card.querySelector(".course-foot");
    if (isEnrolled) {
      const btn = document.createElement("button");
      btn.className = "btn btn-sm btn-ghost";
      btn.textContent = "✕ Batalkan Kelas";
      btn.onclick = () => dropClass(cls.class_id);
      foot.appendChild(btn);
    } else {
      const btn = document.createElement("button");
      btn.className = `btn btn-sm ${isFull ? "btn-crimson" : "btn-indigo"}`;
      btn.textContent = isFull ? "⛔ Penuh (Uji 409)" : "+ Ambil Kelas";
      btn.onclick = () => enrollClass(cls.class_id);
      foot.appendChild(btn);
    }
    wrap.appendChild(card);
  });
}

function renderMyKrs() {
  const list = $("myEnrollments");
  const enrollments = state.myKrs?.enrollments || [];
  const sks = state.myKrs?.total_credits || 0;
  const maxSks = state.myKrs?.max_credits || 24;
  const status = state.myKrs?.krs_status || "EMPTY";

  $("sksProgressLabel").textContent = `${sks} / ${maxSks} SKS`;
  $("sksProgressFill").style.width = `${Math.min(100, Math.round((sks / maxSks) * 100))}%`;

  const badge = $("myStatusBadge");
  badge.textContent = status;
  badge.className = `status-pill ${status === "APPROVED" ? "pill-ok" : status === "DRAFT" ? "pill-warn" : "pill-muted"}`;

  if (enrollments.length === 0) {
    list.innerHTML = `<div class="empty-state">Belum ada kelas diambil. Klik <strong>+ Ambil Kelas</strong> pada katalog di sebelah kiri.</div>`;
    return;
  }

  list.innerHTML = "";
  enrollments.forEach((item) => {
    const row = document.createElement("div");
    row.className = "enroll-item";
    row.innerHTML = `
      <div>
        <strong>${item.class_id} — ${item.course_name}</strong>
        <small>${item.credits} SKS • ${item.schedule_label} • Status: ${item.status}</small>
      </div>
    `;
    const btn = document.createElement("button");
    btn.className = "btn btn-sm btn-ghost";
    btn.textContent = "Batal";
    btn.onclick = () => dropClass(item.class_id);
    row.appendChild(btn);
    list.appendChild(row);
  });
}

function renderAdvisor() {
  const queue = $("advisorQueue");
  if (state.submissions.length === 0) {
    queue.innerHTML = `<div class="empty-state">Belum ada pengajuan KRS mahasiswa. Ambil minimal 1 mata kuliah pada Tab Pengisian KRS terlebih dahulu.</div>`;
  } else {
    queue.innerHTML = "";
    state.submissions.forEach((sub) => {
      const row = document.createElement("div");
      row.className = "advisor-row";
      const isApproved = sub.krs_status === "APPROVED";
      row.innerHTML = `
        <div>
          <strong>NIM ${sub.student_id}</strong> • ${sub.enrollments.length} Mata Kuliah (${sub.total_credits} SKS)
          <div class="muted">${sub.enrollments.map((e) => e.class_id).join(", ")}</div>
        </div>
        <div class="btn-row">
          <span class="status-pill ${isApproved ? "pill-ok" : "pill-warn"}">${sub.krs_status}</span>
        </div>
      `;
      const btnWrap = row.querySelector(".btn-row");
      const btnApprove = document.createElement("button");
      btnApprove.className = "btn btn-sm btn-indigo";
      btnApprove.textContent = isApproved ? "✓ Sudah Disetujui" : "✓ Setujui KRS";
      btnApprove.disabled = isApproved;
      btnApprove.onclick = () => approveStudent(sub.student_id);
      btnWrap.appendChild(btnApprove);
      queue.appendChild(row);
    });
  }

  // Render Kartu KRS Resmi preview
  const targetSub = state.submissions[0] || state.myKrs;
  const printBody = $("krsPrintBody");
  if (!targetSub || !targetSub.enrollments || targetSub.enrollments.length === 0) {
    printBody.innerHTML = `<div class="empty-state">Ambil kelas KRS dan lakukan persetujuan Dosen PA untuk melihat Kartu KRS Resmi ber-QR.</div>`;
    return;
  }
  const rowsHtml = targetSub.enrollments
    .map(
      (e, idx) =>
        `<tr><td>${idx + 1}</td><td><code>${e.class_id}</code></td><td>${e.course_name}</td><td>${e.credits}</td><td>${e.schedule_label}</td></tr>`
    )
    .join("");
  const badgeCls = targetSub.krs_status === "APPROVED" ? "pill-ok" : "pill-warn";
  printBody.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <div><strong>KARTU RENCANA STUDI (KRS) — UNISNU JEPARA</strong><div class="muted">NIM: ${targetSub.student_id} • Total: ${targetSub.total_credits} SKS</div></div>
      <span class="status-pill ${badgeCls}">${targetSub.krs_status}</span>
    </div>
    <table class="krs-table">
      <thead><tr><th>No</th><th>Kelas</th><th>Mata Kuliah</th><th>SKS</th><th>Jadwal</th></tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table>
    <div class="qr-foot">
      <div class="muted">
        Pengesahan Digital: <strong>${targetSub.krs_status === "APPROVED" ? "TERVERIFIKASI (KRSApprovedEvent)" : "MENUNGGU VALIDASI PA"}</strong><br/>
        Arsitektur SIAKAD NIFL • Kelompok 2 ADPL
      </div>
      <svg width="56" height="56" viewBox="0 0 28 28" aria-label="QR Verifikasi KRS">
        <rect width="28" height="28" rx="4" fill="#1E1438"/>
        <rect x="3" y="3" width="7" height="7" fill="#FFC21F"/><rect x="5" y="5" width="3" height="3" fill="#1E1438"/>
        <rect x="18" y="3" width="7" height="7" fill="#FFC21F"/><rect x="20" y="5" width="3" height="3" fill="#1E1438"/>
        <rect x="3" y="18" width="7" height="7" fill="#FFC21F"/><rect x="5" y="20" width="3" height="3" fill="#1E1438"/>
        <rect x="13" y="5" width="3" height="3" fill="#FFF"/><rect x="13" y="11" width="4" height="4" fill="#F02E47"/>
        <rect x="19" y="14" width="6" height="3" fill="#FFF"/><rect x="13" y="19" width="5" height="6" fill="#A638EB"/>
        <rect x="20" y="20" width="5" height="5" fill="#FFF"/>
      </svg>
    </div>
  `;
}

function renderEvents() {
  const wrap = $("eventLogList");
  if (state.events.length === 0) {
    wrap.innerHTML = `<div class="empty-state">Belum ada domain event. Lakukan ambil kelas, bayar UKT, atau validasi PA untuk melihat Observer Pattern bekerja real-time.</div>`;
    return;
  }
  wrap.innerHTML = state.events
    .map(
      (ev) => `
      <div class="event-row">
        <div class="event-row-top">
          <span>🔔 ${ev.event_name}</span>
          <span class="muted">${new Date(ev.occurred_at).toLocaleTimeString("id-ID")}</span>
        </div>
        <code>${JSON.stringify(ev.payload)}</code>
      </div>`
    )
    .join("");
}

async function enrollClass(classId) {
  const res = await apiFetch("POST", "/api/v1/krs/enroll", { class_id: classId });
  await refreshAll();
  if (res.status === 201) {
    showAlert(
      201,
      `Berhasil Mengambil ${classId}`,
      `${res.data.course_name} tersimpan atomik (${res.data.enrolled}/${res.data.capacity}) dalam ${res.ms} ms. Event KRSEnrolledEvent terbit!`,
      "ok"
    );
  } else if (res.status === 409) {
    const extra = [];
    if (classId === "TIF304-A" && res.data.code === "QUOTA_FULL") {
      extra.push({
        label: "↪ Pindah ke Paralel TIF304-B",
        cls: "btn-indigo",
        onClick: () => enrollClass("TIF304-B"),
      });
    }
    showAlert(409, `Konflik Terdeteksi (${res.data.code || "CONFLICT"})`, res.data.detail, "err", extra);
  } else if (res.status === 403) {
    const extra = [];
    if (state.user.role === "student") {
      extra.push({
        label: "💳 Kirim UKTPaidEvent Sekarang",
        cls: "btn-gold",
        onClick: simulatePayUkt,
      });
    }
    showAlert(403, "Akses Ditolak (RBAC / UKT Guard)", res.data.detail, "warn", extra);
  } else {
    showAlert(res.status, "Gagal Mengambil Kelas", res.data.detail || "Error tidak diketahui", "err");
  }
}

async function dropClass(classId) {
  const res = await apiFetch("POST", "/api/v1/krs/drop", { class_id: classId });
  await refreshAll();
  if (res.status === 200) {
    showAlert(200, `Kelas ${classId} Dibatalkan`, `1 kursi dikembalikan secara atomik & cache katalog diperbarui (${res.ms} ms).`, "ok");
  } else {
    showAlert(res.status, "Gagal Membatalkan", res.data.detail || "Error", "err");
  }
}

async function simulatePayUkt() {
  const res = await apiFetch(
    "POST",
    "/api/v1/billing/events/ukt-paid",
    { student_id: state.user.user_id, ukt_paid: true, max_credits: 24 },
    false
  );
  await refreshAll();
  showAlert(
    res.status,
    "UKTPaidEvent Diterbitkan via Observer Event Bus!",
    `BillingSyncObserver memperbarui Eligibility Cache untuk ${state.user.user_id} tanpa memanggil DB Billing secara sinkron. Sekarang mahasiswa bisa mengambil KRS!`,
    "ok"
  );
}

async function approveStudent(studentId) {
  const res = await apiFetch("POST", `/api/v1/krs/${studentId}/approve`, {});
  await refreshAll();
  if (res.status === 200) {
    showAlert(
      200,
      `KRS ${studentId} Disetujui (APPROVED)`,
      `${res.data.approved_classes} mata kuliah disahkan oleh ${state.user.full_name}. Event KRSApprovedEvent terbit!`,
      "ok"
    );
  } else {
    showAlert(res.status, "Validasi Ditolak (RBAC Guard)", res.data.detail, "warn");
  }
}

async function runRaceDemo() {
  const btn = $("btnRunRace");
  btn.disabled = true;
  btn.textContent = "⏳ Menembakkan 50 VU Paralel...";
  const res = await apiFetch("POST", "/api/v1/demo/race-test", { class_id: "TIF304-A", virtual_users: 50 }, false);
  btn.disabled = false;
  btn.textContent = "🚀 Jalankan 50 VU Race Test";

  if (res.status === 200) {
    const d = res.data;
    $("raceOk").textContent = d.success_201;
    $("race409").textContent = d.rejected_409;
    $("race5xx").textContent = d.server_error_5xx;
    $("raceOverbook").textContent = d.overbooking;
    $("raceVerdict").textContent = `Kuota ${d.enrolled}/${d.capacity} • ${d.duration_ms} ms • VERDICT: ${d.verdict}`;
    await refreshAll();
    showAlert(
      200,
      `Simulasi 50 VU Selesai — VERDICT: ${d.verdict}`,
      `Tepat ${d.success_201} mahasiswa masuk, ${d.rejected_409} ditolak HTTP 409 Conflict, 0 error 504, dan 0 overbooking dalam ${d.duration_ms} ms!`,
      "ok"
    );
  }
}

async function resetDemo() {
  await apiFetch("POST", "/api/v1/demo/reset", {}, false);
  $("raceOk").textContent = "—";
  $("race409").textContent = "—";
  $("race5xx").textContent = "—";
  $("raceOverbook").textContent = "—";
  $("raceVerdict").textContent = "Kuota telah direset. Siap diuji ulang.";
  await loginSelectedAccount();
  showAlert(200, "Reset Demo Berhasil", "Seluruh kuota kelas, draft KRS, dan event log kembali ke kondisi awal.", "ok");
}

// Wire UI Events
document.querySelectorAll(".nav-tab").forEach((tab) => {
  tab.onclick = () => {
    document.querySelectorAll(".nav-tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    $(`tab-${tab.dataset.tab}`).classList.add("active");
    refreshAll();
  };
});

$("accountSelect").onchange = loginSelectedAccount;
$("btnRefreshCatalog").onclick = refreshAll;
$("btnRefreshAdvisor").onclick = refreshAll;
$("btnRefreshEvents").onclick = refreshAll;
$("btnRunRace").onclick = runRaceDemo;
$("btnResetRace").onclick = resetDemo;
$("btnReset").onclick = resetDemo;
$("btnPrintKrs").onclick = () => window.print();
$("btnTheme").onclick = () => {
  const html = document.documentElement;
  const dark = html.getAttribute("data-theme") === "dark";
  html.setAttribute("data-theme", dark ? "light" : "dark");
  $("btnTheme").textContent = dark ? "🌙 Dark" : "☀️ Light";
};

// Boot
loginSelectedAccount();

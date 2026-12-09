/* SIAKAD NIFL — Production Single-Page Academic Portal */

const STORAGE_TOKEN_KEY = "siakad_nifl_jwt";
const STORAGE_THEME_KEY = "siakad_nifl_theme";

const appState = {
  token: localStorage.getItem(STORAGE_TOKEN_KEY) || "",
  user: null,
  activePage: "dashboard",
  catalog: [],
  cacheStatus: "—",
  myKrs: null,
  advisees: [],
  selectedAdviseeId: null,
  events: [],
  searchQuery: "",
  dayFilter: "ALL",
};

const $ = (id) => document.getElementById(id);

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatIdr(n) {
  return "Rp " + Number(n || 0).toLocaleString("id-ID");
}

function showToast(title, message, type = "ok") {
  const stack = $("toastStack");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `<strong>${esc(title)}</strong><span>${esc(message)}</span>`;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function api(method, path, body = null) {
  const headers = { "Content-Type": "application/json" };
  if (appState.token) headers["Authorization"] = `Bearer ${appState.token}`;
  const res = await fetch(path, {
    method,
    headers,
    body: body !== null ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== "/api/v1/auth/login") {
    clearSession();
  }
  return { status: res.status, data };
}

function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(STORAGE_THEME_KEY, theme);
  const btn = $("btnThemeToggle");
  if (btn) btn.textContent = theme === "dark" ? "Mode Terang" : "Mode Gelap";
}

function clearSession() {
  appState.token = "";
  appState.user = null;
  localStorage.removeItem(STORAGE_TOKEN_KEY);
  $("appView").classList.add("hidden");
  $("loginView").classList.remove("hidden");
}

/* ========================================================================= */
/* AUTHENTICATION & BOOTSTRAP                                                */
/* ========================================================================= */
async function boot() {
  setTheme(localStorage.getItem(STORAGE_THEME_KEY) || "light");
  if (!appState.token) {
    clearSession();
    return;
  }
  const me = await api("GET", "/api/v1/auth/me");
  if (me.status !== 200 || !me.data.user) {
    clearSession();
    return;
  }
  enterApp(me.data.user);
}

async function enterApp(user) {
  appState.user = user;
  $("loginView").classList.add("hidden");
  $("appView").classList.remove("hidden");

  const initials = user.full_name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0].toUpperCase())
    .join("");
  $("sideAvatar").textContent = initials || "SN";
  $("sideName").textContent = user.full_name;
  $("sideId").textContent = user.user_id;
  const roleLabel = { student: "MAHASISWA", advisor: "DOSEN PA", admin: "ADMIN AKADEMIK" };
  $("sideRoleBadge").textContent = roleLabel[user.role] || user.role.toUpperCase();

  appState.activePage =
    user.role === "student" ? "dashboard" : user.role === "advisor" ? "advisor_home" : "admin_classes";

  buildSidebarMenu();
  await loadRoleData();
  renderActivePage();
}

function buildSidebarMenu() {
  const role = appState.user.role;
  const menus = {
    student: [
      { group: "Akademik" },
      { id: "dashboard", label: "Dashboard & Biodata", icon: "🏠" },
      { id: "ukt", label: "UKT & Herregistrasi", icon: "💳" },
      { id: "catalog", label: "Katalog & Jadwal", icon: "📅" },
      { id: "krs", label: "Pengisian KRS", icon: "📝" },
      { id: "krs_card", label: "Kartu KRS Resmi", icon: "📄" },
    ],
    advisor: [
      { group: "Pembimbing Akademik" },
      { id: "advisor_home", label: "Validasi KRS Bimbingan", icon: "🎓" },
      { id: "catalog", label: "Katalog & Kuota Kelas", icon: "📅" },
      { id: "audit", label: "Log Aktivitas Akademik", icon: "🛰️" },
    ],
    admin: [
      { group: "Administrasi Akademik" },
      { id: "admin_classes", label: "Manajemen Kelas & Kuota", icon: "🏛️" },
      { id: "advisor_home", label: "Rekap KRS Mahasiswa", icon: "📊" },
      { id: "audit", label: "Monitoring & Audit Sistem", icon: "🛰️" },
    ],
  };

  const nav = $("sideNav");
  nav.innerHTML = "";
  (menus[role] || []).forEach((item) => {
    if (item.group) {
      const g = document.createElement("div");
      g.className = "nav-group-label";
      g.textContent = item.group;
      nav.appendChild(g);
      return;
    }
    const btn = document.createElement("button");
    btn.className = `side-item ${appState.activePage === item.id ? "active" : ""}`;
    btn.innerHTML = `<span>${item.icon}</span><span>${esc(item.label)}</span>`;
    btn.onclick = async () => {
      appState.activePage = item.id;
      closeMobileDrawer();
      buildSidebarMenu();
      await loadRoleData();
      renderActivePage();
    };
    nav.appendChild(btn);
  });
}

async function loadRoleData() {
  const cat = await api("GET", "/api/v1/krs/catalog");
  if (cat.status === 200) {
    appState.catalog = cat.data.classes || [];
    appState.cacheStatus = cat.data.cache_status || "OK";
    $("cacheStatusPill").textContent = `Read-Cache: ${appState.cacheStatus}`;
  }

  if (appState.user.role === "student") {
    const krs = await api("GET", "/api/v1/krs/my");
    if (krs.status === 200) appState.myKrs = krs.data;
  } else {
    const adv = await api("GET", "/api/v1/advisor/students");
    if (adv.status === 200) {
      appState.advisees = adv.data.students || [];
      if (!appState.selectedAdviseeId && appState.advisees.length > 0) {
        appState.selectedAdviseeId = appState.advisees[0].student_id;
      }
    }
    const ev = await api("GET", "/api/v1/system/events");
    if (ev.status === 200) appState.events = ev.data.events || [];
  }
}

/* ========================================================================= */
/* PAGE RENDERING                                                            */
/* ========================================================================= */
function setHeader(title, subtitle) {
  $("pageTitle").textContent = title;
  $("pageSubtitle").textContent = subtitle;
}

function statusPillHtml(status) {
  const map = {
    APPROVED: ["pill-ok", "DISETUJUI PA"],
    SUBMITTED: ["pill-info", "MENUNGGU VALIDASI PA"],
    REVISION: ["pill-err", "PERLU REVISI PA"],
    DRAFT: ["pill-warn", "DRAFT KRS"],
    EMPTY: ["pill-warn", "BELUM MENGISI"],
    PAID: ["pill-ok", "LUNAS"],
    UNPAID: ["pill-err", "BELUM LUNAS"],
  };
  const [cls, txt] = map[status] || ["pill-info", status];
  return `<span class="pill ${cls}">${esc(txt)}</span>`;
}

function renderActivePage() {
  const p = appState.activePage;
  if (p === "dashboard") return renderStudentDashboard();
  if (p === "ukt") return renderUktPage();
  if (p === "catalog") return renderCatalogPage();
  if (p === "krs") return renderKrsPage();
  if (p === "krs_card") return renderKrsCardPage();
  if (p === "advisor_home") return renderAdvisorPage();
  if (p === "admin_classes") return renderAdminClassesPage();
  if (p === "audit") return renderAuditPage();
}

function renderStudentDashboard() {
  const u = appState.user;
  const krs = appState.myKrs || { total_credits: 0, max_credits: 24, ukt_paid: false, krs_status: "EMPTY", enrollments: [] };
  setHeader("Dashboard & Biodata Mahasiswa", `${u.program_study} • Semester ${u.semester} • Gasal 2026/2027`);

  const rows = krs.enrollments.length
    ? `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Kelas</th><th>Mata Kuliah</th><th>SKS</th><th>Jadwal</th><th>Ruang</th></tr></thead>
        <tbody>${krs.enrollments.map((e) => `<tr>
          <td><code>${esc(e.class_id)}</code></td><td><strong>${esc(e.course_name)}</strong></td>
          <td>${e.credits}</td><td>${esc(e.schedule_label)}</td><td>${esc(e.room)}</td>
        </tr>`).join("")}</tbody></table></div>`
    : `<div class="empty-box">Anda belum mengambil mata kuliah semester ini. Buka menu <strong>Pengisian KRS</strong> untuk memilih kelas.</div>`;

  $("mainContent").innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card"><span class="kpi-label">IPK Kumulatif</span><strong class="kpi-val">${u.gpa.toFixed(2)}</strong><span class="kpi-sub">IPS Semester Lalu: ${u.last_ips.toFixed(2)}</span></div>
      <div class="kpi-card accent-gold"><span class="kpi-label">Status Herregistrasi UKT</span><strong class="kpi-val">${krs.ukt_paid ? "AKTIF" : "BELUM LUNAS"}</strong><span class="kpi-sub">${krs.ukt_paid ? "Siap mengisi KRS" : "Selesaikan di menu UKT"}</span></div>
      <div class="kpi-card accent-crimson"><span class="kpi-label">Beban SKS Diambil</span><strong class="kpi-val">${krs.total_credits} / ${krs.max_credits} SKS</strong><span class="kpi-sub">Total SKS Lulus: ${u.completed_credits} SKS</span></div>
      <div class="kpi-card accent-violet"><span class="kpi-label">Status Validasi KRS</span><strong class="kpi-val" style="font-size:17px">${statusPillHtml(krs.krs_status)}</strong><span class="kpi-sub">Dosen PA: ${esc(u.advisor_name)}</span></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <div><h2>Jadwal Kuliah Terdaftar Semester Ini</h2><p class="muted">Sinkron real-time dengan modul Pengisian KRS</p></div>
          <button class="btn btn-sm btn-primary" id="btnGoKrs">Kelola KRS →</button>
        </div>
        ${krs.advisor_note ? `<div class="note-box ${krs.krs_status === "APPROVED" ? "approved" : ""}"><strong>Catatan Dosen PA:</strong> ${esc(krs.advisor_note)}</div>` : ""}
        ${rows}
      </div>

      <div class="card">
        <div class="card-head"><h2>Biodata Akademik</h2></div>
        <div style="display:flex;flex-direction:column;gap:8px;font-size:13.5px">
          <div><span class="muted">Nama Lengkap</span><br/><strong>${esc(u.full_name)}</strong></div>
          <div><span class="muted">Nomor Induk Mahasiswa (NIM)</span><br/><code>${esc(u.user_id)}</code></div>
          <div><span class="muted">Program Studi</span><br/><strong>${esc(u.program_study)}</strong></div>
          <div><span class="muted">Dosen Pembimbing Akademik</span><br/><strong>${esc(u.advisor_name)}</strong></div>
          <div><span class="muted">Semester / Status</span><br/><strong>Semester ${u.semester} • Mahasiswa Aktif</strong></div>
        </div>
      </div>
    </div>
  `;
  $("btnGoKrs").onclick = async () => {
    appState.activePage = "krs";
    buildSidebarMenu();
    await loadRoleData();
    renderActivePage();
  };
}

function renderUktPage() {
  const krs = appState.myKrs || {};
  const inv = krs.invoice;
  setHeader("Tagihan UKT & Herregistrasi", "Sinkronisasi status pembayaran asinkron via UKTPaidEvent");

  if (!inv) {
    $("mainContent").innerHTML = `<div class="card"><div class="empty-box">Tidak ada tagihan aktif.</div></div>`;
    return;
  }
  const isPaid = inv.status === "PAID";
  $("mainContent").innerHTML = `
    <div class="grid-even">
      <div class="card">
        <div class="card-head">
          <div><h2>Tagihan Semester ${esc(inv.semester_label)}</h2><p class="muted">Nomor Invoice: <code>${esc(inv.invoice_id)}</code></p></div>
          ${statusPillHtml(inv.status)}
        </div>
        <div class="invoice-box">
          <div><span class="muted">Total Tagihan UKT</span><div style="font-size:26px;font-weight:900">${formatIdr(inv.amount_idr)}</div></div>
          <div><span class="muted">Virtual Account (${esc(inv.bank_name)})</span><div class="va-display">${esc(inv.va_number)}</div></div>
          ${isPaid
            ? `<div class="note-box approved">Pembayaran telah terverifikasi pada ${new Date(inv.paid_at).toLocaleString("id-ID")}. Akses Pengisian KRS Anda aktif (maksimal 24 SKS).</div>`
            : `<p class="muted">Setelah melakukan transfer ke Nomor Virtual Account di atas, klik tombol konfirmasi untuk memicu sinkronisasi status herregistrasi ke portal KRS.</p>
               <button id="btnPayVa" class="btn btn-success">Konfirmasi Pembayaran Virtual Account</button>`
          }
        </div>
      </div>
      <div class="card">
        <div class="card-head"><h2>Informasi Layanan Keuangan</h2></div>
        <p class="muted" style="line-height:1.7">
          Sistem pembayaran UKT terisolasi penuh dari layanan pengisian KRS. Ketika pembayaran terverifikasi,
          layanan keuangan menerbitkan event <code>UKTPaidEvent</code> yang secara otomatis mengaktifkan status
          herregistrasi pada cache portal KRS tanpa memperlambat proses transaksi akademik.
        </p>
      </div>
    </div>
  `;
  const btn = $("btnPayVa");
  if (btn) {
    btn.onclick = async () => {
      btn.disabled = true;
      const res = await api("POST", "/api/v1/billing/pay", {});
      if (res.status === 200) {
        showToast("Pembayaran UKT Terverifikasi", "Status herregistrasi aktif. Anda kini dapat mengisi KRS.", "ok");
        await loadRoleData();
        renderUktPage();
      } else {
        btn.disabled = false;
        showToast("Gagal Memproses", res.data.detail || "Terjadi kesalahan", "err");
      }
    };
  }
}

function renderCatalogPage() {
  setHeader("Katalog Mata Kuliah & Jadwal", "Data jadwal & sisa kuota dilayani melalui Read-Cache real-time");
  const q = appState.searchQuery.toLowerCase();
  const day = appState.dayFilter;
  const filtered = appState.catalog.filter((c) => {
    const matchDay = day === "ALL" || c.day === day;
    const matchQ =
      !q ||
      c.class_id.toLowerCase().includes(q) ||
      c.course_name.toLowerCase().includes(q) ||
      c.lecturer.toLowerCase().includes(q);
    return matchDay && matchQ;
  });

  $("mainContent").innerHTML = `
    <div class="card">
      <div class="card-head">
        <div><h2>Daftar Kelas Perkuliahan Ditawarkan</h2><p class="muted">Menampilkan ${filtered.length} dari ${appState.catalog.length} kelas aktif</p></div>
        <button id="btnReloadCat" class="btn btn-sm btn-ghost">↻ Muat Ulang</button>
      </div>
      <div class="filter-bar">
        <input id="inpSearchCat" type="text" placeholder="Cari kode kelas, mata kuliah, atau dosen..." value="${esc(appState.searchQuery)}" />
        <select id="selDayCat">
          ${["ALL", "Senin", "Selasa", "Rabu", "Kamis", "Jumat"].map((d) =>
            `<option value="${d}" ${day === d ? "selected" : ""}>${d === "ALL" ? "Semua Hari" : d}</option>`
          ).join("")}
        </select>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Kelas</th><th>Mata Kuliah</th><th>SKS</th><th>Jadwal &amp; Ruang</th><th>Dosen Pengampu</th><th>Kuota</th></tr></thead>
          <tbody>
            ${filtered.map((c) => `<tr>
              <td><code>${esc(c.class_id)}</code></td>
              <td><strong>${esc(c.course_name)}</strong><div class="muted">${esc(c.course_code)}</div></td>
              <td>${c.credits}</td>
              <td>${esc(c.schedule_label)}<div class="muted">${esc(c.room)}</div></td>
              <td>${esc(c.lecturer)}</td>
              <td>${c.remaining_quota === 0 ? `<span class="pill pill-err">PENUH (${c.enrolled}/${c.capacity})</span>` : `<span class="pill pill-ok">Sisa ${c.remaining_quota} (${c.enrolled}/${c.capacity})</span>`}</td>
            </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
  $("inpSearchCat").oninput = (e) => { appState.searchQuery = e.target.value; renderCatalogPage(); };
  $("selDayCat").onchange = (e) => { appState.dayFilter = e.target.value; renderCatalogPage(); };
  $("btnReloadCat").onclick = async () => { await loadRoleData(); renderCatalogPage(); };
}

function renderKrsPage() {
  const krs = appState.myKrs || { total_credits: 0, max_credits: 24, ukt_paid: false, krs_status: "EMPTY", enrollments: [] };
  const enrolledIds = new Set(krs.enrollments.map((e) => e.class_id));
  const locked = krs.krs_status === "APPROVED";
  setHeader("Pengisian Kartu Rencana Studi (KRS)", "Transaksi kuota atomik & deteksi bentrok jadwal otomatis");

  const sksPct = Math.min(100, Math.round((krs.total_credits / krs.max_credits) * 100));

  $("mainContent").innerHTML = `
    ${!krs.ukt_paid ? `<div class="note-box"><strong>Perhatian:</strong> Tagihan UKT semester ini belum lunas. Selesaikan pembayaran pada menu <strong>UKT &amp; Herregistrasi</strong> sebelum mengambil mata kuliah.</div>` : ""}
    ${krs.advisor_note ? `<div class="note-box ${locked ? "approved" : ""}"><strong>Catatan Dosen PA:</strong> ${esc(krs.advisor_note)}</div>` : ""}

    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <div><h2>Pilih Mata Kuliah &amp; Kelas</h2><p class="muted">Kuota diperbarui secara atomik untuk mencegah kelebihan kapasitas</p></div>
          <button id="btnRefreshKrs" class="btn btn-sm btn-ghost">↻ Refresh</button>
        </div>
        <div class="course-grid" id="krsCourseGrid"></div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h2>Ringkasan KRS Saya</h2><p class="muted">${krs.enrollments.length} mata kuliah terpilih</p></div>
          ${statusPillHtml(krs.krs_status)}
        </div>
        <div style="margin-bottom:14px">
          <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:5px">
            <span>Beban SKS Terdaftar</span><strong>${krs.total_credits} / ${krs.max_credits} SKS</strong>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${sksPct}%"></div></div>
        </div>

        <div id="myKrsItems" style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">
          ${krs.enrollments.length === 0
            ? `<div class="empty-box">Belum ada mata kuliah dipilih.</div>`
            : krs.enrollments.map((item) => `
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--bg-subtle)">
                <div>
                  <strong style="font-size:13px">${esc(item.class_id)} — ${esc(item.course_name)}</strong>
                  <div class="muted">${item.credits} SKS • ${esc(item.schedule_label)}</div>
                </div>
                ${locked ? "" : `<button class="btn btn-sm btn-ghost" data-drop="${esc(item.class_id)}">Batal</button>`}
              </div>`).join("")}
        </div>

        ${locked
          ? `<button id="btnOpenPrintCard" class="btn btn-success btn-block">Lihat &amp; Cetak Kartu KRS Resmi →</button>`
          : `<button id="btnSubmitKrs" class="btn btn-primary btn-block" ${krs.enrollments.length === 0 ? "disabled" : ""}>
              ${krs.krs_status === "SUBMITTED" ? "KRS Telah Diajukan (Menunggu Validasi PA)" : "Ajukan Validasi ke Dosen PA"}
            </button>`
        }
      </div>
    </div>
  `;

  const grid = $("krsCourseGrid");
  appState.catalog.forEach((c) => {
    const isEnr = enrolledIds.has(c.class_id);
    const isFull = c.remaining_quota === 0;
    const pct = Math.min(100, Math.round((c.enrolled / c.capacity) * 100));
    const card = document.createElement("div");
    card.className = `course-card ${isEnr ? "is-enrolled" : ""} ${isFull ? "is-full" : ""}`;
    card.innerHTML = `
      <div class="course-top">
        <span class="course-code-pill">${esc(c.class_id)}</span>
        <span class="muted"><strong>${c.credits} SKS</strong></span>
      </div>
      <div class="course-title">${esc(c.course_name)}</div>
      <div class="course-meta">
        <span>🕒 ${esc(c.schedule_label)} • ${esc(c.room)}</span>
        <span>👤 ${esc(c.lecturer)}</span>
      </div>
      <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:700">
        <span>Terisi ${c.enrolled}/${c.capacity}</span>
        <span>Sisa ${c.remaining_quota} kursi</span>
      </div>
      <div class="progress-track"><div class="progress-fill ${isFull ? "full" : ""}" style="width:${pct}%"></div></div>
      <div style="display:flex;justify-content:flex-end;margin-top:4px">
        ${isEnr
          ? `<button class="btn btn-sm btn-ghost" data-drop="${esc(c.class_id)}" ${locked ? "disabled" : ""}>✕ Batalkan</button>`
          : `<button class="btn btn-sm ${isFull ? "btn-crimson" : "btn-primary"}" data-enroll="${esc(c.class_id)}" ${locked ? "disabled" : ""}>${isFull ? "Kuota Penuh" : "+ Ambil Kelas"}</button>`
        }
      </div>
    `;
    grid.appendChild(card);
  });

  $("mainContent").querySelectorAll("[data-enroll]").forEach((b) => {
    b.onclick = () => handleEnroll(b.dataset.enroll);
  });
  $("mainContent").querySelectorAll("[data-drop]").forEach((b) => {
    b.onclick = () => handleDrop(b.dataset.drop);
  });
  $("btnRefreshKrs").onclick = async () => { await loadRoleData(); renderKrsPage(); };
  const btnSub = $("btnSubmitKrs");
  if (btnSub) {
    btnSub.onclick = async () => {
      const res = await api("POST", "/api/v1/krs/submit", {});
      if (res.status === 200) {
        showToast("KRS Diajukan", "Pengajuan KRS Anda telah dikirim ke Dosen PA untuk validasi.", "ok");
        await loadRoleData();
        renderKrsPage();
      } else {
        showToast("Gagal Mengajukan", res.data.detail || "Terjadi kesalahan", "err");
      }
    };
  }
  const btnCard = $("btnOpenPrintCard");
  if (btnCard) {
    btnCard.onclick = () => {
      appState.activePage = "krs_card";
      buildSidebarMenu();
      renderActivePage();
    };
  }
}

async function handleEnroll(classId) {
  const res = await api("POST", "/api/v1/krs/enroll", { class_id: classId });
  await loadRoleData();
  renderKrsPage();

  if (res.status === 201) {
    showToast(`Kelas ${classId} Ditambahkan`, `${res.data.course_name} berhasil disimpan ke KRS.`, "ok");
  } else if (res.status === 409) {
    openConflictModal(classId, res.data);
  } else {
    showToast(`Gagal (${res.status})`, res.data.detail || "Permintaan ditolak", "warn");
  }
}

async function handleDrop(classId) {
  const res = await api("POST", "/api/v1/krs/drop", { class_id: classId });
  await loadRoleData();
  renderKrsPage();
  if (res.status === 200) {
    showToast(`Kelas ${classId} Dibatalkan`, "Kuota kelas telah dikembalikan ke sistem.", "ok");
  } else {
    showToast("Tidak Dapat Membatalkan", res.data.detail || "Terjadi kesalahan", "err");
  }
}

function openConflictModal(classId, data) {
  $("conflictTitle").textContent =
    data.code === "QUOTA_FULL"
      ? `Kuota Kelas ${classId} Telah Penuh`
      : data.code === "SCHEDULE_CONFLICT"
        ? `Bentrok Jadwal Perkuliahan`
        : `Konflik Pengambilan Kelas`;
  $("conflictMessage").textContent = data.detail || "Tidak dapat memproses pengambilan kelas.";
  const act = $("conflictActions");
  act.innerHTML = "";

  // Cari alternatif kelas paralel dengan kode mata kuliah sama yang masih tersedia
  const target = appState.catalog.find((c) => c.class_id === classId);
  if (data.code === "QUOTA_FULL" && target) {
    const alt = appState.catalog.find(
      (c) => c.course_code === target.course_code && c.class_id !== classId && c.remaining_quota > 0
    );
    if (alt) {
      const bAlt = document.createElement("button");
      bAlt.className = "btn btn-primary";
      bAlt.textContent = `Ambil Kelas Paralel ${alt.class_id} (Sisa ${alt.remaining_quota})`;
      bAlt.onclick = () => {
        $("conflictModal").classList.add("hidden");
        handleEnroll(alt.class_id);
      };
      act.appendChild(bAlt);
    }
  }
  const bClose = document.createElement("button");
  bClose.className = "btn btn-ghost";
  bClose.textContent = "Tutup";
  bClose.onclick = () => $("conflictModal").classList.add("hidden");
  act.appendChild(bClose);
  $("conflictModal").classList.remove("hidden");
}

function renderKrsCardPage() {
  const u = appState.user;
  const krs = appState.myKrs || { enrollments: [], total_credits: 0, krs_status: "EMPTY", verification_hash: "—" };
  setHeader("Kartu Rencana Studi (KRS) Resmi", "Dokumen akademik resmi siap cetak A4 / Simpan PDF");

  $("mainContent").innerHTML = `
    <div style="display:flex;justify-content:flex-end;margin-bottom:12px" class="no-print">
      <button id="btnPrintSheet" class="btn btn-primary" ${krs.enrollments.length === 0 ? "disabled" : ""}>🖨️ Cetak / Simpan PDF (A4)</button>
    </div>
    <div class="krs-sheet">
      <div class="krs-kop">
        <div>
          <div style="font-size:12px;font-weight:700;color:var(--indigo)">UNIVERSITAS ISLAM NAHDLATUL ULAMA (UNISNU) JEPARA</div>
          <div style="font-size:19px;font-weight:900">KARTU RENCANA STUDI (KRS) — GASAL 2026/2027</div>
          <div class="muted">Fakultas Sains &amp; Teknologi • Program Studi Teknik Informatika</div>
        </div>
        ${statusPillHtml(krs.krs_status)}
      </div>
      <div class="krs-info-grid">
        <div><span class="muted">Nama Mahasiswa:</span> <strong>${esc(u.full_name)}</strong></div>
        <div><span class="muted">NIM:</span> <code>${esc(u.user_id)}</code></div>
        <div><span class="muted">Dosen PA:</span> <strong>${esc(u.advisor_name)}</strong></div>
        <div><span class="muted">Total SKS:</span> <strong>${krs.total_credits} SKS</strong></div>
      </div>
      ${krs.enrollments.length === 0
        ? `<div class="empty-box">Belum ada mata kuliah pada KRS Anda.</div>`
        : `<table class="data-table">
            <thead><tr><th>No</th><th>Kelas</th><th>Kode MK</th><th>Mata Kuliah</th><th>SKS</th><th>Jadwal &amp; Ruang</th></tr></thead>
            <tbody>
              ${krs.enrollments.map((e, i) => `<tr>
                <td>${i + 1}</td><td><code>${esc(e.class_id)}</code></td><td>${esc(e.course_code)}</td>
                <td><strong>${esc(e.course_name)}</strong></td><td>${e.credits}</td>
                <td>${esc(e.schedule_label)} (${esc(e.room)})</td>
              </tr>`).join("")}
            </tbody>
          </table>`}
      <div class="krs-sign-row">
        <div class="muted" style="font-size:12px">
          <div>Kode Pengesahan Digital: <code>${esc(krs.verification_hash)}</code></div>
          <div>Status Validasi: <strong>${krs.krs_status === "APPROVED" ? "DISAHKAN OLEH DOSEN PA" : "BELUM DISAHKAN"}</strong></div>
          ${krs.advisor_note ? `<div>Catatan PA: ${esc(krs.advisor_note)}</div>` : ""}
        </div>
        <svg width="64" height="64" viewBox="0 0 28 28" aria-label="QR Verifikasi KRS">
          <rect width="28" height="28" rx="4" fill="#1E1438"/>
          <rect x="3" y="3" width="7" height="7" fill="#FFC21F"/><rect x="5" y="5" width="3" height="3" fill="#1E1438"/>
          <rect x="18" y="3" width="7" height="7" fill="#FFC21F"/><rect x="20" y="5" width="3" height="3" fill="#1E1438"/>
          <rect x="3" y="18" width="7" height="7" fill="#FFC21F"/><rect x="5" y="20" width="3" height="3" fill="#1E1438"/>
          <rect x="13" y="4" width="3" height="4" fill="#FFF"/><rect x="12" y="11" width="5" height="4" fill="#F02E47"/>
          <rect x="19" y="13" width="6" height="3" fill="#FFF"/><rect x="12" y="18" width="5" height="7" fill="#A638EB"/>
          <rect x="20" y="19" width="5" height="6" fill="#FFF"/>
        </svg>
      </div>
    </div>
  `;
  $("btnPrintSheet").onclick = () => window.print();
}

function renderAdvisorPage() {
  const isAdvisor = appState.user.role === "advisor";
  setHeader(
    isAdvisor ? "Portal Validasi KRS — Dosen PA" : "Rekapitulasi KRS Mahasiswa",
    "Peninjauan rencana studi, catatan konsultasi, dan pengesahan digital"
  );

  const students = appState.advisees;
  const approvedCount = students.filter((s) => s.krs_status === "APPROVED").length;
  const pendingCount = students.filter((s) => s.krs_status === "SUBMITTED" || s.krs_status === "DRAFT").length;
  const revCount = students.filter((s) => s.krs_status === "REVISION").length;
  const selected = students.find((s) => s.student_id === appState.selectedAdviseeId) || students[0];

  $("mainContent").innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card"><span class="kpi-label">Total Mahasiswa</span><strong class="kpi-val">${students.length}</strong><span class="kpi-sub">Teknik Informatika</span></div>
      <div class="kpi-card accent-gold"><span class="kpi-label">Menunggu Validasi</span><strong class="kpi-val">${pendingCount}</strong><span class="kpi-sub">Draft &amp; Diajukan</span></div>
      <div class="kpi-card accent-green"><span class="kpi-label">KRS Disetujui</span><strong class="kpi-val">${approvedCount}</strong><span class="kpi-sub">Siap cetak kartu KRS</span></div>
      <div class="kpi-card accent-crimson"><span class="kpi-label">Diminta Revisi</span><strong class="kpi-val">${revCount}</strong><span class="kpi-sub">Menunggu perbaikan</span></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <h2>Daftar Mahasiswa Bimbingan</h2>
          <button id="btnReloadAdv" class="btn btn-sm btn-ghost">↻ Refresh</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>NIM &amp; Nama</th><th>UKT</th><th>SKS</th><th>Status KRS</th><th>Aksi</th></tr></thead>
            <tbody>
              ${students.map((s) => `
                <tr style="${selected && s.student_id === selected.student_id ? "background:var(--info-bg)" : ""}">
                  <td><strong>${esc(s.full_name)}</strong><div class="muted"><code>${esc(s.student_id)}</code> • IPK ${s.gpa.toFixed(2)}</div></td>
                  <td>${statusPillHtml(s.ukt_paid ? "PAID" : "UNPAID")}</td>
                  <td><strong>${s.total_credits}</strong> / ${s.max_credits}</td>
                  <td>${statusPillHtml(s.krs_status)}</td>
                  <td><button class="btn btn-sm btn-ghost" data-inspect="${esc(s.student_id)}">Periksa</button></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h2>Inspeksi KRS Mahasiswa</h2><p class="muted">${selected ? `${esc(selected.full_name)} (${esc(selected.student_id)})` : "Pilih mahasiswa"}</p></div>
          ${selected ? statusPillHtml(selected.krs_status) : ""}
        </div>
        ${!selected || selected.enrollments.length === 0
          ? `<div class="empty-box">Mahasiswa ini belum mengambil mata kuliah pada semester berjalan.</div>`
          : `
            <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:14px">
              ${selected.enrollments.map((e) => `
                <div style="padding:9px 11px;border:1px solid var(--border);border-radius:9px;background:var(--bg-subtle)">
                  <strong style="font-size:13px">${esc(e.class_id)} — ${esc(e.course_name)}</strong>
                  <div class="muted">${e.credits} SKS • ${esc(e.schedule_label)} • ${esc(e.room)}</div>
                </div>`).join("")}
            </div>
            ${isAdvisor ? `
              <div class="field" style="margin-bottom:12px">
                <label for="inpPaNote">Catatan Konsultasi Dosen PA</label>
                <textarea id="inpPaNote" rows="2" placeholder="Tuliskan catatan persetujuan atau arahan revisi...">${esc(selected.advisor_note || "")}</textarea>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button id="btnApproveStu" class="btn btn-success" style="flex:1">✓ Setujui KRS (APPROVED)</button>
                <button id="btnReviseStu" class="btn btn-warn" style="flex:1">↺ Minta Revisi</button>
              </div>
            ` : `<div class="muted">Tampilan baca-saja untuk Admin Akademik. Persetujuan KRS dilakukan oleh Dosen PA.</div>`}
          `}
      </div>
    </div>
  `;

  $("btnReloadAdv").onclick = async () => { await loadRoleData(); renderAdvisorPage(); };
  $("mainContent").querySelectorAll("[data-inspect]").forEach((b) => {
    b.onclick = () => { appState.selectedAdviseeId = b.dataset.inspect; renderAdvisorPage(); };
  });
  const btnApp = $("btnApproveStu");
  if (btnApp && selected) {
    btnApp.onclick = async () => {
      const note = $("inpPaNote").value;
      const res = await api("POST", `/api/v1/krs/${selected.student_id}/approve`, { note });
      if (res.status === 200) {
        showToast("KRS Disetujui", `KRS ${selected.full_name} berhasil disahkan (KRSApprovedEvent).`, "ok");
        await loadRoleData();
        renderAdvisorPage();
      } else {
        showToast("Gagal Menyetujui", res.data.detail || "Terjadi kesalahan", "err");
      }
    };
  }
  const btnRev = $("btnReviseStu");
  if (btnRev && selected) {
    btnRev.onclick = async () => {
      const note = $("inpPaNote").value;
      const res = await api("POST", `/api/v1/krs/${selected.student_id}/revision`, { note });
      if (res.status === 200) {
        showToast("Permintaan Revisi Dikirim", `Catatan revisi terkirim ke ${selected.full_name}.`, "warn");
        await loadRoleData();
        renderAdvisorPage();
      } else {
        showToast("Gagal", res.data.detail || "Terjadi kesalahan", "err");
      }
    };
  }
}

function renderAdminClassesPage() {
  setHeader("Manajemen Kelas & Kuota — Admin BAAK", "Pembukaan kelas paralel dan penyesuaian kapasitas secara persisten");
  const totalSeats = appState.catalog.reduce((s, c) => s + c.capacity, 0);
  const totalEnrolled = appState.catalog.reduce((s, c) => s + c.enrolled, 0);
  const fullClasses = appState.catalog.filter((c) => c.remaining_quota === 0).length;

  $("mainContent").innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card"><span class="kpi-label">Total Kelas Aktif</span><strong class="kpi-val">${appState.catalog.length}</strong><span class="kpi-sub">Gasal 2026/2027</span></div>
      <div class="kpi-card accent-violet"><span class="kpi-label">Total Kapasitas Kursi</span><strong class="kpi-val">${totalSeats}</strong><span class="kpi-sub">Terisi: ${totalEnrolled} kursi</span></div>
      <div class="kpi-card accent-crimson"><span class="kpi-label">Kelas Penuh (100%)</span><strong class="kpi-val">${fullClasses}</strong><span class="kpi-sub">Perlu pertimbangan kelas paralel</span></div>
      <div class="kpi-card accent-green"><span class="kpi-label">Status Read-Cache</span><strong class="kpi-val">${esc(appState.cacheStatus)}</strong><span class="kpi-sub">SQLite WAL Aktif</span></div>
    </div>

    <div class="card">
      <div class="card-head">
        <div><h2>Daftar Kelas &amp; Pengaturan Kapasitas</h2><p class="muted">Perubahan kuota langsung tersimpan di SQLite &amp; membersihkan cache katalog</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button id="btnFlushCache" class="btn btn-sm btn-ghost">Flush Read-Cache</button>
          <button id="btnOpenAddClass" class="btn btn-sm btn-primary">+ Buka Kelas Baru</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>ID Kelas</th><th>Mata Kuliah</th><th>Jadwal</th><th>Terisi / Kapasitas</th><th>Ubah Kuota</th></tr></thead>
          <tbody>
            ${appState.catalog.map((c) => `<tr>
              <td><code>${esc(c.class_id)}</code></td>
              <td><strong>${esc(c.course_name)}</strong><div class="muted">${esc(c.lecturer)}</div></td>
              <td>${esc(c.schedule_label)}<div class="muted">${esc(c.room)}</div></td>
              <td><strong>${c.enrolled} / ${c.capacity}</strong></td>
              <td>
                <div style="display:flex;gap:6px;align-items:center">
                  <input type="number" min="${c.enrolled}" max="200" value="${c.capacity}" data-cap-input="${esc(c.class_id)}" style="width:74px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;background:var(--bg-subtle);color:var(--text-primary)" />
                  <button class="btn btn-sm btn-primary" data-cap-save="${esc(c.class_id)}">Simpan</button>
                </div>
              </td>
            </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  $("btnOpenAddClass").onclick = () => $("addClassModal").classList.remove("hidden");
  $("btnFlushCache").onclick = async () => {
    const res = await api("POST", "/api/v1/admin/cache/flush", {});
    if (res.status === 200) {
      showToast("Cache Dibersihkan", "Read-Cache katalog berhasil di-invalidate.", "ok");
      await loadRoleData();
      renderAdminClassesPage();
    }
  };
  $("mainContent").querySelectorAll("[data-cap-save]").forEach((btn) => {
    btn.onclick = async () => {
      const cid = btn.dataset.capSave;
      const inp = $("mainContent").querySelector(`[data-cap-input="${cid}"]`);
      const res = await api("PATCH", `/api/v1/admin/classes/${cid}`, { capacity: Number(inp.value) });
      if (res.status === 200) {
        showToast("Kuota Diperbarui", `Kapasitas ${cid} kini ${res.data.class.capacity} kursi.`, "ok");
        await loadRoleData();
        renderAdminClassesPage();
      } else {
        showToast("Gagal Mengubah Kuota", res.data.detail || "Terjadi kesalahan", "err");
      }
    };
  });
}

function renderAuditPage() {
  setHeader("Monitoring & Audit Event Sistem", "Jejak permanen DomainEventBus (Observer Pattern) dari SQLite WAL");
  $("mainContent").innerHTML = `
    <div class="card">
      <div class="card-head">
        <div><h2>Riwayat Domain Events Terakhir</h2><p class="muted">Tercatat otomatis oleh AuditLogObserver di basis data</p></div>
        <button id="btnReloadAudit" class="btn btn-sm btn-ghost">↻ Refresh</button>
      </div>
      ${appState.events.length === 0
        ? `<div class="empty-box">Belum ada aktivitas event tercatat.</div>`
        : `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Waktu</th><th>Nama Event</th><th>Payload Transaksi</th></tr></thead>
            <tbody>
              ${appState.events.map((ev) => `<tr>
                <td style="white-space:nowrap">${new Date(ev.occurred_at).toLocaleString("id-ID")}</td>
                <td><span class="pill pill-info">${esc(ev.event_name)}</span></td>
                <td><code>${esc(JSON.stringify(ev.payload))}</code></td>
              </tr>`).join("")}
            </tbody>
          </table></div>`}
    </div>
  `;
  $("btnReloadAudit").onclick = async () => { await loadRoleData(); renderAuditPage(); };
}

/* ========================================================================= */
/* EVENT BINDINGS                                                            */
/* ========================================================================= */
function closeMobileDrawer() {
  $("sidebar").classList.remove("open");
  $("sidebarBackdrop").classList.add("hidden");
}

$("btnMobileMenu").onclick = () => {
  $("sidebar").classList.toggle("open");
  $("sidebarBackdrop").classList.toggle("hidden");
};
$("sidebarBackdrop").onclick = closeMobileDrawer;

$("btnTogglePw").onclick = () => {
  const inp = $("inpPassword");
  const isPw = inp.type === "password";
  inp.type = isPw ? "text" : "password";
  $("btnTogglePw").textContent = isPw ? "Sembunyi" : "Tampil";
};

$("loginForm").onsubmit = async (e) => {
  e.preventDefault();
  $("loginError").classList.add("hidden");
  const btn = $("btnLoginSubmit");
  btn.disabled = true;
  btn.textContent = "Memverifikasi SSO...";
  const res = await api("POST", "/api/v1/auth/login", {
    username: $("inpUsername").value.trim(),
    password: $("inpPassword").value,
  });
  btn.disabled = false;
  btn.textContent = "Masuk ke Portal SIAKAD";

  if (res.status === 200 && res.data.access_token) {
    appState.token = res.data.access_token;
    localStorage.setItem(STORAGE_TOKEN_KEY, appState.token);
    showToast("Berhasil Masuk", `Selamat datang, ${res.data.user.full_name}`, "ok");
    enterApp(res.data.user);
  } else {
    $("loginError").textContent = res.data.detail || "Gagal masuk. Periksa NIM/NIDN dan kata sandi.";
    $("loginError").classList.remove("hidden");
  }
};

$("btnLogout").onclick = async () => {
  await api("POST", "/api/v1/auth/logout", {});
  clearSession();
  showToast("Sesi Berakhir", "Token JWT Anda telah dicabut dengan aman.", "ok");
};

$("btnThemeToggle").onclick = () => {
  const cur = document.documentElement.getAttribute("data-theme");
  setTheme(cur === "dark" ? "light" : "dark");
};

$("btnCloseConflict").onclick = () => $("conflictModal").classList.add("hidden");
$("btnCloseAddClass").onclick = () => $("addClassModal").classList.add("hidden");
$("btnCancelAddClass").onclick = () => $("addClassModal").classList.add("hidden");

$("addClassForm").onsubmit = async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  const res = await api("POST", "/api/v1/admin/classes", payload);
  if (res.status === 201) {
    $("addClassModal").classList.add("hidden");
    e.target.reset();
    showToast("Kelas Dibuka", `Kelas ${res.data.class.class_id} berhasil ditambahkan.`, "ok");
    await loadRoleData();
    renderAdminClassesPage();
  } else {
    showToast("Gagal Menambah Kelas", res.data.detail || "Periksa kembali data kelas", "err");
  }
};

boot();

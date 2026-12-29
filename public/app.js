/* UniMed Frontend Controller */

const SESSION_STORAGE_KEY = "unimed_general_session_v1";
const ADMIN_SESSION_STORAGE_KEY = "unimed_admin_session_v1";
const THEME_STORAGE_KEY = "unimed_theme_v2";

const state = {
  universities: [],
  nationalHotlines: [],
  activeUniversityId: null,
  data: null,
  generalSessionToken: localStorage.getItem(SESSION_STORAGE_KEY) || "",
  adminSessionToken: localStorage.getItem(ADMIN_SESSION_STORAGE_KEY) || "",
  currentUser: null,
  currentAdmin: null,
  challengeToken: "",
  generalData: null,
  assistantGreeted: false,
};

const el = (id) => document.getElementById(id);

function showToast(message) {
  const toast = el("toast");
  toast.textContent = message;
  toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => toast.classList.add("hidden"), 3200);
}

async function api(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.generalSessionToken) {
    headers["X-UniMed-Session"] = state.generalSessionToken;
  }
  if (state.adminSessionToken) {
    headers["X-UniMed-Admin-Session"] = state.adminSessionToken;
  }
  const res = await fetch(url, {
    ...options,
    headers,
  });
  const payload = await res.json();
  if (!res.ok) {
    throw new Error(payload.error || "Request failed");
  }
  return payload;
}

function statusPillClass(status) {
  if (["On Duty", "In Stock", "Confirmed", "Completed"].includes(status)) return "pill-success";
  if (["In Consultation", "Low Stock", "Pending"].includes(status)) return "pill-warning";
  if (["Off Duty", "Out of Stock", "Cancelled"].includes(status)) return "pill-danger";
  return "pill-neutral";
}

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".mnav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  if (tabName === "general") {
    refreshGeneralTab();
    if (!state.generalSessionToken) {
      openLoginModal("user");
    }
  }
  if (tabName === "admin" && state.currentAdmin) {
    if (state.activeUniversityId !== state.currentAdmin.university_id) {
      state.activeUniversityId = state.currentAdmin.university_id;
      el("universitySelect").value = String(state.activeUniversityId);
      loadUniversityData(state.activeUniversityId);
    }
  }
}

function renderUniversityOptions(filterText = "") {
  const q = filterText.trim().toLowerCase();
  const list = state.universities.filter(
    (u) => !q || `${u.code} ${u.name} ${u.city} ${u.type}`.toLowerCase().includes(q)
  );
  const select = el("universitySelect");
  if (!list.length) {
    select.innerHTML = `<option value="">No university matched "${escapeHtml(filterText)}"</option>`;
    return;
  }
  select.innerHTML = list
    .map(
      (u) =>
        `<option value="${u.id}">${escapeHtml(u.code)} — ${escapeHtml(u.name)} (${escapeHtml(u.type)} · ${escapeHtml(u.city)})</option>`
    )
    .join("");
  if (list.some((u) => u.id === state.activeUniversityId)) {
    select.value = String(state.activeUniversityId);
  }
}

function renderGateUniversityOptions(filterText = "") {
  const gateUniSelect = el("gateUniversitySelect");
  if (!gateUniSelect) return;
  const q = filterText.trim().toLowerCase();
  const list = state.universities.filter(
    (u) => !q || `${u.code} ${u.name} ${u.city} ${u.type}`.toLowerCase().includes(q)
  );
  gateUniSelect.innerHTML =
    list
      .map((u) => `<option value="${escapeHtml(u.name)}">${escapeHtml(u.name)} (${escapeHtml(u.code)} · ${escapeHtml(u.type)})</option>`)
      .join("") + `<option value="__OTHER__">Other Bangladeshi University (Type Name)</option>`;
}

function validateRealMemberId(role, rawId) {
  const cleaned = String(rawId || "").trim();
  if (cleaned.length < 6 || cleaned.length > 22) {
    return `Enter a real ${role} ID (6–22 characters, e.g., 2021-1-60-042 or 1905042).`;
  }
  if (!/^[A-Za-z0-9][A-Za-z0-9\-/_]{4,20}[A-Za-z0-9]$/.test(cleaned)) {
    return `Use only letters, numbers, hyphens (-), or slashes (/) in your ${role} ID.`;
  }
  const digits = cleaned.replace(/\D/g, "");
  if (digits.length < 4) {
    return `Real ${role} ID must contain at least 4 numeric digits.`;
  }
  const blockedSeq = ["1234", "12345", "123456", "1234567", "12345678", "123456789", "012345", "654321", "987654"];
  if (new Set(digits.split("")).size === 1 || blockedSeq.includes(digits)) {
    return `Placeholder IDs like "${cleaned}" are not accepted. Enter your real ${role} ID.`;
  }
  const upper = cleaned.toUpperCase();
  const blockedWords = ["TEST", "DEMO", "FAKE", "ADMIN", "USER", "STUDENT", "NONE", "NULL", "SAMPLE", "QWERTY", "ABCD", "XXXX"];
  if (blockedWords.some((w) => upper.includes(w))) {
    return `Dummy/test IDs like "${cleaned}" are not allowed. Enter your real ${role} ID.`;
  }
  return null;
}

function renderAdminUniversityOptions(selectId, filterText = "") {
  const sel = el(selectId);
  if (!sel) return;
  const q = filterText.trim().toLowerCase();
  const list = state.universities.filter(
    (u) => !q || `${u.code} ${u.name} ${u.city} ${u.type}`.toLowerCase().includes(q)
  );
  sel.innerHTML = list
    .map((u) => `<option value="${u.id}">${escapeHtml(u.name)} (${escapeHtml(u.code)} · ${escapeHtml(u.type)})</option>`)
    .join("");
  if (state.activeUniversityId && list.some((u) => u.id === state.activeUniversityId)) {
    sel.value = String(state.activeUniversityId);
  }
}

async function loadOverview(preferredUniversityId = null) {
  const { universities, stats, national_hotlines } = await api("/api/overview");
  state.universities = universities;
  state.nationalHotlines = national_hotlines || [];

  el("kpiUniversities").textContent = stats.universities;
  el("kpiOnDuty").textContent = stats.doctors_on_duty;
  el("kpiMedicines").textContent = stats.medicines_tracked;
  el("kpiAppointments").textContent = stats.appointments_total;

  if (preferredUniversityId && universities.some((u) => u.id === Number(preferredUniversityId))) {
    state.activeUniversityId = Number(preferredUniversityId);
  } else if (!state.activeUniversityId || !universities.some((u) => u.id === state.activeUniversityId)) {
    const du = universities.find((u) => u.code === "DU");
    state.activeUniversityId = du?.id ?? universities[0]?.id ?? null;
  }

  renderUniversityOptions(el("universityFilterInput")?.value || "");
  renderGateUniversityOptions(el("gateUniversitySearch")?.value || "");
  renderAdminUniversityOptions("adminUniSelect", el("adminUniSearch")?.value || "");
  renderAdminUniversityOptions("modalAdminUniSelect", el("modalAdminUniSearch")?.value || "");
  renderNationalAndUniversityHotlines();

  if (state.activeUniversityId) {
    el("universitySelect").value = String(state.activeUniversityId);
    await loadUniversityData(state.activeUniversityId);
  }
}

async function loadUniversityData(universityId) {
  const data = await api(`/api/university-data?university_id=${universityId}`);
  state.data = data;
  renderBanner(data.university);
  renderDoctors();
  renderMedicines();
  renderAppointmentFormDoctors();
  renderRecentAppointments();
  renderServices();
  renderEmergencies();
  renderAdminPanel();
}

/* Official-style University Crest / Emblem SVG Generator (Zero broken images for all 170+ BD universities) */
const UNI_BRAND_PALETTES = {
  DU: ["#7f1d1d", "#b91c1c", "#fbbf24"],
  BUET: ["#881337", "#be123c", "#f8fafc"],
  BAU: ["#064e3b", "#059669", "#fbbf24"],
  RU: ["#1e3a8a", "#2563eb", "#fde047"],
  CU: ["#065f46", "#0d9488", "#fcd34d"],
  JU: ["#14532d", "#16a34a", "#fef08a"],
  SUST: ["#0c4a6e", "#0284c7", "#38bdf8"],
  KU: ["#1e3a8a", "#0f766e", "#fbbf24"],
  CUET: ["#1e293b", "#0369a1", "#38bdf8"],
  RUET: ["#312e81", "#4f46e5", "#a5b4fc"],
  KUET: ["#0f172a", "#0284c7", "#7dd3fc"],
  DUET: ["#1e3a8a", "#0d9488", "#99f6e4"],
  NSU: ["#0f2957", "#1d4ed8", "#fbbf24"],
  BRACU: ["#0c2d6b", "#1d4ed8", "#60a5fa"],
  EWU: ["#4c1d95", "#7c3aed", "#fde68a"],
  AIUB: ["#1e3a8a", "#2563eb", "#f87171"],
  IUB: ["#0f172a", "#0284c7", "#fbbf24"],
  DIU: ["#064e3b", "#0284c7", "#34d399"],
  UIU: ["#7c2d12", "#ea580c", "#fde047"],
  AUST: ["#065f46", "#047857", "#fcd34d"],
  BUP: ["#14532d", "#15803d", "#fbbf24"],
  MIST: ["#1e3a8a", "#1e40af", "#fbbf24"],
  IUT: ["#064e3b", "#0f766e", "#5eead4"],
};

function getUniversityPalette(code, type) {
  const key = String(code || "").toUpperCase();
  if (UNI_BRAND_PALETTES[key]) return UNI_BRAND_PALETTES[key];
  const fallbacks =
    type === "Public"
      ? [
          ["#0f3d5e", "#0284c7", "#fde047"],
          ["#064e3b", "#059669", "#fde68a"],
          ["#3b0764", "#7c3aed", "#fcd34d"],
          ["#7f1d1d", "#dc2626", "#fde047"],
        ]
      : [
          ["#1e3a8a", "#2563eb", "#93c5fd"],
          ["#134e4a", "#0d9488", "#99f6e4"],
          ["#431407", "#c2410c", "#fed7aa"],
          ["#1e1b4b", "#4338ca", "#c7d2fe"],
        ];
  let hash = 0;
  for (let i = 0; i < key.length; i += 1) hash = (hash * 31 + key.charCodeAt(i)) % 997;
  return fallbacks[hash % fallbacks.length];
}

function createUniversityCrestSvg(code, name, type = "Public") {
  const shortCode = String(code || "UNI").replace(/[^A-Za-z0-9]/g, "").slice(0, 6).toUpperCase() || "UNI";
  const [c1, c2, accent] = getUniversityPalette(code, type);
  const fontSize = shortCode.length <= 3 ? 25 : shortCode.length === 4 ? 20 : 16;
  const gradId = `ug_${shortCode}_${Math.abs(shortCode.charCodeAt(0) || 1)}`;
  return `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" role="img" aria-label="${escapeHtml(name || shortCode)} Logo">
      <defs>
        <linearGradient id="${gradId}" x1="0" y1="0" x2="96" y2="96" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="${c1}" />
          <stop offset="100%" stop-color="${c2}" />
        </linearGradient>
      </defs>
      <rect width="96" height="96" rx="20" fill="url(#${gradId})" />
      <path d="M48 10L78 21V46C78 65.5 65.2 79.6 48 86C30.8 79.6 18 65.5 18 46V21L48 10Z"
            fill="rgba(255,255,255,0.1)" stroke="${accent}" stroke-opacity="0.72" stroke-width="2.2" />
      <path d="M48 17L62 23L48 29L34 23L48 17Z" fill="${accent}" />
      <text x="48" y="57" text-anchor="middle" fill="#ffffff" font-family="Plus Jakarta Sans, Segoe UI, sans-serif" font-weight="800" font-size="${fontSize}" letter-spacing="0.5">${escapeHtml(shortCode)}</text>
      <rect x="45.5" y="65" width="5" height="13" rx="1.5" fill="${accent}" />
      <rect x="41.5" y="69" width="13" height="5" rx="1.5" fill="${accent}" />
    </svg>
  `;
}

function getUniversityDomain(uni) {
  const email = String(uni?.email || "").trim();
  if (email.includes("@")) {
    return email.split("@").pop().toLowerCase();
  }
  return "";
}

function buildRealUniversityLogoHtml(uni, fallbackCode, fallbackName, fallbackType = "Public") {
  const code = uni?.code || fallbackCode || "UNI";
  const name = uni?.name || fallbackName || "University";
  const type = uni?.type || fallbackType || "Public";
  const domain = getUniversityDomain(uni);
  const fallbackSvg = createUniversityCrestSvg(code, name, type);
  const encodedSvg = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(fallbackSvg.trim())}`;

  if (!domain) {
    return fallbackSvg;
  }

  const primaryLogoUrl = `https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=128`;
  const secondaryLogoUrl = `https://icons.duckduckgo.com/ip3/${encodeURIComponent(domain)}.ico`;

  return `<img src="${escapeHtml(primaryLogoUrl)}" alt="${escapeHtml(name)} Official Logo" loading="lazy" data-fallback-1="${escapeHtml(secondaryLogoUrl)}" data-fallback-2="${encodedSvg}" onerror="if(this.dataset.step!=='1'){this.dataset.step='1';this.src=this.dataset.fallback1;}else{this.onerror=null;this.src=this.dataset.fallback2;}" />`;
}

function syncUniversityBrandLogos() {
  const identity = state.currentAdmin || state.currentUser;
  const isLoggedIn = Boolean((state.currentUser && state.generalSessionToken) || (state.currentAdmin && state.adminSessionToken));

  // 1. Header Co-Brand Real University Logo (shown whenever user/admin is logged into their university)
  const cobrand = el("headerUniCobrand");
  const headerLogoSlot = el("headerUniLogoSlot");
  if (cobrand && headerLogoSlot) {
    if (isLoggedIn && identity) {
      const matchedUni =
        state.universities.find((u) => Number(u.id) === Number(identity.university_id)) ||
        state.universities.find((u) => u.name.toLowerCase() === String(identity.university_name || "").toLowerCase());
      const code = matchedUni?.code || identity.university_code || "UNI";
      const name = matchedUni?.name || identity.university_name || "University";
      const type = matchedUni?.type || "Public";
      headerLogoSlot.innerHTML = buildRealUniversityLogoHtml(matchedUni, code, name, type);
      el("headerUniCodeLabel").textContent = code;
      el("headerUniPortalLabel").textContent = identity.is_admin ? "Chief Admin" : "Verified Campus";
      cobrand.title = `${name} (${code})`;
      cobrand.classList.remove("hidden");
    } else {
      cobrand.classList.add("hidden");
    }
  }

  // 2. Center Banner Real University Logo (shown when logged in and viewing their own university)
  const bannerLogo = el("bannerUniLogo");
  const currentUni = state.data?.university;
  if (bannerLogo && currentUni) {
    const isOwnUni =
      isLoggedIn &&
      identity &&
      (Number(identity.university_id) === Number(currentUni.id) ||
        String(identity.university_name || "").toLowerCase() === String(currentUni.name || "").toLowerCase());
    if (isOwnUni) {
      bannerLogo.innerHTML = buildRealUniversityLogoHtml(currentUni, currentUni.code, currentUni.name, currentUni.type);
      bannerLogo.classList.remove("hidden");
    } else {
      bannerLogo.classList.add("hidden");
    }
  }
}

function renderBanner(uni) {
  el("centerName").textContent = uni.medical_center_name;
  el("uniNameMeta").textContent = `${uni.name} (${uni.code}) · ${uni.city}`;
  el("uniHours").textContent = uni.hours;
  el("uniHotline").textContent = uni.hotline;
  el("uniEmail").textContent = uni.email;
  el("adminScopeLabel").textContent = `Managing: ${uni.code}`;

  const cleanPhone = String(uni.hotline || "").replace(/[^\d+]/g, "");
  const hotlineLink = el("uniHotlineLink");
  if (hotlineLink) hotlineLink.href = cleanPhone ? `tel:${cleanPhone}` : "#";
  const quickCall = el("quickCallCampusLink");
  if (quickCall) quickCall.href = cleanPhone ? `tel:${cleanPhone}` : "tel:999";
  const emailLink = el("uniEmailLink");
  if (emailLink) emailLink.href = uni.email ? `mailto:${uni.email}` : "#";
  const mobileCode = el("mobileUniShortCode");
  if (mobileCode) mobileCode.textContent = uni.code || "UNI";
  const assistantCtx = el("assistantUniContext");
  if (assistantCtx) assistantCtx.textContent = `${uni.code} · Live helper (English & বাংলা)`;

  const badges = [
    `<span class="pill pill-info">${escapeHtml(uni.type)} University</span>`,
    `<span class="pill pill-neutral">${escapeHtml(uni.city)}</span>`,
  ];
  if (uni.has_veterinary) {
    badges.push('<span class="pill pill-success">Includes Veterinary Services</span>');
  }
  el("uniBadges").innerHTML = badges.join("");
  syncUniversityBrandLogos();
}

function renderDoctors() {
  const query = el("doctorSearch").value.trim().toLowerCase();
  const statusFilter = el("doctorStatusFilter").value;
  const rows = state.data.staff.filter((s) => {
    const matchesStatus = statusFilter === "ALL" || s.status === statusFilter;
    const matchesText =
      !query ||
      `${s.name} ${s.role} ${s.specialization} ${s.room}`.toLowerCase().includes(query);
    return matchesStatus && matchesText;
  });

  const grid = el("doctorsGrid");
  if (!rows.length) {
    grid.innerHTML = `<div class="panel-card muted">No doctors or medical staff match your filter.</div>`;
    return;
  }

  grid.innerHTML = rows
    .map(
      (s) => `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(s.name)}</h4>
              <p class="card-subtitle">${escapeHtml(s.role)}</p>
            </div>
            <span class="pill ${statusPillClass(s.status)}">${escapeHtml(s.status)}</span>
          </div>
          <div class="card-details" style="margin-top: 10px;">
            <div><strong>Specialty:</strong> ${escapeHtml(s.specialization)}</div>
            <div><strong>Schedule:</strong> ${escapeHtml(s.schedule)}</div>
            <div><strong>Location:</strong> ${escapeHtml(s.room)}</div>
          </div>
        </div>
        <button class="btn btn-secondary btn-sm" onclick="quickBookDoctor(${s.id})">
          Book Appointment
        </button>
      </article>
    `
    )
    .join("");
}

window.quickBookDoctor = (staffId) => {
  const identity = state.currentAdmin || state.currentUser;
  if (!identity) {
    showToast("Please login to your university account first to book an appointment.");
    openLoginModal("user");
    return;
  }
  switchTab("appointments");
  if (el("appointmentDoctorSelect")) {
    el("appointmentDoctorSelect").value = String(staffId);
  }
  el("bookAppointmentForm")?.scrollIntoView({ behavior: "smooth", block: "start" });
};

function renderMedicines() {
  const access = state.data?.access || {};
  const gate = el("medicinesAuthGate");
  const wrap = el("medicinesContentWrap");
  const loginBtn = el("openLoginFromMedGateBtn");
  const switchBtn = el("switchToOwnUniMedBtn");

  if (!access.medicines_allowed) {
    gate?.classList.remove("hidden");
    wrap?.classList.add("hidden");
    if (access.authenticated && access.user_university_id) {
      el("medicinesGateTitle").textContent = `Pharmacy Stock is Private to ${access.user_university_code || "Your University"}`;
      el("medicinesGateDesc").textContent = `You are logged in as a member of ${access.user_university_name}. You cannot view another university's pharmacy stock.`;
      loginBtn?.classList.add("hidden");
      if (switchBtn) {
        switchBtn.classList.remove("hidden");
        switchBtn.textContent = `View My University (${access.user_university_code}) Pharmacy`;
        switchBtn.onclick = () => switchToOwnUniversity(access.user_university_id);
      }
    } else {
      el("medicinesGateTitle").textContent = "Login to Check Your University Pharmacy";
      el("medicinesGateDesc").textContent = "Campus pharmacy stock is private to each university. Please login with your university account to view medicine availability for your own campus.";
      loginBtn?.classList.remove("hidden");
      switchBtn?.classList.add("hidden");
    }
    return;
  }

  gate?.classList.add("hidden");
  wrap?.classList.remove("hidden");
  const badge = el("medOwnUniBadge");
  if (badge) badge.textContent = `Own University Pharmacy · ${state.data.university.name} (${state.data.university.code})`;

  const query = el("medicineSearch").value.trim().toLowerCase();
  const statusFilter = el("medicineStatusFilter").value;
  const rows = state.data.medicines.filter((m) => {
    const matchesStatus = statusFilter === "ALL" || m.status === statusFilter;
    const matchesText =
      !query ||
      `${m.name} ${m.generic_name} ${m.category}`.toLowerCase().includes(query);
    return matchesStatus && matchesText;
  });

  const tbody = el("medicinesTableBody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="muted">No medicines found for this filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map(
      (m) => `
      <tr>
        <td data-label="Medicine"><strong>${escapeHtml(m.name)}</strong></td>
        <td data-label="Generic">${escapeHtml(m.generic_name)}</td>
        <td data-label="Category">${escapeHtml(m.category)}</td>
        <td data-label="Stock">${m.quantity} ${escapeHtml(m.unit)}</td>
        <td data-label="Fee">${m.fee_bdt > 0 ? `৳${m.fee_bdt}` : '<span class="pill pill-success">Free</span>'}</td>
        <td data-label="Status"><span class="pill ${statusPillClass(m.status)}">${escapeHtml(m.status)}</span></td>
        <td data-label="Notes" class="muted">${escapeHtml(m.notes || "—")}</td>
      </tr>
    `
    )
    .join("");
}

async function switchToOwnUniversity(uniId) {
  if (!uniId) return;
  state.activeUniversityId = Number(uniId);
  el("universitySelect").value = String(uniId);
  await loadUniversityData(state.activeUniversityId);
  showToast("Switched to your university medical center");
}

function renderAppointmentFormDoctors() {
  const access = state.data?.access || {};
  const gate = el("appointmentsAuthGate");
  const wrap = el("appointmentsContentWrap");
  const loginBtn = el("openLoginFromApptGateBtn");
  const switchBtn = el("switchToOwnUniApptBtn");

  if (!access.appointments_allowed) {
    gate?.classList.remove("hidden");
    wrap?.classList.add("hidden");
    if (access.authenticated && access.user_university_id) {
      el("appointmentsGateTitle").textContent = `Book Appointments Only at ${access.user_university_name}`;
      el("appointmentsGateDesc").textContent = `You are signed in under ${access.user_university_name} (${access.user_university_code}). Switch back to your own university medical center to book an appointment.`;
      loginBtn?.classList.add("hidden");
      if (switchBtn) {
        switchBtn.classList.remove("hidden");
        switchBtn.textContent = `Switch to ${access.user_university_code} Medical Center`;
        switchBtn.onclick = () => switchToOwnUniversity(access.user_university_id);
      }
    } else {
      el("appointmentsGateTitle").textContent = "Login to Book an Appointment at Your University";
      el("appointmentsGateDesc").textContent = "Students, teachers, officers, and staff must login to their own university account to book an appointment at their university medical center.";
      loginBtn?.classList.remove("hidden");
      switchBtn?.classList.add("hidden");
    }
    return;
  }

  gate?.classList.add("hidden");
  wrap?.classList.remove("hidden");
  const badge = el("apptOwnUniBadge");
  if (badge) badge.textContent = `Booking at: ${state.data.university.medical_center_name} (${state.data.university.code})`;

  const select = el("appointmentDoctorSelect");
  select.innerHTML = state.data.staff
    .map(
      (s) =>
        `<option value="${s.id}">${escapeHtml(s.name)} — ${escapeHtml(s.specialization)} (${escapeHtml(s.status)})</option>`
    )
    .join("");
}

function renderRecentAppointments() {
  const list = el("recentAppointmentsList");
  const rows = state.data.appointments.slice(0, 6);
  if (!rows.length) {
    list.innerHTML = `<div class="muted">No appointments recorded yet for this center.</div>`;
    return;
  }
  list.innerHTML = rows
    .map(
      (a) => `
      <div class="mini-item">
        <div>
          <strong>${escapeHtml(a.token)}</strong> · ${escapeHtml(a.patient_name)} (${escapeHtml(a.user_type)})
          <div class="muted">${escapeHtml(a.doctor_name)} · ${escapeHtml(a.appointment_date)} at ${escapeHtml(a.time_slot)}</div>
        </div>
        <span class="pill ${statusPillClass(a.status)}">${escapeHtml(a.status)}</span>
      </div>
    `
    )
    .join("");
}

function renderServices() {
  const access = state.data?.access || {};
  const gate = el("servicesAuthGate");
  const wrap = el("servicesContentWrap");
  if (!access.services_allowed) {
    gate?.classList.remove("hidden");
    wrap?.classList.add("hidden");
    return;
  }
  gate?.classList.add("hidden");
  wrap?.classList.remove("hidden");

  const filter = el("serviceTypeFilter").value;
  const rows = state.data.services.filter((srv) => {
    if (filter === "MEDICAL") return !srv.is_veterinary;
    if (filter === "VETERINARY") return Boolean(srv.is_veterinary);
    return true;
  });

  const grid = el("servicesGrid");
  if (!rows.length) {
    grid.innerHTML = `<div class="panel-card muted">No services listed under this category for this university.</div>`;
    return;
  }

  grid.innerHTML = rows
    .map(
      (srv) => `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(srv.name)}</h4>
              <p class="card-subtitle">${escapeHtml(srv.category)}</p>
            </div>
            ${
              srv.is_veterinary
                ? '<span class="pill pill-success">Veterinary</span>'
                : '<span class="pill pill-info">Medical</span>'
            }
          </div>
          <p class="muted" style="margin-top: 8px;">${escapeHtml(srv.description)}</p>
        </div>
        <div class="card-details">
          <div><strong>Student Fee:</strong> ${srv.fee_student_bdt > 0 ? `৳${srv.fee_student_bdt}` : "Free"}</div>
          <div><strong>Faculty / Staff Fee:</strong> ${srv.fee_staff_bdt > 0 ? `৳${srv.fee_staff_bdt}` : "Free"}</div>
        </div>
      </article>
    `
    )
    .join("");
}

function renderNationalAndUniversityHotlines() {
  const natGrid = el("nationalHotlinesGrid");
  if (natGrid && state.nationalHotlines.length) {
    natGrid.innerHTML = state.nationalHotlines
      .map(
        (h) => `
        <article class="info-card">
          <div>
            <div class="card-header">
              <div>
                <h4 class="card-title">${escapeHtml(h.name)}</h4>
                <p class="card-subtitle">${escapeHtml(h.availability)}</p>
              </div>
              <span class="pill pill-danger">${escapeHtml(h.kind)}</span>
            </div>
            <div class="card-details" style="margin-top: 10px;">
              <div><strong>Hotline:</strong> ${escapeHtml(h.phone)}</div>
              <div><strong>Coverage:</strong> ${escapeHtml(h.address)}</div>
            </div>
          </div>
          <div class="card-action-row">
            <a class="btn btn-primary btn-sm" href="tel:${escapeHtml(String(h.phone).replace(/[^\d+]/g, ""))}">Call Now</a>
            <button class="btn btn-secondary btn-sm" onclick="copyPhone('${escapeHtml(h.phone)}')">Copy</button>
          </div>
        </article>`
      )
      .join("");
  }

  const uniGrid = el("allUniHotlinesGrid");
  if (!uniGrid) return;
  const q = (el("allUniHotlinesSearch")?.value || "").trim().toLowerCase();
  const matched = state.universities
    .filter((u) => !q || `${u.code} ${u.name} ${u.city} ${u.hotline} ${u.medical_center_name}`.toLowerCase().includes(q))
    .slice(0, 24);

  if (!matched.length) {
    uniGrid.innerHTML = `<div class="panel-card muted">No university hotlines matched "${escapeHtml(q)}".</div>`;
    return;
  }

  uniGrid.innerHTML = matched
    .map(
      (u) => `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(u.name)}</h4>
              <p class="card-subtitle">${escapeHtml(u.medical_center_name)}</p>
            </div>
            <span class="pill pill-info">${escapeHtml(u.code)}</span>
          </div>
          <div class="card-details" style="margin-top: 8px;">
            <div><strong>Hotline:</strong> ${escapeHtml(u.hotline)}</div>
            <div><strong>City:</strong> ${escapeHtml(u.city)} · ${escapeHtml(u.type)}</div>
            <div><strong>Hours:</strong> ${escapeHtml(u.hours)}</div>
          </div>
        </div>
        <div class="card-action-row">
          <a class="btn btn-primary btn-sm" href="tel:${escapeHtml(String(u.hotline).replace(/[^\d+]/g, ""))}">Call Hotline</a>
          <button class="btn btn-secondary btn-sm" onclick="copyPhone('${escapeHtml(u.hotline)}')">Copy</button>
        </div>
      </article>`
    )
    .join("");
}

function renderEmergencies() {
  const grid = el("emergencyGrid");
  grid.innerHTML = state.data.emergencies
    .map(
      (em) => `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(em.name)}</h4>
              <p class="card-subtitle">${escapeHtml(em.availability)}</p>
            </div>
            <span class="pill ${em.kind === "Ambulance" ? "pill-danger" : "pill-warning"}">${escapeHtml(em.kind)}</span>
          </div>
          <div class="card-details" style="margin-top: 10px;">
            <div><strong>Hotline:</strong> ${escapeHtml(em.phone)}</div>
            <div><strong>Distance:</strong> ${escapeHtml(em.distance)}</div>
            <div><strong>Address:</strong> ${escapeHtml(em.address)}</div>
          </div>
        </div>
        <div class="card-action-row">
          <a class="btn btn-primary btn-sm" href="tel:${escapeHtml(String(em.phone || "").replace(/[^\d+]/g, ""))}">
            Call Now
          </a>
          <button class="btn btn-secondary btn-sm" onclick="copyPhone('${escapeHtml(em.phone)}')">
            Copy Number
          </button>
        </div>
      </article>
    `
    )
    .join("");
}

window.copyPhone = async (phone) => {
  try {
    await navigator.clipboard.writeText(phone);
    showToast(`Copied emergency number: ${phone}`);
  } catch {
    showToast(`Emergency number: ${phone}`);
  }
};

function renderAdminPanel() {
  const gate = el("adminAuthGate");
  const wrap = el("adminContentWrap");
  const admin = state.currentAdmin;
  const isOwnAdmin = Boolean(admin && state.data?.university && Number(admin.university_id) === Number(state.data.university.id));

  if (!admin) {
    gate?.classList.remove("hidden");
    wrap?.classList.add("hidden");
    return;
  }

  gate?.classList.add("hidden");
  wrap?.classList.remove("hidden");

  if (!isOwnAdmin) {
    el("adminChiefWelcome").textContent = `Welcome, ${admin.full_name} (Medical Center Chief)`;
    el("adminChiefMeta").innerHTML = `You are authorized for <strong>${escapeHtml(admin.university_name)} (${escapeHtml(admin.university_code)})</strong>. <button type="button" class="link-btn" onclick="switchToOwnUniversity(${admin.university_id})">Switch back to ${escapeHtml(admin.university_code)} to edit</button>`;
    return;
  }

  const uni = state.data.university;
  el("adminChiefWelcome").textContent = `Welcome, ${admin.full_name}`;
  el("adminChiefMeta").textContent = `Medical Center Chief · ${uni.name} (${uni.code}) · ${admin.email}`;
  el("adminScopeLabel").textContent = `Managing: ${uni.code}`;

  // 1. University Profile Form
  if (el("adminUniCenterName")) el("adminUniCenterName").value = uni.medical_center_name || "";
  if (el("adminUniHours")) el("adminUniHours").value = uni.hours || "";
  if (el("adminUniHotline")) el("adminUniHotline").value = uni.hotline || "";
  if (el("adminUniEmail")) el("adminUniEmail").value = uni.email || "";
  if (el("adminUniVet")) el("adminUniVet").checked = Boolean(uni.has_veterinary);

  // 2. Appointments management
  const apptBox = el("adminAppointments");
  if (!state.data.appointments.length) {
    apptBox.innerHTML = `<div class="muted">No appointments yet.</div>`;
  } else {
    apptBox.innerHTML = state.data.appointments
      .map(
        (a) => `
        <div class="admin-item">
          <div>
            <strong>${escapeHtml(a.token)}</strong> — ${escapeHtml(a.patient_name)}
            <div class="muted">${escapeHtml(a.doctor_name)} · ${escapeHtml(a.appointment_date)} (${escapeHtml(a.time_slot)})</div>
          </div>
          <div class="admin-actions">
            <span class="pill ${statusPillClass(a.status)}">${escapeHtml(a.status)}</span>
            <select onchange="updateAppointmentStatus(${a.id}, this.value)" aria-label="Change appointment status">
              ${["Pending", "Confirmed", "Completed", "Cancelled"]
                .map((st) => `<option value="${st}" ${a.status === st ? "selected" : ""}>${st}</option>`)
                .join("")}
            </select>
          </div>
        </div>
      `
      )
      .join("");
  }

  // 3. Staff duty controls
  el("adminStaffList").innerHTML = state.data.staff
    .map(
      (s) => `
      <div class="admin-item">
        <div>
          <strong>${escapeHtml(s.name)}</strong>
          <div class="muted">${escapeHtml(s.role)} · ${escapeHtml(s.room)} · ${escapeHtml(s.schedule)}</div>
        </div>
        <div class="admin-actions">
          <select onchange="updateStaffStatus(${s.id}, this.value)" aria-label="Change duty status">
            ${["On Duty", "In Consultation", "Off Duty"]
              .map((st) => `<option value="${st}" ${s.status === st ? "selected" : ""}>${st}</option>`)
              .join("")}
          </select>
          <button class="btn btn-danger-sm" onclick="deleteAdminResource('staff', ${s.id})">Remove</button>
        </div>
      </div>
    `
    )
    .join("");

  // 4. Medicine stock controls
  el("adminMedicinesList").innerHTML = state.data.medicines
    .map(
      (m) => `
      <div class="admin-item">
        <div>
          <strong>${escapeHtml(m.name)}</strong>
          <div class="muted">${m.quantity} ${escapeHtml(m.unit)} · <span class="pill ${statusPillClass(m.status)}">${escapeHtml(m.status)}</span></div>
        </div>
        <div class="admin-actions">
          <button class="btn btn-secondary btn-sm" onclick="adjustMedicineStock(${m.id}, ${Math.max(0, m.quantity - 10)})">-10</button>
          <button class="btn btn-secondary btn-sm" onclick="adjustMedicineStock(${m.id}, ${m.quantity + 25})">+25</button>
          <button class="btn btn-danger-sm" onclick="deleteAdminResource('medicines', ${m.id})">Remove</button>
        </div>
      </div>
    `
    )
    .join("");

  // 5. Services list
  const srvList = el("adminServicesList");
  if (srvList) {
    srvList.innerHTML = state.data.services.length
      ? state.data.services
          .map(
            (srv) => `
            <div class="admin-item">
              <div>
                <strong>${escapeHtml(srv.name)}</strong>
                <div class="muted">${escapeHtml(srv.category)} · Student: ${srv.fee_student_bdt > 0 ? `৳${srv.fee_student_bdt}` : "Free"}</div>
              </div>
              <button class="btn btn-danger-sm" onclick="deleteAdminResource('services', ${srv.id})">Remove</button>
            </div>`
          )
          .join("")
      : `<div class="muted">No services yet.</div>`;
  }

  // 6. Emergencies list
  const emList = el("adminEmergenciesList");
  if (emList) {
    emList.innerHTML = state.data.emergencies.length
      ? state.data.emergencies
          .map(
            (em) => `
            <div class="admin-item">
              <div>
                <strong>${escapeHtml(em.name)}</strong> (${escapeHtml(em.kind)})
                <div class="muted">${escapeHtml(em.phone)} · ${escapeHtml(em.availability)}</div>
              </div>
              <button class="btn btn-danger-sm" onclick="deleteAdminResource('emergencies', ${em.id})">Remove</button>
            </div>`
          )
          .join("")
      : `<div class="muted">No campus emergency contacts yet.</div>`;
  }
}

window.deleteAdminResource = async (resource, id) => {
  try {
    await api(`/api/${resource}/${id}`, { method: "DELETE" });
    showToast("Record removed");
    await loadOverview(state.activeUniversityId);
  } catch (err) {
    showToast(err.message);
  }
};

window.updateAppointmentStatus = async (id, status) => {
  try {
    await api(`/api/appointments/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    showToast(`Appointment status updated to ${status}`);
    await loadOverview(state.activeUniversityId);
  } catch (err) {
    showToast(err.message);
  }
};

window.updateStaffStatus = async (id, status) => {
  try {
    await api(`/api/staff/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    showToast(`Duty status updated to ${status}`);
    await loadOverview(state.activeUniversityId);
  } catch (err) {
    showToast(err.message);
  }
};

window.adjustMedicineStock = async (id, quantity) => {
  try {
    await api(`/api/medicines/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
    showToast(`Medicine stock updated to ${quantity}`);
    await loadOverview(state.activeUniversityId);
  } catch (err) {
    showToast(err.message);
  }
};

function bindEvents() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  el("universityFilterInput")?.addEventListener("input", (e) => {
    renderUniversityOptions(e.target.value);
    const firstVal = el("universitySelect").value;
    if (firstVal && Number(firstVal) !== state.activeUniversityId) {
      state.activeUniversityId = Number(firstVal);
      loadUniversityData(state.activeUniversityId);
    }
  });

  el("universitySelect").addEventListener("change", async (e) => {
    if (!e.target.value) return;
    state.activeUniversityId = Number(e.target.value);
    await loadUniversityData(state.activeUniversityId);
  });

  el("jumpEmergencyBtn").addEventListener("click", () => switchTab("emergency"));
  el("doctorSearch").addEventListener("input", renderDoctors);
  el("doctorStatusFilter").addEventListener("change", renderDoctors);
  el("medicineSearch").addEventListener("input", renderMedicines);
  el("medicineStatusFilter").addEventListener("change", renderMedicines);
  el("serviceTypeFilter").addEventListener("change", renderServices);

  // Set default appointment date to tomorrow
  const tomorrow = new Date(Date.now() + 86400000).toISOString().split("T")[0];
  el("appointmentDateInput").value = tomorrow;

  el("bookAppointmentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = Object.fromEntries(fd.entries());
    body.university_id = state.activeUniversityId;
    body.staff_id = Number(body.staff_id);
    try {
      const { appointment } = await api("/api/appointments", {
        method: "POST",
        body: JSON.stringify(body),
      });
      const box = el("bookingConfirmation");
      box.innerHTML = `
        <strong>Appointment Request Submitted!</strong><br/>
        Token: <code>${escapeHtml(appointment.token)}</code> · Doctor: ${escapeHtml(appointment.doctor_name)} (${escapeHtml(appointment.doctor_room)})<br/>
        Date: ${escapeHtml(appointment.appointment_date)} at ${escapeHtml(appointment.time_slot)} · Status: <strong>${escapeHtml(appointment.status)}</strong>
        <div class="slip-actions">
          <button type="button" class="btn btn-secondary btn-sm" onclick="copyPhone('${escapeHtml(appointment.token)}')">Copy Token</button>
          <button type="button" class="btn btn-secondary btn-sm" onclick="window.print()">Print Slip</button>
        </div>
      `;
      box.classList.remove("hidden");
      e.target.reset();
      el("appointmentDateInput").value = tomorrow;
      showToast(`Appointment booked: ${appointment.token}`);
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("lookupAppointmentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = el("lookupQuery").value.trim();
    const box = el("lookupResults");
    try {
      const { results } = await api(`/api/appointments/lookup?q=${encodeURIComponent(q)}`);
      if (!results.length) {
        box.innerHTML = `<div class="muted">No appointments matched "${escapeHtml(q)}".</div>`;
        return;
      }
      box.innerHTML = results
        .map(
          (a) => `
          <div class="mini-item">
            <div>
              <strong>${escapeHtml(a.token)}</strong> (${escapeHtml(a.university_code)}) · ${escapeHtml(a.patient_name)}
              <div class="muted">${escapeHtml(a.doctor_name)} · ${escapeHtml(a.appointment_date)} at ${escapeHtml(a.time_slot)}</div>
            </div>
            <span class="pill ${statusPillClass(a.status)}">${escapeHtml(a.status)}</span>
          </div>
        `
        )
        .join("");
    } catch (err) {
      showToast(err.message);
    }
  });

  el("adminAddStaffForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    body.university_id = state.activeUniversityId;
    try {
      await api("/api/staff", { method: "POST", body: JSON.stringify(body) });
      e.target.reset();
      showToast("Staff member added");
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("adminAddMedicineForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    body.university_id = state.activeUniversityId;
    body.quantity = Number(body.quantity);
    body.fee_bdt = Number(body.fee_bdt || 0);
    try {
      await api("/api/medicines", { method: "POST", body: JSON.stringify(body) });
      e.target.reset();
      showToast("Medicine added to inventory");
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("adminAddServiceForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = Object.fromEntries(fd.entries());
    body.university_id = state.activeUniversityId;
    body.is_veterinary = fd.has("is_veterinary");
    body.fee_student_bdt = Number(body.fee_student_bdt || 0);
    body.fee_staff_bdt = Number(body.fee_staff_bdt || 0);
    try {
      await api("/api/services", { method: "POST", body: JSON.stringify(body) });
      e.target.reset();
      showToast("Service published");
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("registerUniversityForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = Object.fromEntries(fd.entries());
    body.has_veterinary = fd.has("has_veterinary");
    try {
      const { university } = await api("/api/universities", {
        method: "POST",
        body: JSON.stringify(body),
      });
      e.target.reset();
      showToast(`${university.code} registered on UniMed!`);
      await loadOverview(university.id);
      switchTab("doctors");
    } catch (err) {
      showToast(err.message);
    }
  });
}

function syncAuthHeader(user = null, admin = state.currentAdmin) {
  state.currentUser = user;
  state.currentAdmin = admin;
  const loginBtn = el("headerLoginBtn");
  const userWrap = el("headerUserWrap");
  const badge = el("headerUserBadge");
  const activeIdentity = admin || user;
  const isLoggedIn = Boolean((user && state.generalSessionToken) || (admin && state.adminSessionToken));

  if (loginBtn && userWrap) {
    loginBtn.classList.toggle("hidden", isLoggedIn);
    userWrap.classList.toggle("hidden", !isLoggedIn);
  }
  if (badge && activeIdentity) {
    const tag = activeIdentity.is_admin ? `Chief · ${activeIdentity.university_code}` : activeIdentity.role.split(" ")[0];
    badge.textContent = `${activeIdentity.full_name} (${tag})`;
    badge.title = `${activeIdentity.full_name} · ${activeIdentity.role} · ${activeIdentity.university_name}`;
    prefillAppointmentFromUser(activeIdentity);
  }
  updateGeneralTabLabel(Boolean(user && state.generalSessionToken));
  syncUniversityBrandLogos();
}

function setLoginModalMode(mode = "user") {
  const isAdmin = mode === "admin";
  document.querySelectorAll(".login-mode-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.loginMode === (isAdmin ? "admin" : "user"));
  });
  el("modalUserLoginPane")?.classList.toggle("hidden", isAdmin);
  el("modalAdminLoginPane")?.classList.toggle("hidden", !isAdmin);
}

function openLoginModal(mode = "user") {
  const modal = el("loginPortalModal");
  if (!modal) return;
  setLoginModalMode(mode);
  const activeUni = state.universities.find((u) => u.id === state.activeUniversityId);
  const gateUniSelect = el("gateUniversitySelect");
  if (activeUni && gateUniSelect) {
    gateUniSelect.value = activeUni.name;
    el("gateCustomUniversityWrap")?.classList.add("hidden");
    const customInput = el("gateCustomUniversityInput");
    if (customInput) customInput.required = false;
  }
  if (activeUni && el("modalAdminUniSelect")) {
    el("modalAdminUniSelect").value = String(activeUni.id);
  }
  modal.classList.remove("hidden");
}

function closeLoginModal() {
  el("loginPortalModal")?.classList.add("hidden");
}

async function logoutUser() {
  state.generalSessionToken = "";
  state.adminSessionToken = "";
  state.currentUser = null;
  state.currentAdmin = null;
  state.generalData = null;
  state.challengeToken = "";
  localStorage.removeItem(SESSION_STORAGE_KEY);
  localStorage.removeItem(ADMIN_SESSION_STORAGE_KEY);
  el("otpVerifyForm")?.classList.add("hidden");
  el("otpRequestForm")?.classList.remove("hidden");
  syncAuthHeader(null, null);
  refreshGeneralTab();
  if (state.activeUniversityId) await loadUniversityData(state.activeUniversityId);
  showToast("Logged out successfully");
}

async function checkInitialSession() {
  try {
    const res = await api("/api/auth/session");
    const user = res.authenticated && res.user ? res.user : null;
    const admin = res.admin_authenticated && res.admin ? res.admin : null;
    if (!user) {
      state.generalSessionToken = "";
      localStorage.removeItem(SESSION_STORAGE_KEY);
    }
    if (!admin) {
      state.adminSessionToken = "";
      localStorage.removeItem(ADMIN_SESSION_STORAGE_KEY);
    }
    syncAuthHeader(user, admin);
    const targetUniId = admin?.university_id || user?.university_id;
    if (targetUniId) {
      state.activeUniversityId = Number(targetUniId);
      el("universitySelect").value = String(targetUniId);
      await loadUniversityData(state.activeUniversityId);
    }
  } catch {
    syncAuthHeader(null, null);
  }
}

async function refreshGeneralTab(season = "") {
  const gate = el("generalAuthGate");
  const content = el("generalContentWrap");
  if (!state.generalSessionToken) {
    gate.classList.remove("hidden");
    content.classList.add("hidden");
    syncAuthHeader(null);
    return;
  }
  try {
    const qs = season ? `?season=${encodeURIComponent(season)}` : "";
    const data = await api(`/api/general-health${qs}`);
    state.generalData = data;
    gate.classList.add("hidden");
    content.classList.remove("hidden");
    syncAuthHeader(data.user);
    renderGeneralContent(data);
  } catch {
    state.generalSessionToken = "";
    localStorage.removeItem(SESSION_STORAGE_KEY);
    gate.classList.remove("hidden");
    content.classList.add("hidden");
    syncAuthHeader(null);
  }
}

function updateGeneralTabLabel(verified) {
  const btn = el("generalTabBtn");
  if (btn) {
    btn.textContent = verified ? "General Health & First Aid ✓" : "General Health & First Aid 🔒";
  }
}

function renderGeneralContent(data) {
  const u = data.user;
  el("verifiedWelcome").textContent = `Welcome, ${u.full_name}`;
  el("verifiedIdentityMeta").textContent = `${u.role} · ID: ${u.member_id} · ${u.university_name} (${u.email})`;

  const meta = data.seasons_meta[data.active_season];
  const isAuto = data.active_season === data.auto_season;
  el("autoSeasonBadge").textContent = isAuto
    ? `Active Season Now: ${meta.label}`
    : `Viewing Season: ${meta.label} (Current: ${data.seasons_meta[data.auto_season].label})`;
  el("seasonalHeadline").textContent = `${meta.label_bn} — ${meta.headline}`;
  el("seasonalSubtext").textContent = isAuto
    ? "Automatically selected based on the current month to help prevent seasonal campus illnesses."
    : "Previewing seasonal awareness advisories for this time of year.";

  document.querySelectorAll("#seasonSwitchers button").forEach((btn) => {
    btn.classList.toggle("active-season", btn.dataset.season === data.active_season);
  });

  el("seasonalAlertsGrid").innerHTML = data.seasonal_alerts
    .map((alert) => {
      const sevClass =
        alert.severity === "High Alert"
          ? "pill-danger"
          : alert.severity === "Seasonal Caution"
          ? "pill-warning"
          : "pill-info";
      return `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(alert.title)}</h4>
              <p class="card-subtitle">${escapeHtml(alert.title_bn)}</p>
            </div>
            <span class="pill ${sevClass}">${escapeHtml(alert.severity)}</span>
          </div>
          <p class="muted" style="margin-top: 8px;">${escapeHtml(alert.summary)}</p>
          <div style="margin-top: 10px; font-size: 0.85rem;">
            <strong>Key Symptoms:</strong>
            <ul class="guide-list">${alert.symptoms.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>
          </div>
          <div style="margin-top: 8px; font-size: 0.85rem;">
            <strong>Prevention Steps:</strong>
            <ul class="guide-list">${alert.prevention.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
          </div>
        </div>
        <div class="when-box">
          <strong>Medical Center Advice:</strong> ${escapeHtml(alert.when_to_visit)}
        </div>
      </article>`;
    })
    .join("");

  renderFirstAidCards();
}

function renderFirstAidCards() {
  if (!state.generalData) return;
  const query = (el("firstAidSearch")?.value || "").trim().toLowerCase();
  const guides = state.generalData.first_aid.filter(
    (g) =>
      !query ||
      `${g.title} ${g.title_bn} ${g.category} ${g.steps.join(" ")}`.toLowerCase().includes(query)
  );
  const grid = el("firstAidGrid");
  if (!guides.length) {
    grid.innerHTML = `<div class="panel-card muted">No first aid topics matched your search.</div>`;
    return;
  }
  grid.innerHTML = guides
    .map(
      (g) => `
      <article class="info-card">
        <div>
          <div class="card-header">
            <div>
              <h4 class="card-title">${escapeHtml(g.title)}</h4>
              <p class="card-subtitle">${escapeHtml(g.title_bn)} · ${escapeHtml(g.category)}</p>
            </div>
            <span class="pill ${g.urgency.includes("Critical") ? "pill-danger" : "pill-info"}">${escapeHtml(g.urgency)}</span>
          </div>
          <div style="margin-top: 10px; font-size: 0.85rem;">
            <strong>Immediate Steps:</strong>
            <ol class="guide-list">${g.steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>
          </div>
        </div>
        <div class="avoid-box">
          <strong>What NOT to Do:</strong>
          <ul>${g.avoid.map((a) => `<li>${escapeHtml(a)}</li>`).join("")}</ul>
        </div>
      </article>`
    )
    .join("");
}

function updateGateRoleLabel() {
  const role = el("gateRoleSelect")?.value || "Student";
  const labelMap = {
    Student: ["Student ID", "e.g., DU-2022-1045"],
    "Teacher / Faculty": ["Teacher / Faculty ID", "e.g., FAC-1042"],
    Officer: ["Officer ID", "e.g., OFF-2041"],
    "Staff / Employee": ["Employee / Staff ID", "e.g., EMP-3098"],
  };
  const [label, placeholder] = labelMap[role] || ["Member ID", "Enter ID"];
  el("gateIdLabel").textContent = label;
  el("gateIdInput").placeholder = placeholder;
}

document.addEventListener("DOMContentLoaded", async () => {
  initBrandIntroSplash();
  initThemeSwitcher();
  initPwaSupport();
  bindEvents();
  bindGeneralEvents();
  bindEnhancedUxEvents();
  try {
    await loadOverview();
    await checkInitialSession();
    handleShortcutQueryTab();
  } catch (err) {
    showToast(`Failed to load UniMed: ${err.message}`);
  }
});

/* =========================================================
   PWA Install Prompt, Service Worker, Offline & App Shortcuts
   ========================================================= */
let deferredInstallPrompt = null;

function handleShortcutQueryTab() {
  const params = new URLSearchParams(window.location.search);
  const tab = params.get("tab");
  const validTabs = ["doctors", "general", "medicines", "appointments", "services", "emergency", "admin", "register"];
  if (tab && validTabs.includes(tab)) {
    el("brandIntroSplash")?.classList.add("exiting");
    document.body.style.overflow = "";
    switchTab(tab);
  }
}

function initPwaSupport() {
  // 1. Register Service Worker for offline shell & installability
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
    });
  }

  // 2. Online / Offline status indicator
  const syncOnlineState = () => {
    el("offlineBanner")?.classList.toggle("hidden", navigator.onLine);
  };
  window.addEventListener("online", () => {
    syncOnlineState();
    showToast("Back online! Live campus data synced.");
  });
  window.addEventListener("offline", () => {
    syncOnlineState();
    showToast("Offline mode active — Emergency 999 still works.");
  });
  syncOnlineState();

  // 3. Install App UI (Android / Chrome / Edge + iOS Safari guide)
  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches ||
    window.navigator.standalone === true;
  const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const headerBtn = el("headerInstallAppBtn");
  const banner = el("pwaInstallBanner");
  const bannerInstallBtn = el("pwaBannerInstallBtn");
  const dismissBtn = el("pwaBannerDismissBtn");
  const iosModal = el("iosInstallModal");

  const triggerInstall = async () => {
    if (deferredInstallPrompt) {
      deferredInstallPrompt.prompt();
      const choice = await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      if (choice?.outcome === "accepted") {
        headerBtn?.classList.add("hidden");
        banner?.classList.add("hidden");
        showToast("Installing UniMed App on your device!");
      }
      return;
    }
    if (isIos) {
      iosModal?.classList.remove("hidden");
      return;
    }
    showToast("Open browser menu (⋮) and tap 'Install app' or 'Add to Home screen'.");
  };

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (!isStandalone) {
      headerBtn?.classList.remove("hidden");
      if (!sessionStorage.getItem("unimed_pwa_dismissed")) {
        banner?.classList.remove("hidden");
      }
    }
  });

  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    headerBtn?.classList.add("hidden");
    banner?.classList.add("hidden");
    showToast("UniMed App installed! Open it anytime from your home screen.");
  });

  // Show compact top-right Install App popup automatically (unless already installed or dismissed)
  if (!isStandalone && !sessionStorage.getItem("unimed_pwa_dismissed")) {
    setTimeout(() => {
      if (!sessionStorage.getItem("unimed_pwa_dismissed")) {
        banner?.classList.remove("hidden");
      }
    }, 900);
  }

  // On iOS Safari (not yet installed), surface the Install button so users get the 1-tap guide
  if (isIos && !isStandalone) {
    headerBtn?.classList.remove("hidden");
    const sub = el("pwaInstallSubtext");
    if (sub) sub.textContent = "Add to iPhone Home Screen";
  }

  headerBtn?.addEventListener("click", triggerInstall);
  bannerInstallBtn?.addEventListener("click", triggerInstall);
  dismissBtn?.addEventListener("click", () => {
    banner?.classList.add("hidden");
    sessionStorage.setItem("unimed_pwa_dismissed", "1");
  });
  el("closeIosModalBtn")?.addEventListener("click", () => iosModal?.classList.add("hidden"));
  el("iosModalOkBtn")?.addEventListener("click", () => iosModal?.classList.add("hidden"));
}

/* =========================================================
   Original UniMed Clinical ECG Heartbeat Intro Splash
   ========================================================= */
function initBrandIntroSplash() {
  const splash = el("brandIntroSplash");
  if (!splash) return;

  const controlsBar = el("introControlsBar");
  const tagline = el("introTagline");
  const themeBtn = el("icThemeToggleBtn");
  const langBtn = el("icLangToggleBtn");

  let isBn = false;
  let readyTimer = null;

  const playAnimation = () => {
    clearTimeout(readyTimer);
    splash.classList.remove("animate", "ready-to-enter");
    void splash.offsetWidth;
    splash.classList.add("animate");
    readyTimer = setTimeout(() => {
      splash.classList.add("ready-to-enter");
    }, 1450);
  };

  const enterWebsite = () => {
    clearTimeout(readyTimer);
    splash.classList.add("exiting");
    document.body.style.overflow = "";
  };

  const openIntro = () => {
    splash.classList.remove("exiting");
    document.body.style.overflow = "hidden";
    playAnimation();
  };

  splash.addEventListener("click", (e) => {
    if (controlsBar?.contains(e.target)) return;
    enterWebsite();
  });

  el("icReplayBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    playAnimation();
  });

  el("icEnterBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    enterWebsite();
  });

  themeBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    const nextIsLight = splash.classList.contains("intro-dark");
    splash.classList.toggle("intro-dark", !nextIsLight);
    splash.classList.toggle("intro-light", nextIsLight);
    themeBtn.textContent = nextIsLight ? "Dark" : "Light";
    applyTheme(nextIsLight ? "light" : "dark", false);
  });

  langBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    isBn = !isBn;
    langBtn.textContent = isBn ? "EN" : "বাংলা";
    if (tagline) {
      tagline.textContent = isBn
        ? "বাংলাদেশের ১৭০+ বিশ্ববিদ্যালয়ে সমন্বিত ডিজিটাল স্বাস্থ্যসেবা"
        : "170+ BANGLADESH UNIVERSITIES · LIVE DIGITAL HEALTHCARE";
      tagline.classList.toggle("bn-font", isBn);
    }
    const hint = el("introEnterHint");
    if (hint) {
      hint.textContent = isBn
        ? "ওয়েবসাইটে প্রবেশ করতে যেকোনো জায়গায় টাচ বা ক্লিক করুন →"
        : "Tap or click anywhere to enter UniMed →";
    }
    playAnimation();
  });

  el("replayBrandIntroBtn")?.addEventListener("click", openIntro);

  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "dark";
  const startLight = savedTheme === "light";
  splash.classList.toggle("intro-dark", !startLight);
  splash.classList.toggle("intro-light", startLight);
  if (themeBtn) themeBtn.textContent = startLight ? "Dark" : "Light";
  document.body.style.overflow = "hidden";
  playAnimation();
}

/* =========================================================
   Theme Switcher (Refined Dark Mode & Matching Light Mode)
   ========================================================= */
const SUN_ICON_SVG = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`;
const MOON_ICON_SVG = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`;

function applyTheme(themeName, notify = false) {
  const chosen = themeName === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", chosen);
  localStorage.setItem(THEME_STORAGE_KEY, chosen);

  const isDark = chosen === "dark";
  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    const iconEl = btn.querySelector(".theme-toggle-icon");
    const labelEl = btn.querySelector(".theme-toggle-label");
    if (iconEl) iconEl.innerHTML = isDark ? SUN_ICON_SVG : MOON_ICON_SVG;
    if (labelEl) labelEl.textContent = isDark ? "Light" : "Dark";
    btn.setAttribute("aria-pressed", String(isDark));
    btn.title = isDark ? "Switch to Light Mode" : "Switch to Dark Mode";
  });

  if (notify) {
    showToast(isDark ? "Switched to Dark Mode" : "Switched to Light Mode");
  }
}

function initThemeSwitcher() {
  const saved = localStorage.getItem(THEME_STORAGE_KEY);
  const initial = saved === "light" || saved === "dark" ? saved : "dark";
  applyTheme(initial, false);
  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(current === "dark" ? "light" : "dark", true);
    });
  });
}

/* =========================================================
   Mobile Nav, Quick Actions & Interactive UniMed Assistant
   ========================================================= */
function bindEnhancedUxEvents() {
  document.querySelectorAll(".mnav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  document.querySelectorAll("[data-quick-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.quickTab);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  const toggleUniBtn = el("toggleUniPickerBtn");
  const uniGroup = el("uniPickerGroup");
  toggleUniBtn?.addEventListener("click", () => {
    const isOpen = uniGroup?.classList.toggle("mobile-open");
    toggleUniBtn.setAttribute("aria-expanded", String(Boolean(isOpen)));
    if (isOpen) el("universityFilterInput")?.focus();
  });

  el("universitySelect")?.addEventListener("change", () => {
    uniGroup?.classList.remove("mobile-open");
    toggleUniBtn?.setAttribute("aria-expanded", "false");
  });

  // Assistant Drawer Controls
  const openAssistant = () => {
    const drawer = el("assistantDrawer");
    if (!drawer) return;
    drawer.classList.remove("hidden");
    el("assistantFab")?.setAttribute("aria-expanded", "true");
    if (!state.assistantGreeted) {
      state.assistantGreeted = true;
      const uniCode = state.data?.university?.code || "your university";
      appendChatBubble(
        "bot",
        `Assalamu Alaikum! 👋 I am the <strong>UniMed Smart Assistant</strong> for <strong>${escapeHtml(uniCode)}</strong>.<br/>You can ask me in English or Bangla/Banglish about <em>on-duty doctors, medicine stock, appointment booking, token tracking (UM-...), fees, or emergency 999</em>.`
      );
    }
    el("assistantInput")?.focus();
  };

  const closeAssistant = () => {
    el("assistantDrawer")?.classList.add("hidden");
    el("assistantFab")?.setAttribute("aria-expanded", "false");
  };

  el("assistantFab")?.addEventListener("click", () => {
    const drawer = el("assistantDrawer");
    if (drawer?.classList.contains("hidden")) openAssistant();
    else closeAssistant();
  });
  el("openAssistantChipBtn")?.addEventListener("click", openAssistant);
  el("closeAssistantBtn")?.addEventListener("click", closeAssistant);

  document.querySelectorAll("#assistantQuickChips button").forEach((chip) => {
    chip.addEventListener("click", () => {
      handleAssistantQuery(chip.dataset.prompt || chip.textContent);
    });
  });

  el("assistantForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = el("assistantInput");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    handleAssistantQuery(text);
  });
}

function appendChatBubble(sender, htmlContent) {
  const box = el("assistantMessages");
  if (!box) return;
  const div = document.createElement("div");
  div.className = `chat-bubble ${sender}`;
  div.innerHTML = htmlContent;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

window.assistantJumpTab = (tabName) => {
  switchTab(tabName);
  el("assistantDrawer")?.classList.add("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
};

window.assistantOpenLogin = (mode = "user") => {
  el("assistantDrawer")?.classList.add("hidden");
  openLoginModal(mode);
};

async function handleAssistantQuery(rawText) {
  appendChatBubble("user", escapeHtml(rawText));

  const box = el("assistantMessages");
  const typingBubble = document.createElement("div");
  typingBubble.className = "chat-bubble bot";
  typingBubble.textContent = "Thinking...";
  box?.appendChild(typingBubble);
  if (box) box.scrollTop = box.scrollHeight;

  try {
    const res = await api("/api/assistant/chat", {
      method: "POST",
      body: JSON.stringify({
        message: rawText,
        university_id: state.activeUniversityId || 1,
      }),
    });
    typingBubble.remove();

    const formattedReply = escapeHtml(res.reply || "How can I help you?").replaceAll("\n", "<br/>");
    const actionBtns = (res.actions || [])
      .map((act) => {
        if (act.href) {
          return `<a class="chat-mini-btn" href="${escapeHtml(act.href)}">${escapeHtml(act.label)}</a>`;
        }
        if (act.openLogin) {
          return `<button type="button" class="chat-mini-btn" onclick="assistantOpenLogin('${escapeHtml(act.openLogin)}')">${escapeHtml(act.label)}</button>`;
        }
        if (act.tab) {
          return `<button type="button" class="chat-mini-btn" onclick="assistantJumpTab('${escapeHtml(act.tab)}')">${escapeHtml(act.label)}</button>`;
        }
        return "";
      })
      .join("");

    appendChatBubble(
      "bot",
      `${formattedReply}${actionBtns ? `<div class="chat-mini-actions">${actionBtns}</div>` : ""}`
    );
  } catch (err) {
    typingBubble.remove();
    appendChatBubble("bot", `Sorry, I couldn't process that right now: ${escapeHtml(err.message)}`);
  }
}

function prefillAppointmentFromUser(user) {
  if (!user) return;
  const nameEl = el("apptPatientName");
  const idEl = el("apptMemberId");
  const roleEl = el("apptUserType");
  if (nameEl && !nameEl.value) nameEl.value = user.full_name || "";
  if (idEl && !idEl.value && user.member_id) idEl.value = user.member_id;
  if (roleEl && user.role) {
    if (user.role.includes("Teacher") || user.role.includes("Faculty")) roleEl.value = "Faculty";
    else if (user.role.includes("Officer") || user.role.includes("Chief")) roleEl.value = "Officer";
    else if (user.role.includes("Staff")) roleEl.value = "Staff";
    else roleEl.value = "Student";
  }
}

function bindGeneralEvents() {
  el("headerLoginBtn")?.addEventListener("click", () => openLoginModal("user"));
  el("openLoginFromGateBtn")?.addEventListener("click", () => openLoginModal("user"));
  el("openLoginFromMedGateBtn")?.addEventListener("click", () => openLoginModal("user"));
  el("openLoginFromApptGateBtn")?.addEventListener("click", () => openLoginModal("user"));
  el("openLoginFromServicesGateBtn")?.addEventListener("click", () => openLoginModal("user"));
  el("closeLoginModalBtn")?.addEventListener("click", closeLoginModal);
  el("headerLogoutBtn")?.addEventListener("click", logoutUser);
  el("generalSignOutBtn")?.addEventListener("click", logoutUser);
  el("adminLogoutBtn")?.addEventListener("click", logoutUser);

  document.querySelectorAll(".login-mode-tab").forEach((btn) => {
    btn.addEventListener("click", () => setLoginModalMode(btn.dataset.loginMode));
  });

  el("allUniHotlinesSearch")?.addEventListener("input", renderNationalAndUniversityHotlines);
  el("adminUniSearch")?.addEventListener("input", (e) => renderAdminUniversityOptions("adminUniSelect", e.target.value));
  el("modalAdminUniSearch")?.addEventListener("input", (e) => renderAdminUniversityOptions("modalAdminUniSelect", e.target.value));

  async function submitAdminLoginForm(formEl, closeOnSuccess = false) {
    const fd = new FormData(formEl);
    const body = Object.fromEntries(fd.entries());
    body.university_id = Number(body.university_id);
    try {
      const res = await api("/api/auth/admin-login", {
        method: "POST",
        body: JSON.stringify(body),
      });
      state.adminSessionToken = res.admin_token;
      localStorage.setItem(ADMIN_SESSION_STORAGE_KEY, res.admin_token);
      syncAuthHeader(state.currentUser, res.admin);
      formEl.reset();
      if (closeOnSuccess) closeLoginModal();
      state.activeUniversityId = res.admin.university_id;
      el("universitySelect").value = String(state.activeUniversityId);
      await loadUniversityData(state.activeUniversityId);
      switchTab("admin");
      showToast(`Logged in as Medical Center Chief (${res.admin.university_code})`);
    } catch (err) {
      showToast(err.message);
    }
  }

  el("adminDashboardLoginForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await submitAdminLoginForm(e.target, false);
  });

  el("modalAdminLoginForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await submitAdminLoginForm(e.target, true);
  });

  el("adminUpdateUniForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = Object.fromEntries(fd.entries());
    body.has_veterinary = fd.has("has_veterinary");
    try {
      await api(`/api/universities/${state.activeUniversityId}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      showToast("University medical center info updated!");
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("adminAddEmergencyForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    body.university_id = state.activeUniversityId;
    try {
      await api("/api/emergencies", { method: "POST", body: JSON.stringify(body) });
      e.target.reset();
      showToast("Emergency contact added!");
      await loadOverview(state.activeUniversityId);
    } catch (err) {
      showToast(err.message);
    }
  });

  el("loginPortalModal")?.addEventListener("click", (e) => {
    if (e.target.id === "loginPortalModal") closeLoginModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeLoginModal();
  });

  document.querySelectorAll("#gateRolePills .role-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#gateRolePills .role-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      el("gateRoleSelect").value = pill.dataset.role;
      updateGateRoleLabel();
    });
  });

  el("gateUniversitySearch")?.addEventListener("input", (e) => {
    renderGateUniversityOptions(e.target.value);
  });

  el("gateIdInput")?.addEventListener("input", () => {
    const role = el("gateRoleSelect")?.value || "Student";
    const err = validateRealMemberId(role, el("gateIdInput").value);
    const hint = el("gateIdHint");
    if (!hint) return;
    if (!el("gateIdInput").value.trim()) {
      hint.textContent = "Enter your real university ID (min 6 chars, at least 4 digits).";
      hint.classList.remove("error");
    } else if (err) {
      hint.textContent = err;
      hint.classList.add("error");
    } else {
      hint.textContent = "Valid university ID format.";
      hint.classList.remove("error");
    }
  });

  el("gateUniversitySelect")?.addEventListener("change", (e) => {
    const isOther = e.target.value === "__OTHER__";
    el("gateCustomUniversityWrap").classList.toggle("hidden", !isOther);
    el("gateCustomUniversityInput").required = isOther;
  });

  el("otpRequestForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = Object.fromEntries(fd.entries());
    const uniSelectVal = el("gateUniversitySelect").value;
    body.university_name =
      uniSelectVal === "__OTHER__" ? el("gateCustomUniversityInput").value.trim() : uniSelectVal;

    const idErr = validateRealMemberId(body.role, body.member_id);
    if (idErr) {
      const hint = el("gateIdHint");
      if (hint) {
        hint.textContent = idErr;
        hint.classList.add("error");
      }
      showToast(idErr);
      el("gateIdInput").focus();
      return;
    }

    const btn = el("requestOtpBtn");
    btn.disabled = true;
    btn.textContent = "Sending Code...";
    try {
      const res = await api("/api/auth/request-otp", {
        method: "POST",
        body: JSON.stringify(body),
      });
      state.challengeToken = res.challenge_token;
      const info = el("otpSentInfo");
      info.innerHTML = `Verification code sent from <strong>${escapeHtml(res.sender)}</strong> to <strong>${escapeHtml(res.email)}</strong>. Please check your inbox or spam folder.`;
      el("otpRequestForm").classList.add("hidden");
      el("otpVerifyForm").classList.remove("hidden");
      el("otpCodeInput").focus();
      showToast("Verification code sent to your email!");
    } catch (err) {
      showToast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Send Verification Code";
    }
  });

  el("otpVerifyForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/auth/verify-otp", {
        method: "POST",
        body: JSON.stringify({
          challenge_token: state.challengeToken,
          otp_code: el("otpCodeInput").value.trim(),
        }),
      });
      state.generalSessionToken = res.session_token;
      localStorage.setItem(SESSION_STORAGE_KEY, res.session_token);
      el("otpVerifyForm").reset();
      el("otpVerifyForm").classList.add("hidden");
      el("otpRequestForm").classList.remove("hidden");
      closeLoginModal();
      syncAuthHeader(res.user, state.currentAdmin);
      if (res.user.university_id) {
        state.activeUniversityId = Number(res.user.university_id);
        el("universitySelect").value = String(state.activeUniversityId);
        await loadUniversityData(state.activeUniversityId);
      }
      showToast(`Logged in as ${res.user.full_name} (${res.user.university_code || res.user.university_name})`);
      switchTab("general");
    } catch (err) {
      showToast(err.message);
    }
  });

  el("otpBackBtn")?.addEventListener("click", () => {
    el("otpVerifyForm").classList.add("hidden");
    el("otpRequestForm").classList.remove("hidden");
  });

  document.querySelectorAll("#seasonSwitchers button").forEach((btn) => {
    btn.addEventListener("click", () => refreshGeneralTab(btn.dataset.season));
  });

  el("firstAidSearch")?.addEventListener("input", renderFirstAidCards);
}

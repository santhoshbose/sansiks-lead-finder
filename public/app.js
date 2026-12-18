(() => {
  "use strict";

  const TOKEN_STORAGE_KEY = "sansiks_access_token";
  const EMAIL_STORAGE_KEY = "sansiks_user_email";

  const state = {
    accessToken: localStorage.getItem(TOKEN_STORAGE_KEY) || "",
    userEmail: localStorage.getItem(EMAIL_STORAGE_KEY) || "",
    authMode: "login",
    pendingAuthAction: null,
    discoveredLeads: [],
    discoverFilter: "All",
    crmLeads: [],
    crmStats: { total: 0, hot: 0, pitches_ready: 0, contacted_or_won: 0 },
    crmPriorityDist: { Hot: 0, Warm: 0, "Low Priority": 0 },
    activeModalLead: null,
    priorityChart: null,
    generatingIds: new Set(),
    savingIds: new Set(),
    deletingIds: new Set(),
  };

  // DOM References
  const el = {
    tabBtns: document.querySelectorAll(".tab-btn"),
    tabPanels: document.querySelectorAll(".tab-panel"),
    crmTabCount: document.getElementById("crm-tab-count"),
    errorBanner: document.getElementById("error-banner"),
    errorBannerText: document.getElementById("error-banner-text"),
    closeErrorBanner: document.getElementById("close-error-banner"),
    fallbackBanner: document.getElementById("fallback-banner"),
    fallbackBannerText: document.getElementById("fallback-banner-text"),
    closeFallbackBanner: document.getElementById("close-fallback-banner"),

    authOpenBtn: document.getElementById("auth-open-btn"),
    authUserGroup: document.getElementById("auth-user-group"),
    authUserEmail: document.getElementById("auth-user-email"),
    authLogoutBtn: document.getElementById("auth-logout-btn"),
    crmAuthGate: document.getElementById("crm-auth-gate"),
    crmWorkspace: document.getElementById("crm-workspace"),
    crmGateLoginBtn: document.getElementById("crm-gate-login-btn"),

    authModal: document.getElementById("auth-modal"),
    closeAuthModalBtn: document.getElementById("close-auth-modal-btn"),
    authModalTitle: document.getElementById("auth-modal-title"),
    authModeLogin: document.getElementById("auth-mode-login"),
    authModeSignup: document.getElementById("auth-mode-signup"),
    authErrorBanner: document.getElementById("auth-error-banner"),
    authErrorText: document.getElementById("auth-error-text"),
    authInfoBanner: document.getElementById("auth-info-banner"),
    authInfoText: document.getElementById("auth-info-text"),
    authForm: document.getElementById("auth-form"),
    authEmailInput: document.getElementById("auth-email-input"),
    authPasswordInput: document.getElementById("auth-password-input"),
    authConfirmPasswordGroup: document.getElementById("auth-confirm-password-group"),
    authConfirmPasswordInput: document.getElementById("auth-confirm-password-input"),
    passwordToggleBtns: document.querySelectorAll(".password-toggle-btn"),
    authSubmitBtn: document.getElementById("auth-submit-btn"),
    authSpinner: document.getElementById("auth-spinner"),
    authSubmitLabel: document.getElementById("auth-submit-label"),

    searchForm: document.getElementById("search-form"),
    searchGrid: document.querySelector(".search-grid"),
    citySelect: document.getElementById("city-select"),
    customCityGroup: document.getElementById("custom-city-group"),
    customCityInput: document.getElementById("custom-city-input"),
    categorySelect: document.getElementById("category-select"),
    customCategoryGroup: document.getElementById("custom-category-group"),
    customCategoryInput: document.getElementById("custom-category-input"),
    findLeadsBtn: document.getElementById("find-leads-btn"),
    searchSpinner: document.getElementById("search-spinner"),
    findLeadsLabel: document.getElementById("find-leads-label"),
    discoverPriorityFilters: document.getElementById("discover-priority-filters"),
    discoverMeta: document.getElementById("discover-meta"),
    discoverResults: document.getElementById("discover-results"),

    kpiTotal: document.getElementById("kpi-total"),
    kpiHot: document.getElementById("kpi-hot"),
    kpiPitches: document.getElementById("kpi-pitches"),
    kpiContacted: document.getElementById("kpi-contacted"),
    chartCanvas: document.getElementById("priority-chart"),
    chartTotalLabel: document.getElementById("chart-total-label"),
    legendHot: document.getElementById("legend-hot"),
    legendWarm: document.getElementById("legend-warm"),
    legendLow: document.getElementById("legend-low"),
    crmStatusFilter: document.getElementById("crm-status-filter"),
    crmPriorityFilter: document.getElementById("crm-priority-filter"),
    refreshCrmBtn: document.getElementById("refresh-crm-btn"),
    downloadCsvBtn: document.getElementById("download-csv-btn"),
    crmTableBody: document.getElementById("crm-table-body"),

    pitchModal: document.getElementById("pitch-modal"),
    closeModalBtn: document.getElementById("close-modal-btn"),
    regeneratePitchBtn: document.getElementById("regenerate-pitch-btn"),
    regenSpinner: document.getElementById("regen-spinner"),
    modalBusinessName: document.getElementById("modal-business-name"),
    modalScorePill: document.getElementById("modal-score-pill"),
    modalBusinessMeta: document.getElementById("modal-business-meta"),
    modalPackageBadge: document.getElementById("modal-package-badge"),
    modalSuggestedOffer: document.getElementById("modal-suggested-offer"),
    modalAuditPoints: document.getElementById("modal-audit-points"),
    modalEmailSubject: document.getElementById("modal-email-subject"),
    modalEmailBody: document.getElementById("modal-email-body"),
    modalWhatsappMessage: document.getElementById("modal-whatsapp-message"),
    modalWhatsappHint: document.getElementById("modal-whatsapp-hint"),
    copyEmailBtn: document.getElementById("copy-email-btn"),
    mailtoBtn: document.getElementById("mailto-btn"),
    copyWhatsappBtn: document.getElementById("copy-whatsapp-btn"),
    whatsappBtn: document.getElementById("whatsapp-btn"),

    toastContainer: document.getElementById("toast-container"),
  };

  /**
   * Strict HTML escaper to prevent XSS from external, Gemini, or user inputs.
   */
  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeExternalUrl(rawUrl) {
    const trimmed = String(rawUrl || "").trim();
    if (!trimmed) return "";
    const candidate = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch (_err) {
      return "";
    }
    return "";
  }

  function normalizeIndianPhone(phone) {
    let digits = String(phone || "").replace(/\D/g, "");
    if (!digits) return "";
    if (digits.length === 11 && digits.startsWith("0")) {
      digits = digits.slice(1);
    }
    if (digits.length === 10) {
      return `91${digits}`;
    }
    return digits;
  }

  function buildWhatsappUrl(phone, message) {
    const normalized = normalizeIndianPhone(phone);
    const encoded = encodeURIComponent(message || "");
    return normalized
      ? `https://wa.me/${normalized}?text=${encoded}`
      : `https://wa.me/?text=${encoded}`;
  }

  function buildMailtoUrl(subject, body) {
    return `mailto:?subject=${encodeURIComponent(subject || "")}&body=${encodeURIComponent(body || "")}`;
  }

  function isAuthenticated() {
    return Boolean(state.accessToken);
  }

  function authHeaders(includeJson = true) {
    const headers = {};
    if (includeJson) {
      headers["Content-Type"] = "application/json";
    }
    if (state.accessToken) {
      headers.Authorization = `Bearer ${state.accessToken}`;
    }
    return headers;
  }

  function setAuthSession(token, email) {
    state.accessToken = token || "";
    state.userEmail = email || "";
    if (state.accessToken) {
      localStorage.setItem(TOKEN_STORAGE_KEY, state.accessToken);
      localStorage.setItem(EMAIL_STORAGE_KEY, state.userEmail);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      localStorage.removeItem(EMAIL_STORAGE_KEY);
    }
    renderAuthState();
  }

  function renderAuthState() {
    const loggedIn = isAuthenticated();
    el.authOpenBtn.classList.toggle("hidden", loggedIn);
    el.authUserGroup.classList.toggle("hidden", !loggedIn);
    el.authUserEmail.textContent = state.userEmail || "Signed In";

    el.crmAuthGate.classList.toggle("hidden", loggedIn);
    el.crmWorkspace.classList.toggle("hidden", !loggedIn);

    if (!loggedIn) {
      state.crmLeads = [];
      state.crmStats = { total: 0, hot: 0, pitches_ready: 0, contacted_or_won: 0 };
      state.crmPriorityDist = { Hot: 0, Warm: 0, "Low Priority": 0 };
      el.crmTabCount.textContent = "0";
      state.discoveredLeads = state.discoveredLeads.map((l) => ({ ...l, is_saved: false }));
      renderDiscoveredLeads();
    }
  }

  function showToast(message) {
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    el.toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 2800);
  }

  function showError(message) {
    el.errorBannerText.textContent = message;
    el.errorBanner.classList.remove("hidden");
  }

  function hideError() {
    el.errorBanner.classList.add("hidden");
  }

  function showFallbackNotice(message) {
    el.fallbackBannerText.textContent = message;
    el.fallbackBanner.classList.remove("hidden");
  }

  function hideFallbackNotice() {
    el.fallbackBanner.classList.add("hidden");
  }

  function resetAuthPasswordFields() {
    [el.authPasswordInput, el.authConfirmPasswordInput].forEach((input) => {
      if (!input) return;
      input.value = "";
      input.type = "password";
    });
    el.passwordToggleBtns.forEach((btn) => {
      const eye = btn.querySelector(".icon-eye");
      const eyeOff = btn.querySelector(".icon-eye-off");
      if (eye) eye.classList.remove("hidden");
      if (eyeOff) eyeOff.classList.add("hidden");
      btn.setAttribute("aria-label", "Show password");
    });
  }

  function setAuthModalMode(mode) {
    state.authMode = mode === "signup" ? "signup" : "login";
    const isSignup = state.authMode === "signup";
    el.authModeLogin.classList.toggle("active", !isSignup);
    el.authModeSignup.classList.toggle("active", isSignup);
    el.authModalTitle.textContent = isSignup ? "Create SansikS Account" : "Sign In to CRM";
    el.authSubmitLabel.textContent = isSignup ? "Create Account" : "Sign In";
    el.authPasswordInput.setAttribute("autocomplete", isSignup ? "new-password" : "current-password");
    el.authConfirmPasswordGroup.classList.toggle("hidden", !isSignup);
    el.authConfirmPasswordInput.required = isSignup;
    resetAuthPasswordFields();
    el.authErrorBanner.classList.add("hidden");
    el.authInfoBanner.classList.add("hidden");
  }

  function openAuthModal(mode = "login", pendingAction = null, noticeText = "") {
    state.pendingAuthAction = pendingAction;
    setAuthModalMode(mode);
    if (noticeText) {
      el.authInfoText.textContent = noticeText;
      el.authInfoBanner.classList.remove("hidden");
    }
    el.authModal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    el.authEmailInput.focus();
  }

  function closeAuthModal() {
    el.authModal.classList.add("hidden");
    document.body.style.overflow = "";
    resetAuthPasswordFields();
    el.authErrorBanner.classList.add("hidden");
    el.authInfoBanner.classList.add("hidden");
  }

  function switchTab(tabName) {
    el.tabBtns.forEach((btn) => {
      const active = btn.dataset.tab === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    el.tabPanels.forEach((panel) => {
      panel.classList.toggle("active", panel.id === `panel-${tabName}`);
    });
    if (tabName === "crm") {
      if (!isAuthenticated()) {
        openAuthModal("login", () => loadCrmLeads(), "Sign in to view and manage your Saved Leads (CRM).");
      } else {
        loadCrmLeads();
      }
    }
  }

  function priorityBadgeHtml(priority) {
    if (priority === "Hot") {
      return `<span class="badge badge-priority-hot"><span class="dot-emerald"></span>Hot</span>`;
    }
    if (priority === "Warm") {
      return `<span class="badge badge-priority-warm">Warm</span>`;
    }
    return `<span class="badge badge-priority-low">Low Priority</span>`;
  }

  function websiteBadgeHtml(website) {
    const safeUrl = safeExternalUrl(website);
    if (!safeUrl) {
      return `<span class="badge badge-no-website">No Website</span>`;
    }
    const label = String(website).replace(/^https?:\/\//i, "").replace(/\/$/, "");
    return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" class="web-link">${escapeHtml(label)}</a>`;
  }

  function scoreTooltipHtml(lead) {
    const bd = lead.score_breakdown || {};
    const rows = [
      { label: "No Website", pts: Number(bd.no_website || 0) },
      { label: "Phone Available", pts: Number(bd.has_phone || 0) },
      { label: "High-Opportunity Niche", pts: Number(bd.high_opportunity_category || 0) },
      { label: "Physical Address", pts: Number(bd.has_address || 0) },
    ];
    const rowsHtml = rows
      .map(
        (r) => `
        <div class="tooltip-row ${r.pts > 0 ? "earned" : ""}">
          <span>${escapeHtml(r.label)}</span>
          <span class="tooltip-pts">+${r.pts}</span>
        </div>`
      )
      .join("");

    return `
      <div class="score-wrap">
        <button type="button" class="score-trigger" aria-label="Show score breakdown">
          <span>${Number(lead.score || 0)}</span>
          <span style="color: var(--text-muted); font-weight: 400;">/100</span>
        </button>
        <div class="score-tooltip" role="tooltip">
          <div class="tooltip-title">Score Breakdown</div>
          ${rowsHtml}
        </div>
      </div>
    `;
  }

  function updateDiscoverFilterCounts() {
    const counts = { All: state.discoveredLeads.length, Hot: 0, Warm: 0, "Low Priority": 0 };
    state.discoveredLeads.forEach((lead) => {
      if (counts[lead.priority] !== undefined) {
        counts[lead.priority] += 1;
      }
    });
    el.discoverPriorityFilters.querySelectorAll("[data-count]").forEach((node) => {
      const key = node.dataset.count;
      node.textContent = String(counts[key] ?? 0);
    });
  }

  function getLeadKey(lead, idx) {
    return String(lead.id || `${lead.name}::${lead.city}::${idx}`);
  }

  function renderDiscoveredLeads() {
    updateDiscoverFilterCounts();

    const filtered =
      state.discoverFilter === "All"
        ? state.discoveredLeads
        : state.discoveredLeads.filter((l) => l.priority === state.discoverFilter);

    if (!state.discoveredLeads.length) {
      el.discoverResults.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon mono">00</div>
          <h3>Search a city and niche to start prospecting</h3>
          <p>
            Businesses without websites and with direct phone numbers score highest (<span class="mono">75–100 Hot</span>) for SansikS website &amp; web app packages.
          </p>
        </div>
      `;
      return;
    }

    if (!filtered.length) {
      el.discoverResults.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon mono">0</div>
          <h3>No ${escapeHtml(state.discoverFilter)} leads in this search</h3>
          <p>Switch priority pills above to inspect other discovered businesses.</p>
        </div>
      `;
      return;
    }

    el.discoverResults.innerHTML = filtered
      .map((lead, idx) => {
        const key = getLeadKey(lead, idx);
        const isGenerating = state.generatingIds.has(key);
        const isSaving = state.savingIds.has(key);
        const isSaved = Boolean(lead.is_saved);
        const hasPitch = Boolean(lead.recommended_package || lead.email_body || lead.pitch_body);
        const pitchBtnLabel = isGenerating
          ? "Generating..."
          : hasPitch
          ? "View Offer & Audit"
          : "Generate Offer & Audit";
        const saveBtnLabel = isSaving ? "Saving..." : isSaved ? "Saved" : "Save Lead";

        return `
          <article class="lead-card" data-lead-key="${escapeHtml(key)}">
            <div class="lead-main">
              <div class="lead-title-row">
                <h3 class="lead-name">${escapeHtml(lead.name)}</h3>
                ${priorityBadgeHtml(lead.priority)}
              </div>
              <div class="lead-sub">
                <span>${escapeHtml(lead.category)} &middot; ${escapeHtml(lead.city)}</span>
                ${lead.address ? `<span>${escapeHtml(lead.address)}</span>` : ""}
              </div>
            </div>

            <div class="lead-contact">
              <div class="contact-line mono">
                ${lead.phone ? escapeHtml(lead.phone) : '<span style="color: var(--text-muted);">No phone listed</span>'}
              </div>
              <div class="contact-line">${websiteBadgeHtml(lead.website)}</div>
            </div>

            <div>${scoreTooltipHtml(lead)}</div>

            <div class="lead-actions">
              <button
                type="button"
                class="btn btn-secondary btn-sm save-lead-btn"
                data-lead-key="${escapeHtml(key)}"
                ${isSaving || isSaved ? "disabled" : ""}
              >
                ${isSaving ? '<span class="btn-spinner" aria-hidden="true"></span>' : ""}
                <span>${escapeHtml(saveBtnLabel)}</span>
              </button>
              <button
                type="button"
                class="btn ${hasPitch ? "btn-secondary" : "btn-primary"} btn-sm generate-pitch-btn"
                data-source="discover"
                data-lead-key="${escapeHtml(key)}"
                ${isGenerating ? "disabled" : ""}
              >
                ${isGenerating ? '<span class="btn-spinner" aria-hidden="true"></span>' : ""}
                <span>${escapeHtml(pitchBtnLabel)}</span>
              </button>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderCrmStats() {
    el.kpiTotal.textContent = String(state.crmStats.total ?? 0);
    el.kpiHot.textContent = String(state.crmStats.hot ?? 0);
    el.kpiPitches.textContent = String(state.crmStats.pitches_ready ?? 0);
    el.kpiContacted.textContent = String(state.crmStats.contacted_or_won ?? 0);
    el.crmTabCount.textContent = String(state.crmStats.total ?? 0);

    const hot = Number(state.crmPriorityDist.Hot || 0);
    const warm = Number(state.crmPriorityDist.Warm || 0);
    const low = Number(state.crmPriorityDist["Low Priority"] || 0);
    el.legendHot.textContent = String(hot);
    el.legendWarm.textContent = String(warm);
    el.legendLow.textContent = String(low);
    el.chartTotalLabel.textContent = `${hot + warm + low} total`;

    renderPriorityChart(hot, warm, low);
  }

  function renderPriorityChart(hot, warm, low) {
    if (!window.Chart || !el.chartCanvas) return;
    const total = hot + warm + low;
    const dataValues = total > 0 ? [hot, warm, low] : [1];
    const bgColors = total > 0 ? ["#FAFAFA", "#71717A", "#27272A"] : ["#1C1C1C"];
    const labels = total > 0 ? ["Hot", "Warm", "Low Priority"] : ["No Leads"];

    if (state.priorityChart) {
      state.priorityChart.data.labels = labels;
      state.priorityChart.data.datasets[0].data = dataValues;
      state.priorityChart.data.datasets[0].backgroundColor = bgColors;
      state.priorityChart.update();
      return;
    }

    state.priorityChart = new window.Chart(el.chartCanvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: dataValues,
            backgroundColor: bgColors,
            borderColor: "#121212",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: true,
        cutout: "70%",
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#0A0A0A",
            borderColor: "#3A3A3A",
            borderWidth: 1,
            titleColor: "#FAFAFA",
            bodyColor: "#A1A1AA",
            padding: 10,
          },
        },
      },
    });
  }

  function renderCrmTable() {
    if (!state.crmLeads.length) {
      el.crmTableBody.innerHTML = `
        <tr>
          <td colspan="6" class="table-empty">
            No saved leads match the current filters. Save leads from Discover Leads to populate your CRM.
          </td>
        </tr>
      `;
      return;
    }

    const statuses = ["New", "Contacted", "Replied", "Won"];

    el.crmTableBody.innerHTML = state.crmLeads
      .map((lead) => {
        const key = String(lead.id || lead.name);
        const isGenerating = state.generatingIds.has(key);
        const isDeleting = state.deletingIds.has(key);
        const hasPitch = Boolean(lead.recommended_package || lead.email_body || lead.pitch_body);
        const optionsHtml = statuses
          .map(
            (st) =>
              `<option value="${st}" ${lead.status === st ? "selected" : ""}>${st}</option>`
          )
          .join("");

        return `
          <tr data-lead-id="${escapeHtml(lead.id)}">
            <td>
              <div style="font-weight: 600; color: var(--text);">${escapeHtml(lead.name)}</div>
              <div style="font-size: 12px; color: var(--text-muted);">${escapeHtml(lead.address || "No street address")}</div>
            </td>
            <td>
              <div>${escapeHtml(lead.category)}</div>
              <div style="font-size: 12px; color: var(--text-secondary);">${escapeHtml(lead.city)}</div>
            </td>
            <td>
              <div class="mono" style="font-size: 12px; margin-bottom: 4px;">
                ${lead.phone ? escapeHtml(lead.phone) : '<span style="color: var(--text-muted);">No phone</span>'}
              </div>
              <div>${websiteBadgeHtml(lead.website)}</div>
            </td>
            <td>
              <div style="display: flex; align-items: center; gap: 8px;">
                ${scoreTooltipHtml(lead)}
                ${priorityBadgeHtml(lead.priority)}
              </div>
            </td>
            <td>
              <div class="status-select-wrap">
                ${lead.status === "Won" ? '<span class="dot-emerald" title="Won"></span>' : ""}
                <select class="status-select" data-lead-id="${escapeHtml(lead.id)}" aria-label="Status for ${escapeHtml(lead.name)}">
                  ${optionsHtml}
                </select>
              </div>
            </td>
            <td class="align-right">
              <div class="crm-row-actions">
                <button
                  type="button"
                  class="btn ${hasPitch ? "btn-secondary" : "btn-primary"} btn-sm generate-pitch-btn"
                  data-source="crm"
                  data-lead-key="${escapeHtml(key)}"
                  ${isGenerating ? "disabled" : ""}
                >
                  ${isGenerating ? '<span class="btn-spinner" aria-hidden="true"></span>' : ""}
                  <span>${isGenerating ? "Generating..." : hasPitch ? "Open Audit" : "Generate Audit"}</span>
                </button>
                <button
                  type="button"
                  class="btn btn-sm btn-danger-ghost delete-lead-btn"
                  data-lead-id="${escapeHtml(lead.id)}"
                  ${isDeleting ? "disabled" : ""}
                >
                  ${isDeleting ? "..." : "Delete"}
                </button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  function updateModalActionLinks() {
    if (!state.activeModalLead) return;
    const subject = el.modalEmailSubject.value;
    const body = el.modalEmailBody.value;
    const waMsg = el.modalWhatsappMessage.value;
    const phone = state.activeModalLead.phone || "";

    el.mailtoBtn.href = buildMailtoUrl(subject, body);
    el.whatsappBtn.href = buildWhatsappUrl(phone, waMsg);
  }

  function openPitchModal(lead) {
    state.activeModalLead = lead;

    el.modalBusinessName.textContent = lead.name || "Lead";
    el.modalScorePill.textContent = `${Number(lead.score || 0)} / 100 · ${lead.priority || "Low Priority"}`;
    const metaParts = [lead.category, lead.city, lead.phone || "No phone", lead.website || "No website"].filter(Boolean);
    el.modalBusinessMeta.textContent = metaParts.join(" · ");

    el.modalPackageBadge.textContent = lead.recommended_package || lead.suggested_package || "Business Website";
    el.modalSuggestedOffer.textContent = lead.suggested_offer || lead.key_gap || "";

    const points = Array.isArray(lead.audit_points) && lead.audit_points.length
      ? lead.audit_points
      : [lead.key_gap].filter(Boolean);
    el.modalAuditPoints.innerHTML = points
      .map(
        (point, i) => `
          <li>
            <span class="audit-idx">0${i + 1}</span>
            <span>${escapeHtml(point)}</span>
          </li>`
      )
      .join("");

    el.modalEmailSubject.value = lead.email_subject || lead.subject_line || "";
    el.modalEmailBody.value = lead.email_body || lead.pitch_body || "";
    el.modalWhatsappMessage.value = lead.whatsapp_message || lead.follow_up_note || "";

    const normalizedPhone = normalizeIndianPhone(lead.phone);
    el.modalWhatsappHint.textContent = normalizedPhone
      ? `Target WhatsApp number: +${normalizedPhone}`
      : "No phone listed on file — WhatsApp button will open contact picker with pre-filled message.";

    updateModalActionLinks();
    el.pitchModal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
  }

  function closePitchModal() {
    el.pitchModal.classList.add("hidden");
    document.body.style.overflow = "";
    state.activeModalLead = null;
  }

  function mergeUpdatedLead(updatedLead) {
    if (!updatedLead) return;
    const match = (item) =>
      (updatedLead.id && item.id === updatedLead.id) ||
      (item.name === updatedLead.name && item.city === updatedLead.city);

    state.discoveredLeads = state.discoveredLeads.map((l) => (match(l) ? { ...l, ...updatedLead } : l));
    state.crmLeads = state.crmLeads.map((l) => (match(l) ? { ...l, ...updatedLead } : l));
  }

  async function verifySessionOnLoad() {
    if (!state.accessToken) {
      renderAuthState();
      return;
    }
    try {
      const res = await fetch("/api/auth/me", {
        headers: authHeaders(false),
      });
      if (!res.ok) {
        setAuthSession("", "");
        return;
      }
      const data = await res.json();
      setAuthSession(state.accessToken, data.user?.email || state.userEmail);
      loadCrmLeads(true);
    } catch (_err) {
      renderAuthState();
    }
  }

  async function handleAuthSubmit(event) {
    event.preventDefault();
    el.authErrorBanner.classList.add("hidden");
    el.authInfoBanner.classList.add("hidden");

    const email = el.authEmailInput.value.trim();
    const password = el.authPasswordInput.value;
    const isSignup = state.authMode === "signup";

    if (!email || !password) {
      el.authErrorText.textContent = "Please enter both email and password.";
      el.authErrorBanner.classList.remove("hidden");
      return;
    }

    if (isSignup) {
      const confirmPassword = el.authConfirmPasswordInput.value;
      if (password !== confirmPassword) {
        el.authErrorText.textContent = "Passwords do not match.";
        el.authErrorBanner.classList.remove("hidden");
        el.authConfirmPasswordInput.focus();
        return;
      }
    }

    const endpoint = isSignup ? "/api/auth/signup" : "/api/auth/login";

    el.authSubmitBtn.disabled = true;
    el.authSpinner.classList.remove("hidden");

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Authentication failed.");
      }

      if (data.needs_email_confirmation || !data.access_token) {
        el.authInfoText.textContent =
          "Account created! Please check your email to confirm your address, then sign in.";
        el.authInfoBanner.classList.remove("hidden");
        setAuthModalMode("login");
        el.authEmailInput.value = email;
        el.authPasswordInput.value = "";
        return;
      }

      setAuthSession(data.access_token, data.user?.email || email);
      closeAuthModal();
      showToast(isSignup ? "Account created & signed in" : "Signed in");

      const pending = state.pendingAuthAction;
      state.pendingAuthAction = null;
      if (typeof pending === "function") {
        await pending();
      } else {
        loadCrmLeads(true);
      }
    } catch (err) {
      el.authErrorText.textContent = err.message || "Authentication failed.";
      el.authErrorBanner.classList.remove("hidden");
    } finally {
      el.authSubmitBtn.disabled = false;
      el.authSpinner.classList.add("hidden");
    }
  }

  async function handleLogout() {
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        headers: authHeaders(false),
      });
    } catch (_err) {
      // Ignore network errors on logout
    }
    setAuthSession("", "");
    showToast("Signed out");
  }

  async function handleSearchSubmit(event) {
    event.preventDefault();
    hideError();

    const isCustomCity = el.citySelect.value === "__custom__";
    const city = isCustomCity
      ? el.customCityInput.value.trim()
      : el.citySelect.value.trim();
    const isCustomCategory = el.categorySelect.value === "__custom__";
    const category = isCustomCategory
      ? el.customCategoryInput.value.trim()
      : el.categorySelect.value.trim();

    if (!city) {
      showError("Please select or enter a target city.");
      if (isCustomCity) el.customCityInput.focus();
      else el.citySelect.focus();
      return;
    }
    if (!category) {
      showError("Please select or enter a business category.");
      if (isCustomCategory) el.customCategoryInput.focus();
      return;
    }

    el.findLeadsBtn.disabled = true;
    el.searchSpinner.classList.remove("hidden");
    el.findLeadsLabel.textContent = "Searching...";

    try {
      const res = await fetch("/api/search-leads", {
        method: "POST",
        headers: authHeaders(true),
        body: JSON.stringify({ city, category }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to fetch leads.");
      }

      state.discoveredLeads = Array.isArray(data.leads) ? data.leads : [];
      state.discoverFilter = "All";
      el.discoverPriorityFilters.querySelectorAll(".pill").forEach((pill) => {
        pill.classList.toggle("active", pill.dataset.priority === "All");
      });

      if (data.source === "fallback" && data.fallback_message) {
        showFallbackNotice(data.fallback_message);
      } else {
        hideFallbackNotice();
      }

      el.discoverMeta.textContent = `${data.count || 0} leads found for ${category} in ${city} (${data.source === "fallback" ? "cache" : "live"})`;
      renderDiscoveredLeads();
    } catch (err) {
      showError(err.message || "Unexpected error while searching leads.");
    } finally {
      el.findLeadsBtn.disabled = false;
      el.searchSpinner.classList.add("hidden");
      el.findLeadsLabel.textContent = "Find Leads";
    }
  }

  async function saveDiscoveredLead(lead, key) {
    if (!isAuthenticated()) {
      openAuthModal(
        "login",
        () => saveDiscoveredLead(lead, key),
        "Sign in to save this lead into your personal CRM."
      );
      return;
    }

    hideError();
    state.savingIds.add(key);
    renderDiscoveredLeads();

    try {
      const res = await fetch("/api/leads", {
        method: "POST",
        headers: authHeaders(true),
        body: JSON.stringify({ lead }),
      });
      const data = await res.json();
      if (res.status === 401) {
        setAuthSession("", "");
        openAuthModal("login", () => saveDiscoveredLead(lead, key), "Session expired. Sign in to save this lead.");
        return;
      }
      if (!res.ok) {
        throw new Error(data.error || "Failed to save lead.");
      }

      mergeUpdatedLead({ ...data.lead, is_saved: true });
      showToast(`Saved ${lead.name} to CRM`);
      loadCrmLeads(true);
    } catch (err) {
      showError(err.message || "Failed to save lead.");
    } finally {
      state.savingIds.delete(key);
      renderDiscoveredLeads();
    }
  }

  async function requestPitchForLead(lead, key, forceRegenerate = false) {
    if (!forceRegenerate && (lead.recommended_package || lead.suggested_package) && (lead.email_body || lead.pitch_body)) {
      openPitchModal(lead);
      return;
    }

    hideError();
    state.generatingIds.add(key);
    renderDiscoveredLeads();
    renderCrmTable();

    if (forceRegenerate) {
      el.regeneratePitchBtn.disabled = true;
      el.regenSpinner.classList.remove("hidden");
    }

    try {
      const res = await fetch("/api/generate-pitch", {
        method: "POST",
        headers: authHeaders(true),
        body: JSON.stringify({ lead_id: lead.id || "", lead }),
      });
      const data = await res.json();
      if (res.status === 401) {
        setAuthSession("", "");
        openAuthModal("login", null, "Please sign in to update saved CRM leads.");
        return;
      }
      if (!res.ok) {
        throw new Error(data.error || "Failed to generate pitch.");
      }

      const updatedLead = data.lead || { ...lead, ...(data.pitch || {}) };
      mergeUpdatedLead(updatedLead);
      openPitchModal(updatedLead);
      if (isAuthenticated()) {
        loadCrmLeads(true);
      }
      showToast("Offer & mini-audit ready");
    } catch (err) {
      showError(err.message || "Failed to generate pitch.");
    } finally {
      state.generatingIds.delete(key);
      el.regeneratePitchBtn.disabled = false;
      el.regenSpinner.classList.add("hidden");
      renderDiscoveredLeads();
      renderCrmTable();
    }
  }

  async function loadCrmLeads(silent = false) {
    if (!isAuthenticated()) {
      renderAuthState();
      return;
    }

    const status = el.crmStatusFilter.value;
    const priority = el.crmPriorityFilter.value;
    const params = new URLSearchParams();
    if (status && status !== "All") params.set("status", status);
    if (priority && priority !== "All") params.set("priority", priority);

    try {
      const query = params.toString();
      const res = await fetch(`/api/leads${query ? `?${query}` : ""}`, {
        headers: authHeaders(false),
      });
      if (res.status === 401) {
        setAuthSession("", "");
        if (!silent) {
          openAuthModal("login", () => loadCrmLeads(), "Session expired. Please sign in again.");
        }
        return;
      }
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to load saved leads.");
      }

      state.crmLeads = Array.isArray(data.leads) ? data.leads : [];
      state.crmStats = data.stats || state.crmStats;
      state.crmPriorityDist = data.priority_distribution || state.crmPriorityDist;

      renderCrmStats();
      renderCrmTable();
    } catch (err) {
      if (!silent) {
        showError(err.message || "Could not load CRM leads.");
      }
    }
  }

  async function handleStatusChange(leadId, newStatus) {
    if (!isAuthenticated()) {
      openAuthModal("login", null, "Sign in to update lead status.");
      return;
    }

    hideError();
    try {
      const res = await fetch(`/api/leads/${encodeURIComponent(leadId)}/status`, {
        method: "PATCH",
        headers: authHeaders(true),
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.status === 401) {
        setAuthSession("", "");
        openAuthModal("login", null, "Session expired. Please sign in again.");
        return;
      }
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to update lead status.");
      }

      mergeUpdatedLead(data.lead);
      showToast(`Status updated to ${newStatus}`);
      loadCrmLeads(true);
    } catch (err) {
      showError(err.message || "Failed to update status.");
      loadCrmLeads(true);
    }
  }

  async function handleDeleteLead(leadId) {
    if (!isAuthenticated()) {
      openAuthModal("login", null, "Sign in to delete saved leads.");
      return;
    }

    hideError();
    state.deletingIds.add(leadId);
    renderCrmTable();

    try {
      const res = await fetch(`/api/leads/${encodeURIComponent(leadId)}`, {
        method: "DELETE",
        headers: authHeaders(false),
      });
      if (res.status === 401) {
        setAuthSession("", "");
        openAuthModal("login", null, "Session expired. Please sign in again.");
        return;
      }
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to delete lead.");
      }

      state.discoveredLeads = state.discoveredLeads.map((l) =>
        l.id === leadId ? { ...l, id: "", is_saved: false } : l
      );
      renderDiscoveredLeads();
      showToast("Lead removed from CRM");
      await loadCrmLeads(true);
    } catch (err) {
      showError(err.message || "Failed to delete lead.");
    } finally {
      state.deletingIds.delete(leadId);
      renderCrmTable();
    }
  }

  async function handleDownloadCsv() {
    if (!isAuthenticated()) {
      openAuthModal("login", handleDownloadCsv, "Sign in to export your CRM leads.");
      return;
    }

    const params = new URLSearchParams();
    if (el.crmStatusFilter.value !== "All") params.set("status", el.crmStatusFilter.value);
    if (el.crmPriorityFilter.value !== "All") params.set("priority", el.crmPriorityFilter.value);
    const query = params.toString();

    try {
      const res = await fetch(`/api/export-csv${query ? `?${query}` : ""}`, {
        headers: authHeaders(false),
      });
      if (res.status === 401) {
        setAuthSession("", "");
        openAuthModal("login", handleDownloadCsv, "Session expired. Please sign in again.");
        return;
      }
      if (!res.ok) {
        throw new Error("Failed to export CSV.");
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "sansiks_leads.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast("Exported sansiks_leads.csv");
    } catch (err) {
      showError(err.message || "Failed to export CSV.");
    }
  }

  async function copyToClipboard(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`${label} copied to clipboard`);
    } catch (_err) {
      showToast("Copy failed — please copy manually");
    }
  }

  function findLeadByKey(source, key) {
    if (source === "crm") {
      return state.crmLeads.find((l) => String(l.id || l.name) === key);
    }
    return state.discoveredLeads.find((l, idx) => getLeadKey(l, idx) === key);
  }

  // Event Wiring
  el.tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  el.closeErrorBanner.addEventListener("click", hideError);
  el.closeFallbackBanner.addEventListener("click", hideFallbackNotice);

  el.authOpenBtn.addEventListener("click", () => openAuthModal("login"));
  el.crmGateLoginBtn.addEventListener("click", () => openAuthModal("login", () => loadCrmLeads()));
  el.authLogoutBtn.addEventListener("click", handleLogout);
  el.closeAuthModalBtn.addEventListener("click", closeAuthModal);
  el.authModal.addEventListener("click", (event) => {
    if (event.target === el.authModal) closeAuthModal();
  });
  el.authModeLogin.addEventListener("click", () => setAuthModalMode("login"));
  el.authModeSignup.addEventListener("click", () => setAuthModalMode("signup"));
  el.passwordToggleBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.target);
      if (!target) return;
      const reveal = target.type === "password";
      target.type = reveal ? "text" : "password";
      const eye = btn.querySelector(".icon-eye");
      const eyeOff = btn.querySelector(".icon-eye-off");
      if (eye) eye.classList.toggle("hidden", reveal);
      if (eyeOff) eyeOff.classList.toggle("hidden", !reveal);
      btn.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
    });
  });
  el.authForm.addEventListener("submit", handleAuthSubmit);

  el.citySelect.addEventListener("change", () => {
    const isCustom = el.citySelect.value === "__custom__";
    el.customCityGroup.classList.toggle("hidden", !isCustom);
    if (isCustom) {
      el.customCityInput.focus();
    }
  });

  el.categorySelect.addEventListener("change", () => {
    const isCustom = el.categorySelect.value === "__custom__";
    el.customCategoryGroup.classList.toggle("hidden", !isCustom);
    if (isCustom) {
      el.customCategoryInput.focus();
    }
  });

  el.searchForm.addEventListener("submit", handleSearchSubmit);

  el.discoverPriorityFilters.addEventListener("click", (event) => {
    const pill = event.target.closest(".pill");
    if (!pill) return;
    state.discoverFilter = pill.dataset.priority || "All";
    el.discoverPriorityFilters.querySelectorAll(".pill").forEach((p) => {
      p.classList.toggle("active", p === pill);
    });
    renderDiscoveredLeads();
  });

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest(".score-trigger");
    if (trigger) {
      const wrap = trigger.closest(".score-wrap");
      const wasOpen = wrap.classList.contains("open");
      document.querySelectorAll(".score-wrap.open").forEach((w) => w.classList.remove("open"));
      if (!wasOpen) wrap.classList.add("open");
      return;
    }

    if (!event.target.closest(".score-wrap")) {
      document.querySelectorAll(".score-wrap.open").forEach((w) => w.classList.remove("open"));
    }

    const saveBtn = event.target.closest(".save-lead-btn");
    if (saveBtn) {
      const key = saveBtn.dataset.leadKey;
      const lead = findLeadByKey("discover", key);
      if (lead) {
        saveDiscoveredLead(lead, key);
      }
      return;
    }

    const deleteBtn = event.target.closest(".delete-lead-btn");
    if (deleteBtn) {
      const leadId = deleteBtn.dataset.leadId;
      if (leadId) {
        handleDeleteLead(leadId);
      }
      return;
    }

    const pitchBtn = event.target.closest(".generate-pitch-btn");
    if (pitchBtn) {
      const source = pitchBtn.dataset.source;
      const key = pitchBtn.dataset.leadKey;
      const lead = findLeadByKey(source, key);
      if (lead) {
        requestPitchForLead(lead, key, false);
      }
    }
  });

  el.crmTableBody.addEventListener("change", (event) => {
    const select = event.target.closest(".status-select");
    if (!select) return;
    const leadId = select.dataset.leadId;
    if (leadId) {
      handleStatusChange(leadId, select.value);
    }
  });

  el.crmStatusFilter.addEventListener("change", () => loadCrmLeads());
  el.crmPriorityFilter.addEventListener("change", () => loadCrmLeads());
  el.refreshCrmBtn.addEventListener("click", () => {
    loadCrmLeads();
    showToast("CRM synced");
  });

  el.downloadCsvBtn.addEventListener("click", handleDownloadCsv);

  // Modal listeners
  el.closeModalBtn.addEventListener("click", closePitchModal);
  el.pitchModal.addEventListener("click", (event) => {
    if (event.target === el.pitchModal) closePitchModal();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!el.authModal.classList.contains("hidden")) {
        closeAuthModal();
      } else if (!el.pitchModal.classList.contains("hidden")) {
        closePitchModal();
      }
    }
  });

  el.regeneratePitchBtn.addEventListener("click", () => {
    if (!state.activeModalLead) return;
    const key = String(state.activeModalLead.id || state.activeModalLead.name);
    requestPitchForLead(state.activeModalLead, key, true);
  });

  el.modalEmailSubject.addEventListener("input", updateModalActionLinks);
  el.modalEmailBody.addEventListener("input", updateModalActionLinks);
  el.modalWhatsappMessage.addEventListener("input", updateModalActionLinks);

  el.copyEmailBtn.addEventListener("click", () => {
    const fullEmail = `Subject: ${el.modalEmailSubject.value}\n\n${el.modalEmailBody.value}`;
    copyToClipboard(fullEmail, "Email draft");
  });

  el.copyWhatsappBtn.addEventListener("click", () => {
    copyToClipboard(el.modalWhatsappMessage.value, "WhatsApp message");
  });

  // Initialize auth state & verify session
  renderAuthState();
  verifySessionOnLoad();
})();

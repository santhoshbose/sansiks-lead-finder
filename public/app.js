(() => {
  "use strict";

  const state = {
    discoveredLeads: [],
    discoverFilter: "All",
    crmLeads: [],
    crmStats: { total: 0, hot: 0, pitches_ready: 0, contacted_or_won: 0 },
    crmPriorityDist: { Hot: 0, Warm: 0, "Low Priority": 0 },
    activeModalLead: null,
    priorityChart: null,
    generatingIds: new Set(),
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
   * Strict HTML escaper to prevent XSS from OSM, Gemini, or user inputs.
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

  /**
   * Validate external HTTP/HTTPS URLs safely before placing in href attributes.
   */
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
      loadCrmLeads();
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
      { label: "No Website", pts: Number(bd.no_website || 0), max: 50 },
      { label: "Phone Available", pts: Number(bd.has_phone || 0), max: 25 },
      { label: "High-Opportunity Niche", pts: Number(bd.high_opportunity_category || 0), max: 15 },
      { label: "Physical Address", pts: Number(bd.has_address || 0), max: 10 },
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
          <h3>No businesses matched this query</h3>
          <p>Try another city spelling or pick a broader local business category.</p>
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
        const key = lead.id || `${lead.name}::${idx}`;
        const isLoading = state.generatingIds.has(key);
        const hasPitch = Boolean(lead.recommended_package || lead.email_body);
        const btnLabel = isLoading
          ? "Generating..."
          : hasPitch
          ? "View Offer & Audit"
          : "Generate Offer & Audit";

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

            <div>
              <button
                type="button"
                class="btn ${hasPitch ? "btn-secondary" : "btn-primary"} btn-sm generate-pitch-btn"
                data-source="discover"
                data-lead-key="${escapeHtml(key)}"
                ${isLoading ? "disabled" : ""}
              >
                ${isLoading ? '<span class="btn-spinner" aria-hidden="true"></span>' : ""}
                <span>${escapeHtml(btnLabel)}</span>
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
            No saved leads match the current filters. Discover leads first to populate your CRM.
          </td>
        </tr>
      `;
      return;
    }

    const statuses = ["New", "Contacted", "Replied", "Won"];

    el.crmTableBody.innerHTML = state.crmLeads
      .map((lead) => {
        const key = String(lead.id || lead.name);
        const isLoading = state.generatingIds.has(key);
        const hasPitch = Boolean(lead.recommended_package || lead.email_body);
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
              <button
                type="button"
                class="btn ${hasPitch ? "btn-secondary" : "btn-primary"} btn-sm generate-pitch-btn"
                data-source="crm"
                data-lead-key="${escapeHtml(key)}"
                ${isLoading ? "disabled" : ""}
              >
                ${isLoading ? '<span class="btn-spinner" aria-hidden="true"></span>' : ""}
                <span>${isLoading ? "Generating..." : hasPitch ? "Open Audit" : "Generate Audit"}</span>
              </button>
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

    el.modalPackageBadge.textContent = lead.recommended_package || "Business Website";
    el.modalSuggestedOffer.textContent = lead.suggested_offer || "";

    const points = Array.isArray(lead.audit_points) ? lead.audit_points : [];
    el.modalAuditPoints.innerHTML = points
      .map(
        (point, i) => `
          <li>
            <span class="audit-idx">0${i + 1}</span>
            <span>${escapeHtml(point)}</span>
          </li>`
      )
      .join("");

    el.modalEmailSubject.value = lead.email_subject || "";
    el.modalEmailBody.value = lead.email_body || "";
    el.modalWhatsappMessage.value = lead.whatsapp_message || "";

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
        headers: { "Content-Type": "application/json" },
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

      el.discoverMeta.textContent = `${data.count || 0} leads found for ${category} in ${city} (${data.source === "fallback" ? "cache" : "live OSM"})`;
      renderDiscoveredLeads();
      loadCrmLeads(true);
    } catch (err) {
      showError(err.message || "Unexpected error while searching leads.");
    } finally {
      el.findLeadsBtn.disabled = false;
      el.searchSpinner.classList.add("hidden");
      el.findLeadsLabel.textContent = "Find Leads";
    }
  }

  async function requestPitchForLead(lead, key, forceRegenerate = false) {
    if (!forceRegenerate && lead.recommended_package && lead.email_body && lead.whatsapp_message) {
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
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lead_id: lead.id || "", lead }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to generate pitch.");
      }

      const updatedLead = data.lead || { ...lead, ...(data.pitch || {}) };
      mergeUpdatedLead(updatedLead);
      openPitchModal(updatedLead);
      loadCrmLeads(true);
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
    const status = el.crmStatusFilter.value;
    const priority = el.crmPriorityFilter.value;
    const params = new URLSearchParams();
    if (status && status !== "All") params.set("status", status);
    if (priority && priority !== "All") params.set("priority", priority);

    try {
      const query = params.toString();
      const res = await fetch(`/api/leads${query ? `?${query}` : ""}`);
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
    hideError();
    try {
      const res = await fetch(`/api/leads/${encodeURIComponent(leadId)}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus }),
      });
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
    return state.discoveredLeads.find((l, idx) => String(l.id || `${l.name}::${idx}`) === key);
  }

  // Event Wiring
  el.tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  el.closeErrorBanner.addEventListener("click", hideError);
  el.closeFallbackBanner.addEventListener("click", hideFallbackNotice);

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
    // Score breakdown click toggle (for touch / keyboard convenience)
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

    // Generate / Open Pitch button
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

  el.downloadCsvBtn.addEventListener("click", () => {
    const params = new URLSearchParams();
    if (el.crmStatusFilter.value !== "All") params.set("status", el.crmStatusFilter.value);
    if (el.crmPriorityFilter.value !== "All") params.set("priority", el.crmPriorityFilter.value);
    const query = params.toString();
    window.location.href = `/api/export-csv${query ? `?${query}` : ""}`;
    showToast("Exporting sansiks_leads.csv");
  });

  // Modal listeners
  el.closeModalBtn.addEventListener("click", closePitchModal);
  el.pitchModal.addEventListener("click", (event) => {
    if (event.target === el.pitchModal) closePitchModal();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el.pitchModal.classList.contains("hidden")) {
      closePitchModal();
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

  // Initial CRM sync
  loadCrmLeads(true);
})();

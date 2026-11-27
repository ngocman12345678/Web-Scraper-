const TYPE_FILTERS = [
  { key: "", label: "Tất cả" },
  { key: "product_link", label: "Sản phẩm" },
  { key: "url", label: "URL" },
  { key: "image", label: "Ảnh" },
  { key: "api_json", label: "API/JSON" },
];

const TYPE_META = {
  product_link: { label: "Sản phẩm", badgeClass: "type-badge-product" },
  url: { label: "URL", badgeClass: "type-badge-url" },
  image: { label: "Ảnh", badgeClass: "type-badge-image" },
  api_json: { label: "API/JSON", badgeClass: "type-badge-api" },
};

const EMBEDDED_JSON_FRAGMENT_RE = /^#(json-ld-|__NEXT_DATA__|__NUXT_DATA__|json-)/i;
const IMAGE_EXT_RE = /\.(png|jpe?g|gif|webp|svg|ico)$/i;
const EMBEDDED_URL_RE = /https?:\/\/[^\s<>"'`]+/gi;

const state = {
  templates: [],
  jobs: [],
  pollTimer: null,
  modalJobId: null,
  modalJob: null,
  itemsOffset: 0,
  itemsLimit: 50,
  itemsTotal: 0,
  itemsSearch: "",
  itemsTypeFilter: "",
  modalHasTypeColumn: false,
  previewItems: [],
  previewTypeFilter: "",
  previewHtml: "",
  previewHtmlTruncated: false,
  previewDoc: null,
  followedUrls: new Map(),
  // Multi-Genre Live & Library state
  mgGenres: [],
  mgSelections: new Map(), // url -> "include" | "exclude"
  mgLiveItems: [],
  mgLivePage: 1,
  mgLivePageSize: 24,
  mgLiveViewMode: "grid", // "grid" | "table"
  libTags: [],
  libSelections: new Map(), // tagName -> "include" | "exclude"
  libItems: [],
  libTotal: 0,
  libPage: 1,
  libPageSize: 24,
  libViewMode: "grid", // "grid" | "table"
  // OAT Lab state
  oatScenarios: [],
  oatResults: new Map(), // scenarioId -> result
};

const els = {
  themeToggleBtn: document.getElementById("themeToggleBtn"),
  kpiTotalJobs: document.getElementById("kpiTotalJobs"),
  kpiRunningJobs: document.getElementById("kpiRunningJobs"),
  kpiCompletedJobs: document.getElementById("kpiCompletedJobs"),
  kpiTotalItems: document.getElementById("kpiTotalItems"),
  templateSelect: document.getElementById("templateSelect"),
  deleteTemplateBtn: document.getElementById("deleteTemplateBtn"),
  scrapeForm: document.getElementById("scrapeForm"),
  jobName: document.getElementById("jobName"),
  scrapeMode: document.getElementById("scrapeMode"),
  targetUrl: document.getElementById("targetUrl"),
  itemSelector: document.getElementById("itemSelector"),
  respectRobots: document.getElementById("respectRobots"),
  fieldsTbody: document.getElementById("fieldsTbody"),
  addFieldBtn: document.getElementById("addFieldBtn"),
  nextSelector: document.getElementById("nextSelector"),
  maxPages: document.getElementById("maxPages"),
  delayMs: document.getElementById("delayMs"),
  waitForSelector: document.getElementById("waitForSelector"),
  waitUntil: document.getElementById("waitUntil"),
  extraWaitMs: document.getElementById("extraWaitMs"),
  scrollToBottom: document.getElementById("scrollToBottom"),
  scrollSteps: document.getElementById("scrollSteps"),
  customHeaders: document.getElementById("customHeaders"),
  formAlert: document.getElementById("formAlert"),
  previewBtn: document.getElementById("previewBtn"),
  saveTemplateBtn: document.getElementById("saveTemplateBtn"),
  runJobBtn: document.getElementById("runJobBtn"),
  previewPanel: document.getElementById("previewPanel"),
  previewMeta: document.getElementById("previewMeta"),
  previewNextUrl: document.getElementById("previewNextUrl"),
  previewTypeFilters: document.getElementById("previewTypeFilters"),
  previewTableWrap: document.getElementById("previewTableWrap"),
  closePreviewBtn: document.getElementById("closePreviewBtn"),
  attrSuggestions: document.getElementById("attrSuggestions"),
  inspectorSuggestions: document.getElementById("inspectorSuggestions"),
  inspectorSelectorInput: document.getElementById("inspectorSelectorInput"),
  inspectorRunBtn: document.getElementById("inspectorRunBtn"),
  inspectorSetItemBtn: document.getElementById("inspectorSetItemBtn"),
  inspectorFeedback: document.getElementById("inspectorFeedback"),
  inspectorStatus: document.getElementById("inspectorStatus"),
  inspectorResults: document.getElementById("inspectorResults"),
  htmlSearchInput: document.getElementById("htmlSearchInput"),
  htmlScopeSelect: document.getElementById("htmlScopeSelect"),
  htmlOnlyMatchedLines: document.getElementById("htmlOnlyMatchedLines"),
  htmlMatchInfo: document.getElementById("htmlMatchInfo"),
  copyRawHtmlBtn: document.getElementById("copyRawHtmlBtn"),
  rawHtmlViewer: document.getElementById("rawHtmlViewer"),
  // Multi-Genre Live elements
  mgSiteUrl: document.getElementById("mgSiteUrl"),
  mgMode: document.getElementById("mgMode"),
  mgDiscoverBtn: document.getElementById("mgDiscoverBtn"),
  mgClearSelectionBtn: document.getElementById("mgClearSelectionBtn"),
  mgGenreSearch: document.getElementById("mgGenreSearch"),
  mgGenresContainer: document.getElementById("mgGenresContainer"),
  mgManualName: document.getElementById("mgManualName"),
  mgManualUrl: document.getElementById("mgManualUrl"),
  mgAddManualBtn: document.getElementById("mgAddManualBtn"),
  mgSelectedSummary: document.getElementById("mgSelectedSummary"),
  mgMatchMode: document.getElementById("mgMatchMode"),
  mgMaxPages: document.getElementById("mgMaxPages"),
  mgKeyword: document.getElementById("mgKeyword"),
  mgRespectRobots: document.getElementById("mgRespectRobots"),
  mgSaveAsJob: document.getElementById("mgSaveAsJob"),
  mgLiveAlert: document.getElementById("mgLiveAlert"),
  mgRunIntersectBtn: document.getElementById("mgRunIntersectBtn"),
  mgLiveResultPanel: document.getElementById("mgLiveResultPanel"),
  mgLiveResultTitle: document.getElementById("mgLiveResultTitle"),
  mgLiveResultMeta: document.getElementById("mgLiveResultMeta"),
  mgLiveViewGridBtn: document.getElementById("mgLiveViewGridBtn"),
  mgLiveViewTableBtn: document.getElementById("mgLiveViewTableBtn"),
  mgLivePageSize: document.getElementById("mgLivePageSize"),
  mgLiveExportBar: document.getElementById("mgLiveExportBar"),
  mgExportCsv: document.getElementById("mgExportCsv"),
  mgExportJson: document.getElementById("mgExportJson"),
  mgExportXlsx: document.getElementById("mgExportXlsx"),
  mgCrawlStatsBar: document.getElementById("mgCrawlStatsBar"),
  mgLiveTableWrap: document.getElementById("mgLiveTableWrap"),
  mgLivePaginationBar: document.getElementById("mgLivePaginationBar"),
  // Library Multi-Tag elements
  libJobSelect: document.getElementById("libJobSelect"),
  libMatchMode: document.getElementById("libMatchMode"),
  libKeyword: document.getElementById("libKeyword"),
  libTagSearch: document.getElementById("libTagSearch"),
  libClearTagsBtn: document.getElementById("libClearTagsBtn"),
  libReloadBtn: document.getElementById("libReloadBtn"),
  libTagsContainer: document.getElementById("libTagsContainer"),
  libSelectedSummary: document.getElementById("libSelectedSummary"),
  libResultPanel: document.getElementById("libResultPanel"),
  libResultMeta: document.getElementById("libResultMeta"),
  libViewGridBtn: document.getElementById("libViewGridBtn"),
  libViewTableBtn: document.getElementById("libViewTableBtn"),
  libPageSize: document.getElementById("libPageSize"),
  libPaginationTop: document.getElementById("libPaginationTop"),
  libTableWrap: document.getElementById("libTableWrap"),
  libPaginationBottom: document.getElementById("libPaginationBottom"),
  // OAT Lab elements
  oatRunAllBtn: document.getElementById("oatRunAllBtn"),
  oatAlert: document.getElementById("oatAlert"),
  oatScenariosList: document.getElementById("oatScenariosList"),
  statusFilter: document.getElementById("statusFilter"),
  jobsList: document.getElementById("jobsList"),
  refreshBtn: document.getElementById("refreshBtn"),
  jobModal: document.getElementById("jobModal"),
  closeModalBtn: document.getElementById("closeModalBtn"),
  modalJobTitle: document.getElementById("modalJobTitle"),
  modalJobMeta: document.getElementById("modalJobMeta"),
  itemSearchInput: document.getElementById("itemSearchInput"),
  exportCsvLink: document.getElementById("exportCsvLink"),
  exportJsonLink: document.getElementById("exportJsonLink"),
  exportXlsxLink: document.getElementById("exportXlsxLink"),
  modalTypeFilters: document.getElementById("modalTypeFilters"),
  modalDataAlert: document.getElementById("modalDataAlert"),
  modalItemsTableWrap: document.getElementById("modalItemsTableWrap"),
  itemsPageInfo: document.getElementById("itemsPageInfo"),
  prevItemsPageBtn: document.getElementById("prevItemsPageBtn"),
  nextItemsPageBtn: document.getElementById("nextItemsPageBtn"),
  modalLogsList: document.getElementById("modalLogsList"),
  modalConfigPre: document.getElementById("modalConfigPre"),
  copyConfigBtn: document.getElementById("copyConfigBtn"),
};

function escapeHtml(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showAlert(message, type = "error") {
  els.formAlert.textContent = message;
  els.formAlert.className = `alert alert-${type}`;
}

function hideAlert() {
  els.formAlert.className = "alert hidden";
  els.formAlert.textContent = "";
}

function showModalDataAlert(message, type = "success") {
  if (!els.modalDataAlert) return;
  els.modalDataAlert.textContent = message;
  els.modalDataAlert.className = `alert alert-${type}`;
}

function hideModalDataAlert() {
  if (!els.modalDataAlert) return;
  els.modalDataAlert.className = "alert hidden";
  els.modalDataAlert.textContent = "";
}

function parseSafeHttpUrl(raw) {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  if (!/^https?:\/\//i.test(trimmed)) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    return parsed;
  } catch {
    return null;
  }
}

function isEmbeddedJsonPseudoUrl(raw, parsedUrl = null) {
  if (typeof raw !== "string") return false;
  const trimmed = raw.trim();
  if (EMBEDDED_JSON_FRAGMENT_RE.test(trimmed)) return true;
  const parsed = parsedUrl || parseSafeHttpUrl(trimmed);
  if (parsed && parsed.hash && EMBEDDED_JSON_FRAGMENT_RE.test(parsed.hash)) {
    return true;
  }
  return false;
}

function isImageUrl(parsedUrl, rowItem = null) {
  if (rowItem && rowItem.type === "image") return true;
  if (!parsedUrl) return false;
  return IMAGE_EXT_RE.test(parsedUrl.pathname || "");
}

function truncateUrlDisplay(url, maxLen = 84) {
  if (url.length <= maxLen) return url;
  return `${url.slice(0, maxLen - 1)}…`;
}

function extractRowTitle(item) {
  if (!item || typeof item !== "object") return "";
  for (const key of ["title", "name", "product_name", "heading"]) {
    const v = item[key];
    if (typeof v === "string" && v.trim()) {
      return v.trim();
    }
  }
  return "";
}

function renderTypeBadge(typeVal) {
  const key = String(typeVal ?? "").trim();
  if (!key) return "";
  const meta = TYPE_META[key];
  const label = meta ? meta.label : key;
  const cls = meta ? meta.badgeClass : "type-badge-other";
  return `<span class="badge type-badge ${cls}">${escapeHtml(label)}</span>`;
}

function renderPseudoUrl(raw) {
  return `<span class="cell-pseudo-wrap"><span class="cell-pseudo-url mono" title="${escapeHtml(raw)}">${escapeHtml(truncateUrlDisplay(raw))}</span><span class="badge-mini">JSON nhúng</span></span>`;
}

function renderUrlWidget(parsedUrl, item) {
  const safeHref = parsedUrl.href;
  if (isEmbeddedJsonPseudoUrl(safeHref, parsedUrl)) {
    return renderPseudoUrl(safeHref);
  }

  if (isImageUrl(parsedUrl, item)) {
    return `
      <div class="cell-url-block cell-image-block">
        <div class="cell-url-row">
          <a class="cell-thumb-link" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener noreferrer" title="Mở ảnh">
            <img class="cell-thumb" src="${escapeHtml(safeHref)}" alt="" loading="lazy" referrerpolicy="no-referrer" />
          </a>
          <a class="cell-link mono" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(safeHref)}">${escapeHtml(truncateUrlDisplay(safeHref, 68))}</a>
        </div>
        <div class="cell-link-actions">
          <a class="btn-inline btn-open-image" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener noreferrer">Mở ảnh ↗</a>
        </div>
      </div>
    `;
  }

  const rowTitle = extractRowTitle(item);
  const followed = state.followedUrls.get(safeHref);
  const followBtn = followed
    ? `<button type="button" class="btn-inline btn-follow-link is-done" data-url="${escapeHtml(safeHref)}" data-title="${escapeHtml(rowTitle)}" data-created-job-id="${escapeHtml(followed.jobId)}" title="Xem chi tiết job vừa tạo">Đã tạo job ✓</button>`
    : `<button type="button" class="btn-inline btn-follow-link" data-url="${escapeHtml(safeHref)}" data-title="${escapeHtml(rowTitle)}" title="Tạo job cào tiếp URL này">Cào tiếp</button>`;

  return `
    <div class="cell-url-block">
      <a class="cell-link mono" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(safeHref)}">${escapeHtml(truncateUrlDisplay(safeHref))}</a>
      <div class="cell-link-actions">
        ${followBtn}
        <button type="button" class="btn-inline btn-load-url" data-url="${escapeHtml(safeHref)}" data-title="${escapeHtml(rowTitle)}" title="Nạp URL vào form và xem trước">Nạp URL</button>
      </div>
    </div>
  `;
}

function renderSingleValue(val, item) {
  if (typeof val !== "string") {
    if (val && typeof val === "object") {
      return { html: escapeHtml(JSON.stringify(val)), hasUrl: false };
    }
    return { html: escapeHtml(val ?? ""), hasUrl: false };
  }

  const trimmed = val.trim();
  if (!trimmed) {
    return { html: "", hasUrl: false };
  }

  if (isEmbeddedJsonPseudoUrl(trimmed)) {
    return { html: renderPseudoUrl(trimmed), hasUrl: false };
  }

  if (/^https?:\/\/\S+$/i.test(trimmed)) {
    const parsed = parseSafeHttpUrl(trimmed);
    if (parsed) {
      return { html: renderUrlWidget(parsed, item), hasUrl: true };
    }
  }

  EMBEDDED_URL_RE.lastIndex = 0;
  let match = EMBEDDED_URL_RE.exec(val);
  if (!match) {
    return { html: escapeHtml(val), hasUrl: false };
  }

  const parts = [];
  let lastIndex = 0;
  let hasValidUrl = false;

  while (match) {
    const matchStart = match.index;
    const rawMatch = match[0];
    const cleanedUrl = rawMatch.replace(/[.,;:!?)\]}]+$/, "");
    const trailing = rawMatch.slice(cleanedUrl.length);

    if (matchStart > lastIndex) {
      const before = val.slice(lastIndex, matchStart);
      if (before.trim()) {
        parts.push(`<span class="cell-text-segment">${escapeHtml(before)}</span>`);
      }
    }

    const parsed = parseSafeHttpUrl(cleanedUrl);
    if (parsed) {
      hasValidUrl = true;
      parts.push(renderUrlWidget(parsed, item));
      if (trailing) {
        parts.push(`<span class="cell-text-segment">${escapeHtml(trailing)}</span>`);
      }
    } else {
      parts.push(`<span class="cell-text-segment">${escapeHtml(rawMatch)}</span>`);
    }

    lastIndex = matchStart + rawMatch.length;
    match = EMBEDDED_URL_RE.exec(val);
  }

  if (lastIndex < val.length) {
    const after = val.slice(lastIndex);
    if (after.trim()) {
      parts.push(`<span class="cell-text-segment">${escapeHtml(after)}</span>`);
    }
  }

  return {
    html: `<div class="cell-url-list">${parts.join("")}</div>`,
    hasUrl: hasValidUrl,
  };
}

function renderCell(colName, val, item) {
  if (colName === "type" && typeof val === "string" && val.trim()) {
    return { html: renderTypeBadge(val), hasUrl: false };
  }

  if (Array.isArray(val)) {
    if (val.length === 0) return { html: "", hasUrl: false };
    const rendered = val.map((entry) => renderSingleValue(entry, item));
    const hasRichEntry = rendered.some(
      (r, idx) => r.hasUrl || (typeof val[idx] === "string" && isEmbeddedJsonPseudoUrl(val[idx])),
    );
    if (hasRichEntry) {
      const listHtml = rendered
        .map((r) => `<div class="cell-url-item">${r.html}</div>`)
        .join("");
      return { html: `<div class="cell-url-list">${listHtml}</div>`, hasUrl: true };
    }
    if (/^(genres?|tags?|the_loai|categories)$/i.test(colName)) {
      const pills = val
        .filter((x) => x !== null && x !== undefined && String(x).trim() !== "")
        .map((x) => `<span class="genre-tag-pill">${escapeHtml(String(x).trim())}</span>`)
        .join("");
      return { html: `<div class="genre-tag-list">${pills}</div>`, hasUrl: false };
    }
    return { html: escapeHtml(val.join(", ")), hasUrl: false };
  }

  return renderSingleValue(val, item);
}

function computeTypeCounts(items) {
  const counts = { "": items.length };
  for (const f of TYPE_FILTERS) {
    if (f.key) counts[f.key] = 0;
  }
  for (const item of items) {
    if (item && typeof item.type === "string" && item.type) {
      counts[item.type] = (counts[item.type] || 0) + 1;
    }
  }
  return counts;
}

function renderTypeFilterPills(container, activeType, countsMap, onSelect) {
  if (!container) return;
  container.classList.remove("hidden");
  container.innerHTML = TYPE_FILTERS.map((f) => {
    const isActive = activeType === f.key;
    const countHtml =
      countsMap && typeof countsMap[f.key] === "number"
        ? `<span class="filter-pill-count">${countsMap[f.key]}</span>`
        : "";
    return `<button type="button" class="filter-pill${isActive ? " active" : ""}" data-type-filter="${escapeHtml(f.key)}" aria-pressed="${isActive ? "true" : "false"}">${escapeHtml(f.label)}${countHtml}</button>`;
  }).join("");

  for (const pill of container.querySelectorAll(".filter-pill")) {
    pill.addEventListener("click", () => {
      onSelect(pill.dataset.typeFilter || "");
    });
  }
}

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      if (data.detail) {
        msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore JSON parse error
    }
    throw new Error(msg);
  }
  return resp.json();
}

function renderFieldsEmptyHint() {
  const hasRules = els.fieldsTbody.querySelectorAll("tr.field-rule-row").length > 0;
  const existingHint = els.fieldsTbody.querySelector("tr.fields-empty-row");
  if (!hasRules && !existingHint) {
    const tr = document.createElement("tr");
    tr.className = "fields-empty-row";
    tr.innerHTML =
      '<td colspan="6" class="fields-empty-cell">Đang ở <strong>chế độ mặc định</strong>: hệ thống sẽ tự động lấy link ảnh, link sản phẩm và API/JSON liên quan. Bấm <strong>+ Thêm trường</strong> nếu bạn muốn trích xuất theo CSS selector riêng.</td>';
    els.fieldsTbody.appendChild(tr);
  } else if (hasRules && existingHint) {
    existingHint.remove();
  }
}

function addFieldRow(rule = {}) {
  const existingHint = els.fieldsTbody.querySelector("tr.fields-empty-row");
  if (existingHint) existingHint.remove();

  const tr = document.createElement("tr");
  tr.className = "field-rule-row";
  tr.innerHTML = `
    <td><input type="text" class="f-name" placeholder="title" value="${escapeHtml(rule.name || "")}" required /></td>
    <td><input type="text" class="f-selector mono" placeholder="h2 a" value="${escapeHtml(rule.selector || "")}" /></td>
    <td><input type="text" class="f-attr mono" list="attrSuggestions" placeholder="text / href / src / html" value="${escapeHtml(rule.attr || "")}" /></td>
    <td style="text-align:center"><input type="checkbox" class="f-multiple" ${rule.multiple ? "checked" : ""} /></td>
    <td><input type="text" class="f-regex mono" placeholder="(\\d+)" value="${escapeHtml(rule.regex || "")}" /></td>
    <td><button type="button" class="btn btn-ghost btn-sm remove-field-btn" title="Xóa trường">✕</button></td>
  `;
  tr.querySelector(".remove-field-btn").addEventListener("click", () => {
    tr.remove();
    renderFieldsEmptyHint();
  });
  els.fieldsTbody.appendChild(tr);
  return tr;
}

function collectConfig() {
  const fields = [];
  for (const row of els.fieldsTbody.querySelectorAll("tr.field-rule-row")) {
    const name = row.querySelector(".f-name").value.trim();
    const selector = row.querySelector(".f-selector").value.trim();
    const attr = row.querySelector(".f-attr").value.trim() || null;
    const multiple = row.querySelector(".f-multiple").checked;
    const regex = row.querySelector(".f-regex").value.trim() || null;
    if (name) {
      fields.push({ name, selector, attr, multiple, regex });
    }
  }

  let headers = {};
  const rawHeaders = els.customHeaders.value.trim();
  if (rawHeaders) {
    try {
      headers = JSON.parse(rawHeaders);
      if (typeof headers !== "object" || Array.isArray(headers) || headers === null) {
        throw new Error("Headers phải là JSON object.");
      }
    } catch (err) {
      throw new Error(`Custom Headers JSON không hợp lệ: ${err.message}`);
    }
  }

  return {
    url: els.targetUrl.value.trim(),
    mode: els.scrapeMode.value,
    item_selector: els.itemSelector.value.trim() || null,
    fields,
    pagination: {
      next_selector: els.nextSelector.value.trim() || null,
      max_pages: Number(els.maxPages.value) || 1,
      delay_ms: Number(els.delayMs.value) || 0,
    },
    dynamic: {
      wait_for_selector: els.waitForSelector.value.trim() || null,
      wait_until: els.waitUntil.value,
      extra_wait_ms: Number(els.extraWaitMs.value) || 0,
      scroll_to_bottom: els.scrollToBottom.checked,
      scroll_steps: Number(els.scrollSteps.value) || 3,
    },
    headers,
    respect_robots: els.respectRobots.checked,
  };
}

function applyConfigToForm(name, config) {
  if (name) els.jobName.value = name;
  els.targetUrl.value = config.url || "";
  els.scrapeMode.value = config.mode || "auto";
  els.itemSelector.value = config.item_selector || "";
  els.respectRobots.checked = config.respect_robots !== false;

  els.fieldsTbody.innerHTML = "";
  for (const f of config.fields || []) {
    addFieldRow(f);
  }
  renderFieldsEmptyHint();

  const pag = config.pagination || {};
  els.nextSelector.value = pag.next_selector || "";
  els.maxPages.value = pag.max_pages ?? 1;
  els.delayMs.value = pag.delay_ms ?? 500;

  const dyn = config.dynamic || {};
  els.waitForSelector.value = dyn.wait_for_selector || "";
  els.waitUntil.value = dyn.wait_until || "networkidle";
  els.extraWaitMs.value = dyn.extra_wait_ms ?? 500;
  els.scrollToBottom.checked = Boolean(dyn.scroll_to_bottom);
  els.scrollSteps.value = dyn.scroll_steps ?? 3;

  els.customHeaders.value =
    config.headers && Object.keys(config.headers).length > 0
      ? JSON.stringify(config.headers, null, 2)
      : "";
}

function renderDataTable(container, items, emptyMessage = "Không có dữ liệu.") {
  if (!items || items.length === 0) {
    container.innerHTML = `<p class="empty-state">${escapeHtml(emptyMessage)}</p>`;
    return;
  }
  const cols = [];
  const seen = new Set();
  for (const item of items) {
    for (const key of Object.keys(item)) {
      if (!seen.has(key)) {
        seen.add(key);
        cols.push(key);
      }
    }
  }

  const thead = `<tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr>`;
  const rows = items
    .map((item) => {
      const tds = cols
        .map((c) => {
          const { html, hasUrl } = renderCell(c, item[c], item);
          const cls = hasUrl ? ' class="cell-has-url"' : "";
          return `<td${cls}>${html}</td>`;
        })
        .join("");
      return `<tr>${tds}</tr>`;
    })
    .join("");

  container.innerHTML = `<table class="data-table"><thead>${thead}</thead><tbody>${rows}</tbody></table>`;
}

function renderPreviewTable() {
  const allItems = state.previewItems || [];
  const hasType = allItems.some((item) => item && typeof item.type === "string" && item.type);

  if (hasType) {
    const counts = computeTypeCounts(allItems);
    renderTypeFilterPills(els.previewTypeFilters, state.previewTypeFilter, counts, (typeKey) => {
      state.previewTypeFilter = typeKey;
      renderPreviewTable();
    });
  } else {
    els.previewTypeFilters.classList.add("hidden");
    els.previewTypeFilters.innerHTML = "";
  }

  const filtered = state.previewTypeFilter
    ? allItems.filter((item) => item && item.type === state.previewTypeFilter)
    : allItems;

  const emptyMsg = state.previewTypeFilter
    ? "Không có bản ghi nào thuộc loại đang lọc."
    : "Không có dữ liệu.";
  renderDataTable(els.previewTableWrap, filtered, emptyMsg);
}

async function handleFollowLinkClick(btn, isModal) {
  const existingJobId = btn.dataset.createdJobId;
  if (existingJobId) {
    await openJobModal(existingJobId);
    return;
  }

  const rawUrl = btn.dataset.url || "";
  const parsed = parseSafeHttpUrl(rawUrl);
  if (!parsed) return;

  const url = parsed.href;
  const title = btn.dataset.title || "";
  const parentJobId = isModal ? state.modalJobId : null;
  const mode = isModal
    ? state.modalJob?.config?.mode || els.scrapeMode.value || "auto"
    : els.scrapeMode.value || "auto";
  const respectRobots = isModal
    ? (state.modalJob?.config?.respect_robots ?? els.respectRobots.checked)
    : els.respectRobots.checked;

  btn.disabled = true;
  btn.classList.add("is-loading");
  btn.textContent = "Đang tạo...";
  if (isModal) hideModalDataAlert();

  try {
    const created = await apiFetch("/api/jobs/follow", {
      method: "POST",
      body: JSON.stringify({
        url,
        title,
        parent_job_id: parentJobId,
        mode,
        respect_robots: respectRobots,
        inherit_fields: false,
      }),
    });

    state.followedUrls.set(url, { jobId: created.id, jobName: created.name });

    btn.disabled = false;
    btn.classList.remove("is-loading");
    btn.classList.add("is-done");
    btn.dataset.createdJobId = created.id;
    btn.title = `Xem chi tiết job "${created.name}"`;
    btn.textContent = "Đã tạo job ✓";

    if (isModal) {
      showModalDataAlert(
        `Đã tạo job "${created.name}". Nhấn "Đã tạo job ✓" để mở chi tiết.`,
        "success",
      );
    } else {
      showAlert(`Đã tạo job cào tiếp "${created.name}".`, "success");
    }

    await Promise.all([loadStats(), loadJobs()]);
  } catch (err) {
    btn.disabled = false;
    btn.classList.remove("is-loading");
    btn.textContent = "Cào tiếp";
    if (isModal) {
      showModalDataAlert(`Không thể tạo job cào tiếp: ${err.message}`, "error");
    } else {
      showAlert(`Không thể tạo job cào tiếp: ${err.message}`, "error");
    }
  }
}

async function handleLoadUrlClick(btn) {
  const rawUrl = btn.dataset.url || "";
  const parsed = parseSafeHttpUrl(rawUrl);
  if (!parsed) return;

  closeJobModal();
  els.targetUrl.value = parsed.href;
  els.jobName.value = "";
  els.itemSelector.value = "";
  els.fieldsTbody.innerHTML = "";
  renderFieldsEmptyHint();
  els.templateSelect.value = "";
  els.deleteTemplateBtn.disabled = true;

  window.scrollTo({ top: 0, behavior: "smooth" });
  els.targetUrl.focus({ preventScroll: true });
  await runPreview();
}

function attachTableActions(container, isModal) {
  container.addEventListener("click", (e) => {
    const followBtn = e.target.closest(".btn-follow-link");
    if (followBtn) {
      handleFollowLinkClick(followBtn, isModal);
      return;
    }
    const loadBtn = e.target.closest(".btn-load-url");
    if (loadBtn) {
      handleLoadUrlClick(loadBtn);
    }
  });

  container.addEventListener(
    "error",
    (e) => {
      const target = e.target;
      if (target && target.tagName === "IMG" && target.classList.contains("cell-thumb")) {
        const thumbLink = target.closest(".cell-thumb-link");
        if (thumbLink) thumbLink.classList.add("hidden");
      }
    },
    true,
  );
}

function statusBadge(status) {
  const labels = {
    pending: "Đang chờ",
    running: "Đang chạy",
    completed: "Hoàn thành",
    failed: "Lỗi",
    cancelled: "Đã hủy",
  };
  const dot = status === "running" ? '<span class="pulse-dot"></span>' : "";
  return `<span class="badge badge-${escapeHtml(status)}">${dot}${labels[status] || status}</span>`;
}

async function loadStats() {
  const stats = await apiFetch("/api/stats");
  els.kpiTotalJobs.textContent = stats.total_jobs;
  els.kpiRunningJobs.textContent = stats.running_jobs;
  els.kpiCompletedJobs.textContent = stats.completed_jobs;
  els.kpiTotalItems.textContent = stats.total_items;
}

async function loadTemplates() {
  state.templates = await apiFetch("/api/templates");
  const current = els.templateSelect.value;
  els.templateSelect.innerHTML = '<option value="">-- Chọn Template mẫu --</option>';
  for (const tpl of state.templates) {
    const opt = document.createElement("option");
    opt.value = tpl.id;
    opt.textContent = tpl.name;
    els.templateSelect.appendChild(opt);
  }
  if (state.templates.some((t) => t.id === current)) {
    els.templateSelect.value = current;
  }
  els.deleteTemplateBtn.disabled = !els.templateSelect.value;
}

async function loadJobs() {
  const status = els.statusFilter.value;
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  state.jobs = await apiFetch(`/api/jobs${query}`);
  renderJobs();

  const hasActive = state.jobs.some((j) => j.status === "pending" || j.status === "running");
  if (hasActive && !state.pollTimer) {
    state.pollTimer = setInterval(refreshAll, 2000);
  } else if (!hasActive && state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function renderJobs() {
  if (state.jobs.length === 0) {
    els.jobsList.innerHTML = '<p class="empty-state">Chưa có job nào.</p>';
    return;
  }

  els.jobsList.innerHTML = state.jobs
    .map((job) => {
      const isActive = job.status === "pending" || job.status === "running";
      return `
        <article class="job-item" data-job-id="${escapeHtml(job.id)}">
          <div class="job-top">
            <div>
              <div class="job-title">${escapeHtml(job.name)}</div>
              <div class="job-url mono">${escapeHtml(job.url)}</div>
            </div>
            ${statusBadge(job.status)}
          </div>
          <div class="job-meta">
            <span>Mode: <strong>${escapeHtml(job.mode)}</strong></span>
            <span>Bản ghi: <strong>${job.items_count}</strong></span>
            <span>Trang: <strong>${job.pages_crawled}</strong></span>
            <span>${new Date(job.created_at).toLocaleString("vi-VN")}</span>
          </div>
          ${job.error_message ? `<div class="alert alert-error">${escapeHtml(job.error_message)}</div>` : ""}
          <div class="job-actions">
            <button class="btn btn-secondary btn-sm btn-view-job" type="button">Chi tiết &amp; Dữ liệu</button>
            <a class="btn btn-secondary btn-sm" href="/api/jobs/${encodeURIComponent(job.id)}/export?format=csv">CSV</a>
            <a class="btn btn-secondary btn-sm" href="/api/jobs/${encodeURIComponent(job.id)}/export?format=xlsx">Excel</a>
            <button class="btn btn-ghost btn-sm btn-rerun-job" type="button">Chạy lại</button>
            ${isActive ? '<button class="btn btn-danger btn-sm btn-cancel-job" type="button">Hủy</button>' : ""}
            <button class="btn btn-ghost btn-sm btn-delete-job" type="button">Xóa</button>
          </div>
        </article>
      `;
    })
    .join("");

  for (const card of els.jobsList.querySelectorAll(".job-item")) {
    const jobId = card.dataset.jobId;
    card.querySelector(".btn-view-job").addEventListener("click", () => openJobModal(jobId));
    card.querySelector(".btn-rerun-job").addEventListener("click", async () => {
      await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/rerun`, { method: "POST" });
      await refreshAll();
    });
    const cancelBtn = card.querySelector(".btn-cancel-job");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", async () => {
        await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" });
        await refreshAll();
      });
    }
    card.querySelector(".btn-delete-job").addEventListener("click", async () => {
      await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" });
      await refreshAll();
    });
  }
}

function closeJobModal() {
  els.jobModal.classList.add("hidden");
  state.modalJobId = null;
  state.modalJob = null;
  hideModalDataAlert();
}

async function openJobModal(jobId) {
  state.modalJobId = jobId;
  state.itemsOffset = 0;
  state.itemsSearch = "";
  state.itemsTypeFilter = "";
  state.modalHasTypeColumn = false;
  els.itemSearchInput.value = "";
  els.modalTypeFilters.classList.add("hidden");
  els.modalTypeFilters.innerHTML = "";
  hideModalDataAlert();
  els.jobModal.classList.remove("hidden");
  await loadModalJobDetail();
  await loadModalItems();
}

async function loadModalJobDetail() {
  if (!state.modalJobId) return;
  const job = await apiFetch(`/api/jobs/${encodeURIComponent(state.modalJobId)}`);
  state.modalJob = job;
  els.modalJobTitle.textContent = job.name;
  els.modalJobMeta.textContent = `${job.url} • Trạng thái: ${job.status} • ${job.items_count} bản ghi`;

  els.exportCsvLink.href = `/api/jobs/${encodeURIComponent(job.id)}/export?format=csv`;
  els.exportJsonLink.href = `/api/jobs/${encodeURIComponent(job.id)}/export?format=json`;
  els.exportXlsxLink.href = `/api/jobs/${encodeURIComponent(job.id)}/export?format=xlsx`;

  els.modalLogsList.innerHTML =
    job.logs.length > 0
      ? job.logs
          .map(
            (l) =>
              `<div class="log-${escapeHtml(l.level)}">[${new Date(l.timestamp).toLocaleTimeString("vi-VN")}] [${escapeHtml(l.level)}] ${escapeHtml(l.message)}</div>`,
          )
          .join("")
      : "<div>Chưa có log.</div>";

  els.modalConfigPre.textContent = JSON.stringify(job.config, null, 2);
}

async function fetchAllModalItemsForFilter() {
  const batchSize = 500;
  const maxItems = 2000;
  let offset = 0;
  let collected = [];
  let total = 0;

  do {
    const params = new URLSearchParams({
      offset: String(offset),
      limit: String(batchSize),
      search: state.itemsSearch,
    });
    const res = await apiFetch(
      `/api/jobs/${encodeURIComponent(state.modalJobId)}/items?${params}`,
    );
    total = res.total;
    collected = collected.concat(res.items || []);
    offset += batchSize;
  } while (offset < total && collected.length < maxItems);

  return collected;
}

async function loadModalItems() {
  if (!state.modalJobId) return;

  let pageItems = [];
  let total = 0;
  let countsMap = null;

  if (state.itemsTypeFilter) {
    const allItems = await fetchAllModalItemsForFilter();
    if (allItems.some((it) => it && typeof it.type === "string" && it.type)) {
      state.modalHasTypeColumn = true;
    }
    countsMap = computeTypeCounts(allItems);
    const filtered = allItems.filter((it) => it && it.type === state.itemsTypeFilter);
    total = filtered.length;
    pageItems = filtered.slice(state.itemsOffset, state.itemsOffset + state.itemsLimit);
  } else {
    const params = new URLSearchParams({
      offset: String(state.itemsOffset),
      limit: String(state.itemsLimit),
      search: state.itemsSearch,
    });
    const res = await apiFetch(
      `/api/jobs/${encodeURIComponent(state.modalJobId)}/items?${params}`,
    );
    total = res.total;
    pageItems = res.items || [];
    if (pageItems.some((it) => it && typeof it.type === "string" && it.type)) {
      state.modalHasTypeColumn = true;
    }
    if (state.modalHasTypeColumn && state.itemsOffset === 0 && total <= state.itemsLimit) {
      countsMap = computeTypeCounts(pageItems);
    }
  }

  if (state.modalHasTypeColumn) {
    renderTypeFilterPills(els.modalTypeFilters, state.itemsTypeFilter, countsMap, (typeKey) => {
      state.itemsTypeFilter = typeKey;
      state.itemsOffset = 0;
      loadModalItems();
    });
  } else {
    els.modalTypeFilters.classList.add("hidden");
    els.modalTypeFilters.innerHTML = "";
  }

  state.itemsTotal = total;
  const emptyMsg = state.itemsTypeFilter
    ? "Không có bản ghi nào thuộc loại đang lọc."
    : "Không có dữ liệu.";
  renderDataTable(els.modalItemsTableWrap, pageItems, emptyMsg);

  const start = total === 0 ? 0 : state.itemsOffset + 1;
  const end = Math.min(state.itemsOffset + state.itemsLimit, total);
  els.itemsPageInfo.textContent = `Hiển thị ${start}–${end} / ${total} bản ghi`;
  els.prevItemsPageBtn.disabled = state.itemsOffset === 0;
  els.nextItemsPageBtn.disabled = state.itemsOffset + state.itemsLimit >= total;
}

async function runPreview() {
  hideAlert();
  els.previewBtn.disabled = true;
  els.previewBtn.textContent = "Đang tải...";
  try {
    const config = collectConfig();
    const res = await apiFetch("/api/preview", {
      method: "POST",
      body: JSON.stringify({ config, limit: 40 }),
    });
    els.previewPanel.classList.remove("hidden");
    els.previewMeta.textContent = ` • Tìm thấy ${res.total_found} bản ghi (hiển thị ${res.items.length}) • Mode: ${res.mode_used} • ${res.elapsed_ms}ms`;
    els.previewNextUrl.textContent = res.next_page_url
      ? `Trang kế tiếp phát hiện: ${res.next_page_url}`
      : "Không phát hiện link trang kế tiếp.";
    state.previewItems = res.items || [];
    state.previewTypeFilter = "";
    state.previewHtml = res.html || "";
    state.previewHtmlTruncated = Boolean(res.html_truncated);
    initPreviewHtmlTools();
    renderPreviewTable();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    els.previewBtn.disabled = false;
    els.previewBtn.textContent = "Xem trước (Test 1 trang)";
  }
}

async function refreshAll() {
  await Promise.all([loadStats(), loadJobs()]);
  if (state.modalJobId && !els.jobModal.classList.contains("hidden")) {
    await loadModalJobDetail();
    await loadModalItems();
  }
}

// ---------------------------------------------------------------------------
// Preview Tabs, Interactive HTML Inspector & Raw HTML Viewer
// ---------------------------------------------------------------------------

const DEFAULT_ATTR_OPTIONS = [
  ["text", "Nội dung chữ hiển thị"],
  ["href", "Đường dẫn link (thẻ a)"],
  ["src", "Link ảnh / media"],
  ["data-original", "Link ảnh Lazy-load (data-original)"],
  ["data-src", "Link ảnh Lazy-load (data-src)"],
  ["data-lazy-src", "Link ảnh Lazy-load (data-lazy-src)"],
  ["alt", "Mô tả ảnh (alt)"],
  ["title", "Tiêu đề đầy đủ (title)"],
  ["html", "Mã HTML bên trong"],
  ["class", "Danh sách class CSS"],
  ["data-id", "Mã định danh (data-id)"],
  ["data-url", "Đường dẫn ẩn (data-url)"],
];

const IGNORED_INSPECTOR_ATTRS = new Set(["style", "onload", "onerror", "onclick"]);

function cssEscapeIdent(ident) {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") {
    return CSS.escape(ident);
  }
  return String(ident).replace(/([^a-zA-Z0-9_-])/g, "\\$1");
}

function buildSimpleTagSelector(el) {
  const tag = el.tagName.toLowerCase();
  const classes = Array.from(el.classList || [])
    .filter((c) => c && c.length <= 36 && !/^\d/.test(c))
    .slice(0, 2);
  if (classes.length > 0) {
    return `${tag}.${classes.map(cssEscapeIdent).join(".")}`;
  }
  if (el.id && el.id.length <= 36) {
    return `${tag}#${cssEscapeIdent(el.id)}`;
  }
  return tag;
}

function computeRelativeSelector(el, rootEl) {
  if (!rootEl || el === rootEl) return "";
  const simple = buildSimpleTagSelector(el);
  try {
    if (rootEl.querySelectorAll(simple).length === 1) {
      return simple;
    }
  } catch {
    // ignore selector check failure
  }

  const parts = [];
  let curr = el;
  let depth = 0;
  while (curr && curr !== rootEl && curr.nodeType === 1 && depth < 4) {
    const step = buildSimpleTagSelector(curr);
    parts.unshift(step);
    const candidate = parts.join(" ");
    try {
      if (rootEl.querySelectorAll(candidate).length === 1) {
        return candidate;
      }
    } catch {
      // ignore
    }
    curr = curr.parentElement;
    depth += 1;
  }
  return parts.join(" ") || simple;
}

function formatOpeningTag(el) {
  const tag = el.tagName.toLowerCase();
  const attrs = Array.from(el.attributes || [])
    .slice(0, 8)
    .map((a) => {
      const v = a.value.length > 90 ? `${a.value.slice(0, 89)}…` : a.value;
      return `${a.name}="${v}"`;
    })
    .join(" ");
  return attrs ? `<${tag} ${attrs}>` : `<${tag}>`;
}

function suggestFieldName(selector, attr) {
  const cleanAttr = (attr || "text").toLowerCase();
  let base = "field";
  if (cleanAttr === "href" || cleanAttr === "data-href" || cleanAttr === "data-url") {
    base = "url";
  } else if (
    cleanAttr === "src" ||
    cleanAttr === "data-original" ||
    cleanAttr === "data-src" ||
    cleanAttr === "data-lazy-src" ||
    selector.startsWith("img")
  ) {
    base = cleanAttr === "alt" ? "title" : "image";
  } else if (cleanAttr === "title" || cleanAttr === "alt") {
    base = "title";
  } else if (/price|gia/i.test(selector)) {
    base = "price";
  } else if (/^h[1-6]|title|name/i.test(selector)) {
    base = "title";
  } else if (cleanAttr !== "text" && cleanAttr !== "html") {
    base = cleanAttr.replace(/^data-/, "").replace(/[^a-z0-9_]/gi, "_") || "attr";
  } else {
    const token = selector
      .split(/\s+/)
      .pop()
      .replace(/^[^a-zA-Z]+/, "")
      .split(/[.:#\[]/)
      .filter(Boolean)
      .pop();
    base = (token || "text").replace(/[^a-z0-9_]/gi, "_").toLowerCase();
  }

  const existing = new Set(
    Array.from(els.fieldsTbody.querySelectorAll(".f-name")).map((inp) => inp.value.trim()),
  );
  if (!existing.has(base)) return base;
  let idx = 2;
  while (existing.has(`${base}_${idx}`)) idx += 1;
  return `${base}_${idx}`;
}

function showInspectorFeedback(msg, type = "success") {
  if (!els.inspectorFeedback) return;
  els.inspectorFeedback.textContent = msg;
  els.inspectorFeedback.className = `alert alert-${type}`;
}

function hideInspectorFeedback() {
  if (!els.inspectorFeedback) return;
  els.inspectorFeedback.className = "alert hidden";
  els.inspectorFeedback.textContent = "";
}

function collectExtractablePairsForElement(el, selectorForField) {
  const pairs = [];
  const text = (el.textContent || "").replace(/\s+/g, " ").trim();
  if (text) {
    pairs.push({
      selector: selectorForField,
      attr: "text",
      preview: text.slice(0, 140),
    });
  }

  for (const attrObj of Array.from(el.attributes || [])) {
    const name = attrObj.name;
    if (IGNORED_INSPECTOR_ATTRS.has(name.toLowerCase())) continue;
    const val = (attrObj.value || "").trim();
    if (!val) continue;
    pairs.push({
      selector: selectorForField,
      attr: name,
      preview: val.slice(0, 140),
    });
  }
  return pairs;
}

function collectNotableChildPairs(containerEl) {
  const pairs = [];
  const seenKey = new Set();
  const candidates = containerEl.querySelectorAll(
    "a[href], img, h1, h2, h3, h4, [data-original], [data-src], [data-href], [data-url], [class*='price'], [class*='title'], p, span",
  );

  for (const child of candidates) {
    if (pairs.length >= 12) break;
    const relSel = computeRelativeSelector(child, containerEl);
    if (!relSel) continue;

    const tag = child.tagName.toLowerCase();
    const attrPriority =
      tag === "img"
        ? ["data-original", "data-src", "data-lazy-src", "src", "alt"]
        : tag === "a"
          ? ["href", "title", "text"]
          : ["text", "data-href", "data-url", "title"];

    for (const attrName of attrPriority) {
      let val = "";
      if (attrName === "text") {
        // Only take leaf-ish text or headings/links so container text isn't noisy
        if (child.children.length > 2 && !/^h[1-6]$|^a$/i.test(tag)) continue;
        val = (child.textContent || "").replace(/\s+/g, " ").trim();
      } else {
        val = (child.getAttribute(attrName) || "").trim();
      }
      if (!val) continue;

      const key = `${relSel}::${attrName}`;
      if (seenKey.has(key)) continue;
      seenKey.add(key);
      pairs.push({
        selector: relSel,
        attr: attrName,
        preview: val.slice(0, 140),
      });
      if (pairs.length >= 12) break;
    }
  }
  return pairs;
}

function updateAttrDatalistFromDoc(doc) {
  if (!els.attrSuggestions || !doc) return;
  const discovered = new Map(DEFAULT_ATTR_OPTIONS);
  for (const el of doc.querySelectorAll("body *")) {
    for (const a of Array.from(el.attributes || [])) {
      const name = a.name.toLowerCase();
      if (!IGNORED_INSPECTOR_ATTRS.has(name) && !discovered.has(name) && discovered.size < 35) {
        discovered.set(name, `Thuộc tính từ trang (${name})`);
      }
    }
    if (discovered.size >= 35) break;
  }
  els.attrSuggestions.innerHTML = Array.from(discovered.entries())
    .map(([val, desc]) => `<option value="${escapeHtml(val)}">${escapeHtml(desc)}</option>`)
    .join("");
}

function detectSuggestedSelectors(doc) {
  if (!doc || !doc.body) return [];
  const counts = new Map();
  const priorityTags = new Set(["article", "li", "div", "tr", "section", "a", "img", "h1", "h2", "h3"]);

  for (const el of doc.body.querySelectorAll("*")) {
    const tag = el.tagName.toLowerCase();
    if (!priorityTags.has(tag)) continue;
    if (tag === "a" || tag === "img" || /^h[1-3]$/.test(tag)) {
      const sel = buildSimpleTagSelector(el);
      counts.set(sel, (counts.get(sel) || 0) + 1);
      continue;
    }
    if (el.classList && el.classList.length > 0 && el.children.length >= 1) {
      const sel = buildSimpleTagSelector(el);
      if (sel.includes(".")) {
        counts.set(sel, (counts.get(sel) || 0) + 1);
      }
    }
  }

  const ranked = Array.from(counts.entries())
    .filter(([, count]) => count >= 2 && count <= 200)
    .sort((a, b) => {
      const aIsCard = /product|item|card|pod|quote|post|row|book|truyen/i.test(a[0]) ? 1 : 0;
      const bIsCard = /product|item|card|pod|quote|post|row|book|truyen/i.test(b[0]) ? 1 : 0;
      if (aIsCard !== bIsCard) return bIsCard - aIsCard;
      return b[1] - a[1];
    })
    .slice(0, 12);

  return ranked.map(([selector, count]) => ({ selector, count }));
}

function renderInspectorSuggestions() {
  if (!els.inspectorSuggestions) return;
  const chips = detectSuggestedSelectors(state.previewDoc);
  if (chips.length === 0) {
    els.inspectorSuggestions.innerHTML = "";
    return;
  }

  const currentSel = (els.inspectorSelectorInput.value || "").trim();
  els.inspectorSuggestions.innerHTML =
    `<span class="inspector-chips-label">Gợi ý trên trang:</span>` +
    chips
      .map(
        (c) =>
          `<button type="button" class="inspector-chip mono${currentSel === c.selector ? " active" : ""}" data-selector="${escapeHtml(c.selector)}">${escapeHtml(c.selector)} <span class="inspector-chip-count">(${c.count})</span></button>`,
      )
      .join("");

  for (const btn of els.inspectorSuggestions.querySelectorAll(".inspector-chip")) {
    btn.addEventListener("click", () => {
      els.inspectorSelectorInput.value = btn.dataset.selector || "";
      runHtmlInspector();
    });
  }
}

function renderAttrRowsHtml(pairs) {
  if (!pairs || pairs.length === 0) {
    return '<div class="muted">Không có text hoặc thuộc tính nào trên phần tử này.</div>';
  }
  const rows = pairs
    .map(
      (p) => `
      <tr>
        <td class="mono">${escapeHtml(p.selector || "(chính thẻ Item)")}</td>
        <td><span class="inspector-attr-badge mono">${escapeHtml(p.attr)}</span></td>
        <td class="inspector-val-preview">${escapeHtml(p.preview)}</td>
        <td style="text-align:right">
          <button
            type="button"
            class="btn-inline btn-follow-link btn-pick-field"
            data-selector="${escapeHtml(p.selector)}"
            data-attr="${escapeHtml(p.attr)}"
          >+ Chọn trường</button>
        </td>
      </tr>
    `,
    )
    .join("");

  return `
    <div class="table-wrap">
      <table class="inspector-attr-table">
        <thead>
          <tr>
            <th>CSS Selector</th>
            <th>Thuộc tính (attr)</th>
            <th>Giá trị mẫu</th>
            <th></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function runHtmlInspector() {
  if (!state.previewDoc || !state.previewDoc.body) {
    els.inspectorStatus.textContent = "Chưa có dữ liệu HTML. Hãy bấm 'Xem trước (Test 1 trang)' trước.";
    els.inspectorResults.innerHTML = "";
    return;
  }

  const rawSelector = (els.inspectorSelectorInput.value || "").trim();
  renderInspectorSuggestions();
  if (!rawSelector) {
    els.inspectorStatus.textContent = "Chọn một gợi ý ở trên hoặc nhập CSS Selector để xem chi tiết phần tử và thuộc tính.";
    els.inspectorResults.innerHTML = "";
    return;
  }

  let matched = [];
  try {
    matched = Array.from(state.previewDoc.querySelectorAll(rawSelector));
  } catch (err) {
    els.inspectorStatus.textContent = `CSS Selector không hợp lệ: ${err.message}`;
    els.inspectorResults.innerHTML = "";
    return;
  }

  if (matched.length === 0) {
    els.inspectorStatus.textContent = `Không tìm thấy phần tử nào khớp với "${rawSelector}".`;
    els.inspectorResults.innerHTML = "";
    return;
  }

  const currentItemSel = (els.itemSelector.value || "").trim();
  const sampleCount = Math.min(matched.length, 15);
  els.inspectorStatus.textContent = `Tìm thấy ${matched.length} phần tử khớp "${rawSelector}" (hiển thị ${sampleCount} mẫu đầu tiên).`;

  els.inspectorResults.innerHTML = matched
    .slice(0, sampleCount)
    .map((el, idx) => {
      let fieldSelector = rawSelector;
      if (currentItemSel) {
        try {
          const itemContainer = el.closest(currentItemSel);
          if (itemContainer) {
            fieldSelector = computeRelativeSelector(el, itemContainer);
          }
        } catch {
          // ignore invalid itemSelector
        }
      }

      const ownPairs = collectExtractablePairsForElement(el, fieldSelector);
      const childPairs = collectNotableChildPairs(el);

      return `
        <article class="inspector-card">
          <div class="inspector-card-head">
            <div>
              <span class="muted">#${idx + 1}</span>
              <code class="inspector-el-selector mono">${escapeHtml(buildSimpleTagSelector(el))}</code>
            </div>
            <button
              type="button"
              class="btn-inline btn-load-url btn-set-card-item"
              data-item-selector="${escapeHtml(rawSelector)}"
            >Đặt "${escapeHtml(rawSelector)}" làm Khung lặp (Item)</button>
          </div>
          <pre class="inspector-tag-preview mono">${escapeHtml(formatOpeningTag(el))}</pre>
          ${renderAttrRowsHtml(ownPairs)}
          ${
            childPairs.length > 0
              ? `<div class="inspector-subhead">Phần tử con bên trong (nếu dùng "${escapeHtml(rawSelector)}" làm Khung lặp Item):</div>${renderAttrRowsHtml(childPairs.map((cp) => ({ ...cp, isChildOfCard: true, cardSelector: rawSelector })))}`
              : ""
          }
        </article>
      `;
    })
    .join("");

  // Attach child-card metadata on child buttons cleanly
  const cards = els.inspectorResults.querySelectorAll(".inspector-card");
  cards.forEach((card) => {
    const tables = card.querySelectorAll(".inspector-attr-table");
    if (tables.length > 1) {
      for (const btn of tables[1].querySelectorAll(".btn-pick-field")) {
        btn.dataset.cardItemSelector = rawSelector;
      }
    }
  });
}

function prettyFormatHtml(rawHtml, scope = "body") {
  if (!rawHtml) return "";
  let source = rawHtml;
  if (scope === "body" && state.previewDoc && state.previewDoc.body) {
    source = state.previewDoc.body.innerHTML || rawHtml;
  }
  const normalized = source
    .replace(/>\s+</g, ">\n<")
    .replace(/(<\/(?:div|section|article|main|header|footer|nav|aside|ul|ol|li|table|thead|tbody|tr|p|h[1-6])>)/gi, "$1\n");

  const rawLines = normalized.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const voidTags = /^(area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr)\b/i;
  let indent = 0;
  const formatted = [];

  for (const line of rawLines) {
    if (/^<\//.test(line)) {
      indent = Math.max(0, indent - 1);
    }
    formatted.push(`${"  ".repeat(indent)}${line}`);
    const openMatch = line.match(/^<([a-zA-Z0-9-]+)\b[^>]*>$/);
    if (
      openMatch &&
      !voidTags.test(openMatch[1]) &&
      !line.endsWith("/>") &&
      !line.includes(`</${openMatch[1]}`)
    ) {
      indent = Math.min(20, indent + 1);
    }
  }
  return formatted.join("\n");
}

function renderRawHtmlViewer() {
  if (!els.rawHtmlViewer) return;
  if (!state.previewHtml) {
    els.htmlMatchInfo.textContent = "Chưa có HTML.";
    els.rawHtmlViewer.textContent = "";
    return;
  }

  const scope = els.htmlScopeSelect ? els.htmlScopeSelect.value : "body";
  const formatted = prettyFormatHtml(state.previewHtml, scope);
  const lines = formatted.split("\n");
  const query = (els.htmlSearchInput.value || "").trim();
  const onlyMatched = Boolean(els.htmlOnlyMatchedLines && els.htmlOnlyMatchedLines.checked);
  const maxLinesToRender = 2500;

  if (!query) {
    const sliced = lines.slice(0, maxLinesToRender);
    els.rawHtmlViewer.innerHTML = sliced
      .map(
        (line, i) =>
          `<span class="html-line-num">${i + 1}</span>${escapeHtml(line)}`,
      )
      .join("\n");
    const truncNote =
      lines.length > maxLinesToRender
        ? ` (hiển thị ${maxLinesToRender}/${lines.length} dòng — hãy nhập từ khóa để lọc nhanh)`
        : state.previewHtmlTruncated
          ? " (HTML rất lớn, đã cắt bớt ở 1MB)"
          : "";
    els.htmlMatchInfo.textContent = `Tổng ${lines.length} dòng HTML${truncNote}.`;
    return;
  }

  const queryLower = query.toLowerCase();
  const matchedIndices = [];
  lines.forEach((line, idx) => {
    if (line.toLowerCase().includes(queryLower)) {
      matchedIndices.push(idx);
    }
  });

  const visibleSet = new Set();
  if (onlyMatched) {
    for (const idx of matchedIndices) {
      for (let k = Math.max(0, idx - 2); k <= Math.min(lines.length - 1, idx + 2); k += 1) {
        visibleSet.add(k);
      }
    }
  }

  const indicesToRender = onlyMatched
    ? Array.from(visibleSet).sort((a, b) => a - b).slice(0, maxLinesToRender)
    : lines.map((_, i) => i).slice(0, maxLinesToRender);

  const escapedQueryRe = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
  const highlightLine = (line) => {
    let last = 0;
    let out = "";
    let m = escapedQueryRe.exec(line);
    while (m) {
      out += escapeHtml(line.slice(last, m.index));
      out += `<mark class="html-match-mark">${escapeHtml(m[0])}</mark>`;
      last = m.index + m[0].length;
      m = escapedQueryRe.exec(line);
    }
    out += escapeHtml(line.slice(last));
    return out;
  };

  const htmlOut = [];
  let prevIdx = -1;
  for (const idx of indicesToRender) {
    if (onlyMatched && prevIdx !== -1 && idx > prevIdx + 1) {
      htmlOut.push(`<span class="html-line-num">···</span><span class="muted">---</span>`);
    }
    htmlOut.push(`<span class="html-line-num">${idx + 1}</span>${highlightLine(lines[idx])}`);
    prevIdx = idx;
  }

  els.rawHtmlViewer.innerHTML = htmlOut.join("\n");
  els.htmlMatchInfo.textContent = `Tìm thấy ${matchedIndices.length} dòng chứa "${query}" trên tổng ${lines.length} dòng.`;
}

function initPreviewHtmlTools() {
  hideInspectorFeedback();
  if (!state.previewHtml) {
    state.previewDoc = null;
    renderInspectorSuggestions();
    runHtmlInspector();
    renderRawHtmlViewer();
    return;
  }

  const parser = new DOMParser();
  state.previewDoc = parser.parseFromString(state.previewHtml, "text/html");
  updateAttrDatalistFromDoc(state.previewDoc);

  const suggested = detectSuggestedSelectors(state.previewDoc);
  const currentFormItem = (els.itemSelector.value || "").trim();
  if (currentFormItem) {
    els.inspectorSelectorInput.value = currentFormItem;
  } else if (!els.inspectorSelectorInput.value.trim() && suggested.length > 0) {
    els.inspectorSelectorInput.value = suggested[0].selector;
  }

  renderInspectorSuggestions();
  runHtmlInspector();
  renderRawHtmlViewer();
}

for (const btn of document.querySelectorAll(".preview-tab-btn")) {
  btn.addEventListener("click", () => {
    for (const b of document.querySelectorAll(".preview-tab-btn")) b.classList.remove("active");
    for (const p of document.querySelectorAll(".preview-tab-pane")) p.classList.remove("active");
    btn.classList.add("active");
    const targetPane = document.getElementById(`preview-pane-${btn.dataset.previewTab}`);
    if (targetPane) targetPane.classList.add("active");
  });
}

if (els.inspectorRunBtn) {
  els.inspectorRunBtn.addEventListener("click", runHtmlInspector);
}

if (els.inspectorSelectorInput) {
  els.inspectorSelectorInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runHtmlInspector();
    }
  });
}

if (els.inspectorSetItemBtn) {
  els.inspectorSetItemBtn.addEventListener("click", () => {
    const sel = (els.inspectorSelectorInput.value || "").trim();
    if (!sel) return;
    els.itemSelector.value = sel;
    showInspectorFeedback(`Đã đặt "${sel}" làm CSS Selector Item (Khung lặp).`, "success");
    runHtmlInspector();
  });
}

if (els.inspectorResults) {
  els.inspectorResults.addEventListener("click", (e) => {
    const setCardBtn = e.target.closest(".btn-set-card-item");
    if (setCardBtn) {
      const itemSel = setCardBtn.dataset.itemSelector || "";
      if (itemSel) {
        els.itemSelector.value = itemSel;
        showInspectorFeedback(`Đã đặt "${itemSel}" làm CSS Selector Item (Khung lặp).`, "success");
        runHtmlInspector();
      }
      return;
    }

    const pickBtn = e.target.closest(".btn-pick-field");
    if (pickBtn) {
      const sel = pickBtn.dataset.selector || "";
      const attr = pickBtn.dataset.attr || "text";
      const cardItemSel = pickBtn.dataset.cardItemSelector || "";
      if (cardItemSel && !els.itemSelector.value.trim()) {
        els.itemSelector.value = cardItemSel;
      }
      const fieldName = suggestFieldName(sel, attr);
      const addedRow = addFieldRow({
        name: fieldName,
        selector: sel,
        attr: attr === "text" ? "text" : attr,
        multiple: false,
      });
      if (addedRow) {
        addedRow.classList.add("field-row-flash");
      }
      showInspectorFeedback(
        `Đã thêm trường "${fieldName}" (selector="${sel || "(Item)"}", attr="${attr}") vào bảng phía trên!`,
        "success",
      );
    }
  });
}

let htmlSearchTimer = null;
if (els.htmlSearchInput) {
  els.htmlSearchInput.addEventListener("input", () => {
    clearTimeout(htmlSearchTimer);
    htmlSearchTimer = setTimeout(renderRawHtmlViewer, 200);
  });
}

if (els.htmlScopeSelect) {
  els.htmlScopeSelect.addEventListener("change", renderRawHtmlViewer);
}

if (els.htmlOnlyMatchedLines) {
  els.htmlOnlyMatchedLines.addEventListener("change", renderRawHtmlViewer);
}

if (els.copyRawHtmlBtn) {
  els.copyRawHtmlBtn.addEventListener("click", async () => {
    if (!state.previewHtml) return;
    const scope = els.htmlScopeSelect ? els.htmlScopeSelect.value : "body";
    await navigator.clipboard.writeText(prettyFormatHtml(state.previewHtml, scope));
    els.copyRawHtmlBtn.textContent = "Đã sao chép!";
    setTimeout(() => {
      els.copyRawHtmlBtn.textContent = "Sao chép HTML";
    }, 1500);
  });
}

// ---------------------------------------------------------------------------
// Multi-Genre Discovery, Intersection & Local Multi-Tag Library
// ---------------------------------------------------------------------------

function showMgAlert(message, type = "error") {
  if (!els.mgLiveAlert) return;
  els.mgLiveAlert.textContent = message;
  els.mgLiveAlert.className = `alert alert-${type}`;
}

function hideMgAlert() {
  if (!els.mgLiveAlert) return;
  els.mgLiveAlert.className = "alert hidden";
  els.mgLiveAlert.textContent = "";
}

function cycleTriState(mapObj, key) {
  const curr = mapObj.get(key);
  if (!curr) {
    mapObj.set(key, "include");
  } else if (curr === "include") {
    mapObj.set(key, "exclude");
  } else {
    mapObj.delete(key);
  }
}

function updateMgSelectedSummary() {
  if (!els.mgSelectedSummary) return;
  const inc = [];
  const exc = [];
  for (const g of state.mgGenres) {
    const st = state.mgSelections.get(g.url);
    if (st === "include") inc.push(g.name);
    else if (st === "exclude") exc.push(g.name);
  }
  if (inc.length === 0 && exc.length === 0) {
    els.mgSelectedSummary.textContent = "Chưa chọn thể loại nào. Hãy bấm vào các thể loại ở trên.";
    return;
  }
  const parts = [];
  if (inc.length > 0) {
    const joiner = els.mgMatchMode && els.mgMatchMode.value === "any" ? " HOẶC " : " + ";
    parts.push(`Cần có (${inc.length}): ${inc.join(joiner)}`);
  }
  if (exc.length > 0) {
    parts.push(`Loại trừ (${exc.length}): ${exc.join(", ")}`);
  }
  els.mgSelectedSummary.textContent = parts.join("  |  ");
}

function renderMgGenresChips() {
  if (!els.mgGenresContainer) return;
  if (state.mgGenres.length === 0) {
    els.mgGenresContainer.innerHTML =
      '<span class="muted">Chưa có thể loại. Nhập URL ở Bước 1 và bấm "🔍 Quét Thể loại" hoặc thêm thủ công.</span>';
    updateMgSelectedSummary();
    return;
  }

  const q = (els.mgGenreSearch ? els.mgGenreSearch.value : "").trim().toLowerCase();
  const visible = q
    ? state.mgGenres.filter((g) => g.name.toLowerCase().includes(q))
    : state.mgGenres;

  if (visible.length === 0) {
    els.mgGenresContainer.innerHTML = '<span class="muted">Không có thể loại nào khớp từ khóa lọc.</span>';
    updateMgSelectedSummary();
    return;
  }

  els.mgGenresContainer.innerHTML = visible
    .map((g) => {
      const selState = state.mgSelections.get(g.url);
      const cls =
        selState === "include"
          ? " is-include"
          : selState === "exclude"
            ? " is-exclude"
            : "";
      const prefix = selState === "include" ? "✓ " : selState === "exclude" ? "✕ " : "";
      return `<button type="button" class="mg-genre-chip${cls}" data-genre-url="${escapeHtml(g.url)}" title="${escapeHtml(g.url)}">${prefix}${escapeHtml(g.name)}</button>`;
    })
    .join("");

  for (const btn of els.mgGenresContainer.querySelectorAll(".mg-genre-chip")) {
    btn.addEventListener("click", () => {
      const gUrl = btn.dataset.genreUrl || "";
      if (!gUrl) return;
      cycleTriState(state.mgSelections, gUrl);
      renderMgGenresChips();
    });
  }
  updateMgSelectedSummary();
}

async function handleDiscoverGenres() {
  hideMgAlert();
  const url = (els.mgSiteUrl.value || "").trim();
  if (!url) {
    showMgAlert("Vui lòng nhập URL trang truyện hoặc danh mục ở Bước 1.");
    return;
  }

  els.mgDiscoverBtn.disabled = true;
  els.mgDiscoverBtn.textContent = "Đang quét...";
  try {
    const res = await apiFetch("/api/genres/discover", {
      method: "POST",
      body: JSON.stringify({
        url,
        mode: els.mgMode.value || "auto",
        respect_robots: els.mgRespectRobots.checked,
      }),
    });
    state.mgGenres = res.genres || [];
    state.mgSelections.clear();
    renderMgGenresChips();
    if (state.mgGenres.length === 0) {
      showMgAlert(
        "Không tự phát hiện được menu thể loại trên URL này. Bạn có thể thêm link thể loại thủ công bên dưới.",
        "error",
      );
    } else {
      showMgAlert(
        `Đã phát hiện ${state.mgGenres.length} thể loại (${res.mode_used}, ${res.elapsed_ms}ms). Hãy bấm chọn nhiều thể loại ở Bước 2!`,
        "success",
      );
    }
  } catch (err) {
    showMgAlert(`Quét thể loại thất bại: ${err.message}`, "error");
  } finally {
    els.mgDiscoverBtn.disabled = false;
    els.mgDiscoverBtn.textContent = "🔍 Quét Thể loại";
  }
}

async function handleRunGenreIntersect() {
  hideMgAlert();
  const includeGenres = [];
  const excludeGenres = [];
  for (const g of state.mgGenres) {
    const st = state.mgSelections.get(g.url);
    if (st === "include") includeGenres.push(g);
    else if (st === "exclude") excludeGenres.push(g);
  }

  if (includeGenres.length === 0) {
    showMgAlert("Hãy bấm chọn ít nhất 1 thể loại Cần có (✓) ở Bước 2 trước khi tìm truyện.");
    return;
  }

  els.mgRunIntersectBtn.disabled = true;
  els.mgRunIntersectBtn.textContent = "Đang cào & giao thoa thể loại...";
  try {
    const payload = {
      genres: includeGenres,
      exclude_genres: excludeGenres,
      match_mode: els.mgMatchMode.value || "all",
      max_pages_per_genre: Number(els.mgMaxPages.value) || 3,
      mode: els.mgMode.value || "auto",
      respect_robots: els.mgRespectRobots.checked,
      keyword: (els.mgKeyword.value || "").trim(),
      save_as_job: els.mgSaveAsJob.checked,
    };

    const res = await apiFetch("/api/genres/intersect", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    els.mgLiveResultPanel.classList.remove("hidden");
    const modeLabel = res.match_mode === "all" ? "khớp ĐỦ TẤT CẢ thể loại (AND)" : "khớp ÍT NHẤT 1 thể loại (OR)";
    els.mgLiveResultTitle.textContent = `Tìm thấy ${res.total_matched} bộ truyện ${modeLabel}`;
    els.mgLiveResultMeta.textContent = ` • Mode: ${res.mode_used} • ${res.elapsed_ms}ms`;

    if (res.job_id) {
      els.mgLiveExportBar.classList.remove("hidden");
      els.mgExportCsv.href = `/api/jobs/${encodeURIComponent(res.job_id)}/export?format=csv`;
      els.mgExportJson.href = `/api/jobs/${encodeURIComponent(res.job_id)}/export?format=json`;
      els.mgExportXlsx.href = `/api/jobs/${encodeURIComponent(res.job_id)}/export?format=xlsx`;
      await refreshAll();
    } else {
      els.mgLiveExportBar.classList.add("hidden");
    }

    els.mgCrawlStatsBar.innerHTML = (res.stats || [])
      .map((s) => {
        const badgeCls = s.role === "exclude" ? "type-badge-other" : "type-badge-product";
        const prefix = s.role === "exclude" ? "Loại trừ: " : "";
        return `<span class="badge ${badgeCls}">${escapeHtml(prefix + s.name)}: ${s.items_found} truyện (${s.pages_crawled} trang)</span>`;
      })
      .join("");

    state.mgLiveItems = res.items || [];
    state.mgLivePage = 1;
    renderMgLiveResultsPage();
  } catch (err) {
    showMgAlert(`Lỗi khi cào giao thoa: ${err.message}`, "error");
  } finally {
    els.mgRunIntersectBtn.disabled = false;
    els.mgRunIntersectBtn.textContent = "🚀 Tìm truyện khớp các thể loại đã chọn";
  }
}

// ---------------------------------------------------------------------------
// Story Website Card Grid + Numbered Pagination (Live & Saved Library)
// ---------------------------------------------------------------------------

function extractStoryCardData(item) {
  const obj = item && typeof item === "object" ? item : {};
  const title =
    String(obj.title || obj.name || obj.story_title || "").trim() ||
    String(obj.url || "Chưa có tiêu đề");
  const parsedUrl = parseSafeHttpUrl(obj.url || obj.link || obj.href || "");
  const parsedImg = parseSafeHttpUrl(obj.image || obj.cover || obj.thumbnail || obj.img || "");
  const chapter = String(obj.chapter || obj.latest_chapter || "").trim();
  const matchedCount = String(obj.matched_count || "").trim();

  const rawGenres =
    obj.genres ?? obj.tags ?? obj.the_loai ?? obj.theloai ?? obj.category ?? obj.categories ?? [];
  let genres = [];
  if (Array.isArray(rawGenres)) {
    genres = rawGenres.map((g) => String(g || "").trim()).filter(Boolean);
  } else if (typeof rawGenres === "string" && rawGenres.trim()) {
    genres = rawGenres
      .split(/[,;|/•·]/)
      .map((g) => g.trim())
      .filter(Boolean);
  }

  return {
    title,
    url: parsedUrl ? parsedUrl.href : "",
    host: parsedUrl ? parsedUrl.hostname.replace(/^www\./, "") : "",
    image: parsedImg ? parsedImg.href : "",
    chapter,
    matchedCount,
    genres,
  };
}

function renderStoryCatalog(containerEl, items, emptyMessage) {
  if (!containerEl) return;
  if (!items || items.length === 0) {
    containerEl.innerHTML = `<p class="empty-state">${escapeHtml(emptyMessage)}</p>`;
    return;
  }

  const cardsHtml = items
    .map((item) => {
      const card = extractStoryCardData(item);
      const safeTitle = escapeHtml(card.title);
      const safeUrl = escapeHtml(card.url);
      const safeImg = escapeHtml(card.image);

      const coverInner = card.image
        ? `<img class="story-cover-img" src="${safeImg}" alt="${safeTitle}" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';" />` +
          `<div class="story-cover-placeholder" style="display:none;"><span class="story-cover-placeholder-icon">📖</span><span>${safeTitle.slice(0, 48)}</span></div>`
        : `<div class="story-cover-placeholder"><span class="story-cover-placeholder-icon">📖</span><span>${safeTitle.slice(0, 48)}</span></div>`;

      const badgesHtml =
        card.chapter || card.matchedCount
          ? `<div class="story-cover-badges">` +
            (card.chapter ? `<span class="story-badge-chapter">${escapeHtml(card.chapter)}</span>` : "") +
            (card.matchedCount ? `<span class="story-badge-match">${escapeHtml(card.matchedCount)}</span>` : "") +
            `</div>`
          : "";

      const coverWrap = card.url
        ? `<a class="story-cover-wrap" href="${safeUrl}" target="_blank" rel="noopener noreferrer" title="${safeTitle}">${coverInner}${badgesHtml}</a>`
        : `<div class="story-cover-wrap">${coverInner}${badgesHtml}</div>`;

      const visibleGenres = card.genres.slice(0, 4);
      const extraGenreCount = Math.max(0, card.genres.length - visibleGenres.length);
      const tagsHtml =
        visibleGenres.length > 0
          ? `<div class="story-tags">` +
            visibleGenres.map((g) => `<span class="story-tag">${escapeHtml(g)}</span>`).join("") +
            (extraGenreCount > 0 ? `<span class="story-tag story-tag-more">+${extraGenreCount}</span>` : "") +
            `</div>`
          : "";

      const titleEl = card.url
        ? `<a class="story-title" href="${safeUrl}" target="_blank" rel="noopener noreferrer" title="${safeTitle}">${safeTitle}</a>`
        : `<div class="story-title" title="${safeTitle}">${safeTitle}</div>`;

      const actionsHtml = card.url
        ? `<div class="story-card-actions">` +
          `<a class="btn btn-primary btn-sm" href="${safeUrl}" target="_blank" rel="noopener noreferrer">Đọc ↗</a>` +
          `<button class="btn btn-secondary btn-sm btn-follow-url" type="button" data-url="${safeUrl}" data-title="${safeTitle}" title="Tạo job cào tiếp URL này">Cào tiếp</button>` +
          `<button class="btn btn-ghost btn-sm btn-load-url" type="button" data-url="${safeUrl}" data-title="${safeTitle}" title="Nạp URL vào form và xem trước">Nạp</button>` +
          `</div>`
        : "";

      return (
        `<article class="story-card">` +
        coverWrap +
        `<div class="story-card-body">` +
        titleEl +
        (card.host ? `<div class="story-host">${escapeHtml(card.host)}</div>` : "") +
        tagsHtml +
        actionsHtml +
        `</div>` +
        `</article>`
      );
    })
    .join("");

  containerEl.innerHTML = `<div class="story-grid">${cardsHtml}</div>`;
}

function buildPaginationSequence(currentPage, totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, idx) => idx + 1);
  }
  const pages = [1];
  const start = Math.max(2, currentPage - 1);
  const end = Math.min(totalPages - 1, currentPage + 1);
  if (start > 2) pages.push("…");
  for (let p = start; p <= end; p += 1) pages.push(p);
  if (end < totalPages - 1) pages.push("…");
  pages.push(totalPages);
  return pages;
}

function renderStoryPagination(containerEl, { total, page, pageSize, onPageChange }) {
  if (!containerEl) return;
  if (!total || total <= 0) {
    containerEl.classList.add("hidden");
    containerEl.innerHTML = "";
    return;
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);
  const startIdx = (safePage - 1) * pageSize + 1;
  const endIdx = Math.min(safePage * pageSize, total);

  containerEl.classList.remove("hidden");
  const seq = buildPaginationSequence(safePage, totalPages);

  const buttonsHtml = [
    `<button type="button" class="story-page-btn" data-page="${safePage - 1}" ${safePage <= 1 ? "disabled" : ""}>« Trước</button>`,
    ...seq.map((token) =>
      token === "…"
        ? `<span class="story-page-ellipsis">…</span>`
        : `<button type="button" class="story-page-btn${token === safePage ? " active" : ""}" data-page="${token}" ${token === safePage ? 'aria-current="page"' : ""}>${token}</button>`,
    ),
    `<button type="button" class="story-page-btn" data-page="${safePage + 1}" ${safePage >= totalPages ? "disabled" : ""}>Tiếp »</button>`,
  ].join("");

  containerEl.innerHTML =
    `<span class="story-pagination-info">Hiển thị ${startIdx}–${endIdx} / ${total} truyện • Trang ${safePage}/${totalPages}</span>` +
    `<div class="story-pagination-controls">${buttonsHtml}</div>`;

  for (const btn of containerEl.querySelectorAll(".story-page-btn[data-page]")) {
    btn.addEventListener("click", () => {
      const targetPage = Number(btn.dataset.page);
      if (!Number.isFinite(targetPage) || targetPage < 1 || targetPage > totalPages || targetPage === safePage) {
        return;
      }
      onPageChange(targetPage);
    });
  }
}

function renderMgLiveResultsPage() {
  const total = state.mgLiveItems.length;
  const pageSize = state.mgLivePageSize;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (state.mgLivePage > totalPages) state.mgLivePage = totalPages;

  const start = (state.mgLivePage - 1) * pageSize;
  const pageSlice = state.mgLiveItems.slice(start, start + pageSize);
  const emptyMsg =
    "Không có bộ truyện nào đồng thời nằm trong tất cả thể loại đã chọn. Hãy thử tăng 'Số trang quét / mỗi thể loại' (ví dụ 5–10 trang)!";

  if (state.mgLiveViewMode === "grid") {
    renderStoryCatalog(els.mgLiveTableWrap, pageSlice, emptyMsg);
  } else {
    renderDataTable(els.mgLiveTableWrap, pageSlice, emptyMsg);
  }

  renderStoryPagination(els.mgLivePaginationBar, {
    total,
    page: state.mgLivePage,
    pageSize,
    onPageChange: (nextPage) => {
      state.mgLivePage = nextPage;
      renderMgLiveResultsPage();
      if (els.mgLiveResultPanel) {
        els.mgLiveResultPanel.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    },
  });
}

function renderLibraryResultsPage() {
  const emptyMsg = "Không có bản ghi nào khớp điều kiện lọc tag hiện tại.";
  if (state.libViewMode === "grid") {
    renderStoryCatalog(els.libTableWrap, state.libItems, emptyMsg);
  } else {
    renderDataTable(els.libTableWrap, state.libItems, emptyMsg);
  }

  const handlePageChange = (nextPage) => {
    state.libPage = nextPage;
    runLibraryFilter(false);
    if (els.libResultPanel) {
      els.libResultPanel.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  renderStoryPagination(els.libPaginationTop, {
    total: state.libTotal,
    page: state.libPage,
    pageSize: state.libPageSize,
    onPageChange: handlePageChange,
  });
  renderStoryPagination(els.libPaginationBottom, {
    total: state.libTotal,
    page: state.libPage,
    pageSize: state.libPageSize,
    onPageChange: handlePageChange,
  });
}

// Local Saved Library Multi-Tag Filter
function syncLibJobSelectOptions() {
  if (!els.libJobSelect) return;
  const current = els.libJobSelect.value;
  const completed = (state.jobs || []).filter((j) => j.status === "completed");
  els.libJobSelect.innerHTML =
    '<option value="">Tất cả Job đã hoàn thành (tự gộp trùng link)</option>' +
    completed
      .map(
        (j) =>
          `<option value="${escapeHtml(j.id)}">${escapeHtml(j.name)} (${j.items_count} bản ghi)</option>`,
      )
      .join("");
  if (completed.some((j) => j.id === current)) {
    els.libJobSelect.value = current;
  }
}

function renderLibTagChips() {
  if (!els.libTagsContainer) return;
  if (state.libTags.length === 0) {
    els.libTagsContainer.innerHTML =
      '<span class="muted">Kho hiện tại chưa có cột tags / genres. Hãy chạy Lọc Đa Thể Loại (có tích Lưu thành Job) hoặc cào dữ liệu có cột tags/genres!</span>';
    return;
  }

  const q = (els.libTagSearch ? els.libTagSearch.value : "").trim().toLowerCase();
  const visible = q
    ? state.libTags.filter((t) => t.name.toLowerCase().includes(q))
    : state.libTags;

  if (visible.length === 0) {
    els.libTagsContainer.innerHTML = '<span class="muted">Không có tag nào khớp từ khóa.</span>';
    return;
  }

  els.libTagsContainer.innerHTML = visible
    .map((t) => {
      const st = state.libSelections.get(t.name);
      const cls = st === "include" ? " is-include" : st === "exclude" ? " is-exclude" : "";
      const prefix = st === "include" ? "✓ " : st === "exclude" ? "✕ " : "";
      return `<button type="button" class="mg-genre-chip${cls}" data-tag-name="${escapeHtml(t.name)}">${prefix}${escapeHtml(t.name)} <span class="mg-chip-count">(${t.count})</span></button>`;
    })
    .join("");

  for (const btn of els.libTagsContainer.querySelectorAll(".mg-genre-chip")) {
    btn.addEventListener("click", () => {
      const tName = btn.dataset.tagName || "";
      if (!tName) return;
      cycleTriState(state.libSelections, tName);
      renderLibTagChips();
      runLibraryFilter();
    });
  }
}

async function loadLibraryTagsAndFilter() {
  if (!els.libJobSelect) return;
  syncLibJobSelectOptions();
  const jobId = els.libJobSelect.value || "";
  const query = jobId ? `?job_id=${encodeURIComponent(jobId)}` : "";
  const res = await apiFetch(`/api/library/tags${query}`);
  state.libTags = res.tags || [];
  // Drop stale selections no longer present
  const validNames = new Set(state.libTags.map((t) => t.name));
  for (const k of Array.from(state.libSelections.keys())) {
    if (!validNames.has(k)) state.libSelections.delete(k);
  }
  renderLibTagChips();
  await runLibraryFilter();
}

async function runLibraryFilter(resetPage = true) {
  if (!els.libTableWrap) return;
  if (resetPage) {
    state.libPage = 1;
  }
  const includeTags = [];
  const excludeTags = [];
  for (const [name, st] of state.libSelections.entries()) {
    if (st === "include") includeTags.push(name);
    else if (st === "exclude") excludeTags.push(name);
  }

  const parts = [];
  if (includeTags.length > 0) parts.push(`Cần có: ${includeTags.join(" + ")}`);
  if (excludeTags.length > 0) parts.push(`Loại trừ: ${excludeTags.join(", ")}`);
  els.libSelectedSummary.textContent =
    parts.length > 0
      ? parts.join("  |  ")
      : "Đang hiển thị toàn bộ bản ghi trong nguồn đã chọn.";

  const offset = (state.libPage - 1) * state.libPageSize;
  const res = await apiFetch("/api/library/filter", {
    method: "POST",
    body: JSON.stringify({
      job_id: els.libJobSelect.value || null,
      include_tags: includeTags,
      exclude_tags: excludeTags,
      match_mode: els.libMatchMode.value || "all",
      keyword: (els.libKeyword.value || "").trim(),
      offset,
      limit: state.libPageSize,
    }),
  });

  state.libTotal = Number(res.total || 0);
  state.libItems = res.items || [];
  const totalPages = Math.max(1, Math.ceil(state.libTotal / state.libPageSize));
  if (state.libPage > totalPages && state.libTotal > 0) {
    state.libPage = totalPages;
    return runLibraryFilter(false);
  }

  els.libResultMeta.textContent = `Kết quả lọc trong kho: ${state.libTotal} bản ghi khớp`;
  renderLibraryResultsPage();
}

// Workspace top-level mode tabs
for (const btn of document.querySelectorAll(".workspace-mode-btn")) {
  btn.addEventListener("click", () => {
    for (const b of document.querySelectorAll(".workspace-mode-btn")) b.classList.remove("active");
    for (const p of document.querySelectorAll(".workspace-mode-pane")) p.classList.remove("active");
    btn.classList.add("active");
    const pane = document.getElementById(`workspace-pane-${btn.dataset.workspaceTab}`);
    if (pane) pane.classList.add("active");
    if (btn.dataset.workspaceTab === "multigenre") {
      syncLibJobSelectOptions();
    } else if (btn.dataset.workspaceTab === "oat") {
      loadOatScenarios();
    }
  });
}

// Multi-genre subtabs (Live vs Library)
for (const btn of document.querySelectorAll(".mg-subtab-btn")) {
  btn.addEventListener("click", () => {
    for (const b of document.querySelectorAll(".mg-subtab-btn")) b.classList.remove("active");
    for (const p of document.querySelectorAll(".mg-subpane")) p.classList.remove("active");
    btn.classList.add("active");
    const pane = document.getElementById(`mg-pane-${btn.dataset.mgSubtab}`);
    if (pane) pane.classList.add("active");
    if (btn.dataset.mgSubtab === "library") {
      loadLibraryTagsAndFilter();
    }
  });
}

if (els.mgDiscoverBtn) {
  els.mgDiscoverBtn.addEventListener("click", handleDiscoverGenres);
}

if (els.mgClearSelectionBtn) {
  els.mgClearSelectionBtn.addEventListener("click", () => {
    state.mgSelections.clear();
    renderMgGenresChips();
  });
}

if (els.mgGenreSearch) {
  els.mgGenreSearch.addEventListener("input", renderMgGenresChips);
}

if (els.mgMatchMode) {
  els.mgMatchMode.addEventListener("change", updateMgSelectedSummary);
}

if (els.mgAddManualBtn) {
  els.mgAddManualBtn.addEventListener("click", () => {
    hideMgAlert();
    const name = (els.mgManualName.value || "").trim();
    const rawUrl = (els.mgManualUrl.value || "").trim();
    const parsed = parseSafeHttpUrl(rawUrl);
    if (!name || !parsed) {
      showMgAlert("Vui lòng nhập tên thể loại và URL hợp lệ (http/https).");
      return;
    }
    if (!state.mgGenres.some((g) => g.url === parsed.href)) {
      state.mgGenres.unshift({ name, url: parsed.href });
    }
    state.mgSelections.set(parsed.href, "include");
    els.mgManualName.value = "";
    els.mgManualUrl.value = "";
    renderMgGenresChips();
  });
}

if (els.mgRunIntersectBtn) {
  els.mgRunIntersectBtn.addEventListener("click", handleRunGenreIntersect);
}

if (els.mgLiveTableWrap) {
  attachTableActions(els.mgLiveTableWrap, false);
}

if (els.libTableWrap) {
  attachTableActions(els.libTableWrap, false);
}

if (els.libJobSelect) {
  els.libJobSelect.addEventListener("change", loadLibraryTagsAndFilter);
}

if (els.libMatchMode) {
  els.libMatchMode.addEventListener("change", runLibraryFilter);
}

let libKwTimer = null;
if (els.libKeyword) {
  els.libKeyword.addEventListener("input", () => {
    clearTimeout(libKwTimer);
    libKwTimer = setTimeout(runLibraryFilter, 200);
  });
}

if (els.libTagSearch) {
  els.libTagSearch.addEventListener("input", renderLibTagChips);
}

if (els.libClearTagsBtn) {
  els.libClearTagsBtn.addEventListener("click", () => {
    state.libSelections.clear();
    renderLibTagChips();
    runLibraryFilter();
  });
}

if (els.libReloadBtn) {
  els.libReloadBtn.addEventListener("click", loadLibraryTagsAndFilter);
}

if (els.libViewGridBtn && els.libViewTableBtn) {
  els.libViewGridBtn.addEventListener("click", () => {
    state.libViewMode = "grid";
    els.libViewGridBtn.classList.add("active");
    els.libViewTableBtn.classList.remove("active");
    renderLibraryResultsPage();
  });
  els.libViewTableBtn.addEventListener("click", () => {
    state.libViewMode = "table";
    els.libViewTableBtn.classList.add("active");
    els.libViewGridBtn.classList.remove("active");
    renderLibraryResultsPage();
  });
}

if (els.libPageSize) {
  els.libPageSize.addEventListener("change", () => {
    state.libPageSize = Number(els.libPageSize.value) || 24;
    runLibraryFilter(true);
  });
}

if (els.mgLiveViewGridBtn && els.mgLiveViewTableBtn) {
  els.mgLiveViewGridBtn.addEventListener("click", () => {
    state.mgLiveViewMode = "grid";
    els.mgLiveViewGridBtn.classList.add("active");
    els.mgLiveViewTableBtn.classList.remove("active");
    renderMgLiveResultsPage();
  });
  els.mgLiveViewTableBtn.addEventListener("click", () => {
    state.mgLiveViewMode = "table";
    els.mgLiveViewTableBtn.classList.add("active");
    els.mgLiveViewGridBtn.classList.remove("active");
    renderMgLiveResultsPage();
  });
}

if (els.mgLivePageSize) {
  els.mgLivePageSize.addEventListener("change", () => {
    state.mgLivePageSize = Number(els.mgLivePageSize.value) || 24;
    state.mgLivePage = 1;
    renderMgLiveResultsPage();
  });
}

// ---------------------------------------------------------------------------
// OWASP OAT Interactive Before / After Defense Lab
// ---------------------------------------------------------------------------

function showOatAlert(message, type = "error") {
  if (!els.oatAlert) return;
  els.oatAlert.textContent = message;
  els.oatAlert.className = `alert alert-${type}`;
}

function hideOatAlert() {
  if (!els.oatAlert) return;
  els.oatAlert.className = "alert hidden";
  els.oatAlert.textContent = "";
}

function renderOatColumn(side, isAfter) {
  const colCls = isAfter ? "oat-col oat-col-after" : "oat-col oat-col-before";
  const heading = isAfter
    ? "🟢 Sau khi áp dụng OAT (Đã bảo vệ)"
    : "🔴 Trước khi áp dụng (Chưa bảo vệ)";
  const stepsHtml = (side.steps || [])
    .map((s) => {
      const pillCls = isAfter
        ? s.blocked
          ? "oat-status-blocked"
          : "oat-status-ok"
        : "oat-status-warn";
      return `
        <li class="oat-step-item">
          <div class="oat-step-top">
            <span>${escapeHtml(s.step)}</span>
            <span class="oat-status-pill mono ${pillCls}">HTTP ${escapeHtml(s.status)}</span>
          </div>
          <div class="muted">${escapeHtml(s.detail)}</div>
        </li>
      `;
    })
    .join("");

  return `
    <div class="${colCls}">
      <div class="oat-col-head">${heading}</div>
      <p class="oat-summary">${escapeHtml(side.summary)}</p>
      <ul class="oat-steps">${stepsHtml}</ul>
    </div>
  `;
}

function renderOatScenarios() {
  if (!els.oatScenariosList) return;
  if (state.oatScenarios.length === 0) {
    els.oatScenariosList.innerHTML = '<p class="empty-state">Chưa có kịch bản OAT.</p>';
    return;
  }

  els.oatScenariosList.innerHTML = state.oatScenarios
    .map((sc) => {
      const res = state.oatResults.get(sc.id);
      const compareHtml = res
        ? `<div class="oat-compare-grid">
             ${renderOatColumn(res.before, false)}
             ${renderOatColumn(res.after, true)}
           </div>`
        : '<div class="muted">Bấm "▶ Chạy so sánh Trước / Sau" để kiểm chứng trực tiếp.</div>';

      const sampleRows = (sc.sample_data || [])
        .map(
          (row) => `
            <div class="oat-sample-row">
              <span class="oat-sample-label">${escapeHtml(row.label)}:</span>
              <span class="oat-sample-val mono">${escapeHtml(row.value)}</span>
            </div>
          `,
        )
        .join("");

      const caseBoxHtml = `
        <div class="oat-case-box">
          <div class="oat-case-text"><strong>📌 Tình huống thực tế:</strong> ${escapeHtml(sc.real_world_case || sc.description)}</div>
          ${
            sampleRows
              ? `<div class="oat-sample-box"><div class="oat-sample-head">🧾 Dữ liệu mẫu dùng kiểm thử:</div>${sampleRows}</div>`
              : ""
          }
        </div>
      `;

      return `
        <article class="oat-card" data-oat-id="${escapeHtml(sc.id)}">
          <div class="oat-card-head">
            <div>
              <div class="oat-card-title">
                <span class="badge type-badge-product">${escapeHtml(sc.code)}</span>
                <h3>${escapeHtml(sc.title)}</h3>
              </div>
              <p class="muted">${escapeHtml(sc.description)} • File: <code class="mono">${escapeHtml(sc.module_file)}</code></p>
            </div>
            <button type="button" class="btn btn-secondary btn-sm btn-run-oat" data-oat-id="${escapeHtml(sc.id)}">▶ Chạy so sánh Trước / Sau</button>
          </div>
          ${caseBoxHtml}
          ${compareHtml}
          <details class="oat-code-details">
            <summary>Xem đoạn code cài đặt nhanh</summary>
            <pre class="code-block mono">${escapeHtml(sc.code_snippet)}</pre>
          </details>
        </article>
      `;
    })
    .join("");

  for (const btn of els.oatScenariosList.querySelectorAll(".btn-run-oat")) {
    btn.addEventListener("click", () => runOatLab(btn.dataset.oatId || "", btn));
  }
}

async function loadOatScenarios() {
  if (state.oatScenarios.length > 0) {
    renderOatScenarios();
    return;
  }
  hideOatAlert();
  try {
    const res = await apiFetch("/api/oat/scenarios");
    state.oatScenarios = res.scenarios || [];
    renderOatScenarios();
  } catch (err) {
    showOatAlert(`Không tải được danh sách OAT: ${err.message}`, "error");
    if (els.oatScenariosList) {
      els.oatScenariosList.innerHTML =
        '<p class="empty-state">Không tải được danh sách OAT. Hãy kiểm tra server và thử lại.</p>';
    }
  }
}

async function runOatLab(scenarioId, triggerBtn = null) {
  hideOatAlert();
  const prevText = triggerBtn ? triggerBtn.textContent : "";
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.textContent = "Đang kiểm thử...";
  }
  try {
    const res = await apiFetch("/api/oat/test", {
      method: "POST",
      body: JSON.stringify({ scenario_id: scenarioId }),
    });
    for (const item of res.results || []) {
      state.oatResults.set(item.id, item);
    }
    renderOatScenarios();
    if (scenarioId === "all") {
      showOatAlert(`Đã hoàn thành kiểm thử Trước/Sau cho ${(res.results || []).length} nhóm OAT!`, "success");
    }
  } catch (err) {
    showOatAlert(`Lỗi khi chạy kiểm thử OAT: ${err.message}`, "error");
  } finally {
    if (triggerBtn) {
      triggerBtn.disabled = false;
      triggerBtn.textContent = prevText;
    }
  }
}

if (els.oatRunAllBtn) {
  els.oatRunAllBtn.addEventListener("click", async () => {
    await loadOatScenarios();
    await runOatLab("all", els.oatRunAllBtn);
  });
}

// Event wiring
attachTableActions(els.previewTableWrap, false);
attachTableActions(els.modalItemsTableWrap, true);

els.addFieldBtn.addEventListener("click", () => addFieldRow());

els.templateSelect.addEventListener("change", () => {
  const tpl = state.templates.find((t) => t.id === els.templateSelect.value);
  els.deleteTemplateBtn.disabled = !tpl;
  if (tpl) {
    applyConfigToForm(tpl.name, tpl.config);
    hideAlert();
  }
});

els.deleteTemplateBtn.addEventListener("click", async () => {
  const id = els.templateSelect.value;
  if (!id) return;
  await apiFetch(`/api/templates/${encodeURIComponent(id)}`, { method: "DELETE" });
  await loadTemplates();
  showAlert("Đã xóa template.", "success");
});

els.previewBtn.addEventListener("click", runPreview);

els.closePreviewBtn.addEventListener("click", () => {
  els.previewPanel.classList.add("hidden");
});

els.saveTemplateBtn.addEventListener("click", async () => {
  hideAlert();
  try {
    const config = collectConfig();
    const name = els.jobName.value.trim() || `Template ${new Date().toLocaleTimeString("vi-VN")}`;
    await apiFetch("/api/templates", {
      method: "POST",
      body: JSON.stringify({ name, description: "", config }),
    });
    await loadTemplates();
    showAlert(`Đã lưu template "${name}".`, "success");
  } catch (err) {
    showAlert(err.message, "error");
  }
});

els.scrapeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideAlert();
  els.runJobBtn.disabled = true;
  try {
    const name = els.jobName.value.trim();
    const config = collectConfig();
    const created = await apiFetch("/api/jobs", {
      method: "POST",
      body: JSON.stringify({ name, config }),
    });
    showAlert(`Đã khởi chạy job "${created.name}".`, "success");
    await refreshAll();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    els.runJobBtn.disabled = false;
  }
});

els.statusFilter.addEventListener("change", loadJobs);
els.refreshBtn.addEventListener("click", refreshAll);

els.closeModalBtn.addEventListener("click", closeJobModal);

els.jobModal.addEventListener("click", (e) => {
  if (e.target === els.jobModal) {
    closeJobModal();
  }
});

for (const btn of document.querySelectorAll(".tab-btn")) {
  btn.addEventListener("click", () => {
    for (const b of document.querySelectorAll(".tab-btn")) b.classList.remove("active");
    for (const p of document.querySelectorAll(".tab-pane")) p.classList.remove("active");
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
}

let searchTimer = null;
els.itemSearchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.itemsSearch = els.itemSearchInput.value.trim();
    state.itemsOffset = 0;
    loadModalItems();
  }, 250);
});

els.prevItemsPageBtn.addEventListener("click", () => {
  state.itemsOffset = Math.max(0, state.itemsOffset - state.itemsLimit);
  loadModalItems();
});

els.nextItemsPageBtn.addEventListener("click", () => {
  if (state.itemsOffset + state.itemsLimit < state.itemsTotal) {
    state.itemsOffset += state.itemsLimit;
    loadModalItems();
  }
});

els.copyConfigBtn.addEventListener("click", async () => {
  await navigator.clipboard.writeText(els.modalConfigPre.textContent);
  els.copyConfigBtn.textContent = "Đã sao chép!";
  setTimeout(() => {
    els.copyConfigBtn.textContent = "Sao chép JSON";
  }, 1500);
});

const THEME_STORAGE_KEY = "scraper-theme";

function applyTheme(theme, persist = false) {
  const resolved = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = resolved;
  if (els.themeToggleBtn) {
    const isDark = resolved === "dark";
    els.themeToggleBtn.textContent = isDark ? "☀️ Sáng" : "🌙 Tối";
    els.themeToggleBtn.setAttribute("aria-pressed", isDark ? "true" : "false");
    els.themeToggleBtn.title = isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối";
  }
  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, resolved);
    } catch {
      // ignore storage failure
    }
  }
}

function initTheme() {
  let saved = null;
  try {
    saved = localStorage.getItem(THEME_STORAGE_KEY);
  } catch {
    saved = null;
  }
  const prefersDark =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  const initialTheme =
    saved === "dark" || saved === "light" ? saved : prefersDark ? "dark" : "light";
  applyTheme(initialTheme, false);

  if (typeof window.matchMedia === "function") {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystemThemeChange = (e) => {
      try {
        const manual = localStorage.getItem(THEME_STORAGE_KEY);
        if (manual === "dark" || manual === "light") return;
      } catch {
        // ignore
      }
      applyTheme(e.matches ? "dark" : "light", false);
    };
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", onSystemThemeChange);
    }
  }
}

if (els.themeToggleBtn) {
  els.themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    applyTheme(current === "dark" ? "light" : "dark", true);
  });
}

// Initialize in Default Auto-Discovery Mode (empty field rules)
initTheme();
renderFieldsEmptyHint();
Promise.all([loadTemplates(), refreshAll()]);

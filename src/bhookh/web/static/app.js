const RECENT_KEY = "bhookh.recent_searches.v1";
const ADDR_KEY = "bhookh.selected_addresses.v2";
const TAB_SESSION_KEY = "bhookh_tab_session_id";
const MAX_FEEDBACK_COMMENT_LEN = 500;
const MAX_RECENT = 8;
const NEUTRAL_FILTERS = Object.freeze({
  dietary: "any",
  max_budget_inr: null,
  fast_delivery: false,
});
const DEFAULT_DISCLAIMER =
  "Prices, delivery/surge fees, taxes, and coupon availability are live point-in-time estimates from Swiggy Food and Zomato. Bhookh Phase 1 is strictly read-only and never places orders.";

const STATUS_LABELS = Object.freeze({
  available: "Cart ready",
  not_listed: "Not listed",
  closed: "Closed now",
  out_of_stock: "Out of stock",
  auth_required: "Sign in needed",
  platform_error: "Temp error",
});

const RACE_CUES = Object.freeze([
  "Checking menu prices, packaging, and GST…",
  "Testing which coupon actually applies in your cart…",
  "Spotting sneaky delivery and surge fees…",
  "Comparing landed totals side by side…",
]);

const state = {
  addresses: readAddressState(),
  tabSessionId: readOrCreateTabSessionId(),
  status: null,
  lastQuery: "",
  priorContext: null,
  recent: readRecent(),
  lastResult: null,
  lastTraceId: null,
  feedbackSubmittedFor: null,
  feedbackSelectedScore: null,
  feedbackState: "hidden",
  sortMode: "savings",
  race: {
    active: false,
    runKey: null,
    ctrl: null,
    timerId: null,
    startedAtMs: 0,
    elapsedSec: 0,
    cueIndex: 0,
    previousSnapshot: null,
    lanes: {
      swiggy: { state: "waiting", status: null, label: "Queued" },
      zomato: { state: "waiting", status: null, label: "Queued" },
    },
  },
  activeDialog: null,
  lastTrigger: null,
  savedScrollY: 0,
  topCardVisible: true,
  inputFocused: false,
  topCardObserver: null,
};

const $ = (id) => document.getElementById(id);
const toggleHidden = (node, visible) => {
  if (node) node.classList.toggle("hidden", !visible);
};

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = String(v);
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const child of children.flat()) {
    if (child != null && child !== false) {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }
  return node;
}

/* -------------------------------------------------------------------------- */
/* Exact Integer-Paise Monetary Arithmetic (zero floating-point arithmetic)   */
/* -------------------------------------------------------------------------- */

function parsePaise(raw) {
  if (raw == null) return null;
  const s = String(raw).trim();
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(s);
  if (!match) return null;
  const neg = match[1] === "-";
  const intPart = match[2];
  const fracRaw = match[3] || "";
  const f2 = (fracRaw + "00").slice(0, 2);
  let paise = BigInt(intPart) * 100n + BigInt(f2);
  // Half-up rounding carry propagation for 3rd decimal digit
  if (fracRaw.length > 2 && fracRaw.charCodeAt(2) >= 53) {
    paise += 1n;
  }
  if (paise === 0n) return 0n;
  return neg ? -paise : paise;
}

function groupIndianDigits(digits) {
  if (digits.length <= 3) return digits;
  const head = digits.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${head},${digits.slice(-3)}`;
}

function formatPaise(paise) {
  if (paise == null) return "—";
  const neg = paise < 0n;
  const abs = neg ? -paise : paise;
  const rupees = (abs / 100n).toString();
  const frac = (abs % 100n).toString().padStart(2, "0");
  return `${neg ? "−" : ""}₹${groupIndianDigits(rupees)}.${frac}`;
}

/**
 * Format a numeric INR string using exact integer-paise math and Indian grouping.
 *
 * @param {string|number|null|undefined} raw - Decimal INR value.
 * @returns {string} Formatted INR string or "—" when invalid/empty.
 */
export function formatINR(raw) {
  const paise = parsePaise(raw);
  return formatPaise(paise);
}

function renderPrice(raw, className = "") {
  const paise = parsePaise(raw);
  if (paise == null) return el("span", { class: className, text: "—" });
  const neg = paise < 0n;
  const abs = neg ? -paise : paise;
  const rupees = groupIndianDigits((abs / 100n).toString());
  const frac = (abs % 100n).toString().padStart(2, "0");
  return el(
    "span",
    { class: className },
    `${neg ? "−" : ""}₹${rupees}`,
    el("span", { class: frac === "00" ? "price-frac-zero" : "", text: `.${frac}` }),
  );
}

function absBigInt(v) {
  return v < 0n ? -v : v;
}

function parseEtaMinutes(etaStr) {
  if (!etaStr || typeof etaStr !== "string") return Number.POSITIVE_INFINITY;
  const m = /(\d+)/.exec(etaStr);
  return m ? parseInt(m[1], 10) : Number.POSITIVE_INFINITY;
}

function foodEquivHint(savingsPaise) {
  if (savingsPaise == null || savingsPaise < 1500n) return null;
  if (savingsPaise < 4000n) return "≈ a cutting chai";
  if (savingsPaise < 8000n) return "≈ a filter coffee";
  if (savingsPaise < 14000n) return "≈ a masala dosa";
  if (savingsPaise < 24000n) return "≈ a plate of momos";
  return "≈ a full dessert on the house";
}

/* -------------------------------------------------------------------------- */
/* Cart URL Check (https:// prefix only)                                      */
/* -------------------------------------------------------------------------- */

function safeCartUrl(_platform, raw) {
  if (typeof raw !== "string") return null;
  const cleaned = raw.trim();
  return cleaned.startsWith("https://") ? cleaned : null;
}

/* -------------------------------------------------------------------------- */
/* Local Storage, Toasts & Accessibility Announcer                            */
/* -------------------------------------------------------------------------- */

function emptyAddressState() {
  return { swiggy: null, zomato: null, hint: null };
}

function generateSessionUuid() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function readOrCreateTabSessionId() {
  try {
    const existing = sessionStorage.getItem(TAB_SESSION_KEY);
    if (existing && existing.trim()) return existing.trim();
    const fresh = generateSessionUuid();
    sessionStorage.setItem(TAB_SESSION_KEY, fresh);
    return fresh;
  } catch {
    return generateSessionUuid();
  }
}

function normalizeSelector(val) {
  return typeof val === "string" && val.trim() ? val.trim() : null;
}

function readAddressState() {
  try {
    const raw = localStorage.getItem(ADDR_KEY);
    if (!raw) return emptyAddressState();
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return emptyAddressState();
    }
    const swiggy = normalizeSelector(parsed.swiggy);
    const zomato = normalizeSelector(parsed.zomato);
    const hint = swiggy || zomato ? null : normalizeSelector(parsed.hint);
    return { swiggy, zomato, hint };
  } catch {
    return emptyAddressState();
  }
}

function saveAddresses(next) {
  const swiggy = normalizeSelector(next?.swiggy);
  const zomato = normalizeSelector(next?.zomato);
  const hint = swiggy || zomato ? null : normalizeSelector(next?.hint);
  state.addresses = { swiggy, zomato, hint };
  try {
    if (swiggy || zomato || hint) {
      localStorage.setItem(ADDR_KEY, JSON.stringify(state.addresses));
    } else {
      localStorage.removeItem(ADDR_KEY);
    }
  } catch {
    // Ignore storage quota / privacy errors
  }
  updateHeaderAddress();
}

function readRecent() {
  try {
    const parsed = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((x) => x && typeof x.query === "string" && x.query.trim())
      .slice(0, MAX_RECENT)
      .map((x) => ({ query: x.query.trim(), timestamp: typeof x.timestamp === "string" ? x.timestamp : "" }));
  } catch {
    return [];
  }
}

function saveRecent(query) {
  const clean = query.trim();
  if (!clean) return;
  const key = clean.toLowerCase();
  state.recent = [
    { query: clean, timestamp: new Date().toISOString() },
    ...state.recent.filter((e) => e.query.toLowerCase() !== key),
  ].slice(0, MAX_RECENT);
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(state.recent));
  } catch {
    // Ignore storage errors
  }
  renderRecent();
}

function renderRecent() {
  const box = $("recent-chips");
  box.replaceChildren();
  toggleHidden($("recent-section"), state.recent.length > 0 && !state.race.active && !state.lastResult);
  for (const entry of state.recent) {
    box.append(
      el("button", {
        class: "recent-chip",
        type: "button",
        title: entry.query,
        text: entry.query,
        onclick: () => {
          $("query-input").value = entry.query;
          syncClearButton();
          runComparison(entry.query, null);
        },
      }),
    );
  }
}

let toastTimer = null;
function showToast(message) {
  const region = $("toast-region");
  if (!region) return;
  region.replaceChildren(el("div", { class: "toast", role: "status", text: message }));
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    region.replaceChildren();
  }, 2800);
}

function announceSR(text) {
  const node = $("sr-announcer");
  if (!node) return;
  node.textContent = "";
  setTimeout(() => {
    node.textContent = text;
  }, 30);
}

async function copyText(text, btn = null, toastMsg = "Copied to clipboard") {
  let ok = false;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      ok = true;
    }
  } catch {
    ok = false;
  }
  if (!ok) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.append(ta);
      ta.select();
      ok = document.execCommand("copy");
      ta.remove();
    } catch {
      ok = false;
    }
  }
  if (ok) {
    if (btn) {
      const orig = btn.textContent;
      btn.textContent = "Copied!";
      btn.classList.add("is-copied");
      setTimeout(() => {
        btn.textContent = orig;
        btn.classList.remove("is-copied");
      }, 1800);
    }
    showToast(toastMsg);
  } else {
    showToast("Copy unavailable — please select text manually");
  }
  return ok;
}

/* -------------------------------------------------------------------------- */
/* Unified Dialog Controller (Bottom Sheet <640px <-> Centered Modal >=640px) */
/* -------------------------------------------------------------------------- */

function openDialog(id, triggerEl = null) {
  const dialog = $(id);
  if (!dialog) return;
  if (state.activeDialog && state.activeDialog !== id) {
    toggleHidden($(state.activeDialog), false);
  }
  state.savedScrollY = window.scrollY;
  state.lastTrigger = triggerEl || document.activeElement;
  state.activeDialog = id;
  toggleHidden($("sheet-backdrop"), true);
  toggleHidden(dialog, true);
  dialog.style.transform = "";
  document.body.style.overflow = "hidden";
  syncVerdictDockVisibility();
  const focusTarget = dialog.querySelector("button, a[href], input, [tabindex]:not([tabindex='-1'])");
  if (focusTarget instanceof HTMLElement) focusTarget.focus();
  else dialog.focus();
}

function closeDialogs() {
  if (!state.activeDialog) return;
  const openEl = $(state.activeDialog);
  if (openEl) {
    openEl.style.transform = "";
    toggleHidden(openEl, false);
  }
  toggleHidden($("sheet-backdrop"), false);
  document.body.style.overflow = "";
  state.activeDialog = null;
  window.scrollTo({ top: state.savedScrollY, behavior: "instant" });
  if (state.lastTrigger instanceof HTMLElement && document.contains(state.lastTrigger)) {
    state.lastTrigger.focus();
  }
  state.lastTrigger = null;
  syncVerdictDockVisibility();
}

function trapFocus(e) {
  if (!state.activeDialog || e.key !== "Tab") return;
  const dialog = $(state.activeDialog);
  if (!dialog) return;
  const focusables = [...dialog.querySelectorAll("button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex='-1'])")].filter(
    (n) => !n.classList.contains("hidden") && n.offsetParent !== null,
  );
  if (!focusables.length) return;
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

function bindSheetDrag(handleEl) {
  const sheetId = handleEl.getAttribute("data-drag-handle");
  const sheet = sheetId ? $(sheetId) : null;
  if (!sheet) return;
  let startY = null;
  let deltaY = 0;

  handleEl.addEventListener("pointerdown", (e) => {
    if (window.innerWidth >= 640) return;
    startY = e.clientY;
    deltaY = 0;
    handleEl.setPointerCapture(e.pointerId);
    sheet.style.transition = "none";
  });

  handleEl.addEventListener("pointermove", (e) => {
    if (startY == null) return;
    deltaY = Math.max(0, e.clientY - startY);
    sheet.style.transform = `translateY(${deltaY}px)`;
  });

  const finish = () => {
    if (startY == null) return;
    sheet.style.transition = "";
    if (deltaY > 90) {
      closeDialogs();
    } else {
      sheet.style.transform = "";
    }
    startY = null;
    deltaY = 0;
  };
  handleEl.addEventListener("pointerup", finish);
  handleEl.addEventListener("pointercancel", finish);
}

/* -------------------------------------------------------------------------- */
/* Address & Account Status Control Center                                    */
/* -------------------------------------------------------------------------- */

function statusClass(status) {
  if (status === "connected") return "status-connected";
  if (status === "expired" || status === "unreachable") return "status-warn";
  return "status-off";
}

function formatExpiryLabel(expiresAt) {
  if (!expiresAt) return null;
  const dt = new Date(expiresAt);
  if (Number.isNaN(dt.getTime())) return null;
  const diffMs = dt.getTime() - Date.now();
  if (diffMs <= 0) return { text: "Session expired — sign in again", urgent: true };
  const mins = Math.round(diffMs / 60000);
  if (mins < 60) return { text: `Expires in ${mins}m`, urgent: true };
  const hours = Math.round(mins / 60);
  if (hours < 2) return { text: `Expires in ~${hours}h`, urgent: true };
  if (hours < 48) return { text: `Expires in ${hours}h`, urgent: false };
  const days = Math.round(hours / 24);
  return { text: `Valid for ${days}d`, urgent: false };
}

function findSavedAddressById(platform, addressId) {
  if (!addressId || !state.status?.platforms) return null;
  const plat = state.status.platforms.find((p) => p.platform === platform);
  if (!plat) return null;
  return (plat.addresses || []).find((a) => a.address_id === addressId) || null;
}

function updateHeaderAddress() {
  const { swiggy, zomato, hint } = state.addresses;
  if (!swiggy && !zomato && !hint) {
    $("active-address-label").textContent = "Platform default";
    $("active-address-sub").textContent = "Address & accounts";
    return;
  }
  if (hint) {
    $("active-address-label").textContent = `Custom: ${hint}`;
    $("active-address-sub").textContent = "Applied to both platforms";
    return;
  }
  const swMatch = swiggy ? findSavedAddressById("swiggy", swiggy) : null;
  const zmMatch = zomato ? findSavedAddressById("zomato", zomato) : null;
  const swText = swiggy ? swMatch?.badge || swMatch?.display_name || swiggy : "Default";
  const zmText = zomato ? zmMatch?.badge || zmMatch?.display_name || zomato : "Default";
  $("active-address-label").textContent = `Swiggy: ${swText} · Zomato: ${zmText}`;
  const subParts = [];
  if (swMatch?.display_name) subParts.push(swMatch.display_name);
  if (zmMatch?.display_name && zmMatch.display_name !== swMatch?.display_name) {
    subParts.push(zmMatch.display_name);
  }
  $("active-address-sub").textContent = subParts.join(" · ") || "Per-platform selection";
}

function detectAddressMismatch(result) {
  if (state.addresses.swiggy && state.addresses.zomato) return null;
  const addrs = result?.resolved_addresses;
  if (!addrs || !addrs.swiggy || !addrs.zomato) return null;
  const sw = String(addrs.swiggy.display_name || addrs.swiggy.label || "").trim();
  const zm = String(addrs.zomato.display_name || addrs.zomato.label || "").trim();
  if (!sw || !zm || sw.toLowerCase() === zm.toLowerCase()) return null;
  return { swiggy: sw, zomato: zm };
}

function renderMismatchUI() {
  const mismatch = detectAddressMismatch(state.lastResult);
  const banner = $("address-mismatch-banner");
  if (!mismatch) {
    toggleHidden(banner, false);
    return;
  }
  $("address-mismatch-detail").textContent = `Swiggy: ${mismatch.swiggy} · Zomato: ${mismatch.zomato}`;
  toggleHidden(banner, true);
}

function renderStatus() {
  const data = state.status;
  if (!data) return;
  const byPlatform = Object.fromEntries((data.platforms || []).map((p) => [p.platform, p]));
  for (const [id, key] of [
    ["badge-swiggy", "swiggy"],
    ["badge-zomato", "zomato"],
  ]) {
    const p = byPlatform[key];
    const dot = $(id);
    dot.className = `mini-status-dot ${p ? statusClass(p.status) : "status-off"}`;
    dot.title = p ? `${p.display_name}: ${p.status.replaceAll("_", " ")}` : key;
  }

  toggleHidden($("zero-auth-notice"), !data.any_connected);
  updateHeaderAddress();

  const freshLabel = data.cached ? "Cached" : "Live";
  if (data.last_refreshed_at) {
    const dt = new Date(data.last_refreshed_at);
    const ts = Number.isNaN(dt.getTime()) ? data.last_refreshed_at : dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    $("status-refreshed-at").textContent = `${freshLabel} status · ${ts}`;
  } else {
    $("status-refreshed-at").textContent = `${freshLabel} status`;
  }

  const warn = $("refresh-warning");
  if (data.refresh_warning) {
    warn.textContent = data.refresh_warning;
    toggleHidden(warn, true);
  } else {
    toggleHidden(warn, false);
  }

  const list = $("platform-status-list");
  list.replaceChildren(
    ...(data.platforms || []).map((p) => {
      const exp = formatExpiryLabel(p.expires_at);
      const needsCmd = Boolean(p.login_command) || Boolean(exp?.urgent);
      const cmd = p.login_command || `bhookh auth login ${p.platform}`;
      return el(
        "div",
        { class: "platform-status-item" },
        el(
          "div",
          { class: "platform-status-top" },
          el("span", { class: "platform-status-name", text: p.display_name }),
          el(
            "div",
            { class: "platform-status-top" },
            el("span", { class: "status-badge", text: freshLabel }),
            el("span", { class: `status-badge ${statusClass(p.status)}`, text: p.status.replaceAll("_", " ") }),
          ),
        ),
        p.saved_addresses_count != null
          ? el("div", { class: "platform-status-detail", text: `${p.saved_addresses_count} saved address(es)` })
          : null,
        exp ? el("div", { class: `expiry-note${exp.urgent ? " is-urgent" : ""}`, text: exp.text }) : null,
        p.detail ? el("div", { class: "platform-status-detail", text: p.detail }) : null,
        needsCmd
          ? el(
              "div",
              { class: "copy-cmd-row" },
              el("code", { text: cmd }),
              el("button", {
                class: "btn-copy",
                type: "button",
                text: "Copy",
                onclick: (e) => copyText(cmd, e.currentTarget, `Copied: ${cmd}`),
              }),
            )
          : null,
      );
    }),
  );

  const addrList = $("saved-addresses-list");
  addrList.replaceChildren();
  for (const p of data.platforms || []) {
    const platKey = p.platform;
    const isSw = platKey === "swiggy";
    const saved = p.addresses || [];
    const defaultSelected = state.addresses[platKey] === null && !state.addresses.hint;

    const group = el(
      "div",
      {
        class: "address-platform-group",
        role: "radiogroup",
        "aria-label": `${p.display_name} saved addresses`,
        "data-platform": platKey,
      },
      el(
        "div",
        { class: "address-group-header" },
        el("span", {
          class: `platform-tag ${isSw ? "platform-tag-swiggy" : "platform-tag-zomato"}`,
          text: p.display_name,
        }),
        el("span", { class: "address-group-count", text: `${saved.length} saved` }),
      ),
      el(
        "button",
        {
          class: `address-option${defaultSelected ? " is-selected" : ""}`,
          type: "button",
          role: "radio",
          "aria-checked": String(defaultSelected),
          "data-platform": platKey,
          onclick: () => {
            saveAddresses({ ...state.addresses, [platKey]: null, hint: null });
            renderStatus();
            const activeRadio = $("saved-addresses-list").querySelector(
              `[role="radio"][data-platform="${platKey}"][aria-checked="true"]`,
            );
            if (activeRadio instanceof HTMLElement) activeRadio.focus();
            showToast(`${p.display_name}: Platform default`);
          },
        },
        el("span", { class: "address-opt-title", text: "Platform default" }),
        el("span", { class: "address-opt-desc", text: `Use ${p.display_name}'s default saved location` }),
      ),
    );

    for (const a of saved) {
      const selectable = a.has_native_id !== false;
      const selected = Boolean(selectable && !state.addresses.hint && state.addresses[platKey] === a.address_id);
      const title = a.building_or_society
        ? `${a.label} · ${a.building_or_society}`
        : a.display_name || a.label || "Saved";
      const subtitle = selectable
        ? a.formatted_address || a.display_name || a.address_id
        : `${a.formatted_address || a.display_name || "Saved address"} — unavailable (missing native address ID)`;

      group.append(
        el(
          "button",
          {
            class: `address-option${selected ? " is-selected" : ""}${selectable ? "" : " is-disabled"}`,
            type: "button",
            role: "radio",
            "aria-checked": String(selected),
            disabled: !selectable,
            "aria-disabled": selectable ? null : "true",
            "data-platform": platKey,
            "data-address-id": a.address_id,
            onclick: () => {
              if (!selectable) return;
              saveAddresses({ ...state.addresses, [platKey]: a.address_id, hint: null });
              renderStatus();
              const activeRadio = $("saved-addresses-list").querySelector(
                `[role="radio"][data-platform="${platKey}"][aria-checked="true"]`,
              );
              if (activeRadio instanceof HTMLElement) activeRadio.focus();
              showToast(`${p.display_name}: ${a.badge || a.display_name || a.label}`);
            },
          },
          el(
            "span",
            { class: "address-opt-head" },
            a.badge ? el("span", { class: "address-badge", text: a.badge }) : null,
            el("span", { class: "address-opt-title", text: title }),
            a.is_default ? el("span", { class: "address-default-pill", text: "Default" }) : null,
          ),
          el("span", { class: "address-opt-desc", text: subtitle }),
        ),
      );
    }

    if (!saved.length) {
      group.append(el("p", { class: "sheet-help", text: `No saved ${p.display_name} addresses returned yet.` }));
    }
    addrList.append(group);
  }
  if (!addrList.children.length) {
    addrList.append(el("p", { class: "sheet-help", text: "No saved addresses returned yet." }));
  }
  $("custom-address-input").value = state.addresses.hint || "";
  renderMismatchUI();
}

async function loadStatus() {
  try {
    const res = await fetch("/api/status", { headers: { Accept: "application/json" } });
    if (res.ok) {
      state.status = await res.json();
      renderStatus();
    }
  } catch {
    // Keep UI responsive offline
  }
}

async function refreshStatus(triggerBtn = null) {
  const btn = triggerBtn || $("refresh-status-btn");
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Checking…";
  try {
    const res = await fetch("/api/status/refresh", {
      method: "POST",
      headers: { Accept: "application/json" },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    state.status = await res.json();
    renderStatus();
    showToast("Account status refreshed");
  } catch (err) {
    const warn = $("refresh-warning");
    warn.textContent = `Could not refresh (${err?.message || "network error"}). Showing previous status.`;
    toggleHidden(warn, true);
    showToast("Could not refresh status");
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
}

/* -------------------------------------------------------------------------- */
/* Comparison Card View-Model, Key-Edge Explanation, Sorting & Share          */
/* -------------------------------------------------------------------------- */

function buildKeyEdgeText(comp, winnerPlatform) {
  const sw = comp.swiggy?.cost;
  const zm = comp.zomato?.cost;
  if (!sw || !zm) return null;
  const winCost = winnerPlatform === "swiggy" ? sw : zm;
  const loseCost = winnerPlatform === "swiggy" ? zm : sw;

  const components = [
    { label: "Delivery", diff: (parsePaise(loseCost.delivery_fee_inr) ?? 0n) - (parsePaise(winCost.delivery_fee_inr) ?? 0n) },
    { label: "Coupon", diff: (parsePaise(winCost.coupon?.discount_inr) ?? 0n) - (parsePaise(loseCost.coupon?.discount_inr) ?? 0n) },
    { label: "Discount / Waiver", diff: (parsePaise(winCost.other_discount_inr) ?? 0n) - (parsePaise(loseCost.other_discount_inr) ?? 0n) },
    { label: "Packaging", diff: (parsePaise(loseCost.packaging_fee_inr) ?? 0n) - (parsePaise(winCost.packaging_fee_inr) ?? 0n) },
    { label: "Surge fee", diff: (parsePaise(loseCost.surge_fee_inr) ?? 0n) - (parsePaise(winCost.surge_fee_inr) ?? 0n) },
    {
      label: "GST & platform fee",
      diff:
        ((parsePaise(loseCost.taxes_gst_inr) ?? 0n) + (parsePaise(loseCost.platform_fee_inr) ?? 0n)) -
        ((parsePaise(winCost.taxes_gst_inr) ?? 0n) + (parsePaise(winCost.platform_fee_inr) ?? 0n)),
    },
    { label: "Other charges", diff: (parsePaise(loseCost.other_charges_inr) ?? 0n) - (parsePaise(winCost.other_charges_inr) ?? 0n) },
    { label: "Item price", diff: (parsePaise(loseCost.item_subtotal_inr) ?? 0n) - (parsePaise(winCost.item_subtotal_inr) ?? 0n) },
    {
      label: "Rounding / adj.",
      diff:
        ((parsePaise(loseCost.rounding_adjustment_inr) ?? 0n) + (parsePaise(loseCost.reconciliation_diff_inr) ?? 0n)) -
        ((parsePaise(winCost.rounding_adjustment_inr) ?? 0n) + (parsePaise(winCost.reconciliation_diff_inr) ?? 0n)),
    },
  ];

  const sortedFav = components.filter((c) => c.diff > 0n).sort((a, b) => (b.diff > a.diff ? 1 : -1));
  const sortedOpp = components.filter((c) => c.diff <= -1000n).sort((a, b) => (a.diff < b.diff ? -1 : 1));
  if (!sortedFav.length) return null;
  const top = sortedFav[0];
  let text = `${top.label} saved ${formatPaise(top.diff)}`;
  if (sortedOpp.length) {
    text += ` (despite ${formatPaise(absBigInt(sortedOpp[0].diff))} higher ${sortedOpp[0].label.toLowerCase()})`;
  }
  return text;
}

function buildComparisonVM(comp) {
  const swAvail = comp.swiggy?.status === "available" && Boolean(comp.swiggy?.cost);
  const zmAvail = comp.zomato?.status === "available" && Boolean(comp.zomato?.cost);
  const swMissing = comp.swiggy?.missing_items || [];
  const zmMissing = comp.zomato?.missing_items || [];
  const swUnavailItems = (comp.swiggy?.items || []).filter((i) => i.available === false);
  const zmUnavailItems = (comp.zomato?.items || []).filter((i) => i.available === false);
  const isIncomplete = swMissing.length + zmMissing.length + swUnavailItems.length + zmUnavailItems.length > 0;

  let outcome = "single";
  let winnerPlatform = null;
  const swTotal = swAvail ? parsePaise(comp.swiggy.cost.final_payable_inr) : null;
  const zmTotal = zmAvail ? parsePaise(comp.zomato.cost.final_payable_inr) : null;
  const savingsPaise = parsePaise(comp.savings_inr);

  if (isIncomplete && (swAvail || zmAvail)) {
    outcome = "incomplete";
  } else if (swAvail && zmAvail && (comp.cheaper_platform === "swiggy" || comp.cheaper_platform === "zomato")) {
    outcome = "winner";
    winnerPlatform = comp.cheaper_platform;
  } else if (swAvail && zmAvail && savingsPaise === 0n) {
    outcome = "tie";
  }

  let savingsPct = null;
  if (outcome === "winner" && swTotal != null && zmTotal != null && savingsPaise != null) {
    const higher = swTotal > zmTotal ? swTotal : zmTotal;
    if (higher > 0n) savingsPct = Number((savingsPaise * 100n + higher / 2n) / higher);
  }

  const duelShare =
    swTotal != null && zmTotal != null && swTotal + zmTotal > 0n
      ? {
          swiggyPct: Number((swTotal * 100n) / (swTotal + zmTotal)),
          zomatoPct: Number((zmTotal * 100n) / (swTotal + zmTotal)),
        }
      : null;

  const warningSet = new Set();
  for (const w of comp.variant_mismatch_warnings || []) warningSet.add(w);
  for (const item of [...(comp.swiggy?.items || []), ...(comp.zomato?.items || [])]) {
    if (item.variant_mismatch_note) warningSet.add(item.variant_mismatch_note);
  }

  const hoistedWarnings = [...warningSet];
  const minTotal =
    swTotal != null && zmTotal != null
      ? swTotal < zmTotal
        ? swTotal
        : zmTotal
      : swTotal ?? zmTotal ?? 999999999n;
  const minEta = Math.min(parseEtaMinutes(comp.swiggy?.eta_minutes), parseEtaMinutes(comp.zomato?.eta_minutes));

  return {
    comp,
    swAvail,
    zmAvail,
    outcome,
    winnerPlatform,
    savingsPaise,
    savingsPct,
    foodHint: outcome === "winner" ? foodEquivHint(savingsPaise) : null,
    keyEdgeText: outcome === "winner" ? buildKeyEdgeText(comp, winnerPlatform) : null,
    duelShare,
    hoistedWarnings,
    missingSw: swMissing,
    missingZm: zmMissing,
    unavailItemsSw: swUnavailItems,
    unavailItemsZm: zmUnavailItems,
    sortKeys: {
      savingsDesc: outcome === "winner" && savingsPaise != null ? savingsPaise : -1n,
      lowestTotalAsc: minTotal,
      fastestEtaAsc: minEta,
    },
  };
}

function buildShareSummary(vm) {
  const { comp, outcome, winnerPlatform, savingsPaise } = vm;
  const title = comp.canonical_restaurant_name + (comp.branch_locality ? ` (${comp.branch_locality})` : "");
  const swPrice = comp.swiggy?.cost ? formatINR(comp.swiggy.cost.final_payable_inr) : null;
  const zmPrice = comp.zomato?.cost ? formatINR(comp.zomato.cost.final_payable_inr) : null;

  if (outcome === "winner") {
    const winName = winnerPlatform === "swiggy" ? "Swiggy" : "Zomato";
    const winTotal = winnerPlatform === "swiggy" ? swPrice : zmPrice;
    const loseTotal = winnerPlatform === "swiggy" ? zmPrice : swPrice;
    const winQuote = comp[winnerPlatform];
    const url = winQuote?.status === "available" ? safeCartUrl(winnerPlatform, winQuote.cart_url) : null;
    return `${title}: ${winName} is cheaper at ${winTotal} vs ${loseTotal} — save ${formatPaise(savingsPaise)} on Bhookh!${url ? `\n${url}` : ""}`;
  }
  if (outcome === "tie") {
    const swEta = comp.swiggy?.eta_minutes || "—";
    const zmEta = comp.zomato?.eta_minutes || "—";
    return `${title}: Exact tie at ${swPrice} on Swiggy (${swEta}) and Zomato (${zmEta}) — compared on Bhookh.`;
  }
  if (outcome === "incomplete") {
    return `${title}: Partial comparison (missing/out-of-stock items). Swiggy: ${swPrice || "unavailable"} · Zomato: ${zmPrice || "unavailable"}.`;
  }
  const availPlatform = vm.swAvail ? "swiggy" : vm.zmAvail ? "zomato" : null;
  if (!availPlatform) return `${title}: Currently unavailable on Swiggy and Zomato.`;
  const other = availPlatform === "swiggy" ? "zomato" : "swiggy";
  const otherStatus = STATUS_LABELS[comp[other]?.status] || "unavailable";
  return `${title}: ${availPlatform === "swiggy" ? "Swiggy" : "Zomato"} is ${availPlatform === "swiggy" ? swPrice : zmPrice} (${other === "swiggy" ? "Swiggy" : "Zomato"}: ${otherStatus}).`;
}

async function shareComparison(vm) {
  const text = buildShareSummary(vm);
  if (navigator.share) {
    try {
      await navigator.share({ title: vm.comp.canonical_restaurant_name, text });
      showToast("Deal shared!");
      return;
    } catch (err) {
      if (err?.name === "AbortError") return;
    }
  }
  await copyText(text, null, "Deal summary copied!");
}

function fssaiMarker(isVeg) {
  if (isVeg === true) return el("span", { class: "fssai-mark fssai-veg", "aria-label": "Vegetarian", title: "Veg" });
  if (isVeg === false) return el("span", { class: "fssai-mark fssai-nonveg", "aria-label": "Non-vegetarian", title: "Non-veg" });
  return null;
}

function renderPlatformQuote(q, isWinner) {
  const isSw = q.platform === "swiggy";
  const displayName = isSw ? "Swiggy" : "Zomato";
  const col = el(
    "div",
    { class: `quote-col ${isSw ? "is-swiggy" : "is-zomato"}${isWinner ? " is-winner" : ""}` },
    el(
      "div",
      { class: "platform-head" },
      el("span", { class: `platform-tag ${isSw ? "platform-tag-swiggy" : "platform-tag-zomato"}`, text: displayName }),
      isWinner ? el("span", { class: "winner-pill", text: "Cheaper" }) : null,
    ),
  );

  if (q.status !== "available" || !q.cost) {
    const label = STATUS_LABELS[q.status] || q.status.replaceAll("_", " ");
    const cmd = `bhookh auth login ${q.platform}`;
    col.append(
      el(
        "div",
        { class: "quote-unavail" },
        el("strong", { text: label }),
        el("span", { text: q.status_reason || `${displayName} quote unavailable right now.` }),
        q.status === "auth_required"
          ? el(
              "div",
              { class: "copy-cmd-row" },
              el("code", { text: cmd }),
              el("button", { class: "btn-copy", type: "button", text: "Copy", onclick: (e) => copyText(cmd, e.currentTarget, `Copied: ${cmd}`) }),
            )
          : null,
      ),
      el("span", { class: "cart-btn cart-btn-disabled", text: "Unavailable" }),
    );
    return col;
  }

  const metaParts = [
    q.rating != null ? `★ ${q.rating}` : null,
    q.eta_minutes || null,
    q.distance_km != null ? `${q.distance_km} km` : null,
  ].filter(Boolean);
  col.append(el("div", { class: "quote-meta-row", text: metaParts.join(" · ") || "Live estimate" }));

  const discountPaise = parsePaise(q.cost.coupon?.discount_inr) ?? 0n;
  const finalPaise = parsePaise(q.cost.final_payable_inr);
  const priceRow = el("div", { class: "quote-price-row" }, renderPrice(q.cost.final_payable_inr, "quote-price"));
  if (discountPaise > 0n && finalPaise != null) {
    priceRow.append(el("span", { class: "quote-price-strike", text: formatPaise(finalPaise + discountPaise) }));
  }
  col.append(priceRow);

  if (q.cost.coupon && discountPaise > 0n) {
    col.append(
      el(
        "div",
        { class: "coupon-ticket" },
        el("span", { class: "coupon-code", text: q.cost.coupon.code }),
        el("span", { text: `−${formatINR(q.cost.coupon.discount_inr)}${q.cost.coupon.description ? ` · ${q.cost.coupon.description}` : ""}` }),
      ),
    );
  }

  // Hoist unavailable items above collapsed available items
  const allItems = q.items || [];
  const unavailItems = allItems.filter((it) => it.available === false);
  const availItems = allItems.filter((it) => it.available !== false);

  if (q.missing_items?.length) {
    col.append(el("div", { class: "warning-pill warning-pill-missing", text: `Missing: ${q.missing_items.join(", ")}` }));
  }

  if (unavailItems.length || availItems.length) {
    const ul = el("ul", { class: "quote-items" });
    const renderItemLi = (it) =>
      el(
        "li",
        { class: `quote-item${it.available === false ? " quote-item-unavail" : ""}` },
        fssaiMarker(it.is_veg),
        el("span", {
          text: `${it.quantity}× ${it.platform_item_name}${it.variant ? ` (${it.variant})` : ""} — ${formatINR(it.unit_price_inr)}${it.available === false ? " (Out of stock)" : ""}`,
        }),
      );

    for (const it of unavailItems) ul.append(renderItemLi(it));
    const visibleAvail = availItems.slice(0, 2);
    const hiddenAvail = availItems.slice(2);
    for (const it of visibleAvail) ul.append(renderItemLi(it));
    col.append(ul);

    if (hiddenAvail.length) {
      let expanded = false;
      const hiddenNodes = hiddenAvail.map(renderItemLi);
      const toggleBtn = el("button", {
        class: "expand-items-btn",
        type: "button",
        "aria-expanded": "false",
        text: `+${hiddenAvail.length} more item${hiddenAvail.length > 1 ? "s" : ""}`,
        onclick: () => {
          expanded = !expanded;
          toggleBtn.setAttribute("aria-expanded", String(expanded));
          if (expanded) {
            for (const hn of hiddenNodes) ul.append(hn);
            toggleBtn.textContent = "Show fewer items";
          } else {
            for (const hn of hiddenNodes) hn.remove();
            toggleBtn.textContent = `+${hiddenAvail.length} more item${hiddenAvail.length > 1 ? "s" : ""}`;
          }
        },
      });
      col.append(toggleBtn);
    }
  }

  const url = safeCartUrl(q.platform, q.cart_url);
  col.append(
    url
      ? el("a", {
          class: `cart-btn ${isSw ? "cart-btn-swiggy" : "cart-btn-zomato"}`,
          href: url,
          target: "_blank",
          rel: "noopener noreferrer",
          text: `Open ${displayName} cart`,
        })
      : el("span", { class: "cart-btn cart-btn-disabled", text: "Cart link unavailable" }),
  );
  return col;
}

function renderComparisonCard(vm) {
  const { comp, outcome, winnerPlatform, savingsPaise, savingsPct, foodHint, keyEdgeText, duelShare, hoistedWarnings } = vm;

  let verdictEl = null;
  if (outcome === "winner") {
    const winName = winnerPlatform === "swiggy" ? "Swiggy Food" : "Zomato";
    const pctText = savingsPct != null && savingsPct > 0 ? ` (${savingsPct}%)` : "";
    verdictEl = el(
      "div",
      { class: "verdict-banner verdict-winner" },
      el(
        "div",
        { class: "verdict-headline" },
        el("span", { text: `${winName} wins` }),
        el("span", { class: "verdict-savings", text: `Save ${formatPaise(savingsPaise)}${pctText}` }),
      ),
      keyEdgeText || foodHint
        ? el("div", { class: "verdict-detail", text: [keyEdgeText, foodHint].filter(Boolean).join(" · ") })
        : null,
    );
  } else if (outcome === "tie") {
    const swEta = parseEtaMinutes(comp.swiggy?.eta_minutes);
    const zmEta = parseEtaMinutes(comp.zomato?.eta_minutes);
    const faster = swEta < zmEta ? `Swiggy is faster (${comp.swiggy.eta_minutes})` : zmEta < swEta ? `Zomato is faster (${comp.zomato.eta_minutes})` : "Similar delivery time";
    verdictEl = el(
      "div",
      { class: "verdict-banner verdict-tie" },
      el("div", { class: "verdict-headline" }, el("span", { text: "Exact price tie" }), el("span", { text: faster })),
    );
  } else if (outcome === "incomplete") {
    verdictEl = el(
      "div",
      { class: "verdict-banner verdict-incomplete" },
      el("div", { class: "verdict-headline", text: "Incomplete cart — winner paused" }),
      el("div", { class: "verdict-detail", text: "One or more items are missing or out of stock." }),
    );
  }

  const duelEl = duelShare
    ? el(
        "div",
        { class: "duel-bar-wrap", "aria-hidden": "true" },
        el(
          "div",
          { class: "duel-bar" },
          el("div", { class: "duel-seg-swiggy", style: `width:${duelShare.swiggyPct}%` }),
          el("div", { class: "duel-seg-zomato", style: `width:${duelShare.zomatoPct}%` }),
        ),
        el(
          "div",
          { class: "duel-labels" },
          el("span", { text: `Swiggy · ${formatINR(comp.swiggy.cost.final_payable_inr)}` }),
          el("span", { text: `Zomato · ${formatINR(comp.zomato.cost.final_payable_inr)}` }),
        ),
      )
    : null;

  return el(
    "article",
    { class: "cmp-card" },
    el(
      "div",
      { class: "cmp-header" },
      el(
        "div",
        { class: "cmp-title-wrap" },
        el("h3", { class: "cmp-title", text: comp.canonical_restaurant_name }),
        comp.branch_locality ? el("div", { class: "cmp-locality", text: comp.branch_locality }) : null,
      ),
      el("button", {
        class: "share-btn",
        type: "button",
        "aria-label": `Share ${comp.canonical_restaurant_name} comparison`,
        text: "Share",
        onclick: () => shareComparison(vm),
      }),
    ),
    verdictEl,
    duelEl,
    hoistedWarnings.length
      ? el("div", { class: "warning-stack" }, hoistedWarnings.map((w) => el("div", { class: "warning-pill", text: `⚠ ${w}` })))
      : null,
    el(
      "div",
      { class: "quote-grid" },
      renderPlatformQuote(comp.swiggy, outcome === "winner" && winnerPlatform === "swiggy"),
      renderPlatformQuote(comp.zomato, outcome === "winner" && winnerPlatform === "zomato"),
    ),
    el("button", {
      class: "bill-toggle",
      type: "button",
      text: "Compare full bill",
      onclick: (e) => openReceipt(comp, e.currentTarget),
    }),
  );
}

/* -------------------------------------------------------------------------- */
/* Itemized Receipt Builder (Exact Integer-Paise Reconciliation)              */
/* -------------------------------------------------------------------------- */

function receiptCell(paise, opts = {}) {
  const { isDelivery = false, lower = false, flagged = false, sub = null, negative = false } = opts;
  const td = el("td", { class: `${lower ? "receipt-cell-lower" : ""} ${flagged ? "receipt-cell-flag" : ""}`.trim() });
  if (paise == null) {
    td.textContent = "—";
    return td;
  }
  if (isDelivery && paise === 0n) {
    td.append(el("span", { class: "free-badge", text: "FREE" }));
    return td;
  }
  if (paise === 0n) {
    td.textContent = "—";
    return td;
  }
  td.append(el("span", { text: negative ? `−${formatPaise(paise)}` : formatPaise(paise) }));
  if (sub) td.append(el("span", { class: "receipt-sublabel", text: sub }));
  return td;
}

function openReceipt(comp, triggerEl) {
  $("bill-sheet-title").textContent = comp.canonical_restaurant_name;
  $("bill-sheet-subtitle").textContent = comp.branch_locality || "Side-by-side itemized bill";
  const body = $("bill-sheet-body");
  const footer = $("bill-sheet-footer");

  const sw = comp.swiggy?.status === "available" ? comp.swiggy.cost : null;
  const zm = comp.zomato?.status === "available" ? comp.zomato.cost : null;

  const val = (cost, key) => (cost ? parsePaise(cost[key]) ?? 0n : null);
  const sumTaxPlatform = (cost) =>
    cost ? (parsePaise(cost.taxes_gst_inr) ?? 0n) + (parsePaise(cost.platform_fee_inr) ?? 0n) : null;
  const couponVal = (cost) => (cost ? parsePaise(cost.coupon?.discount_inr) ?? 0n : null);

  const calcDiff = (cost) => {
    if (!cost) return 0n;
    const subtotal =
      (parsePaise(cost.item_subtotal_inr) ?? 0n) +
      (parsePaise(cost.packaging_fee_inr) ?? 0n) +
      (parsePaise(cost.delivery_fee_inr) ?? 0n) +
      (parsePaise(cost.surge_fee_inr) ?? 0n) +
      (parsePaise(cost.taxes_gst_inr) ?? 0n) +
      (parsePaise(cost.platform_fee_inr) ?? 0n) +
      (parsePaise(cost.other_charges_inr) ?? 0n) -
      (parsePaise(cost.coupon?.discount_inr) ?? 0n) -
      (parsePaise(cost.other_discount_inr) ?? 0n) +
      (parsePaise(cost.rounding_adjustment_inr) ?? 0n);
    const final = parsePaise(cost.final_payable_inr) ?? 0n;
    return final - subtotal;
  };

  const rows = [
    { label: "Items", sw: val(sw, "item_subtotal_inr"), zm: val(zm, "item_subtotal_inr") },
    { label: "Packaging", sw: val(sw, "packaging_fee_inr"), zm: val(zm, "packaging_fee_inr") },
    { label: "Delivery", sw: val(sw, "delivery_fee_inr"), zm: val(zm, "delivery_fee_inr"), isDelivery: true },
  ];

  const swSurge = val(sw, "surge_fee_inr");
  const zmSurge = val(zm, "surge_fee_inr");
  if ((swSurge ?? 0n) > 0n || (zmSurge ?? 0n) > 0n) {
    rows.push({ label: "Surge / Rain", sw: swSurge, zm: zmSurge, isSurge: true });
  }

  rows.push({ label: "GST & platform fee", sw: sumTaxPlatform(sw), zm: sumTaxPlatform(zm) });

  const swOtherCharges = val(sw, "other_charges_inr");
  const zmOtherCharges = val(zm, "other_charges_inr");
  if ((swOtherCharges ?? 0n) > 0n || (zmOtherCharges ?? 0n) > 0n) {
    rows.push({ label: "Other charges", sw: swOtherCharges, zm: zmOtherCharges });
  }

  rows.push({
    label: "Coupon",
    sw: couponVal(sw),
    zm: couponVal(zm),
    negative: true,
    swSub: sw?.coupon ? `${sw.coupon.code}` : null,
    zmSub: zm?.coupon ? `${zm.coupon.code}` : null,
  });

  const swOtherDisc = val(sw, "other_discount_inr");
  const zmOtherDisc = val(zm, "other_discount_inr");
  if ((swOtherDisc ?? 0n) > 0n || (zmOtherDisc ?? 0n) > 0n) {
    rows.push({
      label: "Discount / Waiver",
      sw: swOtherDisc,
      zm: zmOtherDisc,
      negative: true,
      swSub: sw?.other_discount_label || null,
      zmSub: zm?.other_discount_label || null,
    });
  }

  const swRound = val(sw, "rounding_adjustment_inr");
  const zmRound = val(zm, "rounding_adjustment_inr");
  if ((swRound ?? 0n) !== 0n || (zmRound ?? 0n) !== 0n) {
    rows.push({ label: "Rounding", sw: swRound, zm: zmRound });
  }

  const swDiff = sw?.reconciliation_diff_inr != null ? parsePaise(sw.reconciliation_diff_inr) : sw ? calcDiff(sw) : null;
  const zmDiff = zm?.reconciliation_diff_inr != null ? parsePaise(zm.reconciliation_diff_inr) : zm ? calcDiff(zm) : null;
  if ((swDiff ?? 0n) !== 0n || (zmDiff ?? 0n) !== 0n) {
    rows.push({ label: "Unexplained adjustment", sw: sw ? swDiff : null, zm: zm ? zmDiff : null });
  }

  const tbody = el("tbody");
  for (const r of rows) {
    const both = r.sw != null && r.zm != null;
    const diff = both ? absBigInt(r.sw - r.zm) : 0n;
    const swLower = both && (r.negative ? r.sw > r.zm : r.sw < r.zm);
    const zmLower = both && (r.negative ? r.zm > r.sw : r.zm < r.sw);
    const swFlag = Boolean(r.isSurge && (r.sw ?? 0n) > 0n) || (both && !r.negative && r.sw - r.zm >= 1000n);
    const zmFlag = Boolean(r.isSurge && (r.zm ?? 0n) > 0n) || (both && !r.negative && r.zm - r.sw >= 1000n);

    tbody.append(
      el(
        "tr",
        {},
        el("td", { class: "receipt-row-label", text: r.label }),
        receiptCell(r.sw, { isDelivery: r.isDelivery, lower: swLower, flagged: swFlag && diff > 0n, negative: r.negative, sub: r.swSub }),
        receiptCell(r.zm, { isDelivery: r.isDelivery, lower: zmLower, flagged: zmFlag && diff > 0n, negative: r.negative, sub: r.zmSub }),
      ),
    );
  }

  const swFinal = val(sw, "final_payable_inr");
  const zmFinal = val(zm, "final_payable_inr");
  const bothFinal = swFinal != null && zmFinal != null;
  tbody.append(
    el(
      "tr",
      { class: "receipt-row-total" },
      el("td", { class: "receipt-row-label", text: "To pay" }),
      receiptCell(swFinal, { lower: bothFinal && swFinal < zmFinal }),
      receiptCell(zmFinal, { lower: bothFinal && zmFinal < swFinal }),
    ),
  );

  const table = el(
    "table",
    { class: "receipt-table" },
    el("thead", {}, el("tr", {}, el("th", { text: "Charge" }), el("th", { text: "Swiggy" }), el("th", { text: "Zomato" }))),
    tbody,
  );

  const thresholdNotes = [];
  if (sw?.nearby_threshold_offer) thresholdNotes.push(`Swiggy tip: ${sw.nearby_threshold_offer}`);
  if (zm?.nearby_threshold_offer) thresholdNotes.push(`Zomato tip: ${zm.nearby_threshold_offer}`);

  body.replaceChildren(
    table,
    el("p", { class: "receipt-legend", text: "Green indicates lower cost for that line · Amber flags surge or ≥₹10 higher charge." }),
    ...thresholdNotes.map((note) => el("div", { class: "threshold-callout", text: note })),
  );

  footer.replaceChildren();
  for (const [key, label] of [
    ["swiggy", "Swiggy"],
    ["zomato", "Zomato"],
  ]) {
    const q = comp[key];
    const url = q?.status === "available" ? safeCartUrl(key, q.cart_url) : null;
    footer.append(
      url
        ? el("a", {
            class: `cart-btn ${key === "swiggy" ? "cart-btn-swiggy" : "cart-btn-zomato"}`,
            href: url,
            target: "_blank",
            rel: "noopener noreferrer",
            text: `Open ${label}`,
          })
        : el("span", { class: "cart-btn cart-btn-disabled", text: `${label} unavailable` }),
    );
  }

  openDialog("bill-sheet", triggerEl);
}

/* -------------------------------------------------------------------------- */
/* Results Rendering, Sorting & Sticky Verdict Dock                           */
/* -------------------------------------------------------------------------- */

function getSortedVMs() {
  const vms = (state.lastResult?.comparisons || []).map(buildComparisonVM);
  if (state.sortMode === "total") {
    vms.sort((a, b) => (a.sortKeys.lowestTotalAsc < b.sortKeys.lowestTotalAsc ? -1 : a.sortKeys.lowestTotalAsc > b.sortKeys.lowestTotalAsc ? 1 : 0));
  } else if (state.sortMode === "eta") {
    vms.sort((a, b) => a.sortKeys.fastestEtaAsc - b.sortKeys.fastestEtaAsc);
  } else {
    vms.sort((a, b) => (b.sortKeys.savingsDesc > a.sortKeys.savingsDesc ? 1 : b.sortKeys.savingsDesc < a.sortKeys.savingsDesc ? -1 : 0));
  }
  return vms;
}

function updateVerdictDock(topVM) {
  const dock = $("verdict-dock");
  const cta = $("verdict-dock-cta");
  if (!topVM || topVM.outcome !== "winner") {
    dock.dataset.eligible = "false";
    toggleHidden(dock, false);
    return;
  }
  const winName = topVM.winnerPlatform === "swiggy" ? "Swiggy" : "Zomato";
  const winQuote = topVM.comp[topVM.winnerPlatform];
  const url = winQuote?.status === "available" ? safeCartUrl(topVM.winnerPlatform, winQuote.cart_url) : null;
  $("verdict-dock-title").textContent = `${topVM.comp.canonical_restaurant_name}`;
  $("verdict-dock-meta").textContent = `${winName} ${formatINR(winQuote?.cost?.final_payable_inr)} · Save ${formatPaise(topVM.savingsPaise)}`;
  if (url) {
    cta.href = url;
    cta.textContent = `Open ${winName}`;
    toggleHidden(cta, true);
  } else {
    cta.removeAttribute("href");
    toggleHidden(cta, false);
  }
  dock.dataset.eligible = "true";
  syncVerdictDockVisibility();
}

function syncVerdictDockVisibility() {
  const dock = $("verdict-dock");
  const eligible = dock.dataset.eligible === "true";
  const shouldShow = eligible && !state.topCardVisible && !state.activeDialog && !state.inputFocused && !state.race.active;
  toggleHidden(dock, shouldShow);
}

function observeTopCard() {
  if (state.topCardObserver) state.topCardObserver.disconnect();
  const firstCard = $("results-section").querySelector(".cmp-card");
  if (!firstCard || !("IntersectionObserver" in window)) {
    state.topCardVisible = true;
    syncVerdictDockVisibility();
    return;
  }
  state.topCardObserver = new IntersectionObserver(
    (entries) => {
      state.topCardVisible = entries[0]?.isIntersecting ?? true;
      syncVerdictDockVisibility();
    },
    { threshold: 0.15 },
  );
  state.topCardObserver.observe(firstCard);
}

function renderResolvedAddressBar(resolvedAddresses) {
  const bar = $("resolved-address-bar");
  bar.replaceChildren();
  const entries = ["swiggy", "zomato"]
    .map((key) => [key, resolvedAddresses?.[key]])
    .filter(([, info]) => Boolean(info));
  if (!entries.length) {
    toggleHidden(bar, false);
    return false;
  }

  const itemsRow = el("div", { class: "resolved-address-items" });
  const warnings = [];
  for (const [key, info] of entries) {
    const platName = key === "swiggy" ? "Swiggy Food" : "Zomato";
    const name = info.display_name || info.label || info.address_id || "Saved address";
    itemsRow.append(
      el(
        "span",
        { class: "resolved-address-item" },
        el("span", { class: "resolved-address-platform", text: `${platName}:` }),
        el("span", { text: name }),
        info.badge ? el("span", { class: "address-badge", text: info.badge }) : null,
        info.used_default ? el("span", { class: "resolved-address-default", text: "(default)" }) : null,
      ),
    );
    if (info.warning) {
      warnings.push(el("div", { class: "resolved-address-warning", text: `⚠ ${platName}: ${info.warning}` }));
    }
  }
  bar.append(itemsRow, ...warnings);
  toggleHidden(bar, true);
  return true;
}

function renderAmbiguousCandidates(ambiguousAddresses) {
  const mount = $("clarification-candidates");
  if (!mount) return;
  mount.replaceChildren();
  const entries = ["swiggy", "zomato"]
    .map((key) => [key, ambiguousAddresses?.[key]])
    .filter(([, list]) => Array.isArray(list) && list.length > 0);
  if (!entries.length) {
    toggleHidden(mount, false);
    return;
  }

  for (const [platform, candidates] of entries) {
    const platName = platform === "swiggy" ? "Swiggy Food" : "Zomato";
    const listEl = el("div", { class: "ambiguity-candidate-list" });
    for (const c of candidates) {
      const selectable = c.has_native_id !== false;
      const subtitle = selectable
        ? c.formatted_address || c.display_name || c.address_id
        : `${c.formatted_address || c.display_name || "Saved address"} — unavailable (missing native address ID)`;
      listEl.append(
        el(
          "button",
          {
            class: `ambiguity-candidate-btn${selectable ? "" : " is-disabled"}`,
            type: "button",
            disabled: !selectable,
            "aria-disabled": selectable ? null : "true",
            "data-platform": platform,
            "data-address-id": c.address_id,
            onclick: () => {
              if (!selectable) return;
              saveAddresses({ ...state.addresses, [platform]: c.address_id, hint: null });
              if (state.status) renderStatus();
              showToast(`Selected ${platName}: ${c.badge || c.display_name || c.label}`);
              runComparison(state.lastQuery || $("query-input").value, null);
            },
          },
          el(
            "span",
            { class: "address-opt-head" },
            c.badge ? el("span", { class: "address-badge", text: c.badge }) : null,
            el("span", { class: "address-opt-title", text: c.display_name || c.label || "Saved" }),
          ),
          el("span", { class: "address-opt-desc", text: subtitle }),
        ),
      );
    }
    mount.append(
      el(
        "div",
        { class: "ambiguity-group" },
        el("div", { class: "ambiguity-group-title", text: `Choose ${platName} address` }),
        listEl,
      ),
    );
  }
  toggleHidden(mount, true);
}

function renderResults(res, announce = false) {
  stopRaceTimer();
  state.race.active = false;
  state.race.runKey = null;
  state.lastResult = res;

  toggleHidden($("idle-prompt"), false);
  toggleHidden($("recent-section"), false);
  toggleHidden($("progress-section"), false);
  toggleHidden($("skeleton-section"), false);
  toggleHidden($("error-banner"), false);

  $("disclaimer-text").textContent = res.disclaimer || DEFAULT_DISCLAIMER;
  toggleHidden($("disclaimer-box"), true);

  if (res.read_only_refusal) {
    $("refusal-message").textContent = res.read_only_refusal;
    toggleHidden($("refusal-banner"), true);
  } else {
    toggleHidden($("refusal-banner"), false);
  }

  if (res.clarification_needed) {
    state.priorContext = state.lastQuery;
    $("clarification-question").textContent = res.clarification_question || "Could you clarify your request?";
    $("clarification-input").value = "";
    renderAmbiguousCandidates(res.ambiguous_addresses);
    toggleHidden($("clarification-error"), false);
    toggleHidden($("clarification-card"), true);
  } else {
    state.priorContext = null;
    renderAmbiguousCandidates(null);
    toggleHidden($("clarification-card"), false);
  }

  const notices = $("notices-section");
  notices.replaceChildren(...(res.partial_availability_notices || []).map((n) => el("div", { class: "notice-pill", text: n })));
  toggleHidden(notices, notices.children.length > 0);

  renderMismatchUI();

  const hasResolved = renderResolvedAddressBar(res.resolved_addresses);

  const list = $("results-section");
  list.replaceChildren();
  const vms = getSortedVMs();
  toggleHidden($("sort-bar"), vms.length > 1);
  toggleHidden($("results-toolbar"), vms.length > 1 || hasResolved);

  if (vms.length) {
    list.append(...vms.map(renderComparisonCard));
    toggleHidden(list, true);
    updateVerdictDock(vms[0]);
    observeTopCard();
    if (announce) {
      const top = vms[0];
      if (top.outcome === "winner") {
        announceSR(
          `${vms.length} comparison ready. Best deal: ${top.comp.canonical_restaurant_name}, ${top.winnerPlatform === "swiggy" ? "Swiggy" : "Zomato"} saves ${formatPaise(top.savingsPaise)}.`,
        );
      } else {
        announceSR(`${vms.length} comparison results ready.`);
      }
    }
  } else if (!res.clarification_needed && !res.read_only_refusal) {
    list.append(el("div", { class: "empty-results", text: "No matching restaurant quotes found. Try broadening your search." }));
    toggleHidden(list, true);
    updateVerdictDock(null);
  } else {
    toggleHidden(list, false);
    updateVerdictDock(null);
  }
}

/* -------------------------------------------------------------------------- */
/* Order-Independent Parallel Live Race Progress                              */
/* -------------------------------------------------------------------------- */

function updateLaneUI(platform, laneState, status = null, label = null) {
  const lane = state.race.lanes[platform];
  lane.state = laneState;
  lane.status = status;
  lane.label = label || (laneState === "checking" ? "Checking…" : laneState === "waiting" ? "Queued" : STATUS_LABELS[status] || "Done");

  const node = $(`lane-${platform}`);
  node.setAttribute("data-state", lane.state);
  if (lane.status) node.setAttribute("data-status", lane.status);
  else node.removeAttribute("data-status");
  $(`lane-${platform}-status`).textContent = lane.label;
}

function stopRaceTimer() {
  if (state.race.timerId) {
    clearInterval(state.race.timerId);
    state.race.timerId = null;
  }
}

function startRaceTimer() {
  stopRaceTimer();
  state.race.startedAtMs = Date.now();
  state.race.elapsedSec = 0;
  state.race.cueIndex = 0;
  $("race-elapsed").textContent = "0s";
  $("race-cue").textContent = RACE_CUES[0];
  toggleHidden($("race-wait-note"), false);

  state.race.timerId = setInterval(() => {
    const sec = Math.floor((Date.now() - state.race.startedAtMs) / 1000);
    state.race.elapsedSec = sec;
    $("race-elapsed").textContent = `${sec}s`;
    if (sec >= 22) {
      $("race-wait-note").textContent = "Taking longer than usual — you can keep waiting for live prices or tap Cancel.";
      toggleHidden($("race-wait-note"), true);
    } else if (sec >= 8) {
      $("race-wait-note").textContent = "Peak-hour checks can take a few extra seconds on live carts.";
      toggleHidden($("race-wait-note"), true);
    }
    if (sec > 0 && sec % 4 === 0) {
      state.race.cueIndex = (state.race.cueIndex + 1) % RACE_CUES.length;
      $("race-cue").textContent = RACE_CUES[state.race.cueIndex];
    }
  }, 1000);
}

function cancelComparison() {
  if (!state.race.active && !state.race.ctrl) return;
  if (state.race.ctrl) state.race.ctrl.abort();
  stopRaceTimer();
  state.race.active = false;
  state.race.ctrl = null;
  state.race.runKey = null;

  toggleHidden($("progress-section"), false);
  toggleHidden($("skeleton-section"), false);
  resetFeedbackUI();
  if (state.race.previousSnapshot) {
    renderResults(state.race.previousSnapshot, false);
  } else {
    toggleHidden($("idle-prompt"), true);
    renderRecent();
  }
  showToast("Comparison cancelled — query preserved");
}

function handleProgressEvent(payload) {
  const stage = payload.stage;
  if (stage === "parsing") {
    $("progress-message").textContent = payload.message || "Understanding your craving…";
    $("progress-sub").textContent = "Launching Swiggy & Zomato checks in parallel";
    updateLaneUI("swiggy", "checking", null, "Checking…");
    updateLaneUI("zomato", "checking", null, "Checking…");
    return;
  }

  if (payload.platform === "swiggy" || payload.platform === "zomato") {
    if (state.race.lanes.swiggy.state === "waiting") updateLaneUI("swiggy", "checking", null, "Checking…");
    if (state.race.lanes.zomato.state === "waiting") updateLaneUI("zomato", "checking", null, "Checking…");
    if (payload.platform_status) {
      updateLaneUI(payload.platform, "done", payload.platform_status, STATUS_LABELS[payload.platform_status] || "Done");
    } else {
      updateLaneUI(payload.platform, "checking", null, payload.message || "Checking…");
    }
    return;
  }

  if (stage === "synthesizing") {
    $("progress-message").textContent = "Comparing exact landed totals…";
    $("progress-sub").textContent = "Checking best coupons and fees";
  }
}

function showError(message, retryable = true) {
  stopRaceTimer();
  state.race.active = false;
  state.race.runKey = null;
  resetFeedbackUI();
  toggleHidden($("progress-section"), false);
  toggleHidden($("skeleton-section"), false);
  $("error-message").textContent = message || "Something went wrong.";
  toggleHidden($("retry-btn"), retryable !== false);
  toggleHidden($("error-banner"), true);
}

/* -------------------------------------------------------------------------- */
/* Comparison Result Feedback State Machine (hidden/idle/submitting/submitted/error) */
/* -------------------------------------------------------------------------- */

function renderFeedbackUI() {
  const bar = $("feedback-bar");
  if (!bar) return;

  const isVisible = Boolean(state.lastTraceId) && state.feedbackState !== "hidden";
  toggleHidden(bar, isVisible);
  if (!isVisible) return;

  const upBtn = $("feedback-thumb-up");
  const downBtn = $("feedback-thumb-down");
  const form = $("feedback-form");
  const commentInput = $("feedback-comment");
  const submitBtn = $("feedback-submit");
  const statusEl = $("feedback-status");

  const isSubmitting = state.feedbackState === "submitting";
  const isSubmitted =
    state.feedbackState === "submitted" ||
    (state.lastTraceId !== null && state.feedbackSubmittedFor === state.lastTraceId);
  const locked = isSubmitting || isSubmitted;

  if (upBtn) {
    const upSelected = state.feedbackSelectedScore === 1;
    upBtn.classList.toggle("is-selected", upSelected);
    upBtn.setAttribute("aria-pressed", String(upSelected));
    upBtn.disabled = locked;
  }
  if (downBtn) {
    const downSelected = state.feedbackSelectedScore === 0;
    downBtn.classList.toggle("is-selected", downSelected);
    downBtn.setAttribute("aria-pressed", String(downSelected));
    downBtn.disabled = locked;
  }
  if (commentInput) {
    commentInput.disabled = locked;
  }
  if (submitBtn) {
    submitBtn.disabled = locked;
    submitBtn.textContent = isSubmitting ? "Sending…" : "Submit";
  }
  toggleHidden(form, !isSubmitted);

  if (isSubmitted) {
    if (statusEl) statusEl.textContent = "Thanks for your feedback!";
    toggleHidden(statusEl, true);
    toggleHidden($("feedback-error"), false);
  } else {
    toggleHidden(statusEl, false);
  }
}

function resetFeedbackUI() {
  state.lastTraceId = null;
  state.feedbackSubmittedFor = null;
  state.feedbackSelectedScore = null;
  state.feedbackState = "hidden";
  const commentInput = $("feedback-comment");
  if (commentInput) commentInput.value = "";
  const errEl = $("feedback-error");
  if (errEl) errEl.textContent = "";
  toggleHidden(errEl, false);
  const statusEl = $("feedback-status");
  if (statusEl) statusEl.textContent = "";
  toggleHidden(statusEl, false);
  renderFeedbackUI();
}

function initFeedbackForTrace(traceId) {
  if (!traceId) {
    resetFeedbackUI();
    return;
  }
  state.lastTraceId = traceId;
  state.feedbackSubmittedFor = null;
  state.feedbackSelectedScore = null;
  state.feedbackState = "idle";
  const commentInput = $("feedback-comment");
  if (commentInput) commentInput.value = "";
  toggleHidden($("feedback-error"), false);
  toggleHidden($("feedback-status"), false);
  renderFeedbackUI();
}

function selectFeedbackScore(score) {
  if (state.feedbackState === "submitting" || state.feedbackSubmittedFor === state.lastTraceId) {
    return;
  }
  state.feedbackSelectedScore = score;
  toggleHidden($("feedback-error"), false);
  renderFeedbackUI();
}

async function submitFeedback() {
  if (!state.lastTraceId) return;
  if (state.feedbackState === "submitting" || state.feedbackSubmittedFor === state.lastTraceId) {
    return;
  }

  const errEl = $("feedback-error");
  if (state.feedbackSelectedScore !== 0 && state.feedbackSelectedScore !== 1) {
    if (errEl) errEl.textContent = "Please choose Helpful or Not helpful first.";
    toggleHidden(errEl, true);
    return;
  }

  const commentInput = $("feedback-comment");
  const trimmedComment = commentInput ? commentInput.value.trim() : "";
  if (trimmedComment.length > MAX_FEEDBACK_COMMENT_LEN) {
    if (errEl) errEl.textContent = `Comment must be ${MAX_FEEDBACK_COMMENT_LEN} characters or fewer.`;
    toggleHidden(errEl, true);
    return;
  }

  toggleHidden(errEl, false);
  state.feedbackState = "submitting";
  renderFeedbackUI();

  const traceId = state.lastTraceId;
  try {
    const res = await fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        trace_id: traceId,
        score: state.feedbackSelectedScore,
        comment: trimmedComment || null,
      }),
    });
    if (!res.ok) {
      let msg = "Could not record feedback right now. Please try again.";
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") msg = body.detail;
      } catch {
        // Keep generic message
      }
      throw new Error(msg);
    }
    if (state.lastTraceId !== traceId) return;
    state.feedbackSubmittedFor = traceId;
    state.feedbackState = "submitted";
    renderFeedbackUI();
    announceSR("Thanks for your feedback!");
  } catch (err) {
    if (state.lastTraceId !== traceId) return;
    state.feedbackState = "error";
    const message = err?.message || "Could not record feedback right now. Please try again.";
    if (errEl) errEl.textContent = message;
    toggleHidden(errEl, true);
    renderFeedbackUI();
    showToast("Feedback could not be sent — your results are unchanged");
  }
}

function parseSseFrame(frame) {
  if (!frame.trim()) return;
  let ev = "message";
  const dataLines = [];
  for (const line of frame.split(/\r?\n/)) {
    if (line.startsWith("event:")) ev = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
  }
  if (!dataLines.length) return;
  let payload;
  try {
    payload = JSON.parse(dataLines.join("\n"));
  } catch {
    return;
  }
  const type = payload.event || ev;
  if (type === "progress") handleProgressEvent(payload);
  else if (type === "result" && payload.result) {
    renderResults(payload.result, true);
    const traceId = typeof payload.trace_id === "string" && payload.trace_id.trim() ? payload.trace_id.trim() : null;
    initFeedbackForTrace(traceId);
  } else if (type === "error") showError(payload.message, payload.retryable !== false);
}

async function runComparison(rawQuery, priorCtx = null) {
  const query = String(rawQuery ?? "").trim();
  if (!query) {
    $("query-error").textContent = "Please enter a dish or restaurant to compare.";
    toggleHidden($("query-error"), true);
    $("query-input").focus();
    return;
  }
  toggleHidden($("query-error"), false);

  if (!navigator.onLine) {
    showError("You are offline — live prices require an internet connection.", true);
    return;
  }

  const runKey = `${query.toLowerCase()}::${JSON.stringify(NEUTRAL_FILTERS)}::${JSON.stringify(state.addresses)}`;
  if (state.race.active && state.race.runKey === runKey && !priorCtx) {
    showToast("Already checking this exact query");
    return;
  }

  if (state.race.ctrl) state.race.ctrl.abort();
  const ctrl = new AbortController();
  state.race.previousSnapshot = state.lastResult;
  state.race.active = true;
  state.race.ctrl = ctrl;
  state.race.runKey = runKey;
  state.lastQuery = query;
  resetFeedbackUI();

  if (!priorCtx) {
    state.priorContext = null;
    saveRecent(query);
  }

  for (const id of [
    "idle-prompt",
    "recent-section",
    "error-banner",
    "refusal-banner",
    "clarification-card",
    "notices-section",
    "results-toolbar",
    "results-section",
    "disclaimer-box",
    "address-mismatch-banner",
  ]) {
    toggleHidden($(id), false);
  }
  syncVerdictDockVisibility();

  $("progress-message").textContent = "Understanding your craving…";
  $("progress-sub").textContent = "Checking Swiggy Food & Zomato in parallel";
  updateLaneUI("swiggy", "waiting", null, "Queued");
  updateLaneUI("zomato", "waiting", null, "Queued");
  startRaceTimer();
  toggleHidden($("progress-section"), true);
  toggleHidden($("skeleton-section"), true);

  try {
    const res = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({
        query,
        addresses: {
          swiggy: state.addresses.swiggy || null,
          zomato: state.addresses.zomato || null,
        },
        address_hint: state.addresses.hint || null,
        prior_context: priorCtx || null,
        session_id: state.tabSessionId,
        filters: NEUTRAL_FILTERS,
      }),
      signal: ctrl.signal,
    });
    if (!res.ok) {
      let msg = `Request failed (HTTP ${res.status}).`;
      try {
        const j = await res.json();
        if (typeof j?.detail === "string") msg = j.detail;
      } catch {
        // Keep HTTP fallback message
      }
      showError(msg, true);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";
      for (const frame of parts) parseSseFrame(frame);
    }
    parseSseFrame(buffer);
    if (!$("skeleton-section").classList.contains("hidden")) {
      showError("The connection ended before live prices finished loading.", true);
    }
  } catch (err) {
    if (err?.name !== "AbortError") {
      showError("Network interruption while checking live prices. Your query is preserved — tap Retry.", true);
    }
  } finally {
    if (state.race.ctrl === ctrl) {
      state.race.ctrl = null;
      stopRaceTimer();
    }
  }
}

/* -------------------------------------------------------------------------- */
/* Initialization & Global Events                                             */
/* -------------------------------------------------------------------------- */

function syncClearButton() {
  toggleHidden($("query-clear"), $("query-input").value.length > 0);
}

function syncOffline() {
  toggleHidden($("offline-banner"), !navigator.onLine);
}

function initScrollCompactHeader() {
  const header = $("site-header");
  let compact = false;
  window.addEventListener(
    "scroll",
    () => {
      const y = window.scrollY;
      if (!compact && y > 48) {
        compact = true;
        header.classList.add("is-compact");
      } else if (compact && y < 20) {
        compact = false;
        header.classList.remove("is-compact");
      }
    },
    { passive: true },
  );
}

function init() {
  updateHeaderAddress();
  renderRecent();
  syncOffline();
  syncClearButton();
  initScrollCompactHeader();

  window.addEventListener("online", syncOffline);
  window.addEventListener("offline", syncOffline);

  $("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    runComparison($("query-input").value, null);
  });

  $("query-input").addEventListener("input", () => {
    toggleHidden($("query-error"), false);
    syncClearButton();
  });

  $("query-input").addEventListener("focus", () => {
    state.inputFocused = true;
    syncVerdictDockVisibility();
  });

  $("query-input").addEventListener("blur", () => {
    state.inputFocused = false;
    syncVerdictDockVisibility();
  });

  $("query-clear").addEventListener("click", () => {
    $("query-input").value = "";
    syncClearButton();
    $("query-input").focus();
  });

  $("cancel-compare").addEventListener("click", cancelComparison);

  $("clear-recent").addEventListener("click", () => {
    state.recent = [];
    try {
      localStorage.removeItem(RECENT_KEY);
    } catch {
      // Ignore storage errors
    }
    renderRecent();
  });

  $("retry-btn").addEventListener("click", () => runComparison(state.lastQuery || $("query-input").value, state.priorContext));

  $("feedback-thumb-up")?.addEventListener("click", () => selectFeedbackScore(1));
  $("feedback-thumb-down")?.addEventListener("click", () => selectFeedbackScore(0));
  $("feedback-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    submitFeedback();
  });
  $("feedback-comment")?.addEventListener("input", () => {
    toggleHidden($("feedback-error"), false);
  });

  $("clarification-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const reply = $("clarification-input").value.trim();
    if (!reply) {
      $("clarification-error").textContent = "Please enter your clarification reply.";
      toggleHidden($("clarification-error"), true);
      return;
    }
    toggleHidden($("clarification-error"), false);
    runComparison(reply, state.priorContext || state.lastQuery);
  });

  for (const btn of document.querySelectorAll(".sort-chip")) {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-sort") || "savings";
      state.sortMode = mode;
      for (const b of document.querySelectorAll(".sort-chip")) {
        const active = b === btn;
        b.classList.toggle("is-active", active);
        b.setAttribute("aria-pressed", String(active));
      }
      if (state.lastResult) renderResults(state.lastResult, false);
    });
  }

  const openAddressDialog = (e) => {
    if (state.status) renderStatus();
    openDialog("address-sheet", e?.currentTarget);
  };
  $("address-trigger").addEventListener("click", openAddressDialog);
  $("address-mismatch-banner").addEventListener("click", openAddressDialog);

  $("refresh-status-btn").addEventListener("click", (e) => refreshStatus(e.currentTarget));
  $("onboarding-check-status").addEventListener("click", (e) => refreshStatus(e.currentTarget));

  for (const btn of document.querySelectorAll("[data-copy]")) {
    btn.addEventListener("click", () => {
      const cmd = btn.getAttribute("data-copy") || "";
      copyText(cmd, btn, `Copied: ${cmd}`);
    });
  }

  $("custom-address-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = $("custom-address-input").value.trim() || null;
    saveAddresses({ swiggy: null, zomato: null, hint: val });
    if (state.status) renderStatus();
    showToast(val ? `Custom address hint: ${val}` : "Using platform default addresses");
    closeDialogs();
  });

  $("sheet-backdrop").addEventListener("click", closeDialogs);
  for (const btn of document.querySelectorAll("[data-close-sheet]")) {
    btn.addEventListener("click", closeDialogs);
  }
  for (const handle of document.querySelectorAll("[data-drag-handle]")) {
    bindSheetDrag(handle);
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.activeDialog) {
      e.preventDefault();
      closeDialogs();
      return;
    }
    if (state.activeDialog) {
      trapFocus(e);
      return;
    }
    const target = e.target;
    const inEditable =
      target instanceof HTMLElement &&
      (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
    if (!inEditable && (e.key === "/" || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k"))) {
      e.preventDefault();
      $("query-input").focus();
    }
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  loadStatus();
}

init();

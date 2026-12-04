const STORAGE_KEY = "fdt4_schedule_v1";
const CAL_STORAGE_KEY = "fdt4_calibrated_v1";
const LIFE_STORAGE_KEY = "fdt4_life_v1";
const DAY_STATES = ["required", "optional", "off"];
const DAY_LABELS_STATE = {
  required: "✓ Przyjmuj",
  optional: "? Opcjonalnie",
  off: "✗ Nie przyjmuj",
};

let schedule = null;
let lastSchedPngB64 = null;
let previewTimer = null;

// --- Helpers ---
function showToast(msg, type = "info") {
  const area = document.getElementById("toastArea");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  area.appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

async function api(url, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function getSelectedPort() {
  return document.getElementById("portSelect").value || "COM6";
}

function getFeedLines() {
  return Math.max(0, Math.min(15, parseInt(document.getElementById("feedInput").value || "4", 10)));
}

function downloadDataUrl(dataUrl, filename) {
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// --- Ports & Printer ---
async function refreshPorts() {
  const sel = document.getElementById("portSelect");
  const prev = sel.value;
  try {
    const data = await api("/api/ports");
    sel.innerHTML = "";
    if (!data.ports.length) {
      const opt = document.createElement("option");
      opt.value = data.default_port;
      opt.textContent = `${data.default_port} (domyślny)`;
      sel.appendChild(opt);
      return;
    }
    for (const p of data.ports) {
      const opt = document.createElement("option");
      opt.value = p.device;
      opt.textContent = p.is_outgoing_bt
        ? `${p.device} — Bluetooth (wychodzący)`
        : p.is_bluetooth
          ? `${p.device} — Bluetooth`
          : `${p.device} — ${p.description}`;
      sel.appendChild(opt);
    }
    if (prev && [...sel.options].some((o) => o.value === prev)) {
      sel.value = prev;
    } else if (data.ports.some((p) => p.is_outgoing_bt)) {
      sel.value = data.ports.find((p) => p.is_outgoing_bt).device;
    } else if ([...sel.options].some((o) => o.value === data.default_port)) {
      sel.value = data.default_port;
    }
  } catch (err) {
    showToast(`Błąd odświeżania portów: ${err.message}`, "error");
  }
}

async function checkStatus() {
  const port = getSelectedPort();
  try {
    const res = await api("/api/printer/status", "POST", { port });
    const printerTxt = res.printer_ready ? "gotowa" : `status ${res.status_hex || "brak"}`;
    const paperTxt = res.paper_loaded ? "papier OK" : "brak papieru / błąd";
    showToast(`${port}: drukarka ${printerTxt}, ${paperTxt}`, res.printer_ready && res.paper_loaded ? "success" : "info");
  } catch (err) {
    showToast(`Nie można połączyć z ${port}: ${err.message}`, "error");
  }
}

async function printTestTicket() {
  const port = getSelectedPort();
  try {
    const res = await api("/api/printer/test", "POST", { port, feed: getFeedLines() });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku testowego: ${err.message}`, "error");
  }
}

// --- Tabs ---
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// --- Schedule Editor ---
function saveLocalSchedule() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(schedule));
  } catch (_) {}
}

function syncHeaderInputs() {
  document.getElementById("schedTitle").value = schedule.title || "";
  document.getElementById("schedSubtitle").value = schedule.subtitle || "";
  document.getElementById("schedWeek").value = schedule.week_label || "";
  document.getElementById("schedNotesTitle").value = schedule.notes_title || "";
  document.getElementById("schedNotesBody").value = schedule.notes_body || "";
  document.getElementById("schedIncludePacking").checked = Boolean(schedule.include_packing);
}

function schedulePreviewDebounced() {
  saveLocalSchedule();
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updateSchedulePreview, 220);
}

function getCalibration() {
  try {
    const raw = localStorage.getItem(CAL_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        margin_left_px: parseInt(parsed.margin_left_px || "0", 10) || 0,
        margin_right_px: parseInt(parsed.margin_right_px || "0", 10) || 0,
      };
    }
  } catch (_) {}
  return { margin_left_px: 0, margin_right_px: 0 };
}

async function updateSchedulePreview() {
  try {
    const data = await api("/api/schedule/preview", "POST", {
      schedule,
      mode: "full",
      calibration: getCalibration(),
    });
    lastSchedPngB64 = data.image_b64;
    document.getElementById("schedPreviewImg").src = data.image_b64;
    document.getElementById("schedMeta").textContent = `${data.width}×${data.height} px • ok. ${data.length_cm} cm`;
    renderPackingSummary(data.packing_summary || []);
  } catch (err) {
    showToast(`Błąd podglądu: ${err.message}`, "error");
  }
}

function renderPackingSummary(summary) {
  const box = document.getElementById("packingSummaryList");
  box.innerHTML = "";
  if (!summary.length) {
    box.innerHTML = '<p class="hint">Brak aktywnych pozycji do spakowania.</p>';
    return;
  }
  for (const row of summary) {
    const div = document.createElement("div");
    div.className = "packing-row";
    div.innerHTML = `<span>${escapeHtml(row.name)}</span><span class="packing-qty">${escapeHtml(row.qty_text)}</span>`;
    box.appendChild(div);
  }
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderSectionsEditor() {
  const container = document.getElementById("sectionsContainer");
  container.innerHTML = "";
  const days = schedule.days || ["Pn", "Wt", "Śr", "Cz", "Pt", "Sb", "Nd"];

  schedule.sections.forEach((sec, secIdx) => {
    const card = document.createElement("div");
    card.className = "card section-card";

    const top = document.createElement("div");
    top.className = "section-top";
    top.innerHTML = `
      <label class="field" style="flex:1.2;margin:0;">
        <span>Nazwa sekcji</span>
        <input type="text" class="sec-name" value="${escapeHtml(sec.name || "")}" />
      </label>
      <label class="field" style="flex:1;margin:0;">
        <span>Podtytuł sekcji (opcjonalnie)</span>
        <input type="text" class="sec-sub" value="${escapeHtml(sec.subtitle || "")}" />
      </label>
      <button class="btn btn-secondary btn-sm sec-up" title="W górę">↑</button>
      <button class="btn btn-secondary btn-sm sec-down" title="W dół">↓</button>
      <button class="btn btn-danger btn-sm sec-del" title="Usuń sekcję">Usuń</button>
    `;
    card.appendChild(top);

    top.querySelector(".sec-name").addEventListener("input", (e) => {
      sec.name = e.target.value;
      schedulePreviewDebounced();
    });
    top.querySelector(".sec-sub").addEventListener("input", (e) => {
      sec.subtitle = e.target.value;
      schedulePreviewDebounced();
    });
    top.querySelector(".sec-up").addEventListener("click", () => {
      if (secIdx > 0) {
        [schedule.sections[secIdx - 1], schedule.sections[secIdx]] = [schedule.sections[secIdx], schedule.sections[secIdx - 1]];
        renderSectionsEditor();
        schedulePreviewDebounced();
      }
    });
    top.querySelector(".sec-down").addEventListener("click", () => {
      if (secIdx < schedule.sections.length - 1) {
        [schedule.sections[secIdx + 1], schedule.sections[secIdx]] = [schedule.sections[secIdx], schedule.sections[secIdx + 1]];
        renderSectionsEditor();
        schedulePreviewDebounced();
      }
    });
    top.querySelector(".sec-del").addEventListener("click", () => {
      schedule.sections.splice(secIdx, 1);
      renderSectionsEditor();
      schedulePreviewDebounced();
    });

    const itemsWrap = document.createElement("div");
    (sec.items || []).forEach((item, itemIdx) => {
      const box = document.createElement("div");
      box.className = "item-box";
      box.innerHTML = `
        <div class="item-row-top">
          <label class="field" style="margin:0;">
            <span>Godzina</span>
            <input type="text" class="item-time" placeholder="08:00" value="${escapeHtml(item.time || "")}" />
          </label>
          <label class="field" style="margin:0;">
            <span>Suplement / lek</span>
            <input type="text" class="item-name" value="${escapeHtml(item.name || "")}" />
          </label>
          <label class="field" style="margin:0;">
            <span>Notatka</span>
            <input type="text" class="item-note" value="${escapeHtml(item.note || "")}" />
          </label>
          <label class="field" style="margin:0;">
            <span>Dawka</span>
            <input type="number" step="0.5" min="0" class="item-dose" value="${item.dose ?? 1}" />
          </label>
          <label class="field" style="margin:0;">
            <span>Jednostka</span>
            <input type="text" class="item-unit" value="${escapeHtml(item.unit || "kaps.")}" />
          </label>
          <button class="btn btn-danger btn-sm item-del" title="Usuń pozycję">×</button>
        </div>
        <div class="days-row"></div>
      `;

      box.querySelector(".item-time").addEventListener("input", (e) => {
        item.time = e.target.value;
        schedulePreviewDebounced();
      });

      box.querySelector(".item-name").addEventListener("input", (e) => {
        item.name = e.target.value;
        schedulePreviewDebounced();
      });
      box.querySelector(".item-note").addEventListener("input", (e) => {
        item.note = e.target.value;
        schedulePreviewDebounced();
      });
      box.querySelector(".item-dose").addEventListener("input", (e) => {
        item.dose = parseFloat(e.target.value) || 0;
        schedulePreviewDebounced();
      });
      box.querySelector(".item-unit").addEventListener("input", (e) => {
        item.unit = e.target.value;
        schedulePreviewDebounced();
      });
      box.querySelector(".item-del").addEventListener("click", () => {
        sec.items.splice(itemIdx, 1);
        renderSectionsEditor();
        schedulePreviewDebounced();
      });

      const daysRow = box.querySelector(".days-row");
      if (!Array.isArray(item.days)) item.days = Array(days.length).fill("required");

      days.forEach((dLabel, dIdx) => {
        const state = item.days[dIdx] || "off";
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = `day-pill state-${state}`;
        pill.textContent = dLabel;
        pill.title = `${dLabel}: ${DAY_LABELS_STATE[state] || state} (kliknij, aby zmienić)`;
        pill.addEventListener("click", () => {
          const next = DAY_STATES[(DAY_STATES.indexOf(item.days[dIdx] || "off") + 1) % DAY_STATES.length];
          item.days[dIdx] = next;
          pill.className = `day-pill state-${next}`;
          pill.title = `${dLabel}: ${DAY_LABELS_STATE[next]}`;
          schedulePreviewDebounced();
        });
        daysRow.appendChild(pill);
      });

      const quick = document.createElement("div");
      quick.className = "quick-days";
      quick.innerHTML = `
        <button type="button" class="quick-btn" data-mode="all">7/7</button>
        <button type="button" class="quick-btn" data-mode="weekdays">Pn–Pt</button>
        <button type="button" class="quick-btn" data-mode="weekend">Weekend</button>
        <button type="button" class="quick-btn" data-mode="alt">Co 2. dzień</button>
        <button type="button" class="quick-btn" data-mode="clear">Wyczyść</button>
      `;
      quick.querySelectorAll(".quick-btn").forEach((qb) => {
        qb.addEventListener("click", () => {
          if (qb.dataset.mode === "all") {
            item.days = Array(days.length).fill("required");
          } else if (qb.dataset.mode === "weekdays") {
            item.days = days.map((_, i) => (i < 5 ? "required" : "off"));
          } else if (qb.dataset.mode === "weekend") {
            item.days = days.map((_, i) => (i >= 5 ? "required" : "off"));
          } else if (qb.dataset.mode === "alt") {
            item.days = days.map((_, i) => (i % 2 === 0 ? "required" : "optional"));
          } else {
            item.days = Array(days.length).fill("off");
          }
          renderSectionsEditor();
          schedulePreviewDebounced();
        });
      });
      daysRow.appendChild(quick);
      itemsWrap.appendChild(box);
    });

    card.appendChild(itemsWrap);

    const addItemBtn = document.createElement("button");
    addItemBtn.className = "btn btn-secondary btn-sm";
    addItemBtn.textContent = "+ Dodaj suplement / lek";
    addItemBtn.addEventListener("click", () => {
      sec.items.push({
        name: "Nowa pozycja",
        note: "",
        dose: 1,
        unit: "kaps.",
        days: Array(days.length).fill("required"),
      });
      renderSectionsEditor();
      schedulePreviewDebounced();
    });
    card.appendChild(addItemBtn);

    container.appendChild(card);
  });
}

async function initSchedule() {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved) {
    try {
      schedule = JSON.parse(saved);
    } catch (_) {
      schedule = null;
    }
  }
  if (!schedule) {
    const data = await api("/api/schedule/default");
    schedule = data.schedule;
  }
  syncHeaderInputs();
  renderSectionsEditor();
  await updateSchedulePreview();
}

// Header input bindings
["schedTitle", "schedSubtitle", "schedWeek", "schedNotesTitle", "schedNotesBody"].forEach((id) => {
  document.getElementById(id).addEventListener("input", () => {
    schedule.title = document.getElementById("schedTitle").value;
    schedule.subtitle = document.getElementById("schedSubtitle").value;
    schedule.week_label = document.getElementById("schedWeek").value;
    schedule.notes_title = document.getElementById("schedNotesTitle").value;
    schedule.notes_body = document.getElementById("schedNotesBody").value;
    schedulePreviewDebounced();
  });
});

document.getElementById("schedIncludePacking").addEventListener("change", (e) => {
  schedule.include_packing = e.target.checked;
  schedulePreviewDebounced();
});

document.getElementById("addSectionBtn").addEventListener("click", () => {
  schedule.sections.push({
    name: `${schedule.sections.length + 1}. NOWA SEKCJA`,
    subtitle: "",
    items: [],
  });
  renderSectionsEditor();
  schedulePreviewDebounced();
});

document.getElementById("loadExampleBtn").addEventListener("click", async () => {
  const data = await api("/api/schedule/default");
  schedule = data.schedule;
  syncHeaderInputs();
  renderSectionsEditor();
  schedulePreviewDebounced();
  showToast("Wczytano przykładowy harmonogram.", "info");
});

document.getElementById("newBlankBtn").addEventListener("click", () => {
  schedule = {
    title: "LEKI I SUPLEMENTY",
    subtitle: "HARMONOGRAM TYGODNIOWY",
    week_label: "Tydzień: _______ - _______",
    days: ["Pn", "Wt", "Śr", "Cz", "Pt", "Sb", "Nd"],
    include_packing: true,
    notes_title: "UWAGA:",
    notes_body: "",
    sections: [
      {
        name: "1. RANO",
        subtitle: "",
        items: [{ name: "Pozycja 1", note: "", dose: 1, unit: "tabl.", days: Array(7).fill("required") }],
      },
    ],
  };
  syncHeaderInputs();
  renderSectionsEditor();
  schedulePreviewDebounced();
});

document.getElementById("exportJsonBtn").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(schedule, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  downloadDataUrl(url, "harmonogram_suplementacji.json");
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

document.getElementById("importJsonBtn").addEventListener("click", () => {
  document.getElementById("importJsonInput").click();
});

document.getElementById("importJsonInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    const text = await file.text();
    const parsed = JSON.parse(text);
    if (!parsed || !Array.isArray(parsed.sections)) {
      throw new Error("Plik JSON nie zawiera pola 'sections'.");
    }
    schedule = parsed;
    syncHeaderInputs();
    renderSectionsEditor();
    schedulePreviewDebounced();
    showToast("Zaimportowano harmonogram z JSON.", "success");
  } catch (err) {
    showToast(`Błąd importu JSON: ${err.message}`, "error");
  } finally {
    e.target.value = "";
  }
});

document.getElementById("downloadSchedPngBtn").addEventListener("click", () => {
  if (lastSchedPngB64) {
    downloadDataUrl(lastSchedPngB64, "harmonogram_384px.png");
  }
});

document.getElementById("printSchedBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printSchedBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/schedule/print", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      schedule,
      mode: "full",
      calibration: getCalibration(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("printPackingBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printPackingBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/schedule/print", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      schedule,
      mode: "packing",
      calibration: getCalibration(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku listy pakowania: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

// --- Poster / Panorama Print Queue ---
let posterQueue = [];
let selectedPosterId = null;
let posterNextId = 1;
let posterViewMode = "roll"; // "roll" | "grid"
let posterRenderTimer = null;
let draggedPosterId = null;

function getSelectedPosterItem() {
  return posterQueue.find((item) => item.id === selectedPosterId) || null;
}

function createDefaultPosterParams(origWidth, origHeight) {
  const isWide = origWidth > 0 && origHeight > 0 && origWidth / origHeight >= 2.1;
  return {
    is_panorama: isWide,
    strips: isWide ? 3 : 1,
    last_panorama_strips: 3,
    rotate_deg: isWide ? 90 : 0,
    dither: "atkinson",
    gamma: 1.25,
    sharpen: true,
    autocontrast: true,
    markers: isWide,
    cut_labels: true,
  };
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error(`Nie udało się odczytać pliku ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function measureImageDataUrl(dataUrl) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth || 0, height: img.naturalHeight || 0 });
    img.onerror = () => resolve({ width: 0, height: 0 });
    img.src = dataUrl;
  });
}

function syncPosterParamsEditor() {
  const item = getSelectedPosterItem();
  const hasItem = Boolean(item);
  const labelEl = document.getElementById("posterSelectedLabel");
  const applyAllBtn = document.getElementById("applyPosterToAllBtn");
  const printSelBtn = document.getElementById("printSelectedPosterBtn");

  const controls = [
    "posterIsPanorama",
    "posterStrips",
    "posterRotate",
    "posterDither",
    "posterGamma",
    "posterSharpen",
    "posterAutocontrast",
    "posterMarkers",
    "posterCutLabels",
    "renderPosterBtn",
  ];
  controls.forEach((id) => {
    document.getElementById(id).disabled = !hasItem;
  });
  applyAllBtn.disabled = posterQueue.length < 2 || !hasItem;
  printSelBtn.disabled = !hasItem || !(item && item.renderedStrips.length);

  if (!item) {
    labelEl.textContent = "Wybierz plik z kolejki powyżej";
    return;
  }

  const idx = posterQueue.indexOf(item) + 1;
  labelEl.textContent = `Edytujesz: #${idx} ${item.name} (${item.origWidth}×${item.origHeight} px)`;
  const p = item.params;
  document.getElementById("posterIsPanorama").checked = p.strips > 1;
  document.getElementById("posterStrips").value = p.strips;
  document.getElementById("posterRotate").value = String(p.rotate_deg);
  document.getElementById("posterDither").value = p.dither;
  document.getElementById("posterGamma").value = String(p.gamma);
  document.getElementById("gammaVal").textContent = Number(p.gamma).toFixed(2);
  document.getElementById("posterSharpen").checked = Boolean(p.sharpen);
  document.getElementById("posterAutocontrast").checked = Boolean(p.autocontrast);
  document.getElementById("posterMarkers").checked = Boolean(p.markers);
  document.getElementById("posterCutLabels").checked = Boolean(p.cut_labels);
}

function buildPosterItemPayload(item, queueIndex) {
  const p = item.params;
  const shortName = item.name.replace(/\.[^.]+$/, "").slice(0, 14);
  return {
    name: item.name,
    image_b64: item.sourceB64,
    strips: p.strips,
    rotate_deg: p.rotate_deg,
    dither: p.dither,
    gamma: p.gamma,
    sharpen: p.sharpen,
    autocontrast: p.autocontrast,
    markers: p.markers,
    cut_labels: p.cut_labels,
    label_prefix: posterQueue.length > 1 ? `#${queueIndex + 1} ${shortName}` : "",
  };
}

async function renderPosterItem(item) {
  if (!item) return;
  const idx = posterQueue.indexOf(item);
  if (idx < 0) return;
  item.rendering = true;
  renderPosterQueueList();
  try {
    const payload = buildPosterItemPayload(item, idx);
    const data = await api("/api/poster/preview", "POST", payload);
    item.renderedStrips = data.strips || [];
    item.totalWidth = data.total_width || 0;
    item.height = data.height || 0;
  } catch (err) {
    showToast(`Błąd podglądu (${item.name}): ${err.message}`, "error");
  } finally {
    item.rendering = false;
    renderPosterQueueUI();
  }
}

async function renderAllPosterItems() {
  for (const item of posterQueue) {
    await renderPosterItem(item);
  }
}

function movePosterItem(fromIdx, toIdx) {
  if (fromIdx < 0 || toIdx < 0 || fromIdx >= posterQueue.length || toIdx >= posterQueue.length || fromIdx === toIdx) {
    return;
  }
  const [moved] = posterQueue.splice(fromIdx, 1);
  posterQueue.splice(toIdx, 0, moved);
  renderPosterQueueUI();
  if (posterQueue.some((it) => it.params.cut_labels)) {
    renderAllPosterItems();
  }
}

function renderPosterQueueList() {
  const listEl = document.getElementById("posterQueueList");
  const countEl = document.getElementById("posterQueueCount");
  const clearBtn = document.getElementById("clearPosterQueueBtn");
  const infoEl = document.getElementById("posterFileInfo");

  countEl.textContent = `${posterQueue.length} ${posterQueue.length === 1 ? "plik" : posterQueue.length < 5 ? "pliki" : "plików"}`;
  clearBtn.disabled = posterQueue.length === 0;

  if (!posterQueue.length) {
    listEl.innerHTML = '<p class="hint">Brak plików w kolejce.</p>';
    infoEl.textContent = "Kolejka jest pusta. Dodaj zdjęcia — każde może mieć własne ustawienia.";
    return;
  }

  infoEl.textContent = `W kolejce: ${posterQueue.length} plików. Kolejność na liście odpowiada kolejności druku na rolce.`;
  listEl.innerHTML = "";

  posterQueue.forEach((item, idx) => {
    const row = document.createElement("div");
    row.className = `queue-item${item.id === selectedPosterId ? " active" : ""}`;
    const p = item.params;
    const modeTxt = p.strips > 1 ? `Panorama • ${p.strips} paski` : "Zdjęcie • 1 pasek";
    const rotTxt = p.rotate_deg ? ` • ${p.rotate_deg}°` : "";
    const lenCm = item.renderedStrips.reduce((sum, s) => sum + (s.length_cm || 0), 0).toFixed(1);
    const statusTxt = item.rendering ? "przeliczanie..." : `ok. ${lenCm} cm`;

    row.innerHTML = `
      <span class="queue-order-badge">#${idx + 1}</span>
      <img class="queue-thumb" src="${item.sourceB64}" alt="${escapeHtml(item.name)}" />
      <div class="queue-info">
        <div class="queue-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
        <div class="queue-meta">${modeTxt}${rotTxt} • ${p.dither} • ${statusTxt}</div>
      </div>
      <div class="queue-actions">
        <button type="button" class="btn btn-secondary btn-sm q-up" title="Przesuń wyżej" ${idx === 0 ? "disabled" : ""}>↑</button>
        <button type="button" class="btn btn-secondary btn-sm q-down" title="Przesuń niżej" ${idx === posterQueue.length - 1 ? "disabled" : ""}>↓</button>
        <button type="button" class="btn btn-secondary btn-sm q-dup" title="Duplikuj w kolejce">⧉</button>
        <button type="button" class="btn btn-danger btn-sm q-del" title="Usuń z kolejki">×</button>
      </div>
    `;

    row.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      selectedPosterId = item.id;
      renderPosterQueueUI();
    });
    row.querySelector(".q-up").addEventListener("click", () => movePosterItem(idx, idx - 1));
    row.querySelector(".q-down").addEventListener("click", () => movePosterItem(idx, idx + 1));
    row.querySelector(".q-dup").addEventListener("click", () => {
      const clone = {
        ...item,
        id: posterNextId++,
        params: { ...item.params },
        renderedStrips: item.renderedStrips.map((s) => ({ ...s })),
      };
      posterQueue.splice(idx + 1, 0, clone);
      selectedPosterId = clone.id;
      renderPosterQueueUI();
      if (clone.params.cut_labels) renderAllPosterItems();
    });
    row.querySelector(".q-del").addEventListener("click", () => {
      posterQueue.splice(idx, 1);
      if (selectedPosterId === item.id) {
        selectedPosterId = posterQueue[idx]?.id || posterQueue[idx - 1]?.id || null;
      }
      renderPosterQueueUI();
      if (posterQueue.some((it) => it.params.cut_labels)) renderAllPosterItems();
    });

    listEl.appendChild(row);
  });
}

function renderPosterStripPreview() {
  const barEl = document.getElementById("posterQueueStripBar");
  const grid = document.getElementById("posterStripsGrid");
  const metaEl = document.getElementById("posterMeta");
  const dlBtn = document.getElementById("downloadStripsBtn");
  const printBtn = document.getElementById("printPosterBtn");
  const startInput = document.getElementById("posterStartStrip");

  grid.classList.toggle("strips-roll-mode", posterViewMode === "roll");
  barEl.innerHTML = "";
  grid.innerHTML = "";

  if (!posterQueue.length) {
    barEl.innerHTML = '<span class="hint">Kolejka pusta — dodane pliki ułożą się tutaj w kolejności wydruku.</span>';
    metaEl.textContent = "Dodaj obrazy, aby ułożyły się w kolejności wydruku";
    dlBtn.disabled = true;
    printBtn.disabled = true;
    return;
  }

  // Horizontal print-order bar (one chip per queued item, draggable)
  posterQueue.forEach((item, idx) => {
    const chip = document.createElement("div");
    chip.className = `queue-strip-chip${item.id === selectedPosterId ? " active" : ""}`;
    chip.draggable = true;
    const thumbSrc = item.renderedStrips[0]?.image_b64 || item.sourceB64;
    const pCount = item.params.strips;
    const lenCm = item.renderedStrips.reduce((s, st) => s + (st.length_cm || 0), 0).toFixed(1);
    chip.innerHTML = `
      <img src="${thumbSrc}" alt="${escapeHtml(item.name)}" />
      <div>
        <div><strong>#${idx + 1}</strong> ${escapeHtml(item.name.slice(0, 16))}</div>
        <div class="hint">${pCount > 1 ? `Panorama (${pCount})` : "1 pasek"} • ${lenCm} cm</div>
      </div>
    `;
    chip.addEventListener("click", () => {
      selectedPosterId = item.id;
      renderPosterQueueUI();
    });
    chip.addEventListener("dragstart", () => {
      draggedPosterId = item.id;
      chip.classList.add("dragging");
    });
    chip.addEventListener("dragend", () => {
      draggedPosterId = null;
      chip.classList.remove("dragging");
    });
    chip.addEventListener("dragover", (e) => e.preventDefault());
    chip.addEventListener("drop", (e) => {
      e.preventDefault();
      if (draggedPosterId === null || draggedPosterId === item.id) return;
      const fromIdx = posterQueue.findIndex((it) => it.id === draggedPosterId);
      const toIdx = posterQueue.findIndex((it) => it.id === item.id);
      movePosterItem(fromIdx, toIdx);
    });
    barEl.appendChild(chip);
  });

  // Flatten all strips in print order
  let totalStrips = 0;
  let totalLengthCm = 0;
  const flattened = [];
  posterQueue.forEach((item, itemIdx) => {
    (item.renderedStrips || []).forEach((s) => {
      totalStrips += 1;
      totalLengthCm += s.length_cm || 0;
      flattened.push({ item, itemIdx, strip: s, globalIdx: totalStrips });
    });
  });

  startInput.max = Math.max(1, totalStrips);
  if (parseInt(startInput.value || "1", 10) > Math.max(1, totalStrips)) {
    startInput.value = "1";
  }

  flattened.forEach(({ item, itemIdx, strip, globalIdx }) => {
    const card = document.createElement("div");
    card.className = "strip-card";
    const subLabel =
      item.renderedStrips.length > 1
        ? `#${itemIdx + 1} ${item.name} • Pasek ${strip.index}/${item.renderedStrips.length}`
        : `#${itemIdx + 1} ${item.name}`;

    if (posterViewMode === "roll") {
      card.innerHTML = `
        <img src="${strip.image_b64}" alt="${escapeHtml(subLabel)}" />
        <div class="roll-separator">✂ Pasek ${globalIdx}/${flattened.length} • ${escapeHtml(subLabel)} (${strip.length_cm} cm)</div>
      `;
    } else {
      card.innerHTML = `
        <img src="${strip.image_b64}" alt="${escapeHtml(subLabel)}" />
        <span class="strip-label">#${globalIdx}: ${escapeHtml(subLabel)} (${strip.width}×${strip.height} px • ${strip.length_cm} cm)</span>
      `;
    }
    card.addEventListener("click", () => {
      selectedPosterId = item.id;
      renderPosterQueueUI();
    });
    grid.appendChild(card);
  });

  metaEl.textContent = `${posterQueue.length} plików • ${totalStrips} pasków w kolejce • łącznie ok. ${totalLengthCm.toFixed(1)} cm`;
  dlBtn.disabled = totalStrips === 0;
  printBtn.disabled = totalStrips === 0;
}

function renderPosterQueueUI() {
  renderPosterQueueList();
  syncPosterParamsEditor();
  renderPosterStripPreview();
}

async function handlePosterFiles(fileList) {
  const files = [...(fileList || [])].filter((f) => f && f.type.startsWith("image/"));
  if (!files.length) return;

  const added = [];
  for (const file of files) {
    try {
      const sourceB64 = await readFileAsDataUrl(file);
      const dims = await measureImageDataUrl(sourceB64);
      const item = {
        id: posterNextId++,
        name: file.name,
        sizeKb: Math.round(file.size / 1024),
        origWidth: dims.width,
        origHeight: dims.height,
        sourceB64,
        params: createDefaultPosterParams(dims.width, dims.height),
        renderedStrips: [],
        rendering: true,
      };
      posterQueue.push(item);
      added.push(item);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  if (added.length) {
    if (!selectedPosterId || added.length === 1) {
      selectedPosterId = added[0].id;
    }
    renderPosterQueueUI();
    const shouldRefreshAll = posterQueue.length > added.length && posterQueue.some((it) => it.params.cut_labels);
    const targets = shouldRefreshAll ? posterQueue : added;
    for (const item of targets) {
      await renderPosterItem(item);
    }
  }
}

function updateSelectedPosterParamsFromEditor(renderNow = false) {
  const item = getSelectedPosterItem();
  if (!item) return;
  const isPano = document.getElementById("posterIsPanorama").checked;
  let strips = Math.max(1, Math.min(12, parseInt(document.getElementById("posterStrips").value || "1", 10)));
  if (isPano && strips < 2) strips = Math.max(2, item.params.last_panorama_strips || 3);
  if (!isPano && strips > 1) strips = 1;
  if (strips > 1) item.params.last_panorama_strips = strips;

  item.params.is_panorama = strips > 1;
  item.params.strips = strips;
  item.params.rotate_deg = parseInt(document.getElementById("posterRotate").value || "0", 10);
  item.params.dither = document.getElementById("posterDither").value;
  item.params.gamma = parseFloat(document.getElementById("posterGamma").value || "1.25");
  item.params.sharpen = document.getElementById("posterSharpen").checked;
  item.params.autocontrast = document.getElementById("posterAutocontrast").checked;
  item.params.markers = document.getElementById("posterMarkers").checked;
  item.params.cut_labels = document.getElementById("posterCutLabels").checked;

  document.getElementById("posterStrips").value = String(strips);
  document.getElementById("posterIsPanorama").checked = strips > 1;

  clearTimeout(posterRenderTimer);
  if (renderNow) {
    renderPosterItem(item);
  } else {
    posterRenderTimer = setTimeout(() => renderPosterItem(item), 180);
  }
}

const dropZone = document.getElementById("dropZone");
const posterFileInput = document.getElementById("posterFileInput");
dropZone.addEventListener("click", () => posterFileInput.click());
document.getElementById("addMorePosterBtn").addEventListener("click", () => posterFileInput.click());
dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("dragover");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("dragover");
  if (e.dataTransfer.files?.length) handlePosterFiles(e.dataTransfer.files);
});
posterFileInput.addEventListener("change", (e) => {
  if (e.target.files?.length) handlePosterFiles(e.target.files);
  e.target.value = "";
});

document.getElementById("clearPosterQueueBtn").addEventListener("click", () => {
  posterQueue = [];
  selectedPosterId = null;
  renderPosterQueueUI();
});

document.getElementById("posterIsPanorama").addEventListener("change", () => {
  const item = getSelectedPosterItem();
  if (!item) return;
  const isPano = document.getElementById("posterIsPanorama").checked;
  document.getElementById("posterStrips").value = isPano ? String(Math.max(2, item.params.last_panorama_strips || 3)) : "1";
  if (isPano) document.getElementById("posterMarkers").checked = true;
  updateSelectedPosterParamsFromEditor(true);
});

document.getElementById("posterStrips").addEventListener("change", () => {
  const val = Math.max(1, Math.min(12, parseInt(document.getElementById("posterStrips").value || "1", 10)));
  document.getElementById("posterStrips").value = String(val);
  document.getElementById("posterIsPanorama").checked = val > 1;
  updateSelectedPosterParamsFromEditor(true);
});

document.getElementById("posterGamma").addEventListener("input", (e) => {
  document.getElementById("gammaVal").textContent = parseFloat(e.target.value).toFixed(2);
  updateSelectedPosterParamsFromEditor(false);
});

["posterRotate", "posterDither", "posterGamma", "posterSharpen", "posterAutocontrast", "posterMarkers", "posterCutLabels"].forEach((id) => {
  document.getElementById(id).addEventListener("change", () => updateSelectedPosterParamsFromEditor(true));
});

document.getElementById("renderPosterBtn").addEventListener("click", () => {
  const item = getSelectedPosterItem();
  if (item) renderPosterItem(item);
});

document.getElementById("applyPosterToAllBtn").addEventListener("click", async () => {
  const src = getSelectedPosterItem();
  if (!src || posterQueue.length < 2) return;
  posterQueue.forEach((item) => {
    if (item.id !== src.id) {
      item.params = { ...src.params };
    }
  });
  await renderAllPosterItems();
  showToast("Zastosowano parametry do wszystkich plików w kolejce.", "success");
});

document.getElementById("posterViewRollBtn").addEventListener("click", () => {
  posterViewMode = "roll";
  document.getElementById("posterViewRollBtn").classList.add("active-toggle");
  document.getElementById("posterViewGridBtn").classList.remove("active-toggle");
  renderPosterStripPreview();
});

document.getElementById("posterViewGridBtn").addEventListener("click", () => {
  posterViewMode = "grid";
  document.getElementById("posterViewGridBtn").classList.add("active-toggle");
  document.getElementById("posterViewRollBtn").classList.remove("active-toggle");
  renderPosterStripPreview();
});

document.getElementById("downloadStripsBtn").addEventListener("click", () => {
  let seq = 0;
  posterQueue.forEach((item, itemIdx) => {
    const base = item.name.replace(/\.[^.]+$/, "").slice(0, 20);
    (item.renderedStrips || []).forEach((s) => {
      seq += 1;
      downloadDataUrl(
        s.image_b64,
        `${String(itemIdx + 1).padStart(2, "0")}_${base}_pasek_${String(s.index).padStart(2, "0")}_z_${String(item.renderedStrips.length).padStart(2, "0")}.png`,
      );
    });
  });
});

document.getElementById("printSelectedPosterBtn").addEventListener("click", async () => {
  const item = getSelectedPosterItem();
  if (!item) return;
  const btn = document.getElementById("printSelectedPosterBtn");
  btn.disabled = true;
  try {
    const idx = posterQueue.indexOf(item);
    const res = await api("/api/poster/print", "POST", {
      ...buildPosterItemPayload(item, idx),
      port: getSelectedPort(),
      feed: getFeedLines(),
      start_strip: 1,
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku wybranego pliku: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("printPosterBtn").addEventListener("click", async () => {
  if (!posterQueue.length) return;
  const btn = document.getElementById("printPosterBtn");
  btn.disabled = true;
  try {
    const payload = {
      port: getSelectedPort(),
      feed: getFeedLines(),
      start_strip: parseInt(document.getElementById("posterStartStrip").value || "1", 10),
      items: posterQueue.map((item, idx) => buildPosterItemPayload(item, idx)),
    };
    const res = await api("/api/poster/queue/print", "POST", payload);
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku kolejki: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

renderPosterQueueUI();

// --- Movie Souvenir Mode ---
let movieState = {
  fileName: "",
  duration_sec: 0,
  videoWidth: 0,
  videoHeight: 0,
  aspect_ratio: 16 / 9,
  extractedFrames: [],
  originalFrames: [],
  poster_b64: null,
};
let movieVideoObjectUrl = null;
let movieExtractCancelled = false;
let movieExtracting = false;
let moviePreviewTimer = null;
let lastMoviePngB64 = null;

const movieVideoEl = document.createElement("video");
movieVideoEl.muted = true;
movieVideoEl.playsInline = true;
movieVideoEl.preload = "auto";

function formatMovieDuration(sec) {
  const total = Math.max(0, Math.round(sec || 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function guessMovieTitleFromFilename(name) {
  let clean = name.replace(/\.[^.]+$/, "");
  const yearMatch = clean.match(/\b(19\d{2}|20\d{2})\b/);
  if (yearMatch && !document.getElementById("movieYear").value.trim()) {
    document.getElementById("movieYear").value = yearMatch[1];
  }
  clean = clean
    .replace(/\b(19\d{2}|20\d{2}|1080p|720p|2160p|4k|bluray|bdrip|webrip|web-dl|x264|x265|hevc|aac|dts|pl|dubbing|lektor)\b.*/i, "")
    .replace(/[._]+/g, " ")
    .trim();
  return clean || name;
}

function subsampleFrames(frames, targetCount) {
  if (!frames.length) return [];
  if (frames.length <= targetCount) return frames;
  const out = [];
  for (let i = 0; i < targetCount; i++) {
    const srcIdx = Math.min(frames.length - 1, Math.floor((i + 0.5) * (frames.length / targetCount)));
    out.push(frames[srcIdx]);
  }
  return out;
}

function renderMovieFramesEditor() {
  const card = document.getElementById("movieFramesEditorCard");
  const grid = document.getElementById("movieFramesGrid");
  const meta = document.getElementById("movieFramesEditorMeta");
  const restoreBtn = document.getElementById("movieRestoreFramesBtn");
  const trimFirstBtn = document.getElementById("movieTrimFirstBtn");
  const trimLastBtn = document.getElementById("movieTrimLastBtn");

  const origLen = movieState.originalFrames.length;
  if (!origLen) {
    card.hidden = true;
    grid.innerHTML = "";
    return;
  }

  card.hidden = false;
  const active = movieState.extractedFrames;
  const removedCount = Math.max(0, origLen - active.length);
  meta.textContent = removedCount
    ? `Aktywnych: ${active.length} z ${origLen} (usunięto ${removedCount})`
    : `${active.length} klatek • kliknij × na klatce, aby ją usunąć`;

  restoreBtn.disabled = removedCount === 0;
  trimFirstBtn.disabled = active.length === 0;
  trimLastBtn.disabled = active.length === 0;

  grid.innerHTML = "";
  active.forEach((f, idx) => {
    const src = typeof f === "string" ? f : f.data_url;
    const tSec = typeof f === "object" && f !== null ? f.time_sec : null;
    const tLbl = tSec !== null ? formatMovieDuration(tSec) : `#${idx + 1}`;
    const cell = document.createElement("div");
    cell.className = "movie-frame-cell";
    cell.innerHTML = `
      <img src="${src}" alt="Klatka ${idx + 1}" loading="lazy" />
      <span class="movie-frame-time">${tLbl}</span>
      <button type="button" class="movie-frame-del" title="Usuń tę klatkę" aria-label="Usuń klatkę ${idx + 1}">×</button>
    `;
    cell.querySelector(".movie-frame-del").addEventListener("click", () => {
      movieState.extractedFrames.splice(idx, 1);
      document.getElementById("movieTargetFrames").value = String(Math.max(0, movieState.extractedFrames.length));
      renderMovieFramesEditor();
      scheduleMoviePreview();
    });
    grid.appendChild(cell);
  });
}

function getMoviePayload() {
  const targetFrames = Math.max(0, Math.min(800, parseInt(document.getElementById("movieTargetFrames").value || "200", 10)));
  const framesToSend = targetFrames > 0 ? subsampleFrames(movieState.extractedFrames, targetFrames) : [];
  return {
    title: document.getElementById("movieTitle").value,
    original_title: document.getElementById("movieOrigTitle").value,
    year: document.getElementById("movieYear").value,
    director: document.getElementById("movieDirector").value,
    watch_date: document.getElementById("movieWatchDate").value,
    note: document.getElementById("movieNote").value,
    header_style: document.getElementById("movieHeaderStyle").value,
    poster_b64: movieState.poster_b64,
    duration_sec: movieState.duration_sec,
    aspect_ratio: movieState.aspect_ratio,
    frames: framesToSend,
    frames_per_hour: parseInt(document.getElementById("movieFramesPerHour").value || "200", 10),
    cm_per_hour: parseFloat(document.getElementById("movieCmPerHour").value || "10"),
    layout_orientation: document.getElementById("movieLayoutOrientation").value,
    flow_direction: document.getElementById("movieFlowDirection").value,
    frame_rotate: parseInt(document.getElementById("movieFrameRotate").value || "0", 10),
    columns: document.getElementById("movieColumns").value,
    fit_scale: document.getElementById("movieFitScale").checked,
    gap_px: parseInt(document.getElementById("movieGap").value || "2", 10),
    show_timeline: document.getElementById("movieShowTimeline").checked,
    sprockets: document.getElementById("movieSprockets").checked,
    dither: document.getElementById("movieDither").value,
    gamma: parseFloat(document.getElementById("movieGamma").value || "1.25"),
    sharpen: document.getElementById("movieSharpen").checked,
    autocontrast: document.getElementById("movieAutocontrast").checked,
  };
}

async function updateMoviePreview() {
  try {
    const data = await api("/api/movie/preview", "POST", {
      movie: getMoviePayload(),
      calibration: getCalibration(),
    });
    lastMoviePngB64 = data.image_b64;
    const isHoriz = data.orientation === "horizontal";
    const imgEl = document.getElementById("moviePreviewImg");
    const wrapEl = document.getElementById("moviePreviewWrap");
    imgEl.src = data.image_b64;
    imgEl.classList.toggle("thermal-img-horizontal", isHoriz);
    wrapEl.classList.toggle("horizontal-wrap", isHoriz);
    const gridInfo = data.columns ? ` • siatka ${data.columns}×${data.rows} (${data.thumb_width}×${data.thumb_height} px)` : "";
    const orientTxt = isHoriz ? "poziomy" : "pionowy";
    document.getElementById("movieMeta").textContent = `${data.width}×${data.height} px (${orientTxt}) • rolka ok. ${data.length_cm} cm (mozaika ${data.mosaic_length_cm} cm${gridInfo})`;
  } catch (err) {
    showToast(`Błąd podglądu filmu: ${err.message}`, "error");
  }
}

function scheduleMoviePreview() {
  clearTimeout(moviePreviewTimer);
  moviePreviewTimer = setTimeout(updateMoviePreview, 240);
}

function updateMovieAutoFrameCount() {
  if (!movieState.duration_sec) return;
  const fph = Math.max(20, Math.min(600, parseInt(document.getElementById("movieFramesPerHour").value || "200", 10)));
  const calc = Math.max(12, Math.min(800, Math.round((movieState.duration_sec / 3600) * fph)));
  document.getElementById("movieTargetFrames").value = String(calc);
  const cmPerHour = parseFloat(document.getElementById("movieCmPerHour").value || "10");
  const estCm = Math.max(0.8, (movieState.duration_sec / 3600) * cmPerHour).toFixed(1);
  document.getElementById("movieVideoInfo").textContent =
    `Plik: ${movieState.fileName} • Czas: ${formatMovieDuration(movieState.duration_sec)} • ${movieState.videoWidth}×${movieState.videoHeight} px • docelowa mozaika: ~${estCm} cm`;
}

function seekVideoTo(videoEl, timeSec) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        cleanup();
        resolve();
      }
    }, 5000);

    function onSeeked() {
      if (!settled) {
        settled = true;
        cleanup();
        resolve();
      }
    }
    function onError() {
      if (!settled) {
        settled = true;
        cleanup();
        reject(new Error("Błąd dekodowania klatki wideo."));
      }
    }
    function cleanup() {
      clearTimeout(timer);
      videoEl.removeEventListener("seeked", onSeeked);
      videoEl.removeEventListener("error", onError);
    }

    videoEl.addEventListener("seeked", onSeeked);
    videoEl.addEventListener("error", onError);
    videoEl.currentTime = timeSec;
  });
}

function computeCanvasAvgLuma(ctx, w, h) {
  const data = ctx.getImageData(0, 0, w, h).data;
  let sum = 0;
  let count = 0;
  for (let i = 0; i < data.length; i += 16) {
    sum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
    count += 1;
  }
  return count ? sum / count : 0;
}

async function extractMovieFrames() {
  if (!movieState.duration_sec || movieExtracting) return;
  movieExtracting = true;
  movieExtractCancelled = false;

  const extractBtn = document.getElementById("movieExtractBtn");
  const progWrap = document.getElementById("movieExtractProgressWrap");
  const progStatus = document.getElementById("movieExtractStatus");
  const progBar = document.getElementById("movieExtractBar");

  extractBtn.disabled = true;
  progWrap.hidden = false;
  progBar.style.width = "0%";

  const targetFrames = Math.max(4, Math.min(800, parseInt(document.getElementById("movieTargetFrames").value || "200", 10)));
  const skipBlack = document.getElementById("movieSkipBlack").checked;
  const duration = movieState.duration_sec;
  const cw = 144;
  const ch = Math.max(48, Math.round(cw / (movieState.aspect_ratio || 16 / 9)));

  const canvas = document.createElement("canvas");
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });

  const frames = [];
  const step = duration / targetFrames;

  try {
    for (let i = 0; i < targetFrames; i++) {
      if (movieExtractCancelled) break;
      let t = Math.min(Math.max(0.05, (i + 0.5) * step), Math.max(0.1, duration - 0.15));
      await seekVideoTo(movieVideoEl, t);
      ctx.drawImage(movieVideoEl, 0, 0, cw, ch);

      let frameTime = t;
      if (skipBlack && computeCanvasAvgLuma(ctx, cw, ch) < 15) {
        const altT = Math.min(Math.max(0.1, duration - 0.15), t + Math.min(3.0, step * 0.35));
        if (Math.abs(altT - t) > 0.2) {
          await seekVideoTo(movieVideoEl, altT);
          ctx.drawImage(movieVideoEl, 0, 0, cw, ch);
          frameTime = altT;
        }
      }

      frames.push({ time_sec: frameTime, data_url: canvas.toDataURL("image/jpeg", 0.84) });
      const pct = Math.round(((i + 1) / targetFrames) * 100);
      progBar.style.width = `${pct}%`;
      progStatus.textContent = `Wyciąganie klatek: ${i + 1} / ${targetFrames} (${pct}%) • ${formatMovieDuration(t)}`;
    }

    if (movieExtractCancelled) {
      showToast(`Anulowano po wyciągnięciu ${frames.length} klatek.`, "info");
    } else {
      showToast(`Wyciągnięto ${frames.length} klatek z filmu.`, "success");
    }
    if (frames.length) {
      movieState.extractedFrames = frames;
      movieState.originalFrames = frames.slice();
      renderMovieFramesEditor();
      await updateMoviePreview();
    }
  } catch (err) {
    showToast(`Błąd ekstrakcji klatek: ${err.message}`, "error");
  } finally {
    movieExtracting = false;
    extractBtn.disabled = !movieState.duration_sec;
    progWrap.hidden = true;
  }
}

function handleMovieFile(file) {
  if (!file) return;
  if (movieVideoObjectUrl) {
    URL.revokeObjectURL(movieVideoObjectUrl);
    movieVideoObjectUrl = null;
  }
  movieVideoObjectUrl = URL.createObjectURL(file);
  movieState.fileName = file.name;
  movieState.extractedFrames = [];
  movieState.originalFrames = [];
  renderMovieFramesEditor();
  document.getElementById("movieVideoInfo").textContent = `Wczytywanie wideo: ${file.name}...`;
  document.getElementById("movieExtractBtn").disabled = true;

  const onMeta = () => {
    movieVideoEl.removeEventListener("loadedmetadata", onMeta);
    movieVideoEl.removeEventListener("error", onErr);
    if (!movieVideoEl.duration || !movieVideoEl.videoWidth) {
      document.getElementById("movieVideoInfo").textContent = `Przeglądarka nie potrafi zdekodować kodeka w pliku ${file.name} (spróbuj MP4/WebM/MOV).`;
      showToast("Nieobsługiwany kodek wideo w przeglądarce.", "error");
      return;
    }
    movieState.duration_sec = movieVideoEl.duration;
    movieState.videoWidth = movieVideoEl.videoWidth;
    movieState.videoHeight = movieVideoEl.videoHeight;
    movieState.aspect_ratio = movieVideoEl.videoWidth / movieVideoEl.videoHeight;

    const titleInput = document.getElementById("movieTitle");
    if (!titleInput.value.trim()) {
      titleInput.value = guessMovieTitleFromFilename(file.name);
    }

    updateMovieAutoFrameCount();
    document.getElementById("movieExtractBtn").disabled = false;
    extractMovieFrames();
  };

  const onErr = () => {
    movieVideoEl.removeEventListener("loadedmetadata", onMeta);
    movieVideoEl.removeEventListener("error", onErr);
    document.getElementById("movieVideoInfo").textContent = `Nie można otworzyć pliku wideo ${file.name} w przeglądarce.`;
    showToast("Błąd wczytywania wideo (spróbuj MP4 H.264 / WebM).", "error");
  };

  movieVideoEl.addEventListener("loadedmetadata", onMeta);
  movieVideoEl.addEventListener("error", onErr);
  movieVideoEl.src = movieVideoObjectUrl;
}

async function handleMoviePosterFile(file) {
  if (!file) return;
  try {
    movieState.poster_b64 = await readFileAsDataUrl(file);
    document.getElementById("moviePosterThumb").src = movieState.poster_b64;
    document.getElementById("moviePosterThumbWrap").hidden = false;
    scheduleMoviePreview();
  } catch (err) {
    showToast(err.message, "error");
  }
}

const movieDropZone = document.getElementById("movieDropZone");
const movieFileInput = document.getElementById("movieFileInput");
movieDropZone.addEventListener("click", () => movieFileInput.click());
movieDropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  movieDropZone.classList.add("dragover");
});
movieDropZone.addEventListener("dragleave", () => movieDropZone.classList.remove("dragover"));
movieDropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  movieDropZone.classList.remove("dragover");
  if (e.dataTransfer.files?.[0]) handleMovieFile(e.dataTransfer.files[0]);
});
movieFileInput.addEventListener("change", (e) => {
  if (e.target.files?.[0]) handleMovieFile(e.target.files[0]);
  e.target.value = "";
});

const moviePosterDrop = document.getElementById("moviePosterDrop");
const moviePosterInput = document.getElementById("moviePosterInput");
moviePosterDrop.addEventListener("click", () => moviePosterInput.click());
moviePosterDrop.addEventListener("dragover", (e) => {
  e.preventDefault();
  moviePosterDrop.classList.add("dragover");
});
moviePosterDrop.addEventListener("dragleave", () => moviePosterDrop.classList.remove("dragover"));
moviePosterDrop.addEventListener("drop", (e) => {
  e.preventDefault();
  moviePosterDrop.classList.remove("dragover");
  if (e.dataTransfer.files?.[0]) handleMoviePosterFile(e.dataTransfer.files[0]);
});
moviePosterInput.addEventListener("change", (e) => {
  if (e.target.files?.[0]) handleMoviePosterFile(e.target.files[0]);
  e.target.value = "";
});

document.getElementById("movieRemovePosterBtn").addEventListener("click", () => {
  movieState.poster_b64 = null;
  document.getElementById("moviePosterThumbWrap").hidden = true;
  scheduleMoviePreview();
});

document.getElementById("movieExtractBtn").addEventListener("click", extractMovieFrames);
document.getElementById("movieCancelExtractBtn").addEventListener("click", () => {
  movieExtractCancelled = true;
});

document.getElementById("movieTrimFirstBtn").addEventListener("click", () => {
  if (!movieState.extractedFrames.length) return;
  movieState.extractedFrames.shift();
  document.getElementById("movieTargetFrames").value = String(movieState.extractedFrames.length);
  renderMovieFramesEditor();
  scheduleMoviePreview();
});

document.getElementById("movieTrimLastBtn").addEventListener("click", () => {
  if (!movieState.extractedFrames.length) return;
  movieState.extractedFrames.pop();
  document.getElementById("movieTargetFrames").value = String(movieState.extractedFrames.length);
  renderMovieFramesEditor();
  scheduleMoviePreview();
});

document.getElementById("movieRestoreFramesBtn").addEventListener("click", () => {
  if (!movieState.originalFrames.length) return;
  movieState.extractedFrames = movieState.originalFrames.slice();
  document.getElementById("movieTargetFrames").value = String(movieState.extractedFrames.length);
  renderMovieFramesEditor();
  scheduleMoviePreview();
  showToast(`Przywrócono wszystkie ${movieState.extractedFrames.length} klatek.`, "info");
});

document.getElementById("movieFramesPerHour").addEventListener("change", () => {
  updateMovieAutoFrameCount();
  scheduleMoviePreview();
});
document.getElementById("movieCmPerHour").addEventListener("input", () => {
  if (movieState.duration_sec) {
    const cmPerHour = parseFloat(document.getElementById("movieCmPerHour").value || "10");
    const estCm = Math.max(0.8, (movieState.duration_sec / 3600) * cmPerHour).toFixed(1);
    document.getElementById("movieVideoInfo").textContent =
      `Plik: ${movieState.fileName} • Czas: ${formatMovieDuration(movieState.duration_sec)} • ${movieState.videoWidth}×${movieState.videoHeight} px • docelowa mozaika: ~${estCm} cm`;
  }
  scheduleMoviePreview();
});
document.getElementById("movieTargetFrames").addEventListener("change", () => {
  const target = parseInt(document.getElementById("movieTargetFrames").value || "200", 10);
  if (movieState.extractedFrames.length && target > movieState.extractedFrames.length) {
    showToast(`Wyciągnięto dotąd ${movieState.extractedFrames.length} klatek — kliknij „Wyciągnij klatki z filmu”, aby pobrać ${target}.`, "info");
  }
  scheduleMoviePreview();
});

document.getElementById("movieGamma").addEventListener("input", (e) => {
  document.getElementById("movieGammaVal").textContent = parseFloat(e.target.value).toFixed(2);
  scheduleMoviePreview();
});

document.getElementById("movieLayoutOrientation").addEventListener("change", (e) => {
  const flowEl = document.getElementById("movieFlowDirection");
  flowEl.value = e.target.value === "horizontal" ? "ltr" : "ttb";
  scheduleMoviePreview();
});

[
  "movieTitle",
  "movieOrigTitle",
  "movieYear",
  "movieDirector",
  "movieWatchDate",
  "movieNote",
  "movieHeaderStyle",
  "movieFlowDirection",
  "movieFrameRotate",
  "movieColumns",
  "movieGap",
  "movieDither",
  "movieFitScale",
  "movieShowTimeline",
  "movieSprockets",
  "movieSharpen",
  "movieAutocontrast",
].forEach((id) => {
  document.getElementById(id).addEventListener("input", scheduleMoviePreview);
  document.getElementById(id).addEventListener("change", scheduleMoviePreview);
});

document.getElementById("downloadMoviePngBtn").addEventListener("click", () => {
  if (lastMoviePngB64) {
    const slug = (document.getElementById("movieTitle").value || "pamiatka_filmowa")
      .toLowerCase()
      .replace(/[^a-z0-9]+/gi, "_")
      .slice(0, 32);
    downloadDataUrl(lastMoviePngB64, `${slug}_384px.png`);
  }
});

document.getElementById("printMovieBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printMovieBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/movie/print", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      movie: getMoviePayload(),
      calibration: getCalibration(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku pamiątki filmowej: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("movieWatchDate").value = new Date().toISOString().slice(0, 10);
updateMoviePreview();

// --- Init ---
document.getElementById("refreshPortsBtn").addEventListener("click", refreshPorts);
document.getElementById("statusBtn").addEventListener("click", checkStatus);
document.getElementById("testPrintBtn").addEventListener("click", printTestTicket);

// --- Text Notes ---
let lastNotePngB64 = null;
let noteTimer = null;

function getNotePayload() {
  return {
    title: document.getElementById("noteTitle").value,
    body: document.getElementById("noteBody").value,
    font_size: parseInt(document.getElementById("noteFontSize").value || "18", 10),
    align: document.getElementById("noteAlign").value,
    frame: document.getElementById("noteFrame").value,
    auto_checkbox: document.getElementById("noteAutoCheckbox").checked,
    include_timestamp: document.getElementById("noteTimestamp").checked,
  };
}

async function updateNotePreview() {
  try {
    const data = await api("/api/note/preview", "POST", { note: getNotePayload(), calibration: getCalibration() });
    lastNotePngB64 = data.image_b64;
    document.getElementById("notePreviewImg").src = data.image_b64;
    document.getElementById("noteMeta").textContent = `${data.width}×${data.height} px • ok. ${data.length_cm} cm`;
  } catch (err) {
    showToast(`Błąd podglądu notatki: ${err.message}`, "error");
  }
}

function scheduleNotePreview() {
  clearTimeout(noteTimer);
  noteTimer = setTimeout(updateNotePreview, 200);
}

["noteTitle", "noteBody", "noteFontSize", "noteAlign", "noteFrame", "noteAutoCheckbox", "noteTimestamp"].forEach((id) => {
  document.getElementById(id).addEventListener("input", scheduleNotePreview);
  document.getElementById(id).addEventListener("change", scheduleNotePreview);
});

document.getElementById("downloadNotePngBtn").addEventListener("click", () => {
  if (lastNotePngB64) downloadDataUrl(lastNotePngB64, "notatka_384px.png");
});

document.getElementById("printNoteBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printNoteBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/note/print", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      note: getNotePayload(),
      calibration: getCalibration(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku notatki: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

// --- Diagnostics & Calibration ---
function getDiagHeatParams() {
  if (!document.getElementById("diagUseHeat").checked) return null;
  const ht = parseInt(document.getElementById("diagHeatTime").value || "80", 10);
  return [7, ht, 2];
}

document.getElementById("diagHeatTime").addEventListener("input", (e) => {
  document.getElementById("diagHeatVal").textContent = e.target.value;
});

async function loadDiagPreviews() {
  try {
    const [ruler, grad] = await Promise.all([
      api("/api/diagnostics/ruler", "POST", { preview_only: true }),
      api("/api/diagnostics/gradient", "POST", { preview_only: true }),
    ]);
    document.getElementById("rulerPreviewImg").src = ruler.image_b64;
    document.getElementById("gradientPreviewImg").src = grad.image_b64;
  } catch (_) {}
}

document.getElementById("runSppDiagBtn").addEventListener("click", async () => {
  const btn = document.getElementById("runSppDiagBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/diagnostics/spp", "POST", { port: getSelectedPort() });
    const d = res.decoded || {};
    const badges = document.getElementById("sppDiagBadges");
    const rows = [
      ["Drukarka gotowa", d.printer_ready],
      ["Offline", d.offline],
      ["Otwarta klapka", d.cover_open],
      ["Przycisk FEED", d.feed_button_pressed],
      ["Rolka załadowana", d.paper_loaded],
      ["Brak papieru", d.paper_out],
      ["Błąd (temp/napięcie)", d.recoverable_error],
    ];
    badges.innerHTML = rows
      .map(([lbl, val]) => `<div class="packing-row"><span>${lbl}</span><span class="packing-qty">${val === null ? "brak odp." : val ? "TAK" : "NIE"}</span></div>`)
      .join("");
    document.getElementById("sppDiagRaw").textContent = JSON.stringify(res, null, 2);
  } catch (err) {
    document.getElementById("sppDiagRaw").textContent = `Błąd: ${err.message}`;
    showToast(`Błąd diagnostyki SPP: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("runBleDiagBtn").addEventListener("click", async () => {
  const btn = document.getElementById("runBleDiagBtn");
  btn.disabled = true;
  document.getElementById("bleDiagRaw").textContent = "Skanowanie BLE (ok. 6 s)...";
  try {
    const res = await api("/api/diagnostics/ble", "POST", { name_filter: "FDT4" });
    document.getElementById("bleDiagRaw").textContent = JSON.stringify(res, null, 2);
  } catch (err) {
    document.getElementById("bleDiagRaw").textContent = `Błąd: ${err.message}`;
    showToast(`Błąd skanowania BLE: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("printRulerBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printRulerBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/diagnostics/ruler", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      heat_params: getDiagHeatParams(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku linijki: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("printGradientBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printGradientBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/diagnostics/gradient", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      heat_params: getDiagHeatParams(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku gradientu: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

refreshPorts();
initSchedule();
updateNotePreview();
loadDiagPreviews();

// --- Calibration Modal ---
function updateCalInfo() {
  const ml = Math.max(0, Math.min(40, parseInt(document.getElementById("calMarginLeft").value || "0", 10) || 0));
  const mr = Math.max(0, Math.min(40, parseInt(document.getElementById("calMarginRight").value || "0", 10) || 0));
  const active = 384 - ml - mr;
  document.getElementById("calInfo").textContent =
    ml === 0 && mr === 0
      ? "Aktywny obszar zadruku: 384 px (1:1 bez skalowania)"
      : `Aktywny obszar zadruku: ${active} px (lewy +${ml} px, prawy +${mr} px)`;
}

function openCalModal() {
  const cal = getCalibration();
  document.getElementById("calMarginLeft").value = cal.margin_left_px;
  document.getElementById("calMarginRight").value = cal.margin_right_px;
  updateCalInfo();
  document.getElementById("calModal").hidden = false;
}

document.getElementById("openCalBtn").addEventListener("click", openCalModal);
document.getElementById("calMarginLeft").addEventListener("input", updateCalInfo);
document.getElementById("calMarginRight").addEventListener("input", updateCalInfo);
document.getElementById("calTestBtn").addEventListener("click", printTestTicket);
document.getElementById("calRulerBtn").addEventListener("click", () => {
  document.getElementById("printRulerBtn").click();
});
document.getElementById("calSkipBtn").addEventListener("click", () => {
  if (!localStorage.getItem(CAL_STORAGE_KEY)) {
    localStorage.setItem(CAL_STORAGE_KEY, JSON.stringify({ margin_left_px: 0, margin_right_px: 0 }));
  }
  document.getElementById("calModal").hidden = true;
});
document.getElementById("calSaveBtn").addEventListener("click", () => {
  const ml = Math.max(0, Math.min(40, parseInt(document.getElementById("calMarginLeft").value || "0", 10) || 0));
  const mr = Math.max(0, Math.min(40, parseInt(document.getElementById("calMarginRight").value || "0", 10) || 0));
  localStorage.setItem(CAL_STORAGE_KEY, JSON.stringify({ margin_left_px: ml, margin_right_px: mr }));
  document.getElementById("calModal").hidden = true;
  showToast("Zapisano kalibrację marginesów.", "success");
  updateSchedulePreview();
  updateNotePreview();
  updateLifePreview();
  updateMoviePreview();
});

if (!localStorage.getItem(CAL_STORAGE_KEY)) {
  openCalModal();
}

// --- Life Visualization ---
const LIFE_PRESETS = [
  { label: "Pierwszy pocałunek", date: "01072012" },
  { label: "Ukończenie szkoły średniej", date: "20052014" },
  { label: "Pierwsze zarobione pieniądze", date: "01072016" },
  { label: "Pierwsza praca", date: "01022020" },
  { label: "Ukończenie studiów", date: "15062019" },
  { label: "Małżeństwo", date: "12082023" },
  { label: "Narodziny dziecka", date: "10032025" },
  { label: "65 lat — Przejście na emeryturę", date: "65" },
];
const LIFE_RANGE_PRESETS = [
  "Szkoła podstawowa",
  "Liceum / Technikum",
  "Studia",
  "Praca",
  "Związek / Małżeństwo",
];
function toDDMMYYYY(val) {
  if (!val) return "";
  const s = String(val).trim();
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (iso) return `${iso[3]} ${iso[2]} ${iso[1]}`;
  const compact = /^(\d{2})(\d{2})(\d{4})$/.exec(s);
  if (compact) return `${compact[1]} ${compact[2]} ${compact[3]}`;
  return s;
}

function toISODate(val) {
  const s = String(val || "").trim();
  const m = /^(\d{2})[\s.\-/]?(\d{2})[\s.\-/]?(\d{4})$/.exec(s);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
  return "";
}

function parseSortableTimestamp(val, birthStr) {
  const s = String(val || "").trim();
  const birthIso = toISODate(birthStr) || "1995-01-01";
  const birthMs = Date.parse(birthIso) || 0;
  const ageStr = s.toLowerCase().replace(/lat[a]?|rok/g, "").trim();
  if (ageStr && /^\d{1,3}(\.\d+)?$/.test(ageStr)) {
    return birthMs + parseFloat(ageStr) * 365.2425 * 86400000;
  }
  const iso = toISODate(s);
  if (iso) {
    const ts = Date.parse(iso);
    if (!Number.isNaN(ts)) return ts;
  }
  return Number.MAX_SAFE_INTEGER;
}

function splitDateParts(val) {
  const s = String(val || "").trim();
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (iso) return { dd: iso[3], mm: iso[2], yyyy: iso[1] };
  const dmy = /^(\d{2})[\s.\-/]?(\d{2})[\s.\-/]?(\d{4})$/.exec(s);
  if (dmy) return { dd: dmy[1], mm: dmy[2], yyyy: dmy[3] };
  return { dd: "", mm: "", yyyy: "" };
}

function bindSplitDate(container, initialVal, onValueChange, onCommit) {
  const ddEl = container.querySelector(".ds-dd");
  const mmEl = container.querySelector(".ds-mm");
  const yyyyEl = container.querySelector(".ds-yyyy");
  const pickBtn = container.querySelector(".ds-pick");
  const nativeEl = container.querySelector(".ds-native");

  const parts = splitDateParts(initialVal);
  ddEl.value = parts.dd;
  mmEl.value = parts.mm;
  yyyyEl.value = parts.yyyy;

  const getJoined = () => {
    const d = ddEl.value.trim().padStart(2, "0");
    const m = mmEl.value.trim().padStart(2, "0");
    const y = yyyyEl.value.trim();
    if (ddEl.value && mmEl.value && y.length === 4) return `${d} ${m} ${y}`;
    return `${ddEl.value} ${mmEl.value} ${yyyyEl.value}`.trim();
  };

  ddEl.addEventListener("input", () => {
    ddEl.value = ddEl.value.replace(/\D/g, "").slice(0, 2);
    if (ddEl.value.length === 2) mmEl.focus();
    onValueChange(getJoined());
  });
  mmEl.addEventListener("input", () => {
    mmEl.value = mmEl.value.replace(/\D/g, "").slice(0, 2);
    if (mmEl.value.length === 2) yyyyEl.focus();
    onValueChange(getJoined());
  });
  yyyyEl.addEventListener("input", () => {
    yyyyEl.value = yyyyEl.value.replace(/\D/g, "").slice(0, 4);
    onValueChange(getJoined());
  });

  [ddEl, mmEl, yyyyEl].forEach((el) => {
    el.addEventListener("change", () => {
      onValueChange(getJoined());
      if (onCommit && ddEl.value && mmEl.value && yyyyEl.value.length === 4) onCommit();
    });
  });

  pickBtn.addEventListener("click", () => {
    const iso = toISODate(getJoined());
    if (iso) nativeEl.value = iso;
    if (typeof nativeEl.showPicker === "function") nativeEl.showPicker();
    else nativeEl.click();
  });

  nativeEl.addEventListener("change", () => {
    if (nativeEl.value) {
      const p = splitDateParts(nativeEl.value);
      ddEl.value = p.dd;
      mmEl.value = p.mm;
      yyyyEl.value = p.yyyy;
      onValueChange(`${p.dd} ${p.mm} ${p.yyyy}`);
      if (onCommit) onCommit();
    }
  });
}

function sortLifeEventsChronologically() {
  lifeData.events.sort(
    (a, b) => parseSortableTimestamp(a.date, lifeData.birth_date) - parseSortableTimestamp(b.date, lifeData.birth_date),
  );
  renderLifeEvents();
  scheduleLifePreview();
}

function sortLifeRangesChronologically() {
  if (!Array.isArray(lifeData.ranges)) return;
  lifeData.ranges.sort(
    (a, b) =>
      parseSortableTimestamp(a.start_date, lifeData.birth_date) -
      parseSortableTimestamp(b.start_date, lifeData.birth_date),
  );
  renderLifeRanges();
  scheduleLifePreview();
}

let lifeData = {
  name: "Jan",
  birth_date: "15 05 1995",
  country: "Polska",
  sex: "M",
  variant: "tree_to_galaxy",
  events: [
    { date: "20 05 2014", title: "Matura", is_birth: false },
    { date: "01 07 2016", title: "Pierwsze zarobione pieniądze", is_birth: false },
  ],
  ranges: [
    { start_date: "01 09 2010", end_date: "20 05 2014", ongoing: false, title: "Liceum" },
    { start_date: "01 10 2014", end_date: "30 06 2019", ongoing: false, title: "Studia" },
    { start_date: "01 02 2020", end_date: "30 11 2026", ongoing: true, title: "Praca" },
  ],
};
let lifeCountries = [];
let lastLifePngB64 = null;
let lifeTimer = null;

function saveLifeLocal() {
  try {
    localStorage.setItem(LIFE_STORAGE_KEY, JSON.stringify(lifeData));
  } catch (_) {}
}

function updateLifeExpectancyText() {
  const c = lifeCountries.find((x) => x.name === lifeData.country);
  if (!c) return;
  const val = lifeData.sex === "F" ? c.female : lifeData.sex === "M" ? c.male : ((c.female + c.male) / 2).toFixed(1);
  document.getElementById("lifeExpectancyInfo").textContent = `Oczekiwana długość życia (${c.name}): ${val} lat`;
}

function renderLifeEvents() {
  const box = document.getElementById("lifeEventsContainer");
  box.innerHTML = "";
  lifeData.events.forEach((ev, idx) => {
    const row = document.createElement("div");
    row.className = "item-box";
    const isAgeMode = /^\d{1,3}(\.\d+)?$/.test(String(ev.date || "").trim());
    row.innerHTML = `
      <div class="grid-2" style="grid-template-columns: 185px 1fr auto; margin:0 0 6px; align-items:end;">
        <label class="field" style="margin:0;">
          <span>${isAgeMode ? "Wiek (lata)" : "Data (DD / MM / YYYY)"}</span>
          <div class="date-split ev-split" ${isAgeMode ? "hidden" : ""}>
            <input type="text" inputmode="numeric" maxlength="2" class="ds-dd" placeholder="DD" />
            <input type="text" inputmode="numeric" maxlength="2" class="ds-mm" placeholder="MM" />
            <input type="text" inputmode="numeric" maxlength="4" class="ds-yyyy" placeholder="YYYY" />
            <button type="button" class="btn btn-secondary btn-sm date-pick-btn ds-pick" title="Wybierz z kalendarza">📅</button>
            <input type="date" class="native-date-hidden ds-native" tabindex="-1" />
          </div>
          <input type="text" class="ev-age-input" placeholder="np. 65" value="${isAgeMode ? escapeHtml(ev.date) : ""}" ${isAgeMode ? "" : "hidden"} />
        </label>
        <label class="field" style="margin:0;">
          <span>Wydarzenie</span>
          <input type="text" class="ev-title" value="${escapeHtml(ev.title || "")}" />
        </label>
        <button class="btn btn-danger btn-sm ev-del">×</button>
      </div>
      <div class="btn-group" style="gap:14px;">
        <label class="checkbox-field">
          <input type="checkbox" class="ev-birth" ${ev.is_birth ? "checked" : ""} />
          <span>NARODZINY (wyrównaj do lewej)</span>
        </label>
        <label class="checkbox-field">
          <input type="checkbox" class="ev-age-mode" ${isAgeMode ? "checked" : ""} />
          <span>Podaj wiek (np. 65)</span>
        </label>
      </div>
    `;
    bindSplitDate(
      row.querySelector(".ev-split"),
      ev.date,
      (val) => {
        ev.date = val;
        scheduleLifePreview();
      },
      sortLifeEventsChronologically,
    );
    row.querySelector(".ev-age-input").addEventListener("input", (e) => {
      ev.date = e.target.value;
      scheduleLifePreview();
    });
    row.querySelector(".ev-age-input").addEventListener("change", sortLifeEventsChronologically);
    row.querySelector(".ev-age-mode").addEventListener("change", (e) => {
      ev.date = e.target.checked ? "65" : "01 01 2020";
      sortLifeEventsChronologically();
    });
    row.querySelector(".ev-birth").addEventListener("change", (e) => {
      ev.is_birth = e.target.checked;
      scheduleLifePreview();
    });
    row.querySelector(".ev-title").addEventListener("input", (e) => {
      ev.title = e.target.value;
      scheduleLifePreview();
    });
    row.querySelector(".ev-del").addEventListener("click", () => {
      lifeData.events.splice(idx, 1);
      renderLifeEvents();
      scheduleLifePreview();
    });
    box.appendChild(row);
  });
}

function renderLifeRanges() {
  const box = document.getElementById("lifeRangesContainer");
  box.innerHTML = "";
  if (!Array.isArray(lifeData.ranges)) lifeData.ranges = [];
  lifeData.ranges.forEach((rg, idx) => {
    const row = document.createElement("div");
    row.className = "item-box";
    row.innerHTML = `
      <div class="grid-2" style="grid-template-columns: 185px 185px 1fr auto; margin:0 0 6px; align-items:end;">
        <label class="field" style="margin:0;">
          <span>Od (DD / MM / YYYY)</span>
          <div class="date-split rg-start-split">
            <input type="text" inputmode="numeric" maxlength="2" class="ds-dd" placeholder="DD" />
            <input type="text" inputmode="numeric" maxlength="2" class="ds-mm" placeholder="MM" />
            <input type="text" inputmode="numeric" maxlength="4" class="ds-yyyy" placeholder="YYYY" />
            <button type="button" class="btn btn-secondary btn-sm date-pick-btn ds-pick" title="Wybierz z kalendarza">📅</button>
            <input type="date" class="native-date-hidden ds-native" tabindex="-1" />
          </div>
        </label>
        <label class="field" style="margin:0;">
          <span>Do (DD / MM / YYYY)</span>
          <div class="date-split rg-end-split">
            <input type="text" inputmode="numeric" maxlength="2" class="ds-dd" placeholder="DD" ${rg.ongoing ? "disabled" : ""} />
            <input type="text" inputmode="numeric" maxlength="2" class="ds-mm" placeholder="MM" ${rg.ongoing ? "disabled" : ""} />
            <input type="text" inputmode="numeric" maxlength="4" class="ds-yyyy" placeholder="YYYY" ${rg.ongoing ? "disabled" : ""} />
            <button type="button" class="btn btn-secondary btn-sm date-pick-btn ds-pick" title="Wybierz z kalendarza" ${rg.ongoing ? "disabled" : ""}>📅</button>
            <input type="date" class="native-date-hidden ds-native" tabindex="-1" />
          </div>
        </label>
        <label class="field" style="margin:0;">
          <span>Okres / nazwa</span>
          <input type="text" class="rg-title" value="${escapeHtml(rg.title || "")}" />
        </label>
        <button class="btn btn-danger btn-sm rg-del">×</button>
      </div>
      <label class="checkbox-field">
        <input type="checkbox" class="rg-ongoing" ${rg.ongoing ? "checked" : ""} />
        <span>Nadal trwa (do dziś)</span>
      </label>
    `;
    bindSplitDate(
      row.querySelector(".rg-start-split"),
      rg.start_date,
      (val) => {
        rg.start_date = val;
        scheduleLifePreview();
      },
      sortLifeRangesChronologically,
    );
    bindSplitDate(
      row.querySelector(".rg-end-split"),
      rg.end_date,
      (val) => {
        rg.end_date = val;
        scheduleLifePreview();
      },
      sortLifeRangesChronologically,
    );
    row.querySelector(".rg-title").addEventListener("input", (e) => {
      rg.title = e.target.value;
      scheduleLifePreview();
    });
    row.querySelector(".rg-ongoing").addEventListener("change", (e) => {
      rg.ongoing = e.target.checked;
      const endSplit = row.querySelector(".rg-end-split");
      endSplit.querySelectorAll("input, button").forEach((el) => {
        el.disabled = rg.ongoing;
      });
      scheduleLifePreview();
    });
    row.querySelector(".rg-del").addEventListener("click", () => {
      lifeData.ranges.splice(idx, 1);
      renderLifeRanges();
      scheduleLifePreview();
    });
    box.appendChild(row);
  });
}

async function updateLifePreview() {
  saveLifeLocal();
  updateLifeExpectancyText();
  try {
    const data = await api("/api/life/preview", "POST", { life: lifeData, calibration: getCalibration() });
    lastLifePngB64 = data.image_b64;
    document.getElementById("lifePreviewImg").src = data.image_b64;
    document.getElementById("lifeMeta").textContent = `${data.width}×${data.height} px • ok. ${data.length_cm} cm`;
  } catch (err) {
    showToast(`Błąd wizualizacji życia: ${err.message}`, "error");
  }
}

function scheduleLifePreview() {
  clearTimeout(lifeTimer);
  lifeTimer = setTimeout(updateLifePreview, 250);
}

async function initLife() {
  const saved = localStorage.getItem(LIFE_STORAGE_KEY);
  if (saved) {
    try {
      lifeData = JSON.parse(saved);
    } catch (_) {}
  }
  try {
    const res = await api("/api/life/countries");
    lifeCountries = res.countries || [];
    const sel = document.getElementById("lifeCountry");
    sel.innerHTML = "";
    lifeCountries.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.name;
      opt.textContent = `${c.name} (K: ${c.female}, M: ${c.male})`;
      sel.appendChild(opt);
    });
    sel.value = lifeData.country || "Polska";
  } catch (_) {}

  document.getElementById("lifeName").value = lifeData.name || "";
  document.getElementById("lifeSex").value = lifeData.sex || "M";
  document.getElementById("lifeVariant").value = lifeData.variant || "tree_to_galaxy";
  bindSplitDate(
    document.getElementById("lifeBirthSplit"),
    lifeData.birth_date || "15 05 1995",
    (val) => {
      lifeData.birth_date = val;
      scheduleLifePreview();
    },
  );

  const presetsBox = document.getElementById("lifePresets");
  LIFE_PRESETS.forEach((preset) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "quick-btn";
    btn.textContent = `+ ${preset.label}`;
    btn.addEventListener("click", () => {
      lifeData.events.push({ date: toDDMMYYYY(preset.date), title: preset.label });
      sortLifeEventsChronologically();
    });
    presetsBox.appendChild(btn);
  });

  const rangePresetsBox = document.getElementById("lifeRangePresets");
  LIFE_RANGE_PRESETS.forEach((title) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "quick-btn";
    btn.textContent = `+ ${title}`;
    btn.addEventListener("click", () => {
      if (!Array.isArray(lifeData.ranges)) lifeData.ranges = [];
      lifeData.ranges.push({ start_date: "01 01 2018", end_date: "01 01 2022", ongoing: false, title });
      sortLifeRangesChronologically();
    });
    rangePresetsBox.appendChild(btn);
  });

  renderLifeEvents();
  renderLifeRanges();
  updateLifePreview();
}

["lifeName", "lifeCountry", "lifeSex", "lifeVariant"].forEach((id) => {
  document.getElementById(id).addEventListener("input", () => {
    lifeData.name = document.getElementById("lifeName").value;
    lifeData.country = document.getElementById("lifeCountry").value;
    lifeData.sex = document.getElementById("lifeSex").value;
    lifeData.variant = document.getElementById("lifeVariant").value;
    scheduleLifePreview();
  });
  document.getElementById(id).addEventListener("change", () => {
    lifeData.country = document.getElementById("lifeCountry").value;
    lifeData.sex = document.getElementById("lifeSex").value;
    lifeData.variant = document.getElementById("lifeVariant").value;
    scheduleLifePreview();
  });
});

document.getElementById("sortLifeEventsBtn").addEventListener("click", sortLifeEventsChronologically);
document.getElementById("sortLifeRangesBtn").addEventListener("click", sortLifeRangesChronologically);

document.getElementById("addLifeEventBtn").addEventListener("click", () => {
  lifeData.events.push({ date: "01 01 2022", title: "Ważne wydarzenie" });
  sortLifeEventsChronologically();
});

document.getElementById("addLifeRangeBtn").addEventListener("click", () => {
  if (!Array.isArray(lifeData.ranges)) lifeData.ranges = [];
  lifeData.ranges.push({ start_date: "01 01 2020", end_date: "01 01 2024", ongoing: false, title: "Nowy okres" });
  sortLifeRangesChronologically();
});

document.getElementById("downloadLifePngBtn").addEventListener("click", () => {
  if (lastLifePngB64) downloadDataUrl(lastLifePngB64, "linia_zycia_384px.png");
});

document.getElementById("printLifeBtn").addEventListener("click", async () => {
  const btn = document.getElementById("printLifeBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/life/print", "POST", {
      port: getSelectedPort(),
      feed: getFeedLines(),
      life: lifeData,
      calibration: getCalibration(),
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku linii życia: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

initLife();

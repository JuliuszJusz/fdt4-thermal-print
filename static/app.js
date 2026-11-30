const STORAGE_KEY = "fdt4_schedule_v1";
const DAY_STATES = ["required", "optional", "off"];
const DAY_LABELS_STATE = {
  required: "Zalecany",
  optional: "Opcjonalny",
  off: "Brak",
};

let schedule = null;
let lastSchedPngB64 = null;
let posterSourceB64 = null;
let lastPosterStrips = [];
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

async function updateSchedulePreview() {
  try {
    const data = await api("/api/schedule/preview", "POST", { schedule, mode: "full" });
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
        <button type="button" class="quick-btn" data-mode="alt">Co 2. dzień</button>
        <button type="button" class="quick-btn" data-mode="clear">Wyczyść</button>
      `;
      quick.querySelectorAll(".quick-btn").forEach((qb) => {
        qb.addEventListener("click", () => {
          if (qb.dataset.mode === "all") {
            item.days = Array(days.length).fill("required");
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
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku listy pakowania: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

// --- Poster / Panorama ---
function getPosterPayload() {
  return {
    image_b64: posterSourceB64,
    strips: parseInt(document.getElementById("posterStrips").value || "1", 10),
    rotate_deg: parseInt(document.getElementById("posterRotate").value || "0", 10),
    dither: document.getElementById("posterDither").value,
    gamma: parseFloat(document.getElementById("posterGamma").value || "1.25"),
    sharpen: document.getElementById("posterSharpen").checked,
    autocontrast: document.getElementById("posterAutocontrast").checked,
    markers: document.getElementById("posterMarkers").checked,
    cut_labels: document.getElementById("posterCutLabels").checked,
  };
}

function handlePosterFile(file) {
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    posterSourceB64 = reader.result;
    document.getElementById("posterFileInfo").textContent = `Wybrano: ${file.name} (${Math.round(file.size / 1024)} KB)`;
    renderPosterPreview();
  };
  reader.readAsDataURL(file);
}

async function renderPosterPreview() {
  if (!posterSourceB64) return;
  try {
    const data = await api("/api/poster/preview", "POST", getPosterPayload());
    lastPosterStrips = data.strips || [];
    const grid = document.getElementById("posterStripsGrid");
    grid.innerHTML = "";
    lastPosterStrips.forEach((s) => {
      const card = document.createElement("div");
      card.className = "strip-card";
      card.innerHTML = `
        <img src="${s.image_b64}" alt="Pasek ${s.index}" />
        <span class="strip-label">Pasek ${s.index}/${lastPosterStrips.length} (${s.width}×${s.height} px • ${s.length_cm} cm)</span>
      `;
      grid.appendChild(card);
    });
    const widthCm = ((data.total_width || 0) / 80).toFixed(1);
    const heightCm = ((data.height || 0) / 80).toFixed(1);
    document.getElementById("posterMeta").textContent = `${lastPosterStrips.length} pasków • ${data.total_width}×${data.height} px (ok. ${widthCm} × ${heightCm} cm)`;
    document.getElementById("downloadStripsBtn").disabled = !lastPosterStrips.length;
    document.getElementById("printPosterBtn").disabled = !lastPosterStrips.length;
  } catch (err) {
    showToast(`Błąd podglądu panoramy: ${err.message}`, "error");
  }
}

const dropZone = document.getElementById("dropZone");
const posterFileInput = document.getElementById("posterFileInput");
dropZone.addEventListener("click", () => posterFileInput.click());
dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("dragover");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("dragover");
  if (e.dataTransfer.files[0]) handlePosterFile(e.dataTransfer.files[0]);
});
posterFileInput.addEventListener("change", (e) => {
  if (e.target.files[0]) handlePosterFile(e.target.files[0]);
});

document.getElementById("posterGamma").addEventListener("input", (e) => {
  document.getElementById("gammaVal").textContent = parseFloat(e.target.value).toFixed(2);
});

["posterStrips", "posterRotate", "posterDither", "posterGamma", "posterSharpen", "posterAutocontrast", "posterMarkers", "posterCutLabels"].forEach((id) => {
  document.getElementById(id).addEventListener("change", renderPosterPreview);
});

document.getElementById("renderPosterBtn").addEventListener("click", renderPosterPreview);

document.getElementById("downloadStripsBtn").addEventListener("click", () => {
  lastPosterStrips.forEach((s) => {
    downloadDataUrl(s.image_b64, `pasek_${String(s.index).padStart(2, "0")}_z_${String(lastPosterStrips.length).padStart(2, "0")}.png`);
  });
});

document.getElementById("printPosterBtn").addEventListener("click", async () => {
  if (!posterSourceB64) return;
  const btn = document.getElementById("printPosterBtn");
  btn.disabled = true;
  try {
    const payload = {
      ...getPosterPayload(),
      port: getSelectedPort(),
      feed: getFeedLines(),
      start_strip: parseInt(document.getElementById("posterStartStrip").value || "1", 10),
    };
    const res = await api("/api/poster/print", "POST", payload);
    showToast(res.message, "success");
  } catch (err) {
    showToast(`Błąd druku panoramy: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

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
    const data = await api("/api/note/preview", "POST", { note: getNotePayload() });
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

"use strict";

const TOKEN = document.body.dataset.token;
const $ = (sel) => document.querySelector(sel);

const CATEGORIES = {
  duplicates: { title: "Duplicates", desc: "Exact copies and resized or re-saved versions of the same photo. The best one is marked Keep.", group: true },
  similar: { title: "Similar shots", desc: "Photos taken seconds apart that look alike. The sharpest one is marked Keep.", group: true },
  screenshots: { title: "Screenshots", desc: "Select the ones you no longer need.", group: false },
  quality: { title: "Blurry, dark & overexposed", desc: "Check before deleting: blur detection can flag photos that are soft on purpose.", group: false },
  documents: { title: "Photos of documents", desc: "Receipts, paperwork and whiteboards.", group: false },
};
const ORDER = Object.keys(CATEGORIES);
const PAGE = 25; // blocks rendered per scroll step

const state = {
  data: null,
  selected: new Set(),
  filter: "all",
  blocks: [],
  rendered: 0,
  lightbox: { list: [], index: 0 },
  lastScan: JSON.parse(localStorage.getItem("lastScan") || "null"),
};

// ---------- helpers ----------

async function api(path, body) {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "X-Token": TOKEN, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || res.statusText);
  return data;
}

const imgUrl = (kind, path, extra = "") => `/api/${kind}?p=${encodeURIComponent(path)}&t=${encodeURIComponent(TOKEN)}${extra}`;

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function size(n) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return i === 0 ? `${n} B` : `${n.toFixed(1)} ${units[i]}`;
}

function date(ts) {
  if (!ts) return "date unknown";
  return new Date(ts * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function plural(n, word, many = word + "s") {
  return `${n.toLocaleString()} ${n === 1 ? word : many}`;
}

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 4000);
}

function show(view) {
  for (const v of ["start", "scan", "results"]) $(`#view-${v}`).hidden = v !== view;
  $("#topbar-folder").hidden = view !== "results";
}

// ---------- start screen ----------

async function initStart() {
  const cfg = await api("/api/config");
  const form = $("#scan-form");
  const d = cfg.defaults;
  form.blur_threshold.value = d.blur_threshold;
  form.similar_seconds.value = d.similar_seconds;
  const syncRanges = () => {
    $("#blur-value").textContent = form.blur_threshold.value;
    $("#seconds-value").textContent = form.similar_seconds.value + "s";
  };
  form.blur_threshold.oninput = form.similar_seconds.oninput = syncRanges;
  syncRanges();

  if (!cfg.tesseract) {
    form.documents.checked = false;
    form.documents.disabled = true;
    $("#opt-documents").classList.add("disabled");
    $("#documents-hint").textContent = "Needs Tesseract OCR, which isn't installed. See the README.";
  }
  form.quality.onchange = () => {
    if (cfg.tesseract) form.documents.disabled = !form.quality.checked;
  };

  form.folder.value = localStorage.getItem("folder") || "";

  $("#browse").onclick = async () => {
    const btn = $("#browse");
    btn.disabled = true;
    btn.textContent = "Choose in the dialog…";
    try {
      const r = await api("/api/browse", { initial: form.folder.value || null });
      if (r.folder) form.folder.value = r.folder;
    } catch (e) {
      showStartError(e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Browse…";
    }
  };

  form.onsubmit = (ev) => {
    ev.preventDefault();
    startScan({
      folder: form.folder.value.trim(),
      similar: form.similar.checked,
      quality: form.quality.checked,
      documents: form.documents.checked && !form.documents.disabled,
      blur_threshold: Number(form.blur_threshold.value),
      similar_seconds: Number(form.similar_seconds.value),
      ask_again: form.ask_again.checked,
    });
  };

  $("#change-folder").onclick = () => show("start");
  $("#rescan").onclick = () => state.lastScan && startScan(state.lastScan);
}

function showStartError(msg) {
  const el = $("#start-error");
  el.textContent = msg;
  el.hidden = !msg;
}

async function startScan(req) {
  showStartError("");
  try {
    await api("/api/scan", req);
  } catch (e) {
    show("start");
    showStartError(e.message);
    return;
  }
  localStorage.setItem("folder", req.folder);
  state.lastScan = req;
  localStorage.setItem("lastScan", JSON.stringify(req));
  show("scan");
  pollStatus();
}

async function pollStatus() {
  const bar = $("#progress-bar");
  for (;;) {
    let s;
    try {
      s = await api("/api/status");
    } catch (e) {
      $("#scan-message").textContent = "Lost contact with the app. Is it still running?";
      return;
    }
    if (s.state === "scanning") {
      $("#scan-message").textContent = s.message || "Working…";
      const known = s.total > 0 && s.done < s.total;
      bar.classList.toggle("indeterminate", !known);
      bar.style.width = known ? `${(100 * s.done) / s.total}%` : "";
      await new Promise((r) => setTimeout(r, 400));
      continue;
    }
    if (s.state === "error") {
      show("start");
      showStartError(s.message);
      return;
    }
    await loadResults(true);
    return;
  }
}

// ---------- results ----------

async function loadResults(fresh) {
  const data = await api("/api/findings");
  const alive = new Set(data.findings.flatMap((f) => f.photos.map((p) => p.path)));
  if (fresh) {
    state.selected = new Set();
    for (const f of data.findings) {
      if (CATEGORIES[f.category].group) for (const p of f.photos) if (p.suggest_delete) state.selected.add(p.path);
    }
    state.filter = "all";
    state.rendered = PAGE;
    window.scrollTo(0, 0);
  } else {
    for (const p of [...state.selected]) if (!alive.has(p)) state.selected.delete(p);
  }
  state.data = data;
  $("#current-folder").textContent = data.root;
  $("#current-folder").title = data.root;
  show("results");
  render();
}

function counts() {
  const c = Object.fromEntries(ORDER.map((k) => [k, 0]));
  for (const f of state.data.findings) c[f.category]++;
  return c;
}

function render() {
  const data = state.data;
  const c = counts();
  const groups = c.duplicates + c.similar;
  const singles = c.screenshots + c.quality + c.documents;

  $("#summary").innerHTML = [
    stat(data.photo_count.toLocaleString(), "photos scanned"),
    stat(groups.toLocaleString(), "duplicate & similar groups"),
    stat(singles.toLocaleString(), "possibly unwanted photos"),
    stat(size(data.reclaimable), "freed if you accept every suggestion"),
  ].join("");

  const notes = [...data.notes];
  if (data.errors.length) notes.push(`${plural(data.errors.length, "file")} couldn't be read and were skipped (e.g. ${esc(data.errors[0].path)}).`);
  $("#notes").innerHTML = notes.map((n) => `<div class="note">${n}</div>`).join("");

  const tabs = [["all", "All", data.findings.length], ...ORDER.filter((k) => c[k]).map((k) => [k, CATEGORIES[k].title, c[k]])];
  if (!tabs.some(([k]) => k === state.filter)) state.filter = "all";
  $("#tabs").innerHTML = tabs
    .map(([k, label, n]) => `<button class="tab" role="tab" data-filter="${k}" aria-selected="${k === state.filter}">${label}<span class="count">${n.toLocaleString()}</span></button>`)
    .join("");

  const empty = data.findings.length === 0;
  $("#empty").hidden = !empty;
  $("#toolbar").hidden = empty;

  const banner = $("#deleted-banner");
  banner.hidden = !data.deleted_count;
  if (data.deleted_count) {
    banner.innerHTML = `<b>${plural(data.deleted_count, "photo")} (${size(data.freed)}) moved to the Recycle Bin.</b>
      This doesn't remove them from Google Photos: delete the same photos there to free cloud storage.
      List of deleted files: <code>${esc(data.log_path)}</code>`;
  }

  buildBlocks();
  renderList();
  updateSelectionUI();
}

function stat(value, label) {
  return `<div class="stat"><div class="value">${value}</div><div class="label">${label}</div></div>`;
}

/** The list is a flat sequence of blocks (section headers, group cards, tile grids), rendered in pages. */
function buildBlocks() {
  const blocks = [];
  for (const cat of ORDER) {
    if (state.filter !== "all" && state.filter !== cat) continue;
    const items = state.data.findings.filter((f) => f.category === cat);
    if (!items.length) continue;
    blocks.push({ type: "head", cat, items });
    if (CATEGORIES[cat].group) {
      for (const f of items) blocks.push({ type: "group", finding: f });
    } else {
      for (let i = 0; i < items.length; i += 60) blocks.push({ type: "singles", cat, items: items.slice(i, i + 60) });
    }
  }
  state.blocks = blocks;
}

function renderList() {
  const html = state.blocks.slice(0, state.rendered).map(renderBlock).join("");
  $("#list").innerHTML = html;
}

function renderBlock(b) {
  if (b.type === "head") {
    const meta = CATEGORIES[b.cat];
    const actions = meta.group
      ? `<button class="btn ghost small" data-act="keep-section" data-cat="${b.cat}">Keep all ${plural(b.items.length, "group")}</button>`
      : `<button class="btn ghost small" data-act="select-section" data-cat="${b.cat}">Select all</button>
         <button class="btn ghost small" data-act="unselect-section" data-cat="${b.cat}">Select none</button>
         <button class="btn ghost small" data-act="keep-section" data-cat="${b.cat}">Keep all</button>`;
    const n = meta.group ? plural(b.items.length, "group") : plural(b.items.length, "photo");
    return `<div class="section-head"><div><h2>${meta.title} <span class="muted">· ${n}</span></h2><p class="muted">${meta.desc}</p></div>
      <div class="section-actions">${actions}</div></div>`;
  }
  if (b.type === "group") {
    const f = b.finding;
    const title = f.kind === "duplicates" ? "Duplicates" : "Similar shots";
    const sel = f.photos.filter((p) => state.selected.has(p.path)).length;
    return `<section class="card group" data-finding="${f.id}">
      <div class="group-head">
        <div class="group-title">${title} <span class="muted">· ${plural(f.photos.length, "photo")} · <span class="group-sel">${sel} selected</span></span></div>
        <div class="group-actions">
          <button class="btn ghost small" data-act="keep-group" data-id="${f.id}" title="Keep every photo in this group and don't ask again">Keep all</button>
          <button class="btn danger small" data-act="delete-group" data-id="${f.id}" ${sel ? "" : "disabled"}>Delete selected</button>
        </div>
      </div>
      <div class="tiles">${f.photos.map((p) => tile(p, f)).join("")}</div>
    </section>`;
  }
  return `<div class="tiles singles">${b.items.map((f) => tile(f.photos[0], f, true)).join("")}</div>`;
}

function tile(p, f, single = false) {
  const selected = state.selected.has(p.path);
  const keeper = !single && !p.suggest_delete;
  const reason = keeper ? "Suggested keep" : p.reason;
  return `<div class="tile ${selected ? "selected" : ""} ${keeper ? "keeper" : ""}" data-path="${esc(p.path)}" data-finding="${f.id}">
    <button class="thumb" data-act="view" title="View full size"><img loading="lazy" src="${imgUrl("thumb", p.path)}" alt=""></button>
    <label class="check"><input type="checkbox" data-act="toggle" ${selected ? "checked" : ""}> Delete</label>
    ${keeper ? '<span class="badge">KEEP</span>' : ""}
    <div class="meta">
      <div class="name" title="${esc(p.name)}">${esc(p.name)}</div>
      <div class="sub">${p.width}×${p.height} · ${size(p.size)}</div>
      <div class="sub">${date(p.taken_at)}</div>
      <div class="reason">${esc(reason)}</div>
    </div>
    ${single ? `<div class="tile-actions"><button class="btn ghost small" data-act="keep-one" data-id="${f.id}" title="Keep this photo and don't ask again">Keep</button></div>` : ""}
  </div>`;
}

// infinite scroll
new IntersectionObserver((entries) => {
  if (entries.some((e) => e.isIntersecting) && state.data && state.rendered < state.blocks.length) {
    state.rendered += PAGE;
    renderList();
  }
}, { rootMargin: "800px" }).observe($("#sentinel"));

// ---------- selection ----------

function setSelected(path, on) {
  if (on) state.selected.add(path);
  else state.selected.delete(path);
  for (const el of document.querySelectorAll(".tile")) {
    if (el.dataset.path !== path) continue;
    el.classList.toggle("selected", on);
    el.querySelector("input[type=checkbox]").checked = on;
  }
  updateSelectionUI();
}

function photoIndex() {
  const m = new Map();
  for (const f of state.data.findings) for (const p of f.photos) m.set(p.path, p);
  return m;
}

function updateSelectionUI() {
  const idx = photoIndex();
  let bytes = 0;
  for (const p of state.selected) bytes += idx.get(p)?.size || 0;
  const btn = $("#delete-selected");
  btn.disabled = state.selected.size === 0;
  btn.textContent = state.selected.size ? `Delete ${plural(state.selected.size, "photo")} · ${size(bytes)}` : "Delete selected";
  for (const card of document.querySelectorAll(".group")) {
    const f = state.data.findings.find((x) => String(x.id) === card.dataset.finding);
    if (!f) continue;
    const n = f.photos.filter((p) => state.selected.has(p.path)).length;
    card.querySelector(".group-sel").textContent = `${n} selected`;
    card.querySelector('[data-act="delete-group"]').disabled = n === 0;
  }
}

// ---------- actions ----------

$("#list").addEventListener("click", async (ev) => {
  const el = ev.target.closest("[data-act]");
  if (!el) return;
  const act = el.dataset.act;
  const tileEl = el.closest(".tile");

  if (act === "toggle") {
    setSelected(tileEl.dataset.path, el.checked);
  } else if (act === "view") {
    openLightbox(tileEl.dataset.path);
  } else if (act === "keep-group" || act === "keep-one") {
    await keep([Number(el.dataset.id)]);
  } else if (act === "delete-group") {
    const f = state.data.findings.find((x) => x.id === Number(el.dataset.id));
    await confirmDelete(f.photos.filter((p) => state.selected.has(p.path)).map((p) => p.path));
  } else if (act === "select-section" || act === "unselect-section") {
    for (const f of state.data.findings) if (f.category === el.dataset.cat) for (const p of f.photos) {
      if (act === "select-section") state.selected.add(p.path);
      else state.selected.delete(p.path);
    }
    renderList();
    updateSelectionUI();
  } else if (act === "keep-section") {
    const ids = state.data.findings.filter((f) => f.category === el.dataset.cat).map((f) => f.id);
    if (confirm(`Keep all ${ids.length} items in “${CATEGORIES[el.dataset.cat].title}”? You won't be asked about them again.`)) await keep(ids);
  }
});

$("#tabs").addEventListener("click", (ev) => {
  const tab = ev.target.closest("[data-filter]");
  if (!tab) return;
  state.filter = tab.dataset.filter;
  state.rendered = PAGE;
  render();
  window.scrollTo({ top: 0 });
});

$("#select-suggested").onclick = () => {
  for (const f of state.data.findings) if (CATEGORIES[f.category].group) for (const p of f.photos) if (p.suggest_delete) state.selected.add(p.path);
  renderList();
  updateSelectionUI();
};
$("#clear-selection").onclick = () => {
  state.selected.clear();
  renderList();
  updateSelectionUI();
};
$("#delete-selected").onclick = () => confirmDelete([...state.selected]);

async function keep(ids) {
  try {
    await api("/api/keep", { ids });
    toast(ids.length === 1 ? "Kept. You won't be asked about it again." : `Kept ${ids.length} items.`);
    await loadResults(false);
  } catch (e) {
    toast(`Couldn't save: ${e.message}`);
  }
}

function confirmDelete(paths) {
  if (!paths.length) return;
  const idx = photoIndex();
  const bytes = paths.reduce((s, p) => s + (idx.get(p)?.size || 0), 0);
  const chosen = new Set(paths);

  const byCat = {};
  const wholeGroups = [];
  for (const f of state.data.findings) {
    const n = f.photos.filter((p) => chosen.has(p.path)).length;
    if (!n) continue;
    byCat[f.category] = (byCat[f.category] || 0) + n;
    if (CATEGORIES[f.category].group && n === f.photos.length) wholeGroups.push(f);
  }

  $("#confirm-title").textContent = `Move ${plural(paths.length, "photo")} (${size(bytes)}) to the Recycle Bin?`;
  const list = ORDER.filter((k) => byCat[k]).map((k) => `<li>${CATEGORIES[k].title}: ${byCat[k].toLocaleString()}</li>`).join("");
  const warning = wholeGroups.length
    ? `<p class="warning"><b>Every photo is selected in ${plural(wholeGroups.length, "group")}</b>, so no copy of those pictures will be left in this folder.</p>`
    : "";
  $("#confirm-body").innerHTML = `<ul>${list}</ul>${warning}<p class="muted small">You can restore them from the Recycle Bin. Takeout .json files next to the photos are removed too.</p>`;

  const dlg = $("#confirm");
  return new Promise((resolve) => {
    $("#confirm-cancel").onclick = () => { dlg.close(); resolve(false); };
    $("#confirm-ok").onclick = async () => {
      $("#confirm-ok").disabled = true;
      try {
        const r = await api("/api/delete", { paths });
        dlg.close();
        let msg = `Moved ${plural(r.deleted.length, "photo")} to the Recycle Bin.`;
        if (r.failed.length) msg += ` ${r.failed.length} couldn't be moved (${r.failed[0].error}).`;
        toast(msg);
        await loadResults(false);
        resolve(true);
      } catch (e) {
        toast(`Delete failed: ${e.message}`);
        resolve(false);
      } finally {
        $("#confirm-ok").disabled = false;
      }
    };
    dlg.showModal();
  });
}

// ---------- lightbox ----------

function visiblePhotos() {
  const out = [];
  for (const b of state.blocks) {
    if (b.type === "group") out.push(...b.finding.photos);
    if (b.type === "singles") out.push(...b.items.map((f) => f.photos[0]));
  }
  return out;
}

function openLightbox(path) {
  const list = visiblePhotos();
  state.lightbox = { list, index: Math.max(0, list.findIndex((p) => p.path === path)) };
  showLightboxPhoto();
  $("#lightbox").showModal();
}

function showLightboxPhoto() {
  const { list, index } = state.lightbox;
  const p = list[index];
  if (!p) return;
  $("#lb-img").src = imgUrl("photo", p.path);
  $("#lb-info").innerHTML = `<b title="${esc(p.name)}">${esc(p.name)}</b>
    ${p.width}×${p.height} · ${size(p.size)} · ${date(p.taken_at)} · ${index + 1} of ${list.length}
    ${p.reason ? ` · <span style="color:#ff9b9b">${esc(p.reason)}</span>` : ""}`;
  $("#lb-select").checked = state.selected.has(p.path);
  $("#lb-prev").disabled = index === 0;
  $("#lb-next").disabled = index === list.length - 1;
}

function moveLightbox(d) {
  const lb = state.lightbox;
  lb.index = Math.min(lb.list.length - 1, Math.max(0, lb.index + d));
  showLightboxPhoto();
}

$("#lb-prev").onclick = () => moveLightbox(-1);
$("#lb-next").onclick = () => moveLightbox(1);
$("#lb-close").onclick = () => $("#lightbox").close();
$("#lb-select").onchange = (ev) => setSelected(state.lightbox.list[state.lightbox.index].path, ev.target.checked);
$("#lb-reveal").onclick = () => api("/api/reveal", { paths: [state.lightbox.list[state.lightbox.index].path] }).catch((e) => toast(e.message));
$("#lightbox").addEventListener("keydown", (ev) => {
  if (ev.key === "ArrowLeft") moveLightbox(-1);
  else if (ev.key === "ArrowRight") moveLightbox(1);
  else if (ev.key === " " && ev.target.tagName !== "INPUT") {
    ev.preventDefault();
    const p = state.lightbox.list[state.lightbox.index];
    setSelected(p.path, !state.selected.has(p.path));
    $("#lb-select").checked = state.selected.has(p.path);
  }
});
$("#lightbox").addEventListener("click", (ev) => {
  if (ev.target.id === "lightbox") $("#lightbox").close(); // click on the dark background
});

// ---------- boot ----------

(async function boot() {
  try {
    await initStart();
    const s = await api("/api/status");
    if (s.state === "scanning") { show("scan"); pollStatus(); }
    else if (s.state === "ready") await loadResults(true);
    else show("start");
  } catch (e) {
    document.body.innerHTML = `<p style="padding:24px">Couldn't start: ${esc(e.message)}. Restart the app.</p>`;
  }
})();

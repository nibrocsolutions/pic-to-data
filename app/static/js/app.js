const KINDS = [
  ["receipt", "Receipt"],
  ["invoice", "Invoice"],
  ["statement", "Statement"],
  ["label", "Label"],
  ["form", "Form"],
  ["table", "Table"],
  ["card", "Card"],
  ["note", "Note"],
  ["photo", "Photo"],
];
const KIND_LABEL = Object.fromEntries(KINDS);
const FACT_ORDER = ["money", "measure", "percent", "ratio", "date", "time", "pair", "email", "phone", "url", "text"];
const FACT_TITLE = {
  money: "Money",
  measure: "Measures",
  percent: "Percents",
  ratio: "Readings",
  date: "Dates",
  time: "Times",
  pair: "Fields",
  email: "Email",
  phone: "Phone",
  url: "Links",
  text: "Other text",
};

const state = {
  tab: "read",
  status: "",
  tone: "",
  shareUrl: "",
  collection: "",
  query: "",
  kind: "",
  captures: [],
  kinds: [],
  total: 0,
  detail: null,
  overview: null,
  series: [],
  reportKind: "",
  reportCollection: "",
  showAllSeries: false,
  pending: false,
};

const app = document.getElementById("app");
let searchTimer = 0;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function kindName(kind) {
  return KIND_LABEL[kind] || kind || "Picture";
}

function showDay(iso) {
  if (!iso) return "";
  const [year, month, day] = iso.split("-").map(Number);
  if (!year || !month || !day) return iso;
  return new Date(year, month - 1, day).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function showWhen(capture) {
  const day = showDay(capture.noted_on);
  if (day && capture.noted_at) return `${day} · ${capture.noted_at}`;
  if (day) return day;
  if (!capture.created_at) return "";
  const created = new Date(capture.created_at);
  if (Number.isNaN(created.getTime())) return "";
  return created.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function moneyText(number, unit) {
  const symbol = { USD: "$", EUR: "€", GBP: "£" }[unit] || "";
  const sign = number < 0 ? "-" : "";
  return sign + symbol + Math.abs(number).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function statText(series, key) {
  const value = series[key];
  if (series.kind === "money") return moneyText(value, series.unit);
  const unit = series.unit ? ` ${series.unit}` : "";
  const shown = Number.isInteger(value) ? String(value) : String(Math.round(value * 100) / 100);
  return shown + unit;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (response.status === 204) return null;
  const type = response.headers.get("content-type") || "";
  const body = type.includes("json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = body && body.detail ? body.detail : "That didn't work.";
    throw new Error(typeof detail === "string" ? detail : "That didn't work.");
  }
  return body;
}

function setBusy(pending) {
  state.pending = pending;
  document.body.classList.toggle("busy", pending);
}

function go(hash) {
  if (location.hash === hash) render();
  else location.hash = hash;
}

function route() {
  const hash = (location.hash || "#read").replace(/^#/, "");
  const picture = hash.match(/^picture\/(\d+)$/);
  if (picture) {
    state.tab = "library";
    loadDetail(Number(picture[1]));
    return;
  }
  state.detail = null;
  if (hash === "library") {
    state.tab = "library";
    loadLibrary();
    return;
  }
  if (hash === "reports") {
    state.tab = "reports";
    loadReports();
    return;
  }
  state.tab = "read";
  render();
}

async function loadLibrary() {
  const params = new URLSearchParams();
  if (state.query) params.set("q", state.query);
  if (state.kind) params.set("kind", state.kind);
  try {
    const data = await api("/api/captures?" + params.toString());
    state.captures = data.captures;
    state.total = data.total;
    state.kinds = data.kinds;
    state.status = "";
  } catch (error) {
    state.tone = "bad";
    state.status = error.message;
  }
  render();
}

async function loadDetail(id) {
  try {
    state.detail = await api("/api/captures/" + id);
    state.status = "";
  } catch (error) {
    state.detail = null;
    state.tone = "bad";
    state.status = error.message;
  }
  render();
}

async function loadReports() {
  const params = new URLSearchParams();
  if (state.reportKind) params.set("kind", state.reportKind);
  if (state.reportCollection) params.set("collection", state.reportCollection);
  const query = params.toString();
  const suffix = query ? "?" + query : "";
  try {
    const [overview, series] = await Promise.all([
      api("/api/reports/overview" + suffix),
      api("/api/reports/series" + suffix),
    ]);
    state.overview = overview;
    state.series = series.series;
    state.status = "";
  } catch (error) {
    state.tone = "bad";
    state.status = error.message;
  }
  render();
}

function banner() {
  if (!state.status) return "";
  return `<p class="banner ${state.tone === "bad" ? "bad" : "good"}">${esc(state.status)}</p>`;
}

function brand() {
  return `<div class="top"><button class="brand" type="button" data-action="home"><span class="mark"></span>Pictures</button></div>`;
}

function readView() {
  return `
    ${brand()}
    ${banner()}
    <h1>Read a picture</h1>
    <p class="lede">A receipt, label, form, whiteboard, screenshot, or any other picture with words. Pictures files the numbers, dates, and fields it can find.</p>
    <div class="stack" style="margin-top:14px">
      <label class="field">Group, if you want these together
        <input id="group" value="${esc(state.collection)}" placeholder="Bills, labs, receipts" maxlength="60" ${state.pending ? "disabled" : ""}>
      </label>
      <div class="drop" id="drop">
        <strong>Drop a picture here</strong>
        <p class="muted">or choose one from this phone</p>
        <div class="pair" style="width:100%">
          <button class="primary" type="button" data-action="pick" ${state.pending ? "disabled" : ""}>Choose a picture</button>
          <button class="secondary" type="button" data-action="camera" ${state.pending ? "disabled" : ""}>Take a photo</button>
        </div>
        <input id="file" type="file" accept="image/*" hidden>
        <input id="camera" type="file" accept="image/*" capture="environment" hidden>
      </div>
      <details class="card">
        <summary>iPhone shortcut</summary>
        <p class="muted">Share a picture to a shortcut that posts it here. The picture is read on this machine and is not sent anywhere else.</p>
        <ol class="steps">
          <li>The shortcut receives Images and Files. Its first action is Continue Shortcut in App.</li>
          <li>Get Contents of URL, method POST, to <code>${esc(state.shareUrl || "/share")}</code>.</li>
          <li>The request body is the file. A form field named picture works too.</li>
          <li>Add <code>?collection=Bills</code> when that shortcut should file one group.</li>
        </ol>
      </details>
    </div>`;
}

function libraryView() {
  if (state.detail) return detailView(state.detail);
  const chips = [`<button class="chip ${state.kind ? "" : "on"}" type="button" data-action="kind" data-kind="">All</button>`]
    .concat((state.kinds.length ? state.kinds : KINDS.map(([kind]) => ({ kind, count: 0 })))
      .filter((item) => item.count)
      .map((item) => `<button class="chip ${state.kind === item.kind ? "on" : ""}" type="button" data-action="kind" data-kind="${esc(item.kind)}">${esc(kindName(item.kind))}${item.count ? ` ${item.count}` : ""}</button>`))
    .join("");
  const rows = state.captures.length
    ? state.captures.map((item) => `
        <button class="rowcard" type="button" data-action="open" data-id="${item.id}">
          <div><span class="kind">${esc(kindName(item.kind))}</span></div>
          <strong>${esc(item.title)}</strong>
          <span class="meta">${esc([showWhen(item), item.collection, item.fact_count + " fields", item.highlight].filter(Boolean).join(" · "))}</span>
        </button>`).join("")
    : `<p class="empty">Nothing filed${state.query || state.kind ? " for that search" : " yet"}. Read a picture and it will show up here.</p>`;
  return `
    ${brand()}
    ${banner()}
    <h1>Library</h1>
    <p class="lede">${state.total} picture${state.total === 1 ? "" : "s"} on this machine.</p>
    <div class="stack" style="margin-top:14px">
      <label class="field">Search
        <input id="q" value="${esc(state.query)}" placeholder="Total, a name, a date" autocomplete="off">
      </label>
      <div class="chips">${chips}</div>
      ${rows}
    </div>`;
}

function detailView(item) {
  const groups = FACT_ORDER
    .map((kind) => {
      const facts = item.facts.filter((fact) => fact.kind === kind);
      if (!facts.length) return "";
      const rows = facts.map((fact) => {
        const value = fact.kind === "url" ? linkValue(fact.value) : esc(fact.value);
        return `<div class="fact"><b>${esc(fact.label)}</b><span>${value}</span></div>`;
      }).join("");
      return `<h3>${esc(FACT_TITLE[kind] || kind)}</h3>${rows}`;
    })
    .join("");
  const options = KINDS.map(([kind, label]) => `<option value="${kind}" ${item.kind === kind ? "selected" : ""}>${label}</option>`).join("");
  return `
    ${brand()}
    ${banner()}
    <button class="secondary" type="button" data-action="back">Back to the library</button>
    <div class="stack" style="margin-top:12px">
      <article class="card">
        ${item.has_image ? `<img class="shot" alt="${esc(item.title)}" src="/api/captures/${item.id}/image">` : ""}
        <p class="lede">${esc(item.summary)}</p>
        <p class="meta">${esc(showWhen(item))}${item.quality ? ` · read quality ${item.quality}` : ""}</p>
      </article>
      <form class="card stack" id="edit">
        <label class="field">Title
          <input name="title" value="${esc(item.title)}" maxlength="80" required>
        </label>
        <div class="pair">
          <label class="field">Type
            <select name="kind">${options}</select>
          </label>
          <label class="field">Group
            <input name="collection" value="${esc(item.collection)}" maxlength="60" placeholder="Bills">
          </label>
        </div>
        <button class="primary" type="submit" ${state.pending ? "disabled" : ""}>Save changes</button>
      </form>
      <article class="card">
        <h2>What was read</h2>
        ${groups || `<p class="empty">No text was found in this picture.</p>`}
        ${item.raw_text ? `<details><summary>All of the text</summary><pre class="text">${esc(item.raw_text)}</pre></details>` : ""}
      </article>
      <button class="danger" type="button" data-action="delete" data-id="${item.id}" ${state.pending ? "disabled" : ""}>Remove this picture</button>
    </div>`;
}

function linkValue(value) {
  const raw = String(value || "");
  try {
    const url = new URL(raw.startsWith("www.") ? "https://" + raw : raw);
    if (url.protocol === "http:" || url.protocol === "https:") {
      return `<a class="linkish" href="${esc(url.href)}" rel="noreferrer">${esc(raw)}</a>`;
    }
  } catch (error) {
    return esc(raw);
  }
  return esc(raw);
}

function reportsView() {
  const overview = state.overview || { captures: 0, facts: 0, by_kind: [], by_collection: [], money: { by_unit: [] }, recent: [] };
  const kindOptions = [`<option value="">Every type</option>`]
    .concat(KINDS.map(([kind, label]) => `<option value="${kind}" ${state.reportKind === kind ? "selected" : ""}>${label}</option>`))
    .join("");
  const groups = overview.collections || [];
  const groupOptions = [`<option value="">Every group</option>`]
    .concat(groups.map((item) => `<option value="${esc(item.collection)}" ${state.reportCollection === item.collection ? "selected" : ""}>${esc(item.collection)}</option>`))
    .join("");
  const money = (overview.money && overview.money.by_unit) || [];
  const moneyCard = money.length
    ? money.map((item) => `<div class="stat"><b>${esc(moneyText(item.sum, item.unit))}</b><span>${item.count} total${item.count === 1 ? "" : "s"} · avg ${esc(moneyText(item.avg, item.unit))}</span></div>`).join("")
    : `<p class="empty">No totals yet. A total, amount due, or balance on a picture shows up here.</p>`;
  const visible = state.showAllSeries ? state.series : state.series.slice(0, 6);
  const seriesCards = visible.map((series, index) => seriesCard(series, index)).join("");
  const more = state.series.length > 6
    ? `<button class="secondary" type="button" data-action="more">${state.showAllSeries ? "Show fewer" : `Show all ${state.series.length}`}</button>`
    : "";
  return `
    ${brand()}
    ${banner()}
    <h1>Reports</h1>
    <p class="lede">Every repeated field becomes a report. Filter by the type Pictures guessed, or by a group you named.</p>
    <div class="stack" style="margin-top:14px">
      <div class="pair">
        <label class="field">Type
          <select id="report-kind">${kindOptions}</select>
        </label>
        <label class="field">Group
          <select id="report-group">${groupOptions}</select>
        </label>
      </div>
      <div class="stats">
        <div class="stat card"><b>${overview.captures}</b><span>Pictures</span></div>
        <div class="stat card"><b>${overview.facts}</b><span>Fields read</span></div>
      </div>
      <article class="card">
        <h2>Totals</h2>
        <div class="stats" style="margin-top:8px">${moneyCard}</div>
      </article>
      ${overview.by_kind && overview.by_kind.length ? `<article class="card"><h2>By type</h2><p class="lede">${overview.by_kind.map((item) => `${esc(kindName(item.kind))} ${item.count}`).join(" · ")}</p></article>` : ""}
      ${seriesCards || `<article class="card"><p class="empty">Read a picture with numbers on it and those numbers will collect here, under whatever they were called.</p></article>`}
      ${more}
      <div class="pair">
        <a class="secondary" href="/api/export.csv" style="text-align:center;text-decoration:none">Download CSV</a>
        <a class="secondary" href="/api/export" style="text-align:center;text-decoration:none">Download JSON</a>
      </div>
    </div>`;
}

function seriesCard(series, index) {
  const max = Math.max(...series.points.map((point) => Math.abs(point.value)), 1);
  const bars = series.points.slice(-12).map((point) => {
    const height = Math.max(8, Math.round((Math.abs(point.value) / max) * 88));
    return `<button type="button" data-action="open" data-id="${point.capture_id}" title="${esc(point.title)}">
      <i style="height:${height}px"></i>
      <small>${esc(point.text || String(point.value))}</small>
    </button>`;
  }).join("");
  return `<article class="card">
    <div class="series-head">
      <h2>${esc(series.label)}</h2>
      <span>${series.count} · ${esc(series.kind)}</span>
    </div>
    <p class="fine">Sum ${esc(statText(series, "sum"))} · avg ${esc(statText(series, "avg"))} · ${esc(statText(series, "min"))} to ${esc(statText(series, "max"))}</p>
    <div class="trend">${bars}</div>
  </article>`;
}

function render() {
  const focus = document.activeElement;
  const focusId = focus && focus.id;
  const caret = focusId && focus.selectionStart;
  if (state.tab === "library") app.innerHTML = libraryView();
  else if (state.tab === "reports") app.innerHTML = reportsView();
  else app.innerHTML = readView();
  document.querySelectorAll("#nav button").forEach((button) => {
    button.classList.toggle("on", button.dataset.tab === state.tab);
  });
  if (focusId) {
    const next = document.getElementById(focusId);
    if (next) {
      next.focus();
      if (caret != null && next.setSelectionRange) next.setSelectionRange(caret, caret);
    }
  }
  bindDrop();
}

async function upload(file) {
  if (!file) return;
  const group = document.getElementById("group");
  state.collection = group ? group.value : state.collection;
  const body = new FormData();
  body.append("picture", file);
  body.append("collection", state.collection || "");
  setBusy(true);
  state.status = "Reading that picture…";
  state.tone = "good";
  render();
  try {
    const saved = await api("/api/pictures", { method: "POST", body });
    state.tone = "good";
    state.status = saved.summary || "Filed.";
    setBusy(false);
    go("#picture/" + saved.id);
  } catch (error) {
    setBusy(false);
    state.tone = "bad";
    state.status = error.message;
    render();
  }
}

function bindDrop() {
  const drop = document.getElementById("drop");
  if (!drop) return;
  drop.addEventListener("dragover", (event) => {
    event.preventDefault();
    drop.classList.add("over");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    drop.classList.remove("over");
    const file = event.dataTransfer.files && event.dataTransfer.files[0];
    upload(file);
  });
}

app.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "home") go("#read");
  if (action === "pick") document.getElementById("file").click();
  if (action === "camera") document.getElementById("camera").click();
  if (action === "kind") {
    state.kind = button.dataset.kind || "";
    loadLibrary();
  }
  if (action === "open") go("#picture/" + button.dataset.id);
  if (action === "back") go("#library");
  if (action === "more") {
    state.showAllSeries = !state.showAllSeries;
    render();
  }
  if (action === "delete") {
    if (!confirm("Remove this picture and everything read from it?")) return;
    setBusy(true);
    try {
      await api("/api/captures/" + button.dataset.id, { method: "DELETE" });
      setBusy(false);
      state.tone = "good";
      state.status = "Removed.";
      go("#library");
    } catch (error) {
      setBusy(false);
      state.tone = "bad";
      state.status = error.message;
      render();
    }
  }
});

app.addEventListener("change", (event) => {
  if (event.target.id === "file" || event.target.id === "camera") {
    upload(event.target.files && event.target.files[0]);
    event.target.value = "";
  }
  if (event.target.id === "report-kind" || event.target.id === "report-group") {
    state.reportKind = document.getElementById("report-kind").value;
    state.reportCollection = document.getElementById("report-group").value;
    state.showAllSeries = false;
    loadReports();
  }
  if (event.target.id === "group") state.collection = event.target.value;
});

app.addEventListener("input", (event) => {
  if (event.target.id !== "q") return;
  state.query = event.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadLibrary, 250);
});

app.addEventListener("submit", async (event) => {
  const form = event.target;
  if (form.id !== "edit" || !state.detail) return;
  event.preventDefault();
  const payload = {
    title: form.title.value,
    kind: form.kind.value,
    collection: form.collection.value,
  };
  setBusy(true);
  try {
    state.detail = await api("/api/captures/" + state.detail.id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.tone = "good";
    state.status = "Saved.";
  } catch (error) {
    state.tone = "bad";
    state.status = error.message;
  }
  setBusy(false);
  render();
});

document.getElementById("nav").addEventListener("click", (event) => {
  const button = event.target.closest("[data-tab]");
  if (!button) return;
  go("#" + button.dataset.tab);
});

window.addEventListener("hashchange", route);

api("/api/health").then((data) => {
  state.shareUrl = data.share_url || "";
  if (state.tab === "read") render();
}).catch(() => {});

route();

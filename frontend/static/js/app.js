// ServeHub front end: hash router, API client, and views. No framework, no build step.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fmt = new Intl.NumberFormat();
const fmtDate = (iso, opts = { month: "short", day: "numeric" }) =>
  new Date(iso + "T00:00:00").toLocaleDateString(undefined, opts);
const fmtTime = (hhmm) => {
  const [h, m] = hhmm.split(":").map(Number);
  return new Date(2000, 0, 1, h, m).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
};

// ---------- API ----------
async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}
const qs = (params) => {
  const p = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  return p.toString() ? `?${p}` : "";
};

// ---------- state ----------
const state = {
  campuses: [],
  teams: [],
  campusId: localStorage.getItem("campusId") || "",
  shiftStatus: "open",
};

function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => el.classList.remove("show"), 2600);
}

function fillSelect(select, items, { placeholder, value } = {}) {
  select.innerHTML = (placeholder ? `<option value="">${esc(placeholder)}</option>` : "") +
    items.map((i) => `<option value="${i.id}">${esc(i.name)}</option>`).join("");
  if (value != null) select.value = value;
}

// ---------- router ----------
const views = { dashboard: renderDashboard, schedule: renderSchedule, volunteers: renderVolunteers, attendance: renderAttendance, match: renderMatch, ready: renderReady, status: renderStatus };

function route() {
  const name = location.hash.slice(1) in views ? location.hash.slice(1) : "dashboard";
  $$(".view").forEach((v) => (v.hidden = v.id !== `view-${name}`));
  window.scrollTo(0, 0);  // every page starts at its top
  if (name !== "ready") stopReadyRefresh();  // only refresh Campus Ready while it's on screen
  $$("nav a").forEach((a) => a.dataset.route === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  views[name]().catch((e) => toast(e.message));
}

// Numbers on the dashboard roll up from 0 when the page shows.
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
function countUp(root) {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const end = Number(el.dataset.count);
    if (reduceMotion || !end) return;
    const start = performance.now(), ms = 900;
    const step = (now) => {
      const t = Math.min((now - start) / ms, 1);
      el.textContent = fmt.format(Math.round(end * (1 - (1 - t) ** 3)));
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

// ---------- dashboard ----------
async function renderDashboard() {
  const sunday = new Date();
  sunday.setDate(sunday.getDate() + ((7 - sunday.getDay()) % 7));
  $("#hero-date").textContent = `Next up: ${sunday.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" })}`;

  const d = await api(`/api/dashboard${qs({ campus_id: state.campusId })}`);
  const latest = d.latest;
  const delta = d.change_pct;
  const deltaHtml = delta == null ? "" :
    `<div class="delta ${delta >= 0 ? "up" : "down"}">${delta >= 0 ? "▲" : "▼"} ${Math.abs(delta)}% vs prior week</div>`;

  $("#kpis").innerHTML = [
    { label: `In person · ${latest ? fmtDate(latest.service_date) : "—"}`, n: latest?.in_person, extra: deltaHtml },
    { label: "Online viewers", n: latest?.online },
    { label: "Active volunteers", n: d.active_volunteers },
    { label: "Open shifts (next 2 weeks)", n: d.open_shifts,
      extra: d.fill_rate == null ? "" : `<div class="delta">${d.fill_rate}% filled</div>` },
  ].map((k) => `<div class="kpi"><div class="label">${esc(k.label)}</div>
      <div class="value" ${k.n != null ? `data-count="${k.n}"` : ""}>${k.n != null ? fmt.format(k.n) : "—"}</div>${k.extra || ""}</div>`).join("");
  countUp($("#kpis"));

  drawTrend($("#trend-chart"), d.trend);

  $("#team-bars").innerHTML = d.fill_by_team.length ? d.fill_by_team.map((t) => {
    const pct = t.total ? Math.round((t.filled / t.total) * 100) : 0;
    return `<div class="bar-row"><span>${esc(t.team)}</span>
      <div class="bar" role="progressbar" aria-label="${esc(t.team)} shifts filled" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><span style="width:${pct}%"></span></div>
      <span class="pct">${t.filled}/${t.total}</span></div>`;
  }).join("") : `<p class="empty">No upcoming shifts.</p>`;
}

function drawTrend(el, data) {
  if (!data.length) { el.innerHTML = `<p class="empty">No attendance recorded yet.</p>`; return; }
  const W = 560, H = 220, P = { t: 16, r: 16, b: 28, l: 48 };
  const vals = data.map((d) => d.in_person);
  const max = Math.max(...vals) * 1.1, min = Math.min(...vals) * 0.85;
  const x = (i) => P.l + (i * (W - P.l - P.r)) / Math.max(data.length - 1, 1);
  const y = (v) => H - P.b - ((v - min) / (max - min || 1)) * (H - P.t - P.b);
  const pts = data.map((d, i) => `${x(i)},${y(d.in_person)}`);
  const ticks = [min, (min + max) / 2, max];

  el.setAttribute("aria-label", `In-person attendance from ${fmt.format(vals[0])} to ${fmt.format(vals.at(-1))} over ${data.length} weekends`);
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">
    <defs>
      <linearGradient id="line-grad" x1="0" x2="1"><stop offset="0" style="stop-color:var(--accent)"/><stop offset="1" style="stop-color:var(--accent)"/></linearGradient>
      <linearGradient id="area-grad" x1="0" x2="0" y1="0" y2="1"><stop offset="0" style="stop-color:var(--accent);stop-opacity:.18"/><stop offset="1" style="stop-color:var(--accent);stop-opacity:0"/></linearGradient>
    </defs>
    ${ticks.map((t) => `<line class="axis" x1="${P.l}" x2="${W - P.r}" y1="${y(t)}" y2="${y(t)}"/>
      <text x="${P.l - 8}" y="${y(t) + 4}" text-anchor="end">${fmt.format(Math.round(t / 10) * 10)}</text>`).join("")}
    <polygon class="area" points="${P.l},${H - P.b} ${pts.join(" ")} ${x(data.length - 1)},${H - P.b}"/>
    <polyline class="line" pathLength="1" points="${pts.join(" ")}"/>
    ${data.map((d, i) => `<circle class="dot" style="--i:${i}" cx="${x(i)}" cy="${y(d.in_person)}" r="4"><title>${fmtDate(d.service_date)}: ${fmt.format(d.in_person)}</title></circle>
      <text x="${x(i)}" y="${H - 8}" text-anchor="middle">${fmtDate(d.service_date)}</text>`).join("")}
  </svg>`;
}

// ---------- schedule ----------
async function renderSchedule() {
  $$(".segmented button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.status === state.shiftStatus)));
  const shifts = await api(`/api/shifts${qs({ campus_id: state.campusId, status: state.shiftStatus })}`);
  const list = $("#schedule-list");
  if (!shifts.length) { list.innerHTML = `<div class="card empty">Nothing here. Every shift is covered. 🎉</div>`; return; }

  const groups = new Map();
  for (const s of shifts) {
    const key = `${s.service_date}|${s.start_time}|${s.campus}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(s);
  }
  list.innerHTML = [...groups].map(([key, items]) => {
    const [d, t, campus] = key.split("|");
    const open = items.filter((s) => !s.volunteer_id).length;
    return `<article class="card service">
      <h2><span>${fmtDate(d, { weekday: "short", month: "short", day: "numeric" })} · ${fmtTime(t)} · ${esc(campus)}</span>
        <span class="muted">${open} open</span></h2>
      <ul class="shift-list">${items.map((s) => `
        <li class="shift" style="--i:${items.indexOf(s)}">
          <div><strong>${esc(s.role)}</strong><div class="team">${esc(s.team)}</div></div>
          <div>${s.volunteer_id ? esc(s.volunteer) : `<span class="badge open">Open</span>`}</div>
          <div>${s.volunteer_id
            ? `<button class="btn small" data-unassign="${s.id}" aria-label="Remove ${esc(s.volunteer)} from ${esc(s.role)}">Remove</button>`
            : `<button class="btn small primary" data-assign="${s.id}" data-desc="${esc(`${s.role} · ${s.team} · ${fmtDate(d)} ${fmtTime(t)} · ${campus}`)}">Fill</button>`}</div>
        </li>`).join("")}
      </ul></article>`;
  }).join("");
}

async function openAssign(btn) {
  const dlg = $("#assign-dialog");
  const select = $("select", dlg);
  $("#assign-desc").textContent = btn.dataset.desc;
  $(".form-error", dlg).textContent = "";
  const people = await api(`/api/shifts/${btn.dataset.assign}/candidates`);
  fillSelect(select, people, { placeholder: people.length ? "Choose a volunteer" : "No one available on this team" });
  select.disabled = !people.length;
  $("button[type=submit]", dlg).disabled = !people.length;
  dlg.dataset.shiftId = btn.dataset.assign;
  dlg.showModal();
}

// ---------- volunteers ----------
let searchTimer;
async function renderVolunteers() {
  const rows = await api(`/api/volunteers${qs({ campus_id: state.campusId, team_id: $("#vol-team").value, q: $("#vol-search").value.trim() })}`);
  $("#vol-rows").innerHTML = rows.length ? rows.map((v) => `<tr>
      <td>${esc(v.first_name)} ${esc(v.last_name)}</td><td>${esc(v.email)}</td>
      <td>${esc(v.campus)}</td><td>${esc(v.team)}</td>
      <td><span class="badge ${v.active ? "active" : "inactive"}">${v.active ? "Active" : "Inactive"}</span></td></tr>`).join("")
    : `<tr><td colspan="5" class="empty">No volunteers match.</td></tr>`;
  $("#vol-count").textContent = `${rows.length} volunteer${rows.length === 1 ? "" : "s"}`;
}

// ---------- attendance ----------
async function renderAttendance() {
  const form = $("#attendance-form");
  fillSelect(form.campus_id, state.campuses, { placeholder: "Choose a campus", value: state.campusId });
  const today = new Date();
  const sunday = new Date(today); sunday.setDate(today.getDate() - today.getDay());
  if (!form.service_date.value) form.service_date.value = sunday.toLocaleDateString("en-CA");
  form.service_date.max = today.toLocaleDateString("en-CA");
}

// ---------- Module 1: Serve Matcher (find your team) ----------
// The quiz lives in the browser; scoring happens on the server (backend/app/services/matcher_service.py).
const quiz = { questions: [], step: 0, answers: {} };

async function renderMatch() {
  if (!quiz.questions.length) quiz.questions = await api("/api/matcher/questions");
  if ($("#quiz-results").hidden) showQuestion();
}

function showQuestion() {
  const q = quiz.questions[quiz.step];
  const total = quiz.questions.length;
  const bar = $(".quiz-progress");
  bar.setAttribute("aria-valuenow", String(quiz.step));
  bar.setAttribute("aria-valuemax", String(total));
  $("span", bar).style.width = `${(quiz.step / total) * 100}%`;
  $(".quiz-step").textContent = `Question ${quiz.step + 1} of ${total}`;
  $(".quiz-question").textContent = q.text;
  $(".quiz-options").innerHTML = q.options.map((o) => `
    <label class="quiz-option">
      <input type="radio" name="quiz-${q.id}" value="${esc(o.id)}" ${quiz.answers[q.id] === o.id ? "checked" : ""}>
      <span>${esc(o.label)}</span>
    </label>`).join("");
  $("#quiz-back").disabled = quiz.step === 0;
  $("#quiz-next").disabled = !quiz.answers[q.id];
  $("#quiz-next").textContent = quiz.step === total - 1 ? "See my matches" : "Next";
}

async function showResults() {
  const matches = await api("/api/matcher/results", {
    method: "POST",
    body: { answers: quiz.answers, campus_id: state.campusId ? Number(state.campusId) : null },
  });
  $("#quiz").hidden = true;
  $("#quiz-results").hidden = false;
  $("#join-form").hidden = true;
  const where = state.campusId ? `at ${state.campuses.find((c) => String(c.id) === state.campusId)?.name}` : "across all campuses";
  $("#match-cards").innerHTML = matches.map((m, i) => `
    <article class="card match-card ${i === 0 ? "best" : ""}" style="--i:${i}">
      ${i === 0 ? `<span class="badge active">Best match</span>` : ""}
      <h3>${esc(m.team)}</h3>
      <div class="bar" role="progressbar" aria-label="${esc(m.team)} match" aria-valuenow="${m.percent}" aria-valuemin="0" aria-valuemax="100"><span style="width:${m.percent}%"></span></div>
      <p class="match-pct">${m.percent}% match</p>
      ${m.reasons.length ? `<ul class="reasons">${m.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}
      <p class="muted">${m.open_shifts} open shift${m.open_shifts === 1 ? "" : "s"} ${where}</p>
      <button type="button" class="btn ${i === 0 ? "primary" : ""}" data-join="${m.team_id}" data-team="${esc(m.team)}">Join ${esc(m.team)}</button>
    </article>`).join("");
  $("#quiz-results").scrollIntoView({ behavior: "smooth", block: "start" });
}

function restartQuiz() {
  quiz.step = 0;
  quiz.answers = {};
  $("#quiz").hidden = false;
  $("#quiz-results").hidden = true;
  showQuestion();
}

function wireMatch() {
  $(".quiz-options").addEventListener("change", (e) => {
    quiz.answers[quiz.questions[quiz.step].id] = e.target.value;
    $("#quiz-next").disabled = false;
  });
  $("#quiz-back").addEventListener("click", () => { quiz.step -= 1; showQuestion(); });
  $("#quiz-next").addEventListener("click", () => {
    if (quiz.step < quiz.questions.length - 1) { quiz.step += 1; showQuestion(); }
    else showResults().catch((e) => toast(e.message));
  });
  $("#quiz-restart").addEventListener("click", restartQuiz);

  // "Join <team>": open the sign-up form with that team picked.
  $("#match-cards").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-join]");
    if (!btn) return;
    const form = $("#join-form");
    form.reset();
    $(".form-error", form).textContent = "";
    form.team_id.value = btn.dataset.join;
    $("#join-title").textContent = `Join the ${btn.dataset.team} team`;
    fillSelect(form.campus_id, state.campuses, { placeholder: "Choose a campus", value: state.campusId });
    form.hidden = false;
    form.first_name.focus();
  });

  // Joining reuses the same volunteers API the Volunteers page uses.
  $("#join-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitForm(e.target, async (data) => {
      await api("/api/volunteers", { method: "POST", body: data });
      toast(`Welcome to the team, ${data.first_name}! Pick a shift on the Schedule page.`);
      e.target.hidden = true;
    });
  });
}

// ---------- Module 2: Sunday Readiness Checklist (campus ready) ----------
// HQ sees every campus; one campus's checklist opens below. The page refreshes
// itself every 15 seconds so HQ sees other campuses' updates without reloading.
const ready = { campusId: null, timer: null, date: null, items: [] };
const STATUS_TEXT = { ready: "Ready", in_progress: "In progress", problem: "Problem", not_started: "Not started" };

async function renderReady() {
  ready.campusId = ready.campusId || state.campusId || null;
  $("#ready-name").value = localStorage.getItem("readyName") || "";
  await refreshReady();
  stopReadyRefresh();
  ready.timer = setInterval(() => refreshReady().catch(() => {}), 15000);
}

function stopReadyRefresh() {
  clearInterval(ready.timer);
  ready.timer = null;
}

// Redraw only when something changed, so the 15-second refresh doesn't swallow
// a tap or move keyboard focus while someone is using the checklist.
function setHTMLIfChanged(el, html) {
  if (el._lastHTML === html) return;
  el.innerHTML = html;
  el._lastHTML = html;
}

async function refreshReady() {
  const o = await api("/api/checklist/overview");
  ready.date = o.service_date;
  const readyCount = o.campuses.filter((c) => c.status === "ready").length;
  const now = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
  $("#ready-meta").textContent =
    `${fmtDate(o.service_date, { weekday: "long", month: "long", day: "numeric" })} · ` +
    `${readyCount} of ${o.campuses.length} campuses ready · updated ${now}`;
  setHTMLIfChanged($("#ready-overview"), o.campuses.map((c) => {
    const pct = c.total ? Math.round((c.done / c.total) * 100) : 0;
    const selected = String(c.campus_id) === String(ready.campusId);
    const last = c.last_update ? ` · last update ${fmtTime(c.last_update.slice(11, 16))}` : "";
    return `<button type="button" class="card ready-card ${c.status} ${selected ? "selected" : ""}"
        data-campus="${c.campus_id}" aria-pressed="${selected}">
      <span class="status-pill ${c.status}">${STATUS_TEXT[c.status]}</span>
      <strong>${esc(c.campus)}</strong>
      <div class="bar" role="progressbar" aria-label="${esc(c.campus)} checklist progress" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><span style="width:${pct}%"></span></div>
      <span class="muted">${c.done} of ${c.total} done${last}</span>
      ${c.issues.map((i) => `<span class="issue">⚠ ${esc(i.label)}: ${esc(i.note)}</span>`).join("")}
    </button>`;
  }).join(""));
  if (ready.campusId) await renderCampusChecklist();
}

async function renderCampusChecklist() {
  const data = await api(`/api/checklist/${ready.campusId}`);
  ready.items = data.items;
  $("#ready-campus").hidden = false;
  $("#ready-campus-title").textContent = `${data.campus} checklist`;
  const areas = [...new Set(data.items.map((i) => i.area))];
  setHTMLIfChanged($("#ready-items"), areas.map((area) => `
    <fieldset class="ready-area">
      <legend>${esc(area)}</legend>
      ${data.items.filter((i) => i.area === area).map(itemRow).join("")}
    </fieldset>`).join(""));
}

function itemRow(i) {
  const who = i.updated_by
    ? `<span class="muted small">${i.status === "done" ? "Checked" : "Reported"} by ${esc(i.updated_by)}</span>` : "";
  const undo = i.status !== "pending"
    ? `<button type="button" class="btn small" data-item="${i.id}" data-status="pending" aria-label="Undo ${esc(i.label)}">Undo</button>` : "";
  return `
    <div class="ready-item ${i.status}">
      <div>
        <span class="ready-label">${esc(i.label)}</span>
        ${i.status === "issue" ? `<span class="issue">⚠ ${esc(i.note)}</span>` : ""}
        ${who}
      </div>
      <div class="ready-actions" role="group" aria-label="${esc(i.label)}">
        <button type="button" class="btn small ${i.status === "done" ? "primary" : ""}" data-item="${i.id}" data-status="done" aria-pressed="${i.status === "done"}">✓ Done</button>
        <button type="button" class="btn small ${i.status === "issue" ? "danger" : ""}" data-item="${i.id}" data-status="issue" aria-pressed="${i.status === "issue"}">⚠ Problem</button>
        ${undo}
      </div>
    </div>`;
}

async function setItem(itemId, status, note) {
  await api(`/api/checklist/${ready.campusId}/items/${itemId}`, {
    method: "POST",
    body: { status, note, updated_by: $("#ready-name").value.trim() },
  });
  await refreshReady();
}

function wireReady() {
  $("#ready-overview").addEventListener("click", (e) => {
    const card = e.target.closest("[data-campus]");
    if (!card) return;
    ready.campusId = card.dataset.campus;
    refreshReady()
      .then(() => $("#ready-campus").scrollIntoView({ behavior: "smooth", block: "start" }))
      .catch((err) => toast(err.message));
  });

  $("#ready-name").addEventListener("change", (e) => localStorage.setItem("readyName", e.target.value.trim()));

  $("#ready-items").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-item]");
    if (!btn) return;
    if (btn.dataset.status === "issue") {
      const dlg = $("#issue-dialog");
      const item = ready.items.find((i) => String(i.id) === btn.dataset.item);
      dlg.dataset.item = btn.dataset.item;
      $("#issue-item").textContent = item ? item.label : "";
      $("#issue-form").reset();
      $(".form-error", dlg).textContent = "";
      dlg.showModal();
      return;
    }
    setItem(btn.dataset.item, btn.dataset.status).catch((err) => toast(err.message));
  });

  $("#issue-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const dlg = $("#issue-dialog");
    submitForm(e.target, async ({ note }) => {
      await setItem(dlg.dataset.item, "issue", note);
      dlg.close();
      toast("Problem reported. HQ can see it now.");
    });
  });
}

// ---------- Module 3: Weather & Closure Status (campus status) ----------
// Everyone sees whether each campus is Open, Delayed, Closed or Online only this
// Sunday, plus live weather alerts. Staff publish changes with the form below.
const STATUS_LABEL = { open: "Open", delayed: "Delayed", closed: "Closed", online_only: "Online only" };

async function renderStatus() {
  // The first weather check can take a few seconds, so say what's happening.
  if (!$("#status-cards").children.length) $("#weather-banner").textContent = "Checking campuses and weather…";
  const data = await api("/api/status");
  $("#status-meta").textContent = fmtDate(data.service_date, { weekday: "long", month: "long", day: "numeric" });

  const alerts = data.campuses.flatMap((c) => c.alerts.map((a) => ({ ...a, campus: c.campus })));
  const banner = $("#weather-banner");
  banner.className = `weather-banner ${alerts.length ? "alert" : data.weather_ok ? "calm" : "unknown"}`;
  banner.innerHTML = alerts.length
    ? `<strong>⚠ ${alerts.length} weather alert${alerts.length === 1 ? "" : "s"}</strong>` +
      alerts.map((a) => `<div>${esc(a.campus)}: ${esc(a.event)}${a.ends ? ` until ${new Date(a.ends).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}` : ""}</div>`).join("")
    : data.weather_ok
      ? "☀ No active weather alerts for our campuses (National Weather Service)."
      : "Weather alerts are unavailable right now. Check local news before you travel.";

  $("#status-cards").innerHTML = data.campuses.map((c) => `
    <article class="card status-card ${c.status}">
      <div class="status-head">
        <div><h2>${esc(c.campus)}</h2><span class="muted">${esc(c.city)}</span></div>
        <span class="status-badge ${c.status}">${STATUS_LABEL[c.status]}</span>
      </div>
      ${c.status === "delayed" && c.new_time ? `<p class="new-time">Starts at ${fmtTime(c.new_time)}</p>` : ""}
      ${c.message ? `<p>${esc(c.message)}</p>` : `<p class="muted">Services are running as normal.</p>`}
      ${c.alerts.map((a) => `<p class="issue">⚠ ${esc(a.event)}</p>`).join("")}
      ${c.updated_at ? `<p class="muted small">Updated by ${esc(c.updated_by)} · ${new Date(c.updated_at).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}</p>` : ""}
      ${c.updated_at ? `<details data-history="${c.campus_id}"><summary>Change history</summary><ol class="history"></ol></details>` : ""}
    </article>`).join("");

  const form = $("#status-form");
  if (!form.campus_id.options.length) {
    fillSelect(form.campus_id, state.campuses, { placeholder: "Choose a campus", value: state.campusId });
    form.updated_by.value = localStorage.getItem("readyName") || "";
  }
}

function wireStatus() {
  // Load a campus's history the first time someone opens it.
  $("#status-cards").addEventListener("toggle", async (e) => {
    const box = e.target.closest("[data-history]");
    if (!box || !box.open) return;
    try {
      const rows = await api(`/api/status/${box.dataset.history}/history`);
      $(".history", box).innerHTML = rows.map((r) => `<li>
        <strong>${STATUS_LABEL[r.status]}${r.new_time ? ` (${fmtTime(r.new_time)})` : ""}</strong>
        · ${esc(r.updated_by)} · ${new Date(r.updated_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
        ${r.message ? `<div class="muted">${esc(r.message)}</div>` : ""}</li>`).join("");
    } catch (err) { toast(err.message); }
  }, true);

  // The new-time box only matters for "Delayed".
  $("#status-form").addEventListener("change", (e) => {
    if (e.target.name === "status") $("#new-time-field").hidden = e.target.value !== "delayed";
  });

  $("#status-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitForm(e.target, async (data) => {
      if (!data.campus_id) throw new Error("Choose a campus");
      await api(`/api/status/${data.campus_id}`, { method: "POST", body: data });
      localStorage.setItem("readyName", data.updated_by.trim());
      const campus = state.campuses.find((c) => String(c.id) === data.campus_id)?.name;
      toast(`${campus} is now ${STATUS_LABEL[data.status]}`);
      e.target.message.value = "";
      await renderStatus();
    });
  });
}

// ---------- form helpers ----------
async function submitForm(form, fn) {
  const err = $(".form-error", form);
  const btn = $("button[type=submit]", form);
  err.textContent = "";
  btn.disabled = true;
  try { await fn(Object.fromEntries(new FormData(form))); }
  catch (e) { err.textContent = e.message; }
  finally { btn.disabled = false; }
}

// ---------- wiring ----------
function wire() {
  window.addEventListener("hashchange", route);

  $("#campus-filter").addEventListener("change", (e) => {
    state.campusId = e.target.value;
    localStorage.setItem("campusId", state.campusId);
    route();
  });

  $(".segmented").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    state.shiftStatus = b.dataset.status;
    renderSchedule().catch((err) => toast(err.message));
  });

  $("#schedule-list").addEventListener("click", async (e) => {
    const assign = e.target.closest("[data-assign]");
    const unassign = e.target.closest("[data-unassign]");
    try {
      if (assign) await openAssign(assign);
      if (unassign) {
        await api(`/api/shifts/${unassign.dataset.unassign}/unassign`, { method: "POST" });
        toast("Volunteer removed from shift");
        await renderSchedule();
      }
    } catch (err) { toast(err.message); }
  });

  $("#assign-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const dlg = $("#assign-dialog");
    submitForm(e.target, async ({ volunteer_id }) => {
      if (!volunteer_id) throw new Error("Choose a volunteer");
      await api(`/api/shifts/${dlg.dataset.shiftId}/assign`, { method: "POST", body: { volunteer_id: Number(volunteer_id) } });
      dlg.close();
      toast("Shift filled");
      await renderSchedule();
    });
  });

  $("#vol-search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => renderVolunteers().catch((e) => toast(e.message)), 200); });
  $("#vol-team").addEventListener("change", () => renderVolunteers().catch((e) => toast(e.message)));

  $("#add-volunteer-btn").addEventListener("click", () => {
    const dlg = $("#volunteer-dialog"), form = $("#volunteer-form");
    form.reset();
    $(".form-error", form).textContent = "";
    fillSelect(form.campus_id, state.campuses, { placeholder: "Choose a campus", value: state.campusId });
    fillSelect(form.team_id, state.teams, { placeholder: "Choose a team" });
    dlg.showModal();
  });

  $("#volunteer-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitForm(e.target, async (data) => {
      await api("/api/volunteers", { method: "POST", body: data });
      $("#volunteer-dialog").close();
      toast(`${data.first_name} added`);
      await renderVolunteers();
    });
  });

  $("#attendance-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitForm(e.target, async (data) => {
      for (const k of ["campus_id", "adults", "kids", "online"]) {
        if (data[k] === "") throw new Error("Please fill in every field");
      }
      await api("/api/attendance", { method: "POST", body: data });
      toast("Attendance saved");
      e.target.reset();
      renderAttendance();
    });
  });

  $$("dialog [data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
  wireMatch();
  wireReady();
  wireStatus();
}

async function init() {
  [state.campuses, state.teams] = await Promise.all([api("/api/campuses"), api("/api/teams")]);
  fillSelect($("#campus-filter"), state.campuses, { placeholder: "All campuses", value: state.campusId });
  if ($("#campus-filter").value !== state.campusId) state.campusId = "";
  fillSelect($("#vol-team"), state.teams, { placeholder: "All teams" });
  wire();
  route();
}

init().catch((e) => toast(e.message));

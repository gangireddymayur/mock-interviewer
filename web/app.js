// Mock Interviewer: a small single-page app, no build step.
// Sidebar pages: dashboard, interviews, profile & resume, settings.
// New interview: resume (saved or new) -> job description -> setup -> interview room -> report.

const $ = (s, el = document) => el.querySelector(s);
const MARK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 11v2"/></svg>';  // the logo: a small voice waveform
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const app = $("#app");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = {  // per-tab state for the interview being set up
  get(k, d = null) { try { const v = sessionStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const DEFAULT_PREFS = { preset: "standard", voice: true, speak: true, camera: true, voice_id: "", auto_send: true };
const prefsStore = {  // settings remembered on this computer
  get() { try { return { ...DEFAULT_PREFS, ...JSON.parse(localStorage.getItem("prefs") || "{}"), voice: true, speak: true }; } catch { return { ...DEFAULT_PREFS }; } },
  set(p) { try { localStorage.setItem("prefs", JSON.stringify(p)); } catch {} },
};
let cleanup = null;

async function api(path, opts = {}) {
  const init = { ...opts };
  if (opts.json !== undefined) {
    init.method = init.method || "POST";
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(opts.json);
  }
  const r = await fetch("/api" + path, init);
  if (!r.ok) {
    let msg = "";
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : ""; } catch {}
    const err = new Error(msg || `Something went wrong (${r.status}). Try again.`); err.status = r.status; throw err;
  }
  return r.json();
}

function toast(msg, ms = 3500) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}

const fmtDate = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const fmtDay = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.max(0, Math.floor(s % 60))).padStart(2, "0")}`;
const modeBadge = (m, label) => `<span class="badge badge-${esc(m || "standard")}">${esc(label || (m ? m[0].toUpperCase() + m.slice(1) : "Standard"))}</span>`;
const scoreClass = (v) => (v >= 75 ? "s-hi" : v >= 50 ? "s-mid" : "s-lo");
const CRITERIA = ["relevance", "depth", "specificity", "clarity"];
const avg5 = (s) => CRITERIA.reduce((a, c) => a + s[c], 0) / CRITERIA.length;
const initials = (name) => (name || "You").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
const loading = (text) => `<div class="card loading-card"><span class="spinner"></span> ${esc(text)}</div>`;
async function savedProfile() { try { return await api("/resume/latest"); } catch { return null; } }

// ---------- router ----------

const routes = [
  [/^#?\/?$/, dashboard, "dashboard"],
  [/^#\/interviews$/, interviewsView, "interviews"],
  [/^#\/profile$/, profilePage, "profile"],
  [/^#\/settings$/, settingsView, "settings"],
  [/^#\/new\/resume$/, resumeStep, "new"],
  [/^#\/new\/job$/, jobView, "new"],
  [/^#\/new\/setup$/, setupView, "new"],
  [/^#\/interview\/(\w+)$/, roomView, "room"],
  [/^#\/report\/(\w+)$/, reportView, "interviews"],
];

async function render() {
  if (cleanup) { try { cleanup(); } catch {} cleanup = null; }
  document.body.classList.remove("in-room");
  app.onclick = null; app.oninput = null;
  const hash = location.hash || "#/";
  for (const [re, view, nav] of routes) {
    const m = hash.match(re);
    if (m) {
      $$(".side-nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
      window.scrollTo(0, 0);
      const out = view(...m.slice(1));
      Promise.resolve(out).then(enter, () => {});
      return out;
    }
  }
  location.hash = "#/";
}
window.addEventListener("hashchange", render);

// page entrance: cards rise in one after another, numbers count up, bars and charts draw themselves
let enterT = 0;
function enter() {
  if (document.body.classList.contains("in-room") || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  app.classList.remove("enter"); void app.offsetWidth; app.classList.add("enter");
  $$(".section-head, .steps, .banner, .card, .qa", app).forEach((el, i) => el.style.setProperty("--d", `${Math.min(i, 12) * 50}ms`));
  $$(".metric .value, .ring-score .val b", app).forEach(countUp);
  clearTimeout(enterT); enterT = setTimeout(() => app.classList.remove("enter"), 2600);
}
function countUp(el) {
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let node; while ((node = walk.nextNode()) && !/^\s*\d+\s*$/.test(node.nodeValue));
  if (!node) return;
  const to = +node.nodeValue.trim(), t0 = performance.now();
  const step = () => { const k = Math.max(0, Math.min(1, (performance.now() - t0) / 1000)); node.nodeValue = String(Math.round(to * (1 - (1 - k) ** 3))); if (k < 1) requestAnimationFrame(step); };
  node.nodeValue = "0"; requestAnimationFrame(step);
}

function steps(active) {
  const names = ["Resume", "Job description", "Interview setup"];
  return `<div class="steps">${names
    .map((n, i) => `<div class="step ${i === active ? "active" : i < active ? "done" : ""}"><span class="num">${i < active ? "✓" : i + 1}</span>${n}</div>`)
    .join("")}</div>`;
}

// ---------- dashboard ----------

function trendChart(points) {
  if (points.length < 2) {
    return `<div class="empty" style="padding:30px 10px"><p class="muted">${points.length ? "Finish one more interview to see your trend." : "Your scores over time will appear here."}</p></div>`;
  }
  const W = 640, H = 220, L = 34, R = 12, T = 12, B = 30;
  const x = (i) => L + (i * (W - L - R)) / (points.length - 1);
  const y = (v) => T + ((100 - v) * (H - T - B)) / 100;
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.score).toFixed(1)}`).join(" ");
  const area = `${line} L${x(points.length - 1)},${y(0)} L${x(0)},${y(0)} Z`;
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Interview scores over time">
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#14b8a6" stop-opacity=".25"/><stop offset="1" stop-color="#14b8a6" stop-opacity="0"/></linearGradient></defs>
    ${[0, 25, 50, 75, 100].map((v) => `<line class="grid-line" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}
    <path class="area" d="${area}" fill="url(#g)"/>
    <path class="line" pathLength="1" d="${line}" fill="none" stroke="#0d9488" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
    ${points.map((p, i) => `<g><circle class="dot" style="--i:${(i / (points.length - 1)).toFixed(3)}" cx="${x(i)}" cy="${y(p.score)}" r="5" fill="#fff" stroke="#0d9488" stroke-width="2.5"><title>${esc(p.title || "Interview")} · ${p.score}/100</title></circle>
      <text class="axis" x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(fmtDay(p.date))}</text></g>`).join("")}
  </svg>`;
}

const hbars = (rows, max = 5, whole = false) => rows.map(([name, v]) =>
  `<div class="hbar"><span class="name" title="${esc(name)}">${esc(name)}</span><div class="track"><div style="width:${((v || 0) / max) * 100}%"></div></div><b>${v == null ? "–" : whole ? v : v.toFixed(1)}</b></div>`).join("");

async function dashboard() {
  app.innerHTML = loading("Loading your dashboard…");
  const [st, prof] = await Promise.all([api("/stats").catch(() => null), savedProfile()]);
  const p = prof?.profile;
  const first = (p?.name || "").split(" ")[0];
  const s = st || { interviews: 0, scored: 0, trend: [], criteria: {}, by_mode: {}, weakest_topics: [], strongest_topics: [], latest_focus: [] };
  const metric = (label, value, sub = "") => `<div class="card metric"><div class="label">${label}</div><div class="value">${value ?? "–"}</div><div class="sub">${sub}</div></div>`;
  app.innerHTML = `
    <div class="section-head">
      <div><h1>${first ? `Welcome back, ${esc(first)}` : "Welcome"}</h1><p class="muted" style="margin:0">Your interview practice at a glance.</p></div>
      <a class="btn btn-primary" href="#/new/resume">＋ New interview</a>
    </div>
    ${!p ? `<div class="banner"><div><h3 style="margin:0">Add your resume to get started</h3><p class="muted" style="margin:0">The interviewer uses it to ask about your real work.</p></div><a class="btn btn-primary" href="#/profile">Add resume</a></div>` : ""}
    <div class="grid grid-4">
      ${metric("Interviews", s.interviews, `${s.scored} scored`)}
      ${metric("Average score", s.average != null ? `<span class="${scoreClass(s.average)}">${s.average}</span>` : "–", "out of 100")}
      ${metric("Best score", s.best != null ? `<span class="${scoreClass(s.best)}">${s.best}</span>` : "–", "out of 100")}
      ${metric("Answers scored", s.answers ?? 0, "across all interviews")}
    </div>
    <div class="grid" style="grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); margin-top:16px">
      <div class="card"><div class="row-between"><h2>Score trend</h2><span class="faint">last ${s.trend.length || 0} interviews</span></div>${trendChart(s.trend)}</div>
      <div class="card"><h2>Your answers, on average</h2><p class="faint">Out of 5, across every scored answer</p>
        ${s.answers ? hbars(CRITERIA.map((c) => [c[0].toUpperCase() + c.slice(1), s.criteria[c]])) : `<p class="muted" style="margin-top:16px">Complete an interview to see this.</p>`}
        ${s.answers ? `<p class="faint" style="margin-top:10px">Lowest: <b>${esc(CRITERIA.reduce((a, c) => (s.criteria[c] < s.criteria[a] ? c : a)))}</b>. Work on this first.</p>` : ""}
      </div>
    </div>
    <div class="grid grid-3" style="margin-top:16px">
      <div class="card"><h3>Topics to practise</h3>${s.weakest_topics.length ? `<div class="scroll">${hbars(s.weakest_topics)}</div>` : `<p class="muted">Nothing yet.</p>`}</div>
      <div class="card"><h3>Your strongest topics</h3>${s.strongest_topics.length ? `<div class="scroll">${hbars(s.strongest_topics)}</div>` : `<p class="muted">Nothing yet.</p>`}</div>
      <div class="card"><h3>Focus from your last interview</h3>${s.latest_focus.length ? `<div class="scroll"><ul class="list">${s.latest_focus.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>` : `<p class="muted">Nothing yet.</p>`}</div>
    </div>
    <div class="grid grid-2" style="margin-top:16px">
      <div class="card">
        <div class="row-between"><h3>Your resume</h3><a href="#/profile" class="faint">View profile →</a></div>
        ${p ? `<div class="row" style="margin:10px 0 14px"><span class="avatar" style="width:44px;height:44px;font-size:15px">${esc(initials(p.name))}</span><div><b>${esc(p.name || "Your profile")}</b><div class="faint">${esc(p.headline || "")}</div></div></div>
          <div class="row" style="gap:18px; margin-bottom:12px"><span class="faint"><b style="color:var(--text)">${(p.experience || []).length}</b> roles</span><span class="faint"><b style="color:var(--text)">${(p.projects || []).length}</b> projects</span><span class="faint"><b style="color:var(--text)">${(p.skills || []).length}</b> skills</span></div>
          <div class="chips">${(p.skills || []).slice(0, 14).map((k) => `<span class="chip">${esc(k)}</span>`).join("")}</div>`
        : `<p class="muted" style="margin-top:10px">No resume yet. <a href="#/profile">Add one</a>.</p>`}
      </div>
      <div class="card"><h3>Practice by mode</h3>
        ${hbars(["easy", "standard", "hard"].map((m) => [m[0].toUpperCase() + m.slice(1), s.by_mode?.[m] || 0]), Math.max(1, ...Object.values(s.by_mode || { x: 1 })), true)}
        <p class="faint" style="margin-top:10px">Try a Hard interview once your Standard scores are above 70.</p>
      </div>
    </div>`;
}

// ---------- interviews (history) ----------

async function interviewsView() {
  app.innerHTML = loading("Loading your interviews…");
  let rows = [];
  try { rows = await api("/interviews"); } catch (e) { toast(e.message); }
  const PAGE = 10;
  let query = "", page = 1, mode = "all";
  const head = `<div class="section-head"><div><h1>Interviews</h1><p class="muted" style="margin:0">Every interview you've taken, with its report.</p></div><a class="btn btn-primary" href="#/new/resume">＋ New interview</a></div>`;
  if (!rows.length) {
    app.innerHTML = head + `<div class="card empty"><div class="art"></div><h2>No interviews yet</h2><p class="muted">Start your first one. It takes about 15 minutes.</p><a class="btn btn-primary" href="#/new/resume" style="margin-top:8px">Start an interview</a></div>`;
    return;
  }
  const statusText = (r) => r.status === "in_progress" ? "In progress" : r.status === "scoring" ? "Scoring…" : "Not scored";
  const matches = (r) => {
    if (mode !== "all" && r.mode !== mode) return false;
    if (!query) return true;
    const hay = `${r.job_title} ${r.company} ${r.preset || ""} ${r.mode} ${fmtDate(r.created_at)}`.toLowerCase();
    return query.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
  };
  app.innerHTML = head + `
    <div class="card" style="overflow-x:auto">
      <div class="row-between list-tools">
        <div class="search"><span aria-hidden="true">⌕</span><input type="search" id="q" placeholder="Search by role, company or preset" aria-label="Search interviews"></div>
        <div class="seg" id="mode-filter">${["all", "easy", "standard", "hard"].map((m) => `<button type="button" data-m="${m}" class="${m === "all" ? "on" : ""}">${m === "all" ? "All" : m[0].toUpperCase() + m.slice(1)}</button>`).join("")}</div>
      </div>
      <div id="table"></div>
    </div>`;
  const draw = () => {
    const list = rows.filter(matches);
    const pages = Math.max(1, Math.ceil(list.length / PAGE));
    page = Math.min(page, pages);
    const shown = list.slice((page - 1) * PAGE, page * PAGE);
    const nums = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1);
    const pager = pages > 1 ? `<div class="pager">
        <button class="btn btn-sm" data-page="${page - 1}" ${page === 1 ? "disabled" : ""}>‹ Previous</button>
        ${nums.map((n, i) => `${i && n - nums[i - 1] > 1 ? `<span class="faint">…</span>` : ""}<button class="btn btn-sm ${n === page ? "btn-primary" : "btn-ghost"}" data-page="${n}">${n}</button>`).join("")}
        <button class="btn btn-sm" data-page="${page + 1}" ${page === pages ? "disabled" : ""}>Next ›</button></div>` : "";
    $("#table").innerHTML = !list.length
      ? `<div class="empty" style="padding:36px 10px"><p class="muted">No interviews match “${esc(query)}”.</p></div>`
      : `<table class="history">
        <thead><tr><th>Role</th><th>Mode</th><th>Date</th><th>Questions</th><th>Score</th><th></th></tr></thead>
        <tbody>${shown.map((r) => `
          <tr class="click" data-id="${esc(r.id)}" data-status="${esc(r.status)}">
            <td><b>${esc(r.job_title || "Interview")}</b>${r.company ? `<div class="faint">${esc(r.company)}</div>` : ""}</td>
            <td>${modeBadge(r.mode, r.preset)}</td>
            <td class="muted">${fmtDate(r.created_at)}</td>
            <td class="muted">${r.questions}</td>
            <td>${r.status === "done" ? `<span class="score-pill ${scoreClass(r.score)}">${r.score}/100</span>` : `<span class="badge badge-status">${statusText(r)}</span>`}</td>
            <td style="text-align:right"><button class="btn btn-ghost btn-sm" data-del="${esc(r.id)}" aria-label="Delete interview">Delete</button></td>
          </tr>`).join("")}
        </tbody>
      </table>
      <div class="row-between" style="margin-top:14px"><span class="faint">Showing ${(page - 1) * PAGE + 1}–${Math.min(page * PAGE, list.length)} of ${list.length}</span>${pager}</div>`;
  };
  $("#q").oninput = (e) => { query = e.target.value.trim(); page = 1; draw(); };
  $("#mode-filter").onclick = (e) => {
    const b = e.target.closest("[data-m]"); if (!b) return;
    mode = b.dataset.m; page = 1;
    $$("#mode-filter button").forEach((x) => x.classList.toggle("on", x === b)); draw();
  };
  app.onclick = async (e) => {
    const pg = e.target.closest("[data-page]");
    if (pg && !pg.disabled) { page = +pg.dataset.page; draw(); return; }
    const del = e.target.closest("[data-del]");
    if (del) {
      e.stopPropagation();
      if (!confirm("Delete this interview and its report?")) return;
      await api(`/interviews/${del.dataset.del}`, { method: "DELETE" });
      rows = rows.filter((r) => r.id !== del.dataset.del); draw(); return;
    }
    const tr = e.target.closest("tr.click");
    if (tr) location.hash = tr.dataset.status === "in_progress" ? `#/interview/${tr.dataset.id}` : `#/report/${tr.dataset.id}`;
  };
  draw();
}

// ---------- resume: upload, view and edit (used by the profile page and the first interview step) ----------

function uploadBox(container, onDone, intro = "") {
  container.innerHTML = `${intro}
    <label class="dropzone" id="drop">
      <input type="file" id="file" accept=".pdf,.txt" hidden />
      <div class="icon">⬆</div>
      <h2>Drop your resume here, or click to choose</h2>
      <p class="faint">PDF or .txt, up to 5 MB. Read on this computer; nothing is uploaded anywhere else.</p>
    </label>`;
  const drop = $("#drop", container);
  ["dragover", "dragenter"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("drag")));
  const go = async (file) => {
    container.innerHTML = `<div class="card"><div class="loading-card"><span class="spinner"></span><div><h3 style="margin:0">Reading ${esc(file.name)}…</h3><p class="muted" style="margin:0">Extracting your experience, projects and skills. This usually takes about 30 seconds.</p></div></div><div class="progress" style="margin-top:16px"><div id="fake" style="width:5%"></div></div></div>`;
    let w = 5; const iv = setInterval(() => { w = Math.min(92, w + (95 - w) * 0.06); const f = $("#fake"); if (f) f.style.width = w + "%"; }, 600);
    try {
      const fd = new FormData(); fd.append("file", file);
      const res = await api("/resume", { method: "POST", body: fd });
      onDone(res.profile);
    } catch (e) { toast(e.message, 6000); uploadBox(container, onDone, intro); }
    finally { clearInterval(iv); }
  };
  drop.addEventListener("drop", (e) => { e.preventDefault(); if (e.dataTransfer.files[0]) go(e.dataTransfer.files[0]); });
  $("#file", container).addEventListener("change", (e) => e.target.files[0] && go(e.target.files[0]));
}

function profileEditor(container, profile, { onSave, onCancel, saveLabel = "Save" }) {
  const items = (arr, kind) => arr.map((it, i) => `
    <div class="card" style="padding:16px 18px">
      <div class="grid grid-3">
        ${kind === "experience"
          ? `<label class="field"><span>Role</span><input type="text" data-path="experience.${i}.role" value="${esc(it.role)}"></label>
             <label class="field"><span>Company</span><input type="text" data-path="experience.${i}.company" value="${esc(it.company)}"></label>
             <label class="field"><span>Period</span><input type="text" data-path="experience.${i}.period" value="${esc(it.period)}"></label>`
          : `<label class="field"><span>Project</span><input type="text" data-path="projects.${i}.name" value="${esc(it.name)}"></label>
             <label class="field" style="grid-column: span 2"><span>Description</span><input type="text" data-path="projects.${i}.description" value="${esc(it.description)}"></label>`}
      </div>
      <label class="field" style="margin-top:10px"><span>Highlights (one per line)</span><textarea rows="3" data-path="${kind}.${i}.highlights" data-lines>${esc((it.highlights || []).join("\n"))}</textarea></label>
      <div style="text-align:right; margin-top:6px"><button class="btn btn-ghost btn-sm btn-danger" data-remove="${kind}.${i}">Remove</button></div>
    </div>`).join("");
  const draw = () => {
    const p = profile;
    container.innerHTML = `
      <div class="card">
        <div class="grid grid-2">
          <label class="field"><span>Name</span><input type="text" data-path="name" value="${esc(p.name)}"></label>
          <label class="field"><span>Headline</span><input type="text" data-path="headline" value="${esc(p.headline)}"></label>
        </div>
        <label class="field" style="margin-top:12px"><span>Summary</span><textarea rows="2" data-path="summary">${esc(p.summary)}</textarea></label>
        <div style="margin-top:14px"><span style="font-size:13px; font-weight:600; color:#334155">Skills</span>
          <div class="chips" style="margin-top:8px">${(p.skills || []).map((s, i) => `<span class="chip">${esc(s)}<button data-skill="${i}" aria-label="Remove ${esc(s)}">×</button></span>`).join("")}</div>
          <div class="row" style="margin-top:10px; max-width:420px"><input type="text" id="new-skill" placeholder="Add a skill, then press Enter"></div>
        </div>
      </div>
      <h2 style="margin:26px 0 10px">Experience</h2>${items(p.experience || [], "experience")}
      <h2 style="margin:26px 0 10px">Projects</h2>${items(p.projects || [], "projects")}
      <div class="card" style="margin-top:26px"><label class="field"><span>Education and certifications (one per line)</span><textarea rows="3" data-path="education" data-lines>${esc((p.education || []).join("\n"))}</textarea></label></div>
      <div class="row-between" style="margin-top:24px">${onCancel ? `<button class="btn btn-ghost" id="cancel">Cancel</button>` : "<span></span>"}<button class="btn btn-primary btn-lg" id="save">${esc(saveLabel)}</button></div>`;
    $("#new-skill", container).addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.value.trim()) { profile.skills = [...(profile.skills || []), e.target.value.trim()]; draw(); $("#new-skill", container).focus(); }
    });
    $("#save", container).onclick = async () => {
      if (!profile.name?.trim() && !profile.experience?.length) return toast("Add at least your name or one job first.");
      try { await api("/resume/latest", { method: "PUT", json: { profile } }); } catch (e) { return toast(e.message); }
      onSave(profile);
    };
    if (onCancel) $("#cancel", container).onclick = onCancel;
  };
  container.oninput = (e) => {
    const path = e.target.dataset.path; if (!path) return;
    const keys = path.split("."); let o = profile;
    keys.slice(0, -1).forEach((k) => (o = o[k]));
    o[keys.at(-1)] = e.target.hasAttribute("data-lines") ? e.target.value.split("\n").map((s) => s.trim()).filter(Boolean) : e.target.value;
  };
  container.onclick = (e) => {
    const sk = e.target.closest("[data-skill]");
    if (sk) { profile.skills.splice(+sk.dataset.skill, 1); return draw(); }
    const rm = e.target.closest("[data-remove]");
    if (rm) { const [k, i] = rm.dataset.remove.split("."); profile[k].splice(+i, 1); return draw(); }
  };
  draw();
}

function profileCard(p, updated) {
  return `
    <div class="card">
      <div class="row" style="gap:18px; align-items:flex-start">
        <span class="avatar">${esc(initials(p.name))}</span>
        <div style="min-width:0">
          <h2 style="font-size:22px">${esc(p.name || "Your profile")}</h2>
          <div class="muted">${esc(p.headline || "")}</div>
          ${p.summary ? `<p style="margin-top:10px">${esc(p.summary)}</p>` : ""}
          ${updated ? `<div class="faint">Updated ${esc(fmtDate(updated))}</div>` : ""}
        </div>
      </div>
      <div class="chips" style="margin-top:16px">${(p.skills || []).map((k) => `<span class="chip">${esc(k)}</span>`).join("")}</div>
    </div>
    <div class="grid grid-2" style="margin-top:16px">
      <div class="card"><h3>Experience</h3><div class="timeline" style="margin-top:12px">${(p.experience || []).map((e) => `
        <div class="tl-item"><b>${esc(e.role)}</b><div class="faint">${esc(e.company)}${e.period ? ` · ${esc(e.period)}` : ""}</div>
        <ul class="list" style="margin-top:6px">${(e.highlights || []).map((h) => `<li>${esc(h)}</li>`).join("")}</ul></div>`).join("") || `<p class="muted">None listed.</p>`}</div></div>
      <div class="card"><h3>Projects</h3>${(p.projects || []).map((pr) => `
        <div style="margin-top:12px"><b>${esc(pr.name)}</b><div class="faint">${esc(pr.description || "")}</div>
        <ul class="list" style="margin-top:4px">${(pr.highlights || []).map((h) => `<li>${esc(h)}</li>`).join("")}</ul></div>`).join("") || `<p class="muted">None listed.</p>`}
        ${(p.education || []).length ? `<h3 style="margin-top:18px">Education</h3><ul class="list">${p.education.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      </div>
    </div>`;
}

async function profilePage() {
  app.innerHTML = loading("Loading your profile…");
  const saved = await savedProfile();
  const head = (actions = "") => `<div class="section-head"><div><h1>Profile &amp; resume</h1><p class="muted" style="margin:0">What the interviewer knows about you. Every new interview uses this unless you upload another resume.</p></div><div class="row">${actions}</div></div>`;
  const view = (p, updated) => {
    app.innerHTML = head(`<button class="btn" id="upload">Upload new resume</button><button class="btn btn-primary" id="edit">Edit</button>`) + profileCard(p, updated);
    $("#edit").onclick = () => edit(structuredClone(p));
    $("#upload").onclick = () => upload();
  };
  const edit = (p) => {
    app.innerHTML = head() + `<div id="editor"></div>`;
    profileEditor($("#editor"), p, { saveLabel: "Save profile", onSave: (np) => { toast("Profile saved"); view(np, new Date().toISOString()); }, onCancel: () => profilePage() });
  };
  const upload = () => {
    app.innerHTML = head(saved ? `<button class="btn" id="back">Cancel</button>` : "") + `<div id="up"></div>`;
    if (saved) $("#back").onclick = () => view(saved.profile, saved.updated_at);
    uploadBox($("#up"), (p) => { toast("Resume read. Check the details below."); edit(p); });
  };
  saved ? view(saved.profile, saved.updated_at) : upload();
}

// ---------- new interview, step 1: which resume ----------

async function resumeStep() {
  app.innerHTML = steps(0) + loading("Loading your resume…");
  const saved = await savedProfile();
  const box = () => $("#step-body");
  const head = `<div class="section-head"><div><h1>Which resume?</h1><p class="muted" style="margin:0">The interviewer asks about the work on this resume.</p></div></div>`;
  const useProfile = (p) => { store.set("profile", p); location.hash = "#/new/job"; };
  const uploadNew = () => {
    app.innerHTML = steps(0) + `<div class="section-head"><div><h1>Upload a resume</h1><p class="muted" style="margin:0">It becomes your saved profile for future interviews too.</p></div></div><div id="step-body"></div>`;
    uploadBox(box(), (p) => {
      app.innerHTML = steps(0) + `<div class="section-head"><div><h1>Check your profile</h1><p class="muted" style="margin:0">Fix anything that was read wrong, then continue.</p></div></div><div id="step-body"></div>`;
      profileEditor(box(), p, { saveLabel: "Save and continue", onSave: useProfile });
    });
  };
  if (!saved) return uploadNew();
  const p = saved.profile;
  app.innerHTML = steps(0) + head + `
    <div class="choice">
      <div class="card">
        <span class="badge">Saved resume</span>
        <div class="row" style="margin:14px 0"><span class="avatar" style="width:48px;height:48px;font-size:16px">${esc(initials(p.name))}</span><div><b>${esc(p.name || "Your profile")}</b><div class="faint">${esc(p.headline || "")}</div><div class="faint">Updated ${esc(fmtDate(saved.updated_at))}</div></div></div>
        <div class="row" style="gap:18px"><span class="faint"><b style="color:var(--text)">${(p.experience || []).length}</b> roles</span><span class="faint"><b style="color:var(--text)">${(p.projects || []).length}</b> projects</span><span class="faint"><b style="color:var(--text)">${(p.skills || []).length}</b> skills</span></div>
        <div class="row" style="margin-top:18px"><button class="btn btn-primary" id="use">Use this resume</button><a class="btn btn-ghost" href="#/profile">View or edit</a></div>
      </div>
      <div class="card" style="display:flex; flex-direction:column; justify-content:space-between">
        <div><span class="badge badge-status">New</span><h2 style="margin-top:14px">Upload a different resume</h2><p class="muted">For example, a version tailored to this job. It replaces your saved profile.</p></div>
        <div><button class="btn" id="new">Upload new resume</button></div>
      </div>
    </div>`;
  $("#use").onclick = () => useProfile(p);
  $("#new").onclick = uploadNew;
}

// ---------- new interview, step 2: job description ----------

function jobView() {
  if (!store.get("profile")) { location.hash = "#/new/resume"; return; }
  const job = store.get("job");
  const show = (job) => {
    const list = (arr) => (arr || []).map((x) => `<li>${esc(x)}</li>`).join("");
    const chips = (arr, cls = "") => `<div class="chips">${(arr || []).map((x) => `<span class="chip ${cls}">${esc(x)}</span>`).join("")}</div>`;
    app.innerHTML = steps(1) + `
      <div class="section-head"><div><h1>The role</h1><p class="muted" style="margin:0">Here's what the interviewer will focus on.</p></div><button class="btn" id="edit">Use a different job</button></div>
      <div class="card">
        <div class="row" style="gap:10px; flex-wrap:wrap"><h2 style="margin:0">${esc(job.title)}</h2>${job.company ? `<span class="muted">at ${esc(job.company)}</span>` : ""}<span class="badge">${esc(job.level === "unspecified" ? "Level not stated" : job.level[0].toUpperCase() + job.level.slice(1) + " level")}</span></div>
        <p class="muted" style="margin-top:10px">${esc(job.summary)}</p>
      </div>
      <div class="grid grid-2" style="margin-top:16px">
        <div class="card"><h3>Must have</h3>${chips(job.must_have, "chip-accent")}</div>
        <div class="card"><h3>Nice to have</h3>${chips(job.nice_to_have)}</div>
        <div class="card"><h3>Responsibilities</h3><ul class="list">${list(job.responsibilities)}</ul></div>
        <div class="card"><h3>Interviewers will probe</h3><ul class="list">${list(job.interview_focus)}</ul></div>
      </div>
      <div class="row-between" style="margin-top:24px"><a class="btn btn-ghost" href="#/new/resume">Back</a><a class="btn btn-primary btn-lg" href="#/new/setup">Continue</a></div>`;
    $("#edit").onclick = () => edit();
  };
  const edit = () => {
    app.innerHTML = steps(1) + `
      <div class="section-head"><div><h1>Job description</h1><p class="muted" style="margin:0">Paste the full job post. Company boilerplate is ignored.</p></div></div>
      <div class="card">
        <textarea id="jd" rows="14" placeholder="Paste the job description here…">${esc(store.get("jobText", ""))}</textarea>
        <div class="row-between" style="margin-top:14px"><span class="faint" id="count"></span><button class="btn btn-primary" id="analyze">Analyse job</button></div>
      </div>
      <div class="row-between" style="margin-top:24px"><a class="btn btn-ghost" href="#/new/resume">Back</a></div>`;
    const jd = $("#jd"), count = $("#count");
    const upd = () => (count.textContent = `${jd.value.trim().split(/\s+/).filter(Boolean).length} words`);
    jd.oninput = upd; upd();
    $("#analyze").onclick = async () => {
      const text = jd.value.trim();
      if (text.length < 40) return toast("Paste a longer job description first.");
      store.set("jobText", text);
      const btn = $("#analyze"); btn.disabled = true; btn.innerHTML = `<span class="spinner" style="border-top-color:#fff"></span> Reading the job…`;
      try { const res = await api("/job", { json: { text } }); store.set("job", res.job); show(res.job); }
      catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Analyse job"; }
    };
  };
  job ? show(job) : edit();
}

// ---------- interview presets: built-in (Easy, Standard, Hard) and custom (saved on this computer) ----------

const customPresets = {
  all() { try { return JSON.parse(localStorage.getItem("presets") || "[]"); } catch { return []; } },
  save(list) { try { localStorage.setItem("presets", JSON.stringify(list)); } catch {} },
  upsert(p) { const list = this.all().filter((x) => x.id !== p.id); list.push(p); this.save(list); },
  remove(id) { this.save(this.all().filter((x) => x.id !== id)); },
};
let META = null;  // /api/modes: presets, question types (with groups), languages, tones, limits
const typeLabel = (k) => META?.question_types?.[k]?.label || k;
const PRESET_FIELDS = ["label", "difficulty", "tone", "topics", "followups", "answer_seconds", "question_types", "coding_language", "coding_tasks", "coding_minutes", "focus", "warm_up", "hints", "practice_feedback"];
const pickSettings = (v) => Object.fromEntries(PRESET_FIELDS.map((k) => [k, v[k]]));
const DEFAULTS = { tone: "neutral", coding_language: "Python", coding_tasks: 1, coding_minutes: 5, hints: true, practice_feedback: false };

// every preset as {key, label, difficulty, topics, ..., custom}
function allPresets(meta) {
  const built = Object.entries(meta.presets).map(([k, p]) => ({ key: k, ...p, custom: false }));
  const custom = customPresets.all().map((p) => ({ key: `custom:${p.id}`, ...DEFAULTS, ...p, custom: true }));
  return [...built, ...custom];
}
const presetByKey = (meta, key) => allPresets(meta).find((p) => p.key === key) || allPresets(meta).find((p) => p.key === "standard");
const estMinutes = (s) => {
  const coding = s.question_types.includes("coding") ? Math.min(s.coding_tasks, s.topics) : 0;
  const talk = (s.topics - coding) * (1 + s.followups * 0.6) + (s.warm_up ? 1 : 0);
  return `about ${Math.max(5, Math.round((talk * 2.2 + coding * (s.coding_minutes + 1.5)) / 5) * 5)} minutes`;
};
const presetSummary = (p) => `${p.topics} topic${p.topics === 1 ? "" : "s"} · ${p.followups} follow-up${p.followups === 1 ? "" : "s"} each · ${p.answer_seconds >= 60 ? `${+(p.answer_seconds / 60).toFixed(1)} min` : `${p.answer_seconds} s`} per answer`;

function presetCard(p, selected, actions = "") {
  const shown = p.question_types.slice(0, 4);
  return `<div class="card mode ${selected ? "selected" : ""}" data-preset="${esc(p.key)}" style="padding:16px 18px">
    <div class="row-between"><b>${esc(p.label)}</b>${modeBadge(p.difficulty)}</div>
    <div class="faint" style="margin-top:6px">${esc(presetSummary(p))}</div>
    <div class="chips" style="margin-top:8px">${shown.map((t) => `<span class="chip">${esc(typeLabel(t))}${t === "coding" ? ` (${esc(p.coding_language)})` : ""}</span>`).join("")}${p.question_types.length > 4 ? `<span class="chip">+${p.question_types.length - 4} more</span>` : ""}${p.focus ? `<span class="chip chip-accent">Focus: ${esc(p.focus)}</span>` : ""}</div>
    <div class="row-between" style="margin-top:10px"><span class="faint">${esc(estMinutes(p))}${p.warm_up ? "" : " · no warm-up"}</span><span class="row" style="gap:4px">${actions}</span></div>
  </div>`;
}

// the settings form; returns a function that reads the current values
function settingsForm(container, start, { withName = false } = {}) {
  const s = { ...DEFAULTS, ...start, question_types: [...start.question_types] };
  const lim = META.limits;
  const groups = {};
  Object.entries(META.question_types).forEach(([k, v]) => (groups[v.group] ||= []).push([k, v.label]));
  const toggle = (id, on, title, sub) => `<div class="toggle"><div><b>${title}</b><div class="faint">${sub}</div></div><label class="switch"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><span></span></label></div>`;
  const slider = (id, label, key, min, max, step, fmt) => `<label class="field"><span>${label} <b id="v-${id}" class="vnum">${fmt(s[key])}</b></span><input type="range" id="f-${id}" min="${min}" max="${max}" step="${step}" value="${s[key]}"></label>`;
  const draw = () => {
    const hasCoding = s.question_types.includes("coding");
    container.innerHTML = `
      ${withName ? `<label class="field"><span>Preset name</span><input type="text" id="f-label" value="${esc(s.label)}" maxlength="40" placeholder="Backend deep dive"></label>` : ""}
      <div class="grid grid-3" style="margin-top:${withName ? 14 : 0}px">
        <div>
          <span class="flabel">Difficulty</span>
          <div class="seg">${["easy", "standard", "hard"].map((d) => `<button type="button" class="${s.difficulty === d ? "on" : ""}" data-diff="${d}">${d[0].toUpperCase() + d.slice(1)}</button>`).join("")}</div>
          <p class="faint" style="margin-top:6px">${{ easy: "Fundamentals, no trick questions.", standard: "Like a real first-round screen.", hard: "Trade-offs, edge cases, numbers." }[s.difficulty]}</p>
        </div>
        <div>
          <span class="flabel">Interviewer's manner</span>
          <div class="seg">${META.tones.map((t) => `<button type="button" class="${s.tone === t ? "on" : ""}" data-tone="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}</div>
          <p class="faint" style="margin-top:6px">${{ friendly: "Warm and encouraging.", neutral: "Calm and professional.", tough: "Brisk and direct, still respectful." }[s.tone]}</p>
        </div>
        <label class="field"><span>Focus areas (optional)</span><input type="text" id="f-focus" value="${esc(s.focus)}" maxlength="300" placeholder="LangGraph, AWS, SQL"></label>
      </div>
      <div class="grid grid-3" style="margin-top:14px">
        ${slider("topics", "Topics", "topics", lim.topics[0], lim.topics[1], 1, (v) => v)}
        ${slider("followups", "Follow-ups per topic", "followups", lim.followups[0], lim.followups[1], 1, (v) => v)}
        ${slider("secs", "Time per spoken answer", "answer_seconds", 30, 600, 30, mmss)}
      </div>
      <div style="margin-top:16px">
        <div class="row-between"><span class="flabel" style="margin:0">Question types <span class="faint" style="font-weight:400">(${s.question_types.length} selected)</span></span>
          <span class="row" style="gap:2px"><button type="button" class="btn btn-ghost btn-sm" id="t-all">Select all</button><button type="button" class="btn btn-ghost btn-sm" id="t-none">Clear</button></span></div>
        ${Object.entries(groups).map(([g, items]) => `<div class="type-group"><div class="faint" style="margin:8px 0 6px">${esc(g)}</div><div class="chips">${items.map(([k, lab]) => `<label class="chip check-chip ${s.question_types.includes(k) ? "chip-accent" : ""}"><input type="checkbox" data-type="${k}" ${s.question_types.includes(k) ? "checked" : ""}>${esc(lab)}</label>`).join("")}</div></div>`).join("")}
      </div>
      ${hasCoding ? `<div class="card editor-card" style="margin-top:16px; padding:16px 18px"><h3 style="margin-bottom:10px">Coding exercises</h3>
        <div class="grid grid-3">
          <label class="field"><span>Language</span><select id="f-lang">${META.languages.map((l) => `<option ${l === s.coding_language ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          ${slider("ctasks", "Number of coding tasks", "coding_tasks", lim.coding_tasks[0], lim.coding_tasks[1], 1, (v) => v)}
          ${slider("cmin", "Minutes per task", "coding_minutes", lim.coding_minutes[0], lim.coding_minutes[1], 1, (v) => `${v} min`)}
        </div></div>` : ""}
      <div style="margin-top:12px">
        ${toggle("f-warm", s.warm_up, "Warm-up question", `"Tell me about yourself" to start`)}
        ${toggle("f-hints", s.hints, "Hints", "A Hint button and an offer when you're stuck; it nudges but never gives the answer")}
        ${toggle("f-practice", s.practice_feedback, "Practice mode", "A short coaching tip after each answer, during the interview (real interviews don't do this)")}
      </div>
      <div class="faint" style="text-align:right; margin-top:6px" id="f-est">${esc(estMinutes(s))}</div>`;
    const est = () => ($("#f-est", container).textContent = estMinutes(s));
    container.querySelectorAll("[data-diff]").forEach((b) => (b.onclick = () => { s.difficulty = b.dataset.diff; draw(); }));
    container.querySelectorAll("[data-tone]").forEach((b) => (b.onclick = () => { s.tone = b.dataset.tone; draw(); }));
    const bind = (id, key, fmt) => { const el = $(`#f-${id}`, container); if (!el) return; el.oninput = (e) => { s[key] = +e.target.value; $(`#v-${id}`, container).textContent = fmt(s[key]); est(); }; };
    bind("topics", "topics", (v) => v); bind("followups", "followups", (v) => v); bind("secs", "answer_seconds", mmss);
    bind("ctasks", "coding_tasks", (v) => v); bind("cmin", "coding_minutes", (v) => `${v} min`);
    $("#f-focus", container).oninput = (e) => (s.focus = e.target.value);
    if (withName) $("#f-label", container).oninput = (e) => (s.label = e.target.value);
    $("#f-lang", container) && ($("#f-lang", container).onchange = (e) => (s.coding_language = e.target.value));
    $("#f-warm", container).onchange = (e) => { s.warm_up = e.target.checked; est(); };
    $("#f-hints", container).onchange = (e) => (s.hints = e.target.checked);
    $("#f-practice", container).onchange = (e) => (s.practice_feedback = e.target.checked);
    $("#t-all", container).onclick = () => { s.question_types = Object.keys(META.question_types); draw(); };
    $("#t-none", container).onclick = () => { s.question_types = ["technical"]; draw(); toast("Keep at least one question type."); };
    container.querySelectorAll("[data-type]").forEach((c) => (c.onchange = () => {
      const t = c.dataset.type;
      s.question_types = c.checked ? [...new Set([...s.question_types, t])] : s.question_types.filter((x) => x !== t);
      if (!s.question_types.length) { s.question_types = [t]; toast("Keep at least one question type."); }
      draw();
    }));
  };
  draw();
  return () => ({ ...s, label: (s.label || "").trim() });
}

// ---------- settings ----------

async function settingsView() {
  const prefs = prefsStore.get();
  app.innerHTML = loading("Checking your setup…");
  const [meta, health] = await Promise.all([api("/modes").catch(() => null), api("/health").catch(() => ({}))]);
  if (!meta) { app.innerHTML = `<div class="card">Couldn't reach the server.</div>`; return; }
  META = meta;

  const draw = (editing = null) => {
    const presets = allPresets(meta);
    if (!presets.some((p) => p.key === prefs.preset)) prefs.preset = "standard";
    app.innerHTML = `
      <div class="section-head"><div><h1>Settings</h1><p class="muted" style="margin:0">Your defaults for new interviews. You can still change them before each one.</p></div></div>
      <div class="card">
        <div class="row-between"><div><h3 style="margin:0">Interview presets</h3><p class="faint" style="margin:2px 0 0">Click one to make it your default. Custom presets are saved on this computer.</p></div>
          <button class="btn btn-primary btn-sm" id="new-preset">＋ New preset</button></div>
        <div class="grid grid-3" style="margin-top:14px">${presets.map((p) => presetCard(p, p.key === prefs.preset,
          p.custom ? `<button class="btn btn-ghost btn-sm" data-edit="${esc(p.key)}">Edit</button><button class="btn btn-ghost btn-sm btn-danger" data-delete="${esc(p.key)}">Delete</button>` : `<span class="faint">Built-in</span>`)).join("")}</div>
        ${editing ? `<div class="card editor-card" style="margin-top:16px"><h3>${editing.id ? "Edit preset" : "New preset"}</h3><div id="preset-form" style="margin-top:12px"></div>
          <div class="row-between" style="margin-top:16px"><button class="btn btn-ghost" id="cancel-preset">Cancel</button><button class="btn btn-primary" id="save-preset">Save preset</button></div></div>` : ""}
      </div>
      <div class="grid grid-2" style="margin-top:16px">
        <div class="card">
          <h3>Interviewer voice and camera</h3>
          <div id="voice-picker" style="margin:10px 0 4px"></div>
          <div class="toggle"><div><b>Show camera</b><div class="faint">A preview of you, like a video call. Nothing is recorded.</div></div><label class="switch"><input type="checkbox" id="opt-camera" ${prefs.camera ? "checked" : ""}><span></span></label></div>
          <div class="toggle"><div><b>Send answers automatically</b><div class="faint">When you stop talking for about 3 seconds, your answer is sent, like a real conversation. Turn it off to always press Done.</div></div><label class="switch"><input type="checkbox" id="opt-auto_send" ${prefs.auto_send ? "checked" : ""}><span></span></label></div>
        </div>
        <div class="card">
          <h3>System</h3>
          <div class="stack" style="margin-top:12px">
            <div class="check"><span class="dot ${health.ollama ? "ok" : "bad"}"></span>Ollama ${health.ollama ? "running" : "not running: start Ollama"}</div>
            <div class="check"><span class="dot ${health.model_ready ? "ok" : "bad"}"></span>Model ${esc(health.model || "")} ${health.model_ready ? "ready" : "not downloaded"}</div>
            <div class="check"><span class="dot ${health.server_voice ? "ok" : ""}"></span>${health.server_voice ? `Interviewer voice: ${esc(health.voice_name)}${health.voice_engine === "kokoro" ? " (natural voice, runs locally)" : " (basic Mac voice)"}` : "Interviewer voice: your browser's voice"}</div>
            <div class="check"><span class="dot ok"></span>Speech to text: Whisper ${esc(health.speech_to_text || "")} (local)</div>
          </div>
          <p class="faint" style="margin-top:14px">Your resume, interviews and reports are stored only on this computer, in the project's <code>data/</code> folder.</p>
        </div>
      </div>`;
    let read = null;
    if (editing) { read = settingsForm($("#preset-form"), editing, { withName: true }); $("#preset-form").scrollIntoView({ block: "center", behavior: "smooth" }); }
    $("#new-preset").onclick = () => draw({ ...presetByKey(meta, prefs.preset), label: "", id: null });
    if (editing) {
      $("#cancel-preset").onclick = () => draw();
      $("#save-preset").onclick = () => {
        const v = read();
        if (!v.label) return toast("Give the preset a name.");
        const id = editing.id || Math.random().toString(36).slice(2, 9);
        customPresets.upsert({ id, ...pickSettings(v) });
        prefs.preset = `custom:${id}`; prefsStore.set(prefs);
        toast("Preset saved and set as your default"); draw();
      };
    }
    app.onclick = (e) => {
      const ed = e.target.closest("[data-edit]");
      if (ed) { e.stopPropagation(); const p = presetByKey(meta, ed.dataset.edit); return draw({ ...p, id: p.key.slice(7) }); }
      const del = e.target.closest("[data-delete]");
      if (del) {
        e.stopPropagation();
        if (!confirm("Delete this preset?")) return;
        customPresets.remove(del.dataset.delete.slice(7));
        if (prefs.preset === del.dataset.delete) { prefs.preset = "standard"; prefsStore.set(prefs); }
        return draw();
      }
      const card = e.target.closest("[data-preset]");
      if (card && !editing) { prefs.preset = card.dataset.preset; prefsStore.set(prefs); toast("Default preset saved"); draw(); }
    };
    ["camera", "auto_send"].forEach((k) => ($(`#opt-${k}`).onchange = (e) => { prefs[k] = e.target.checked; prefsStore.set(prefs); toast("Saved"); }));
    drawVoicePicker(prefs);
  };
  draw();
}

// choose the interviewer's voice and hear a sample
async function drawVoicePicker(prefs) {
  const box = $("#voice-picker"); if (!box) return;
  let v; try { v = await api("/voices"); } catch { return; }
  if (v.engine !== "kokoro") {
    box.innerHTML = `<div class="faint">${v.engine === "say" ? "Using the basic Mac voice. For a much more natural voice, install the local neural voice (see the README)." : "Using your browser's voice."}</div>`;
    return;
  }
  const cur = prefs.voice_id || v.default;
  box.innerHTML = `<label class="field"><span>Interviewer voice</span>
      <div class="row"><select id="voice-sel">${v.voices.map((x) => `<option value="${x.id}" ${x.id === cur ? "selected" : ""}>${esc(x.name)} · ${esc(x.description)}</option>`).join("")}</select>
      <button class="btn btn-sm nowrap" id="voice-play">▶ Play sample</button></div></label>`;
  let audio = null;
  $("#voice-sel").onchange = (e) => { prefs.voice_id = e.target.value; prefsStore.set(prefs); toast("Voice saved"); $("#voice-play").click(); };
  $("#voice-play").onclick = () => {
    audio?.pause();
    const sample = "Hi, I'm your interviewer today. Thanks for joining. To start, could you tell me a little about yourself?";
    audio = new Audio(`/api/tts?text=${encodeURIComponent(sample)}&voice_id=${encodeURIComponent($("#voice-sel").value)}`);
    audio.play().catch(() => toast("Couldn't play the sample."));
  };
}

// ---------- new interview, step 3: setup ----------

async function setupView() {
  const profile = store.get("profile"), job = store.get("job");
  if (!profile) { location.hash = "#/new/resume"; return; }
  if (!job) { location.hash = "#/new/job"; return; }
  const prefs = prefsStore.get();
  app.innerHTML = steps(2) + loading("Checking your setup…");
  const [meta, health] = await Promise.all([api("/modes").catch(() => null), api("/health").catch(() => ({}))]);
  if (!meta) { app.innerHTML = `<div class="card">Couldn't reach the server.</div>`; return; }
  META = meta;
  let selected = presetByKey(meta, prefs.preset).key;
  let custom = null;  // settings tweaked for this interview only
  let read = null;

  const draw = () => {
    const presets = allPresets(meta);
    const base = presetByKey(meta, selected);
    app.innerHTML = steps(2) + `
      <div class="section-head"><div><h1>Set up your interview</h1><p class="muted" style="margin:0">${esc(profile.name || "You")} for <b>${esc(job.title)}</b>${job.company ? ` at ${esc(job.company)}` : ""}</p></div></div>
      <div class="card">
        <div class="row-between"><h3 style="margin:0">Choose a preset</h3><a href="#/settings" class="faint">Manage presets →</a></div>
        <div class="grid grid-3" style="margin-top:14px">${presets.map((p) => presetCard(p, p.key === selected)).join("")}</div>
        <div style="margin-top:16px">${custom
          ? `<div class="card editor-card"><div class="row-between"><h3 style="margin:0">Customise this interview</h3><button class="btn btn-ghost btn-sm" id="reset">Reset to ${esc(base.label)}</button></div><div id="custom-form" style="margin-top:12px"></div>
             <div class="row" style="margin-top:14px; justify-content:flex-end"><button class="btn btn-sm" id="save-as">Save as a preset</button></div></div>`
          : `<button class="btn" id="customise">Customise this interview</button> <span class="faint" style="margin-left:8px">Change topics, follow-ups, time, question types or focus, just for this one.</span>`}</div>
      </div>
      <div class="grid grid-2" style="margin-top:16px">
        <div class="card">
          <h3>Camera</h3>
          <div class="toggle"><div><b>Show camera</b><div class="faint">A preview of you, like a video call. Nothing is recorded.</div></div><label class="switch"><input type="checkbox" id="opt-camera" ${prefs.camera ? "checked" : ""}><span></span></label></div>
          <div class="toggle"><div><b>Send answers automatically</b><div class="faint">When you stop talking for about 3 seconds, your answer is sent, like a real conversation. Turn it off to always press Done.</div></div><label class="switch"><input type="checkbox" id="opt-auto_send" ${prefs.auto_send ? "checked" : ""}><span></span></label></div>
        </div>
        <div class="card">
          <h3>System check</h3>
          <div class="stack" style="margin-top:12px">
            <div class="check"><span class="dot ${health.ollama ? "ok" : "bad"}"></span>Ollama ${health.ollama ? "running" : "not running: start Ollama"}</div>
            <div class="check"><span class="dot ${health.model_ready ? "ok" : "bad"}"></span>Model ${esc(health.model || "")} ${health.model_ready ? "ready" : "not downloaded"}</div>
            <div class="check"><span class="dot ${health.server_voice ? "ok" : ""}"></span>${health.server_voice ? `Interviewer voice: ${esc(health.voice_name)}${health.voice_engine === "kokoro" ? " (natural voice, runs locally)" : " (basic Mac voice)"}` : "Interviewer voice: your browser's voice"}</div>
            <div class="check"><span class="dot ok"></span>Speech to text: Whisper ${esc(health.speech_to_text || "")} (local)</div>
          </div>
        </div>
      </div>
      <div class="row-between" style="margin-top:24px"><a class="btn btn-ghost" href="#/new/job">Back</a><button class="btn btn-primary btn-lg" id="start">Start interview</button></div>`;

    read = custom ? settingsForm($("#custom-form"), custom) : null;
    if (custom) {
      $("#reset").onclick = () => { custom = null; draw(); };
      $("#save-as").onclick = () => {
        const v = read(); const name = prompt("Name for this preset:", `${base.label} (custom)`);
        if (!name?.trim()) return;
        const id = Math.random().toString(36).slice(2, 9);
        customPresets.upsert({ id, ...pickSettings({ ...v, label: name.trim().slice(0, 40) }) });
        selected = `custom:${id}`; prefs.preset = selected; prefsStore.set(prefs); custom = null; toast("Preset saved"); draw();
      };
    } else {
      $("#customise").onclick = () => { custom = { ...presetByKey(meta, selected) }; draw(); };
    }
    app.onclick = (e) => {
      const card = e.target.closest("[data-preset]");
      if (card) { selected = card.dataset.preset; prefs.preset = selected; prefsStore.set(prefs); if (custom) custom = { ...presetByKey(meta, selected) }; draw(); }
    };
    ["camera", "auto_send"].forEach((k) => ($(`#opt-${k}`).onchange = (e) => { prefs[k] = e.target.checked; prefsStore.set(prefs); }));
    $("#start").onclick = async () => {
      if (!health.ollama || !health.model_ready) return toast("Start Ollama and download the model first.");
      const chosen = read ? { ...read(), label: `${presetByKey(meta, selected).label} (customised)` } : presetByKey(meta, selected);
      const settings = pickSettings(chosen);
      const btn = $("#start"); btn.disabled = true; btn.innerHTML = `<span class="spinner" style="border-top-color:#fff"></span> Preparing your interview…`;
      try {
        const res = await api("/interviews", { json: { profile, job, mode: chosen.difficulty, settings } });
        store.set(`room:${res.id}`, { first: res, settings: res.settings, prefs, name: (profile.name || "").split(" ")[0], title: job.title });
        location.hash = `#/interview/${res.id}`;
      } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Start interview"; }
    };
  };
  draw();
}

// ---------- the interview room ----------

async function roomView(id) {
  let ctx = store.get(`room:${id}`);
  let q;
  try {
    const cur = await api(`/interviews/${id}/current`);
    if (cur.done) { location.hash = `#/report/${id}`; return; }
    q = cur;
    if (!ctx) ctx = { settings: cur.settings, prefs: prefsStore.get(), name: "", title: cur.job_title };
  } catch (e) { toast(e.message); location.hash = "#/"; return; }
  const { prefs, settings } = ctx;
  let voiceMode = prefs.voice;
  document.body.classList.add("in-room");
  // the interviewer's waveform: louder in the middle, quieter at the edges
  const NB = 31;
  const WAVE = Array.from({ length: NB }, (_, k) => `<i style="--i:${k}; --e:${(0.3 + 0.7 * Math.sin(Math.PI * (k + 0.5) / NB) ** 1.5).toFixed(3)}"></i>`).join("");

  app.innerHTML = `
    <div class="room">
      <div class="room-top">
        <div class="brand"><span class="brand-mark">${MARK}</span><span>Mock Interviewer</span></div>
        <div class="right">${modeBadge(settings.difficulty, settings.label)}<span class="clock">⏱ <span id="clock">0:00</span></span><button class="btn btn-sm" id="end">End interview</button></div>
      </div>
      <div class="room-main">
        <div class="voice idle" id="orb"><div class="wave" id="wave">${WAVE}</div><div class="voice-label" id="vlabel"></div></div>
        <div class="panel">
          <div class="ack" id="ack" hidden></div>
          <div class="tipbox" id="tipbox" hidden></div>
          <div class="qmeta" id="qmeta"></div>
          <div class="question" id="question"></div>
          <div id="controls"></div>
        </div>
      </div>
      <div class="room-bottom">
        <div class="cam" id="cam"><div class="placeholder">${prefs.camera ? "Starting camera…" : "Camera off"}</div><video id="video" autoplay muted playsinline hidden></video><div class="you"><span>You</span><div class="level"><div id="lvl"></div></div></div></div>
        <div class="progress-wrap"><div class="progress"><div id="prog" style="width:0%"></div></div><div class="faint" id="progtext" style="text-align:right; margin-top:6px"></div></div>
      </div>
    </div>`;

  // --- media: camera preview, microphone level, recording
  let stream = null, audioCtx = null, analyser = null, rafId = 0, recorder = null, chunks = [], audioEl = null;
  let lastActivity = Date.now(), nudges = 0, aiSpeaking = false, spokenMs = 0;  // spokenMs: speech heard in this answer  // for "are you stuck?" nudges
  const started = Date.now();
  const clockIv = setInterval(() => ($("#clock").textContent = mmss((Date.now() - started) / 1000)), 1000);
  let answerIv = 0;
  async function startMedia() {
    if (!prefs.camera && !voiceMode) return;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: prefs.camera ? { width: 640, height: 400 } : false, audio: voiceMode ? { echoCancellation: true, noiseSuppression: true } : false });
      if (prefs.camera) { const v = $("#video"); v.srcObject = stream; v.hidden = false; $("#cam .placeholder").hidden = true; }
      if (voiceMode) {
        audioCtx = new AudioContext();
        analyser = audioCtx.createAnalyser(); analyser.fftSize = 512;
        audioCtx.createMediaStreamSource(new MediaStream(stream.getAudioTracks())).connect(analyser);
        const data = new Uint8Array(analyser.fftSize);
        const loop = () => {
          analyser.getByteTimeDomainData(data);
          let peak = 0; for (const x of data) peak = Math.max(peak, Math.abs(x - 128));
          const lvl = Math.min(1, peak / 60);
          if (lvl > 0.15 && !aiSpeaking) { lastActivity = Date.now(); spokenMs += 16; }
          $("#lvl") && ($("#lvl").style.width = `${lvl * 100}%`);
          if ($("#orb")?.classList.contains("listening")) {  // the waveform follows your voice
            const now = performance.now();
            $$("#wave i").forEach((b, k) => { const e = +b.style.getPropertyValue("--e"); b.style.transform = `scaleY(${(0.07 + lvl * e * (0.55 + 0.45 * Math.sin(now / 95 + k * 0.8))).toFixed(3)})`; });
          }
          rafId = requestAnimationFrame(loop);
        };
        loop();
      }
    } catch {
      toast("Couldn't use the camera or microphone. You can type your answers.", 5000);
      $("#cam .placeholder").textContent = "Camera unavailable";
      voiceMode = false;
    }
  }

  const LABELS = { speaking: "Interviewer speaking", listening: "Listening", thinking: "Thinking", idle: "" };
  const setOrb = (state) => {
    const o = $("#orb"); if (!o) return;
    o.className = `voice ${state}`;
    $("#vlabel").textContent = LABELS[state] || "";
    if (state !== "listening") $$("#wave i").forEach((b) => (b.style.transform = ""));
  };

  async function speak(text) {
    if (!prefs.speak) return;
    aiSpeaking = true;
    const prev = $("#orb")?.className.replace("voice ", "") || "idle";
    setOrb("speaking");
    try {
      await new Promise((resolve, reject) => {
        audioEl = new Audio(`/api/tts?text=${encodeURIComponent(text)}${prefs.voice_id ? `&voice_id=${encodeURIComponent(prefs.voice_id)}` : ""}`);
        audioEl.onended = resolve; audioEl.onerror = reject;
        audioEl.play().catch(reject);
      });
    } catch {
      await new Promise((resolve) => {  // the browser's own voice as a fallback
        if (!window.speechSynthesis) return resolve();
        const u = new SpeechSynthesisUtterance(text); u.rate = 1; u.onend = resolve; u.onerror = resolve;
        speechSynthesis.speak(u); setTimeout(resolve, 20000);
      });
    }
    aiSpeaking = false;
    if (prev === "listening") setOrb("listening");
  }

  // say something while the candidate is answering: pause the recording so the AI's voice isn't transcribed
  async function sayDuringAnswer(text) {
    const n = $("#nudge"); if (n) { n.textContent = text; n.hidden = false; }
    const rec = recorder && recorder.state === "recording" ? recorder : null;
    rec?.pause();
    await speak(text);
    rec?.state === "paused" && rec.resume();
    lastActivity = Date.now();
  }

  function showQuestion() {
    $("#qmeta").innerHTML = `<span>Question ${q.number}</span><span>·</span><span>${q.kind === "follow_up" ? "Follow-up" : esc(q.topic)}</span>`;
    const qel = $("#question"), code = q.answer_format === "code";
    qel.classList.toggle("code-task", code);
    // the question appears word by word as the interviewer starts asking it
    qel.innerHTML = code ? `<div class="fade-in">${esc(q.question)}</div>` : q.question.split(/(\s+)/).map((w, i) => (/^\s+$/.test(w) ? w : `<span class="w" style="--i:${i >> 1}">${esc(w)}</span>`)).join("");
    const pct = Math.round(((q.topic_number - 1) / q.topic_count) * 100);
    $("#prog").style.width = `${pct}%`;
    $("#progtext").textContent = `Topic ${q.topic_number} of ${q.topic_count} · ${q.topic}`;
  }

  function status(html) { $("#controls").innerHTML = `<div class="status">${html}</div>`; }

  async function ask(first = false) {
    showQuestion();
    const ackEl = $("#ack");
    if (q.ack && !first) { ackEl.textContent = q.ack; ackEl.hidden = false; } else ackEl.hidden = true;
    status(`<span class="spinner"></span> ${first ? "Your interviewer is joining…" : "Asking…"}`);
    if (first) {
      const hello = `Hi${ctx.name ? " " + ctx.name : ""}. I'm your AI interviewer${ctx.title ? " for the " + ctx.title + " role" : ""}. This is a ${settings.label} interview with ${settings.topics} topics, and you'll have about ${Math.round(settings.answer_seconds / 60)} minutes for each answer. Let's begin.`;
      await speak(hello);
    }
    if (q.ack && !first) await speak(q.ack);
    // a coding task can be long (with an example): say the start, the rest is on screen
    const spoken = q.answer_format === "code"
      ? (q.question.replace(/\s+/g, " ").match(/[^.!?]+[.!?]+/g) || [q.question]).slice(0, 2).join(" ") + " The full task is on your screen."
      : q.question;
    await speak(spoken);
    startAnswer();
  }

  // How this answer is given: by voice (the default), typed (fallback), or code in an editor for coding tasks.
  // For code, the microphone keeps listening so the candidate can talk through the approach while typing.
  let typedNow = false, isCode = false, starter = "";
  const EXT = { Python: "py", JavaScript: "js", TypeScript: "ts", Java: "java", Go: "go", SQL: "sql", Kotlin: "kt", "C++": "cpp" };
  let codeLang = "Python";

  function startAnswer(forceTyped = false) {
    isCode = q.answer_format === "code";
    starter = q.starter_code || "";
    codeLang = q.code_language || "Python";
    const listening = voiceMode && !forceTyped && !!stream?.getAudioTracks().length;
    typedNow = !listening && !isCode;
    setOrb(listening ? "listening" : "idle");
    const total = isCode ? Math.min(600, Math.max(300, settings.answer_seconds * 2)) : settings.answer_seconds;
    let left = total;
    const tools = `<span class="row" style="gap:2px"><button class="btn btn-ghost btn-sm nowrap" id="repeat">Repeat question</button>${settings.hints ? `<button class="btn btn-ghost btn-sm" id="hint">Hint</button>` : ""}<button class="btn btn-ghost btn-sm" id="skip">Skip</button></span>`;
    if (isCode) {
      $("#controls").innerHTML = `
        <div class="code-head"><span>solution.${EXT[codeLang] || "txt"}</span><span>${esc(codeLang)} · about 10–15 lines · Tab indents</span></div>
        <div class="editor"><pre class="gutter" id="gutter" aria-hidden="true"></pre><textarea id="code" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Your solution">${esc(starter)}</textarea></div>
        ${listening ? `<div class="status small"><span class="rec"></span> Listening: talk through your approach while you code (optional)</div>` : ""}
        <div class="timer-bar" id="tbar"><div style="width:100%"></div></div>
        <div class="faint" style="margin-bottom:10px"><span id="tleft">${mmss(left)}</span> left · <span class="kbd">⌘</span> <span class="kbd">Enter</span> to submit</div>
        <div class="row-between">${tools}<button class="btn btn-primary" id="done">Submit solution</button></div>
        <div class="nudge" id="nudge" hidden></div>`;
      setupEditor($("#code"), $("#gutter"));
    } else if (typedNow) {
      $("#controls").innerHTML = `
        <textarea id="ans" class="answer-box" rows="6" placeholder="Type your answer…"></textarea>
        <div class="timer-bar" id="tbar"><div style="width:100%"></div></div>
        <div class="faint" style="margin-bottom:10px"><span id="tleft">${mmss(left)}</span> left · <span class="kbd">⌘</span> <span class="kbd">Enter</span> to submit${voiceMode && stream?.getAudioTracks().length ? ` · <a href="#" id="use-voice">answer by voice instead</a>` : ""}</div>
        <div class="row-between">${tools}<button class="btn btn-primary" id="done">Submit answer</button></div>
        <div class="nudge" id="nudge" hidden></div>`;
      const ta = $("#ans"); ta.focus();
      ta.addEventListener("input", () => (lastActivity = Date.now()));
      ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) finish(); });
      $("#use-voice") && ($("#use-voice").onclick = (e) => { e.preventDefault(); clearInterval(answerIv); startAnswer(false); });
    } else {
      $("#controls").innerHTML = `
        <div class="status" id="lstatus"><span class="rec"></span> <span id="ltext">${prefs.auto_send ? "Listening… speak your answer. It's sent when you pause." : "Listening… speak your answer"}</span></div>
        <div class="timer-bar" id="tbar"><div style="width:100%"></div></div>
        <button class="btn btn-primary" style="width:100%" id="done">Done answering, continue</button>
        <div class="row-between" style="margin-top:10px"><button class="btn btn-ghost btn-sm" id="type">Type instead</button><span class="faint"><span id="tleft">${mmss(left)}</span> left</span>${tools}</div>
        <div class="nudge" id="nudge" hidden></div>`;
      $("#type").onclick = async () => { await stopRecorder(); clearInterval(answerIv); startAnswer(true); };
    }
    if (listening) {
      chunks = [];
      recorder = new MediaRecorder(new MediaStream(stream.getAudioTracks()));
      recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      recorder.start(250);
    }
    $("#done").onclick = () => finish();
    $("#skip").onclick = async () => { await stopRecorder(); clearInterval(answerIv); submit(""); };
    $("#hint") && ($("#hint").onclick = () => giveHint());
    $("#repeat").onclick = () => sayDuringAnswer(isCode ? "The full task is on your screen. " + (q.question.replace(/\s+/g, " ").match(/[^.!?]+[.!?]+/g) || [q.question]).slice(0, 2).join(" ") : q.question);
    lastActivity = Date.now(); nudges = 0; hintsUsed = 0; spokenMs = 0;
    clearInterval(answerIv);
    answerIv = setInterval(() => {
      left -= 1;
      const bar = $("#tbar"); if (!bar) return clearInterval(answerIv);
      bar.firstElementChild.style.width = `${(left / total) * 100}%`;
      bar.classList.toggle("low", left <= 20);
      $("#tleft").textContent = mmss(left);
      if (left <= 0) { clearInterval(answerIv); toast("Time's up for this answer."); finish(); return; }
      // long silence (voice) or no typing: check in, like a person would
      const quiet = (Date.now() - lastActivity) / 1000;
      // automatic send: they spoke, then paused for about 3 seconds (talking again cancels it)
      if (prefs.auto_send && listening && !isCode && !aiSpeaking && spokenMs > 800) {
        const lt = $("#ltext");
        if (quiet >= 3) { clearInterval(answerIv); finish(); return; }
        if (lt) lt.textContent = quiet >= 1.5 ? "Pause heard: sending your answer… (keep talking to continue)" : "Listening…";
      }
      const first = isCode ? 45 : 15, second = isCode ? 60 : 25;  // coding needs thinking time
      if (!aiSpeaking && nudges === 0 && quiet >= first) { nudges = 1; sayDuringAnswer(isCode ? "Take your time. Would you like me to repeat the task?" : "Take your time. Would you like me to repeat the question?"); }
      else if (!aiSpeaking && nudges === 1 && quiet >= second && settings.hints) { nudges = 2; giveHint(); }
      else if (!aiSpeaking && nudges === 1 && quiet >= second) { nudges = 2; sayDuringAnswer(isCode ? "If you're stuck, write the parts you know and explain the rest out loud." : "No problem if you're stuck. You can skip this one, or try with what you know."); }
    }, 1000);
  }

  let hintsUsed = 0;
  async function giveHint() {
    if (hintsUsed >= 3) return toast("That's all the hints for this question.");
    const btn = $("#hint"); if (btn) btn.disabled = true;
    try { const r = await api(`/interviews/${id}/hint`, { method: "POST" }); hintsUsed++; await sayDuringAnswer("Hint: " + r.hint); }
    catch (e) { toast(e.message); }
    finally { if (btn) btn.disabled = false; }
  }

  // a small code editor: line numbers, Tab = 4 spaces, Enter keeps the indent (and adds one after a colon)
  function setupEditor(ta, gutter) {
    const lines = () => { gutter.textContent = Array.from({ length: ta.value.split("\n").length }, (_, i) => i + 1).join("\n"); };
    const insert = (text) => { ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, "end"); lines(); };
    ta.addEventListener("input", () => { lines(); lastActivity = Date.now(); });
    ta.addEventListener("scroll", () => (gutter.scrollTop = ta.scrollTop));
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); return finish(); }
      if (e.key === "Tab") { e.preventDefault(); insert("    "); lastActivity = Date.now(); return; }
      if (e.key === "Enter") {
        e.preventDefault();
        const before = ta.value.slice(0, ta.selectionStart);
        const line = before.slice(before.lastIndexOf("\n") + 1);
        const indent = line.match(/^\s*/)[0] + (line.trimEnd().endsWith(":") ? "    " : "");
        insert("\n" + indent); lastActivity = Date.now();
      }
    });
    lines();
    ta.focus();
    const marker = starter.indexOf("pass") >= 0 ? "pass" : "// Write your solution here";
    const body = starter.indexOf(marker); if (body >= 0) ta.setSelectionRange(body, body + marker.length);  // ready to replace the placeholder
  }

  function stopRecorder() {
    return new Promise((resolve) => {
      if (!recorder || recorder.state === "inactive") return resolve(null);
      recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
      recorder.stop();
    });
  }

  async function transcribe(blob) {
    if (!blob || !blob.size) return "";
    const fd = new FormData(); fd.append("file", blob, blob.type.includes("mp4") ? "answer.mp4" : "answer.webm");
    return (await api("/stt", { method: "POST", body: fd })).text;
  }

  let finishing = false;
  async function finish() {
    if (finishing) return; finishing = true;
    clearInterval(answerIv);
    let text = "";
    if (isCode) {
      const code = ($("#code")?.value || "").replace(/\s+$/, "");
      if (!code.trim() || code.trim() === starter.trim()) {
        finishing = false; toast("Write your solution first, or press Skip.");
        return startAnswer(typedNow);
      }
      const blob = await stopRecorder();
      setOrb("thinking");
      status(`<span class="spinner"></span> ${blob ? "Transcribing your explanation…" : "Sending your solution…"}`);
      let said = "";
      try { said = await transcribe(blob); } catch (e) { toast(e.message); }
      text = "```" + codeLang.toLowerCase().replace("c++", "cpp") + "\n" + code + "\n```" + (said ? `\n\nExplanation: ${said}` : "");
      $("#controls").innerHTML = `<div class="heard"><b>Solution submitted</b> (${code.split("\n").length} lines)${said ? `<br><b>You said:</b> ${esc(said)}` : ""}</div>`;
    } else if (!typedNow) {
      const blob = await stopRecorder();
      setOrb("thinking");
      status(`<span class="spinner"></span> Transcribing your answer…`);
      try { text = await transcribe(blob); } catch (e) { toast(e.message); }
      if (!text) {
        finishing = false; toast("I didn't catch that. You can type your answer, or try speaking again.", 5000);
        return startAnswer(true);  // typed for this answer only; voice comes back on the next question
      }
      $("#controls").innerHTML = `<div class="heard"><b>You said:</b> ${esc(text)}</div>`;
    } else {
      text = $("#ans")?.value.trim() || "";
    }
    finishing = false;
    submit(text);
  }

  async function submit(text) {
    setOrb("thinking");
    const heard = $(".heard")?.outerHTML || "";
    $("#controls").innerHTML = `${heard}<div class="status" style="margin-top:10px"><span class="spinner"></span> Thinking about your answer…</div>`;
    try {
      const res = await api(`/interviews/${id}/answer`, { json: { answer: text } });
      if (res.done) return end(true);
      q = res; showTip(res.tip); ask();
    } catch (e) { toast(e.message, 6000); startAnswer(); }
  }

  function showTip(tip) {
    const el = $("#tipbox"); if (!el) return;
    el.hidden = !tip; el.innerHTML = tip ? `<b>Coach's tip for your last answer</b>${esc(tip)}` : "";
  }

  async function end(natural = false) {
    clearInterval(answerIv); await stopRecorder();
    if (!natural) await api(`/interviews/${id}/end`, { method: "POST" }).catch(() => {});
    setOrb("speaking");
    $("#question").textContent = "That's the end of the interview. Thank you!";
    $("#qmeta").textContent = ""; $("#prog").style.width = "100%";
    status(`<span class="spinner"></span> Preparing your report…`);
    if (natural) await speak("Thank you, that's the end of the interview. I'm preparing your report now.");
    location.hash = `#/report/${id}`;
  }
  $("#end").onclick = () => { if (confirm("End the interview now? Your answers so far will be scored.")) end(false); };

  cleanup = () => {
    clearInterval(clockIv); clearInterval(answerIv); cancelAnimationFrame(rafId);
    try { recorder && recorder.state !== "inactive" && recorder.stop(); } catch {}
    stream?.getTracks().forEach((t) => t.stop());
    audioCtx?.close().catch(() => {});
    audioEl?.pause(); window.speechSynthesis?.cancel();
  };

  await startMedia();
  ask(q.number === 1 && !!ctx.first);
}

// ---------- report ----------

function renderAnswer(t) {
  if (!t.answer) return `<div class="answer-text"><span class="muted">(no answer)</span></div>`;
  const m = t.answer.match(/```[a-z+]*\n([\s\S]*?)```\s*(?:Explanation:\s*([\s\S]*))?/);
  if (t.format === "code" && m) {
    return `<pre class="code-view">${esc(m[1].replace(/\s+$/, ""))}</pre>${m[2] ? `<div class="answer-text" style="margin-top:8px"><b>Explanation:</b> ${esc(m[2])}</div>` : ""}`;
  }
  return `<div class="answer-text">${esc(t.answer)}</div>`;
}

async function reportView(id) {
  let row;
  try { row = await api(`/interviews/${id}`); } catch (e) { toast(e.message); location.hash = "#/"; return; }
  if (row.status === "in_progress") { location.hash = `#/interview/${id}`; return; }
  if (row.status === "scoring") {
    const p = row.result || {}; const pct = p.total ? Math.round((p.progress / p.total) * 100) : 5;
    app.innerHTML = `<div class="card" style="max-width:620px; margin:40px auto; text-align:center; padding:40px">
      <div class="empty"><div class="art"></div></div>
      <h1>Scoring your interview</h1>
      <p class="muted">${p.total ? `Scoring answer ${Math.min(p.progress + 1, p.total)} of ${p.total}…` : "Getting started…"} Each answer is checked for relevance, depth, specificity and clarity.</p>
      <div class="progress" style="margin-top:18px"><div style="width:${pct}%"></div></div></div>`;
    const t = setTimeout(() => location.hash === `#/report/${id}` && reportView(id), 2000);
    cleanup = () => clearTimeout(t);
    return;
  }
  const turns = row.turns || [];
  const res = row.result || {};
  const scores = res.scores || [];
  const rep = res.report || {};
  const score = row.score ?? 0;
  const C = 2 * Math.PI * 56;
  const color = score >= 75 ? "#16a34a" : score >= 50 ? "#d97706" : "#dc2626";
  const list = (a) => (a || []).map((x) => `<li>${esc(x)}</li>`).join("") || `<li class="muted">—</li>`;
  const bar = (label, v) => `<div class="bar"><span>${label}<b>${v}/5</b></span><div class="track"><div style="width:${v * 20}%; background:${v >= 4 ? "#22c55e" : v >= 3 ? "#f59e0b" : "#ef4444"}"></div></div></div>`;

  app.innerHTML = `
    <div class="section-head"><div><a href="#/interviews" class="faint">← All interviews</a></div>
      <div class="row"><button class="btn" id="again">Practise again</button><a class="btn btn-primary" href="#/new/resume">New interview</a></div></div>
    ${row.status === "failed" ? `<div class="card" style="border-color:#f5c2c2"><h3>Scoring didn't finish</h3><p class="muted">${esc(res.error || "")}. Your transcript is below.</p></div>` : `
    <div class="card report-head">
      <div class="ring-score"><svg width="132" height="132"><circle cx="66" cy="66" r="56" stroke="#e9eeee" stroke-width="12" fill="none"/>
        <circle class="arc" style="--c:${C}" cx="66" cy="66" r="56" stroke="${color}" stroke-width="12" fill="none" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C * (1 - score / 100)}"/></svg>
        <div class="val"><div><b>${score}</b><span>out of 100</span></div></div></div>
      <div>
        <div class="row" style="gap:8px; flex-wrap:wrap; margin-bottom:6px">${modeBadge(row.mode, row.preset)}<span class="faint">${fmtDate(row.created_at)} · ${turns.length} questions</span></div>
        <h1 style="font-size:24px">${esc(row.job_title || "Interview")}${row.company ? ` <span class="muted" style="font-weight:500">at ${esc(row.company)}</span>` : ""}</h1>
        <p class="muted" style="margin:0">${esc(rep.summary || "")}</p>
      </div>
    </div>
    <div class="grid grid-3" style="margin-top:16px">
      <div class="card"><h3>What went well</h3><div class="scroll"><ul class="list">${list(rep.strengths)}</ul></div></div>
      <div class="card"><h3>Focus areas</h3><div class="scroll"><ul class="list">${list(rep.focus_areas)}</ul></div></div>
      <div class="card"><h3>Practise next</h3><div class="scroll"><ul class="list">${list(rep.next_steps)}</ul></div></div>
    </div>`}
    <h2 style="margin:28px 0 12px">Question by question</h2>
    ${turns.map((t, i) => {
      const s = scores[i];
      const a = s ? avg5(s) : null;
      return `<details class="qa" ${i === 0 ? "open" : ""}>
        <summary><span class="qnum">${i + 1}</span><div><div class="faint">${t.kind === "follow_up" ? "Follow-up · " : ""}${esc(t.topic)}</div><div style="font-weight:500">${esc(t.question)}</div></div>
          ${a !== null ? `<span class="qavg ${scoreClass(a * 20)}">${a.toFixed(1)}/5</span>` : ""}</summary>
        <div class="body">
          <div class="faint" style="margin-bottom:4px">Your answer</div>
          ${renderAnswer(t)}
          ${s ? `<div class="bars">${bar("Relevance", s.relevance)}${bar("Depth", s.depth)}${bar("Specificity", s.specificity)}${bar("Clarity", s.clarity)}</div>
            <div class="callout good"><b>Strength</b>${esc(s.strengths)}</div>
            <div class="callout fix"><b>To improve</b>${esc(s.improve)}</div>
            ${s.better_answer ? `<div class="callout better"><b>A stronger answer</b>${t.format === "code"
              ? `<pre class="code-view" style="margin-top:6px">${esc(s.better_answer.replace(/```[a-z]*\n?/g, "").trim())}</pre>`
              : `<div style="white-space:pre-wrap">${esc(s.better_answer)}</div>`}</div>` : ""}` : ""}
        </div></details>`;
    }).join("") || `<div class="card muted">No answers were recorded.</div>`}`;

  $("#again").onclick = () => {
    store.set("profile", row.profile); store.set("job", row.job);
    location.hash = "#/new/setup";
  };
}

render();

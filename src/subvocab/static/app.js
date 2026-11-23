"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const POS_LABEL = { NOUN: "sust", VERB: "verbo", ADJ: "adj", ADV: "adv", PHRASAL: "phrasal", COMPOUND: "compuesta" };
const FEED_MAX = 36;

const prefs = loadPrefs();
const S = {
  config: {},
  episodes: [],
  ep: null,            // {id, name, cues, words}
  statuses: {},        // key -> known | ignored (global)
  senses: {},          // key -> [{t, pos, cues}] for the open episode, biggest sense first
  tab: "live",
  source: prefs.source || "manual",
  manual: { base: 0, startedAt: 0, playing: false },
  offset: 0,           // seconds added to external player time
  player: { ok: false, state: "stopped", time: 0, rate: 1, at: 0 },
  lastFeedSig: "",
  pending: 0,
};

/* ---------- utils ---------- */

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem("subvocab") || "{}"); } catch { return {}; }
}
function savePrefs(patch) {
  Object.assign(prefs, patch);
  try { localStorage.setItem("subvocab", JSON.stringify(prefs)); } catch { /* storage unavailable */ }
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const d = (await res.json()).detail;
      if (d) msg = typeof d === "string" ? d : JSON.stringify(d);
    } catch { /* not json */ }
    throw new Error(msg);
  }
  return res.json();
}
const postJSON = (path, body) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function fmt(t, decimals = 1) {
  t = Math.max(0, t);
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
  const ss = s.toFixed(decimals).padStart(decimals ? 3 + decimals : 2, "0");
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${ss}`;
}
function parseTime(str) {
  const parts = str.trim().replace(",", ".").split(":").map(Number);
  if (!parts.length || parts.some(isNaN)) return null;
  return parts.reduce((acc, p) => acc * 60 + p, 0);
}
function escapeHTML(s) {
  return s.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function debounce(fn, ms) {
  let id;
  return (...a) => { clearTimeout(id); id = setTimeout(() => fn(...a), ms); };
}

/* ---------- filtering ---------- */

const threshold = () => Number($("#threshold").value);

function isVisible(key) {
  const w = S.ep?.words[key];
  if (!w || S.statuses[key]) return false;
  if (w.pos === "PHRASAL" && !$("#show-phrasal").checked) return false;
  return w.zipf < threshold();
}
const visibleKeys = () => (S.ep ? Object.keys(S.ep.words).filter(isVisible) : []);

function updateCounts() {
  if (!S.ep) return;
  const total = Object.keys(S.ep.words).length;
  $("#visible-count").textContent = `${visibleKeys().length} de ${total} palabras visibles`;
}

/* ---------- time ---------- */

function currentTime() {
  const now = performance.now();
  if (S.source === "manual") {
    const m = S.manual;
    return m.playing ? m.base + (now - m.startedAt) / 1000 : m.base;
  }
  const p = S.player;
  const t = p.state === "playing" ? p.time + ((now - p.at) / 1000) * p.rate : p.time;
  return t + S.offset;
}

function setManual(t, playing = S.manual.playing) {
  S.manual = { base: Math.max(0, t), startedAt: performance.now(), playing };
  saveEpisodeTime();
}

function togglePlay() {
  if (S.source !== "manual") return;
  setManual(currentTime(), !S.manual.playing);
  renderTransport();
}

function nudge(dt) {
  if (S.source === "manual") setManual(currentTime() + dt);
  else { S.offset = Math.round((S.offset + dt) * 10) / 10; saveEpisodeTime(); }
  renderTransport();
  tick(true);
}

function seek(t) {
  if (S.source === "manual") setManual(t);
  else { S.offset = t - (currentTime() - S.offset); saveEpisodeTime(); }
  renderTransport();
  tick(true);
}

function saveEpisodeTime() {
  if (!S.ep) return;
  const per = prefs.episodes || {};
  per[S.ep.id] = { t: S.source === "manual" ? S.manual.base : currentTime() - S.offset, offset: S.offset };
  savePrefs({ episodes: per });
}

/* cue index of the last cue that started at or before t (-1 if none) */
function cueIndexAt(t) {
  const cues = S.ep.cues;
  let lo = 0, hi = cues.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cues[mid].start <= t) { ans = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return ans;
}

/* ---------- player polling ---------- */

let pollTimer = null;
function startPolling() {
  clearInterval(pollTimer);
  if (S.source === "manual") return;
  const poll = async () => {
    try {
      const st = await api(`/api/player/${S.source}`);
      S.player = { ...S.player, ...st, at: performance.now() };
    } catch (e) {
      S.player = { ...S.player, ok: false, error: e.message };
    }
    renderPlayerStatus();
  };
  poll();
  pollTimer = setInterval(poll, 500);
}

function renderPlayerStatus() {
  const el = $("#player-status");
  if (S.source === "manual") {
    el.textContent = "Espacio: play/pausa · ←/→: ±1s · Shift: ±5s";
    return;
  }
  const p = S.player;
  const off = S.offset ? ` · desfase ${S.offset > 0 ? "+" : ""}${S.offset.toFixed(1)}s` : "";
  if (!p.ok) el.textContent = p.error || "Conectando…";
  else el.textContent = `${S.source.toUpperCase()} ${p.state === "playing" ? "reproduciendo" : p.state === "paused" ? "en pausa" : "detenido"}${p.title ? " · " + p.title : ""}${off}`;
}

/* ---------- rendering: live ---------- */

function renderTransport() {
  $$(".source button").forEach(b => b.classList.toggle("active", b.dataset.source === S.source));
  const play = $("#play");
  play.hidden = S.source !== "manual";
  play.textContent = S.manual.playing ? "❚❚" : "▶";
  $$(".nudges button").forEach(b => (b.title = S.source === "manual" ? "Mover el tiempo" : "Ajustar desfase con el reproductor"));
  renderPlayerStatus();
}

/* the sense of `key` used in subtitle `cue` (falls back to its most common sense) */
function senseAt(key, cue) {
  const senses = S.senses[key];
  if (!senses?.length) return null;
  return senses.find(s => s.cues.includes(cue)) || senses[0];
}

function makeCard(key, cue) {
  const w = S.ep.words[key];
  const el = $("#card-tpl").content.firstElementChild.cloneNode(true);
  el.dataset.key = key;
  $(".word", el).textContent = w.lemma;
  $(".surface", el).textContent = w.surfaces.length ? w.surfaces.slice(0, 2).join(", ") : "";
  fillCard(el, key, cue);
  return el;
}

/* translation + part of speech for the sense the word has in this line; flashes when the sense changes */
function fillCard(el, key, cue) {
  const sense = senseAt(key, cue);
  const trEl = $(".translation", el);
  const text = sense ? sense.t : (S.config.translation ? "traduciendo…" : "sin traducción");
  const pos = sense?.pos || S.ep.words[key].pos;
  $(".pos", el).textContent = POS_LABEL[pos] || pos;
  if (trEl.textContent !== text) {
    const wasTranslated = trEl.textContent && !trEl.classList.contains("pending");
    trEl.textContent = text;
    if (wasTranslated && !reducedMotion) {
      trEl.animate([{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }],
                   { duration: 350, easing: "ease-out" });
    }
  }
  trEl.classList.toggle("pending", !sense);
  const many = (S.senses[key]?.length || 0) > 1;
  el.classList.toggle("multi", many);
  el.title = many ? `Otros sentidos en la película: ${S.senses[key].filter(s => s !== sense).map(s => s.t).join(", ")}` : "";
}

const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const EASE = "cubic-bezier(.2,.8,.2,1)";
let lastCueShown = null;
const ttl = () => Number($("#ttl").value);

function renderLines(idx, active) {
  const cues = S.ep.cues;
  const cue = idx >= 0 ? cues[idx] : null;
  const prev = idx > 0 ? cues[idx - 1] : null;
  const nowLine = $("#now-line"), prevLine = $("#prev-line");
  nowLine.classList.toggle("stale", !active);
  const nowHTML = cue ? highlight(cue.text, cue.words.filter(isVisible)) : "";
  const prevHTML = prev ? highlight(prev.text, prev.words.filter(isVisible)) : "";
  if (nowLine.innerHTML !== nowHTML) nowLine.innerHTML = nowHTML;
  if (prevLine.innerHTML !== prevHTML) prevLine.innerHTML = prevHTML;
  const changed = (cue?.i ?? null) !== lastCueShown;
  // advancing one line: the old current slides up into the "previous" slot
  if (changed && cue && !reducedMotion) {
    const stepped = lastCueShown === idx - 1;
    if (stepped) {
      prevLine.animate([{ transform: "translateY(1.6em) scale(1.15)", opacity: 0.9 }, { transform: "none", opacity: 1 }],
                       { duration: 380, easing: EASE });
    }
    nowLine.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }],
                    { duration: 340, easing: EASE });
  }
  lastCueShown = cue?.i ?? null;
}

/* fade a card out without disturbing layout: pin it absolutely where it was */
function exitCard(el, rect, feedRect) {
  if (reducedMotion || !rect || el.classList.contains("leaving")) { el.remove(); return; }
  el.classList.add("exiting");
  Object.assign(el.style, {
    left: `${rect.left - feedRect.left}px`, top: `${rect.top - feedRect.top}px`,
    width: `${rect.width}px`, height: `${rect.height}px`,
  });
  el.parentNode.appendChild(el);
  el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.94)" }],
             { duration: 450, easing: "ease", fill: "forwards" }).finished.then(() => el.remove(), () => el.remove());
}

function renderFeed(idx, t) {
  const feed = $("#feed");
  $$(".list-empty", feed).forEach(el => el.remove());
  renderLines(idx, idx >= 0 && t <= S.ep.cues[idx].end + 0.5);

  // desired cards: newest cue first, deduped, dropped once older than the TTL (in video time)
  const order = [];
  const current = new Set();
  const cueOf = new Map();  // key -> most recent line it appeared in
  const life = ttl();
  if (idx >= 0) {
    for (let i = idx; i >= 0 && order.length < FEED_MAX; i--) {
      const c = S.ep.cues[i];
      if (life && t - c.start > life) break;
      for (const key of c.words) {
        if (order.includes(key) || !isVisible(key)) continue;
        order.push(key);
        cueOf.set(key, i);
        if (i === idx) current.add(key);
      }
    }
  }

  // keyed reconcile + FLIP: reuse cards, animate moves, fade new ones in, fade expired ones out
  const existing = new Map($$(".card:not(.exiting)", feed).map(el => [el.dataset.key, el]));
  const feedRect = feed.getBoundingClientRect();
  const before = new Map();
  if (!reducedMotion) existing.forEach((el, k) => before.set(k, el.getBoundingClientRect()));

  const nodes = order.map(key => {
    let el = existing.get(key);
    if (el) {
      existing.delete(key);
      fillCard(el, key, cueOf.get(key));
    } else {
      el = makeCard(key, cueOf.get(key));
      el.dataset.fresh = "1";
    }
    return el;
  });
  existing.forEach((el, k) => exitCard(el, before.get(k), feedRect));
  nodes.forEach((el, i) => { if (feed.children[i] !== el) feed.insertBefore(el, feed.children[i] || null); });

  // orange border: on for the current line; leaving it starts the snake-out transition
  nodes.forEach(el => {
    const on = current.has(el.dataset.key);
    if (el.dataset.fresh && on && !reducedMotion) {
      el.classList.add("pre");  // start hidden, draw the border in on the next frame
      requestAnimationFrame(() => requestAnimationFrame(() => { el.classList.remove("pre"); el.classList.add("current"); }));
    } else {
      el.classList.toggle("current", on);
    }
  });

  if (!order.length) {
    const p = document.createElement("p");
    p.className = "list-empty";
    p.textContent = idx < 0
      ? `El primer subtítulo aparece en ${fmt(S.ep.cues[0]?.start || 0, 0)}.`
      : "Nada difícil por ahora.";
    feed.prepend(p);
  }

  if (reducedMotion) { nodes.forEach(el => delete el.dataset.fresh); return; }
  let freshIdx = 0;
  for (const el of nodes) {
    if (el.dataset.fresh) {
      delete el.dataset.fresh;
      el.animate([{ opacity: 0, transform: "translateY(-10px) scale(.97)" }, { opacity: 1, transform: "none" }],
                 { duration: 380, delay: 40 * freshIdx++, easing: EASE, fill: "backwards" });
      continue;
    }
    const a = before.get(el.dataset.key), b = el.getBoundingClientRect();
    const dx = a.left - b.left, dy = a.top - b.top;
    if (dx || dy) {
      el.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }],
                 { duration: 420, easing: EASE });
    }
  }
}

function highlight(text, keys) {
  let html = escapeHTML(text);
  const forms = new Set();
  for (const k of keys) {
    const w = S.ep.words[k];
    [w.lemma, ...w.surfaces].forEach(f => forms.add(f));
  }
  const sorted = [...forms].sort((a, b) => b.length - a.length).map(f => f.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!sorted.length) return html;
  return html.replace(new RegExp(`\\b(${sorted.join("|")})\\b`, "gi"), "<mark>$1</mark>");
}

function loop() {
  requestAnimationFrame(loop);
  tick();
}

function tick(force = false) {
  if (!S.ep || (S.tab !== "live" && !force)) return;
  const t = currentTime();
  const clock = $("#clock");
  if (document.activeElement !== clock) clock.value = fmt(t);
  const idx = cueIndexAt(t);
  const active = idx >= 0 && t <= S.ep.cues[idx].end + 0.5;
  const sig = `${S.ep.id}|${idx}|${active}|${Math.floor(t)}|${S.version}`;
  if (force || sig !== S.lastFeedSig) {
    S.lastFeedSig = sig;
    renderFeed(idx, t);
  }
}
S.version = 0;
function bump() { S.version++; S.lastFeedSig = ""; }

/* ---------- rendering: study ---------- */

function diffDots(zipf) {
  // 5 dots: rarer word -> more dots
  const n = Math.max(1, Math.min(5, Math.round((6 - zipf) * 1.4)));
  return `<span class="diff" title="Zipf ${zipf}">${[1, 2, 3, 4, 5].map(i => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</span>`;
}

function renderStudy() {
  if (!S.ep) return;
  const q = $("#study-search").value.trim().toLowerCase();
  const sort = $("#study-sort").value;
  let keys = visibleKeys();
  const senseText = k => (S.senses[k] || []).map(s => s.t).join(" ").toLowerCase();
  if (q) keys = keys.filter(k => k.includes(q) || senseText(k).includes(q));
  const W = S.ep.words;
  if (sort === "hard") keys.sort((a, b) => W[a].zipf - W[b].zipf);
  else if (sort === "count") keys.sort((a, b) => W[b].count - W[a].count || W[a].zipf - W[b].zipf);
  else keys.sort((a, b) => W[a].cues[0] - W[b].cues[0]);

  const list = $("#study-list");
  if (!keys.length) {
    list.innerHTML = `<li class="list-empty">No hay palabras con estos filtros.</li>`;
    return;
  }
  list.innerHTML = keys.map(k => {
    const w = W[k];
    const senses = S.senses[k] || [];
    const tr = senses.map(s => s.t).join(" · ");
    const example = (cueIdx, tag) => {
      const cue = S.ep.cues[cueIdx];
      return `<div class="example">${tag ? `<span class="sense-tag">${escapeHTML(tag)}</span>` : ""}<button class="jump" data-t="${cue.start}" title="Ir a este momento en vivo">${fmt(cue.start, 0)}</button>${highlight(cue.text, [k])}</div>`;
    };
    const examples = senses.length > 1
      ? senses.map(s => example(s.cues[0] ?? w.example.cue, s.t)).join("")
      : example(w.example.cue);
    const pos = senses.length === 1 ? senses[0].pos : w.pos;
    return `<li class="study-item" data-key="${escapeHTML(k)}">
      <div>
        <div class="word">${escapeHTML(w.lemma)}</div>
        <div class="sub">${senses.length > 1 ? `${senses.length} sentidos` : POS_LABEL[pos] || pos} · ${w.count}× ${diffDots(w.zipf)}</div>
        <div class="translation ${tr ? "" : "pending"}">${escapeHTML(tr || (S.config.translation ? "traduciendo…" : "—"))}</div>
      </div>
      <div class="examples">${examples}</div>
      <div class="item-actions">
        <button class="known">✓ La sé</button>
        <button class="ignore">Ocultar</button>
      </div>
    </li>`;
  }).join("");
}

/* ---------- rendering: my words ---------- */

async function renderMine() {
  const rows = await api("/api/words");
  const q = $("#mine-search").value.trim().toLowerCase();
  const which = $("#mine-filter").value;
  const list = rows.filter(r => r.status === which && (!q || r.key.includes(q)));
  $("#mine-list").innerHTML = list.length
    ? list.map(r => `<li data-key="${escapeHTML(r.key)}"><span class="word">${escapeHTML(r.key)}</span>
        <span class="meta">${r.updated_at.slice(0, 10)}</span><button class="restore">Volver a mostrar</button></li>`).join("")
    : `<li class="list-empty">${which === "known" ? "Todavía no marcaste palabras como conocidas." : "No hay palabras ocultas."}</li>`;
}

/* ---------- actions ---------- */

async function setStatus(key, status, el) {
  if (el) {
    el.classList.add("leaving");
    await new Promise(r => setTimeout(r, 220));
  }
  if (status) S.statuses[key] = status; else delete S.statuses[key];
  bump();
  updateCounts();
  if (S.tab === "study") renderStudy();
  try {
    await postJSON("/api/words/status", { key, status });
  } catch (e) {
    alertStatus(`No se pudo guardar: ${e.message}`, true);
  }
}

function alertStatus(msg, err = false) {
  const pill = $("#trans-status");
  pill.hidden = false;
  pill.textContent = msg;
  pill.classList.toggle("err", err);
}

let transTimer = null;
async function pollTranslations() {
  clearTimeout(transTimer);
  if (!S.ep) return;
  try {
    const r = await api(`/api/episodes/${S.ep.id}/translations`);
    const before = Object.keys(S.senses).length;
    S.senses = r.senses;
    S.pending = r.pending;
    if (Object.keys(S.senses).length !== before) {
      bump();
      if (S.tab === "study") renderStudyKeepScroll();
    }
    const pill = $("#trans-status");
    if (!S.config.translation) alertStatus("Sin GEMINI_API_KEY: sin traducciones", true);
    else if (r.error && r.pending) alertStatus(`Gemini: ${r.error} · reintentando`, true);
    else if (r.pending) alertStatus(`Traduciendo… ${r.pending} pendientes`);
    else pill.hidden = true;
  } catch { /* server restarting */ }
  transTimer = setTimeout(pollTranslations, S.pending ? 2500 : 15000);
}

function renderStudyKeepScroll() {
  const y = window.scrollY;
  renderStudy();
  window.scrollTo(0, y);
}

const requestMissingTranslations = debounce(async () => {
  if (!S.ep || !S.config.translation) return;
  const missing = visibleKeys().filter(k => !S.senses[k]);
  if (!missing.length) return;
  await postJSON(`/api/episodes/${S.ep.id}/translate`, { keys: missing });
  pollTranslations();
}, 800);

async function loadEpisodes(selectId) {
  S.episodes = await api("/api/episodes");
  const sel = $("#episode-select");
  sel.innerHTML = S.episodes.map(e => `<option value="${e.id}">${escapeHTML(e.name)}</option>`).join("");
  const has = S.episodes.length > 0;
  $("#empty").hidden = has;
  $("#filters").hidden = !has;
  $$(".tab").forEach(t => (t.hidden = !has || t.id !== `tab-${S.tab}`));
  if (!has) return;
  const id = selectId ?? prefs.lastEpisode ?? S.episodes[0].id;
  sel.value = S.episodes.some(e => e.id === id) ? id : S.episodes[0].id;
  await openEpisode(Number(sel.value));
}

async function openEpisode(id) {
  const ep = await api(`/api/episodes/${id}`);
  S.statuses = { ...S.statuses, ...ep.statuses };
  S.senses = ep.senses;
  delete ep.statuses; delete ep.senses;
  S.ep = ep;
  savePrefs({ lastEpisode: id });
  const saved = (prefs.episodes || {})[id] || {};
  S.offset = saved.offset || 0;
  S.manual = { base: saved.t || 0, startedAt: performance.now(), playing: false };
  bump();
  updateCounts();
  renderTransport();
  if (S.tab === "study") renderStudy();
  pollTranslations();
}

async function upload(file) {
  if (!file) return;
  alertStatus(`Analizando ${file.name}…`);
  const fd = new FormData();
  fd.append("file", file);
  try {
    const r = await api("/api/episodes", { method: "POST", body: fd });
    await loadEpisodes(r.id);
  } catch (e) {
    alertStatus(e.message, true);
  }
}

function switchTab(tab) {
  S.tab = tab;
  $$(".tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
  $$(".tab").forEach(t => (t.hidden = !S.ep || t.id !== `tab-${tab}`));
  $("#filters").hidden = !S.ep || tab === "mine";
  if (tab === "study") renderStudy();
  if (tab === "mine") renderMine();
  if (tab === "live") tick(true);
}

/* ---------- wiring ---------- */

function wire() {
  $$(".tabs button").forEach(b => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $("#episode-select").addEventListener("change", e => openEpisode(Number(e.target.value)));
  [$("#file-input"), ...$$(".file-input-alt")].forEach(inp =>
    inp.addEventListener("change", e => { upload(e.target.files[0]); e.target.value = ""; }));

  const th = $("#threshold");
  th.value = prefs.threshold ?? 4.5;
  $("#threshold-out").textContent = Number(th.value).toFixed(1);
  th.addEventListener("input", () => {
    $("#threshold-out").textContent = Number(th.value).toFixed(1);
    savePrefs({ threshold: Number(th.value) });
    bump(); updateCounts();
    if (S.tab === "study") renderStudy();
    requestMissingTranslations();
  });
  const ttlSel = $("#ttl");
  ttlSel.value = String(prefs.ttl ?? 90);
  ttlSel.addEventListener("change", () => { savePrefs({ ttl: Number(ttlSel.value) }); bump(); });

  const ph = $("#show-phrasal");
  ph.checked = prefs.showPhrasal ?? true;
  ph.addEventListener("change", () => {
    savePrefs({ showPhrasal: ph.checked });
    bump(); updateCounts();
    if (S.tab === "study") renderStudy();
    requestMissingTranslations();
  });

  $$(".source button").forEach(b => b.addEventListener("click", () => {
    const t = currentTime();
    S.source = b.dataset.source;
    savePrefs({ source: S.source });
    if (S.source === "manual") setManual(t, false);
    S.player = { ok: false, state: "stopped", time: 0, rate: 1, at: performance.now() };
    startPolling();
    renderTransport();
  }));
  $("#play").addEventListener("click", togglePlay);
  $$(".nudges button").forEach(b => b.addEventListener("click", () => nudge(Number(b.dataset.nudge))));

  const clock = $("#clock");
  clock.addEventListener("keydown", e => {
    if (e.key === "Enter") {
      const t = parseTime(clock.value);
      if (t !== null) seek(t);
      clock.blur();
    } else if (e.key === "Escape") clock.blur();
  });

  document.addEventListener("keydown", e => {
    if (S.tab !== "live" || e.target.matches("input, select, textarea")) return;
    if (e.code === "Space") { e.preventDefault(); togglePlay(); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); nudge(e.shiftKey ? -5 : -1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); nudge(e.shiftKey ? 5 : 1); }
  });

  // card / row actions (delegated)
  document.addEventListener("click", e => {
    const btn = e.target.closest("button");
    if (!btn) return;
    const holder = btn.closest("[data-key]");
    if (btn.classList.contains("known") && holder) setStatus(holder.dataset.key, "known", holder);
    else if (btn.classList.contains("ignore") && holder) setStatus(holder.dataset.key, "ignored", holder);
    else if (btn.classList.contains("restore") && holder) {
      setStatus(holder.dataset.key, null).then(renderMine);
    } else if (btn.classList.contains("jump")) {
      if (S.source !== "manual") { S.source = "manual"; savePrefs({ source: "manual" }); startPolling(); }
      setManual(Number(btn.dataset.t) - 1, false);
      switchTab("live");
      renderTransport();
      window.scrollTo(0, 0);
    }
  });

  $("#study-search").addEventListener("input", debounce(renderStudy, 150));
  $("#study-sort").addEventListener("change", renderStudy);
  $("#mine-search").addEventListener("input", debounce(renderMine, 150));
  $("#mine-filter").addEventListener("change", renderMine);
  window.addEventListener("beforeunload", saveEpisodeTime);
  setInterval(() => { if (S.manual.playing || S.source !== "manual") saveEpisodeTime(); }, 5000);
}

(async function init() {
  wire();
  S.config = await api("/api/config");
  renderTransport();
  startPolling();
  await loadEpisodes();
  loop();
})();

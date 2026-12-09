// Line Design Assistant UI. Live mode talks to the FastAPI service; demo mode (GitHub Pages)
// replays answers recorded from the real model by demo/record_demo.py.
const DEMO = Boolean(window.LDA_DEMO);
const $ = (s) => document.querySelector(s);
let line = null;
let demo = null; // {initial, steps: [{q, architecture, ask, line_after}]}
let demoState = null;

const LABELS = {
  update_station: "Modifier le poste", add_station: "Ajouter le poste", remove_station: "Supprimer le poste",
  set_demand: "Changer la demande", run_simulation: "Simulation", get_line_status: "Lecture de la ligne",
};
const KPI_ROWS = [
  ["takt_s", "Takt (s)"], ["capacity_per_day", "Capacité / jour"], ["bottleneck", "Goulot"],
  ["balance_efficiency_pct", "Équilibrage (%)"], ["total_operators", "Opérateurs"],
];

function esc(t) { return String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }
function md(t) { return esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"); }

// one session per browser: each engineer gets their own line, conversation and audit trail
const SESSION = localStorage.getItem("lda-session") || crypto.randomUUID();
localStorage.setItem("lda-session", SESSION);

async function api(path, body) {
  const headers = { "X-Session-Id": SESSION };
  if (body) headers["Content-Type"] = "application/json";
  const r = await fetch(path, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

// ---------- platform view ----------
function renderLine(l, changed = []) {
  line = l;
  window.dispatchEvent(new CustomEvent("lda:line", { detail: l }));
  const k = l.kpis;
  $("#line-name").textContent = l.name;
  $("#kpis").innerHTML = `
    <div class="kpi"><b>${k.takt_s} s</b><span>Takt (${l.demand_per_day}/jour, ${l.shift_hours} h)</span></div>
    <div class="kpi ${k.meets_demand ? "good" : "bad"}"><b>${k.capacity_per_day}</b><span>Capacité / jour ${k.meets_demand ? "(demande tenue)" : "(sous la demande)"}</span></div>
    <div class="kpi"><b>${esc(k.bottleneck)}</b><span>Goulot (${k.bottleneck_cycle_s} s)</span></div>
    <div class="kpi"><b>${k.balance_efficiency_pct} %</b><span>Efficacité d'équilibrage</span></div>
    <div class="kpi"><b>${k.total_operators}</b><span>Opérateurs</span></div>`;
  const max = Math.max(k.takt_s, ...l.stations.map((s) => s.effective_cycle_s)) * 1.1;
  $("#stations").innerHTML = l.stations.map((s) => {
    const over = s.effective_cycle_s > k.takt_s;
    const bn = s.name === k.bottleneck;
    return `<div class="station ${bn ? "bn" : ""} ${changed.includes(s.name) ? "changed" : ""}" title="${esc(s.operation)}">
      <h3>${esc(s.name)}</h3><div class="op">${esc(s.operation)}</div>
      <div class="bar"><div class="fill ${over ? "over" : ""}" style="height:${(100 * s.effective_cycle_s) / max}%"></div>
        <div class="takt" style="bottom:${(100 * k.takt_s) / max}%"></div></div>
      <div class="meta"><span>${s.effective_cycle_s} s</span><span>${"👤".repeat(s.operators)}</span></div>
      <div class="meta"><span>charge ${s.load_pct} %</span></div></div>`;
  }).join("");
  renderSuggestions();
}

// ---------- guided mode: next actions derived from the platform state ----------
function renderSuggestions() {
  const box = $("#suggestions");
  if (!$("#guided").checked) { box.innerHTML = ""; return; }
  let items;
  if (DEMO) {
    items = demo.steps.slice(demoState.next, demoState.next + 3).map((s) => s.q);
  } else {
    const k = line.kpis;
    items = [];
    if (!k.meets_demand) items.push(`Ajoute un opérateur au poste ${k.bottleneck}`);
    if (k.stations_over_takt.length) items.push("Quels postes dépassent le takt ?");
    items.push("Simule 20 jours avec 10 % de variabilité");
    if (k.balance_efficiency_pct < 80) items.push("Comment améliorer l'équilibrage de la ligne ?");
  }
  box.innerHTML = items.map((q) => `<button type="button">${esc(q)}</button>`).join("");
  box.querySelectorAll("button").forEach((b) => (b.onclick = () => send(b.textContent)));
}

// ---------- chat ----------
function bubble(cls, html) {
  const d = document.createElement("div");
  d.className = `m ${cls}`;
  d.innerHTML = html;
  $("#chat").appendChild(d);
  $("#chat").scrollTop = 1e9;
  return d;
}

function stepText(s) {
  const a = s.args || {};
  const parts = [];
  if (a.name) parts.push(`« ${esc(a.name)} »`);
  if (a.cycle_time_s != null) parts.push(`temps de cycle ${a.cycle_time_s} s`);
  if (a.operators != null) parts.push(`${a.operators} opérateur(s)`);
  if (a.after) parts.push(`après ${esc(a.after)}`);
  if (a.demand_per_day != null) parts.push(`${a.demand_per_day}/jour`);
  if (a.shift_hours != null) parts.push(`${a.shift_hours} h/jour`);
  return `${LABELS[s.tool] || s.tool} : ${parts.join(", ")}`;
}

function impactTable(imp) {
  return `<table>${KPI_ROWS.map(([key, label]) => {
    const b = imp.before[key], a = imp.after[key];
    let cls = "";
    if (typeof a === "number" && a !== b) {
      const better = key === "takt_s" ? null : key === "total_operators" ? a < b : a > b;
      cls = better === null ? "" : better ? "up" : "down";
    }
    return `<tr><td>${label}</td><td>${esc(b)}</td><td>→</td><td class="${cls}">${esc(a)}</td></tr>`;
  }).join("")}</table>`;
}

function proposalCard(p) {
  const d = document.createElement("div");
  d.className = "card";
  d.innerHTML = `<h4>Proposition à valider</h4>
    <ul>${p.steps.map((s) => `<li>${stepText(s)}${s.why ? `<span class="why">${esc(s.why)}</span>` : ""}</li>`).join("")}</ul>
    <h4>Impact prévu (simulé avant application)</h4>${impactTable(p.impact)}
    <div class="row"><input placeholder="Commentaire (optionnel)"><button class="ok">Valider</button><button class="secondary no">Annuler</button></div>`;
  const comment = d.querySelector("input");
  const decide = async (approve) => {
    d.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      const names = p.steps.map((s) => s.args.name).filter(Boolean);
      if (DEMO) {
        if (approve) renderLine(demoState.pendingAfter, names);
      } else {
        const r = await api("/api/decide", { proposal_id: p.id, approve, comment: comment.value });
        renderLine(r.line, names);
      }
      window.dispatchEvent(new CustomEvent("lda:decision", { detail: { approve } }));
      d.classList.add("done");
      d.querySelector(".row").innerHTML = approve ? "✅ Appliqué" : "Annulé, rien n'a changé";
      loadAudit();
    } catch (e) {
      d.querySelector(".row").innerHTML = `⚠️ ${esc(e.message)}`;
    }
  };
  d.querySelector(".ok").onclick = () => decide(true);
  d.querySelector(".no").onclick = () => decide(false);
  $("#chat").appendChild(d);
  $("#chat").scrollTop = 1e9;
}

function show(out) {
  if (out.clarification) bubble("bot clar", `${md(out.clarification)}<span class="tag">Demande de précision</span>`);
  else bubble("bot", `${md(out.answer || "…")}<span class="tag">${out.architecture === "plan" ? "Plan validé" : "Appel direct"} · ${out.latency_s} s</span>`);
  for (const r of out.rejected || []) {
    const d = document.createElement("div");
    d.className = "card rejected";
    d.innerHTML = `<b>Action bloquée par la plateforme</b><br>${esc(r.error)}`;
    $("#chat").appendChild(d);
  }
  if (out.proposal) proposalCard(out.proposal);
}

async function send(q) {
  q = q.trim();
  if (!q) return;
  bubble("user", esc(q));
  window.dispatchEvent(new CustomEvent("lda:ask", { detail: q }));
  $("#msg").value = "";
  const typing = bubble("bot typing", "L'assistant analyse la demande…");
  try {
    let out;
    if (DEMO) {
      const step = demo.steps.find((s) => s.q === q);
      await new Promise((r) => setTimeout(r, 600));
      if (!step) { typing.remove(); bubble("bot", "Dans la démo enregistrée, choisissez une suggestion. Le mode libre fonctionne en local (voir README)."); return; }
      demoState.next = demo.steps.indexOf(step) + 1;
      demoState.pendingAfter = step.line_after;
      out = step.ask;
    } else {
      out = await api("/api/ask", { message: q, architecture: $("#arch").value });
    }
    typing.remove();
    show(out);
    renderSuggestions();
    loadAudit();
  } catch (e) {
    typing.remove();
    bubble("bot", `⚠️ ${esc(e.message)}`);
  }
}

async function loadAudit() {
  if (DEMO) return;
  const rows = await api("/api/audit");
  $("#audit").innerHTML = rows.slice().reverse().map((r) =>
    `<li>${esc(r.t)} · ${esc(r.event)}${r.message ? ` · « ${esc(r.message)} »` : ""}${r.comment ? ` · ${esc(r.comment)}` : ""}</li>`).join("");
}

async function resetLine() {
  $("#chat").innerHTML = "";
  renderLine((await api("/api/reset", {})).line);
  loadAudit();
}
window.LDA = { api, resetLine, send, renderSuggestions };

async function init() {
  $("#ask").onsubmit = (e) => { e.preventDefault(); send($("#msg").value); };
  $("#guided").onchange = renderSuggestions;
  if (DEMO) {
    $("#demo-banner").hidden = false;
    $("#arch").disabled = true;
    $("#audit-box").hidden = true;
    demo = await (await fetch("demo-data.json")).json();
    demoState = { next: 0, pendingAfter: null };
    $("#reset").onclick = () => location.reload();
    renderLine(demo.initial);
  } else {
    $("#reset").onclick = () => resetLine();
    renderLine((await api("/api/state")).line);
    loadAudit();
  }
  bubble("bot", "Bonjour. Je pilote la plateforme pour vous : posez une question sur la ligne ou demandez une modification. Chaque modification vous est proposée avec son impact avant d'être appliquée.");
}
init();

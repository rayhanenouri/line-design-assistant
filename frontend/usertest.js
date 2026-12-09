// User-test mode (open /ui/?test=1). Runs the protocol of docs/03-test-utilisateurs.md and
// measures each task: time, success (checked on the real line state), messages sent, proposals
// cancelled. Results are stored by the server (POST /api/usertest) and summarised by
// scripts/usertest_report.py. Nothing here is shown in normal use.
(function () {
  if (!new URLSearchParams(location.search).has("test") || window.LDA_DEMO) return;
  const box = document.getElementById("usertest");
  const guided = document.getElementById("guided");
  box.hidden = false;

  const TASKS = [
    { id: "T1", text: "La ligne tient-elle la demande de 400 pièces par jour ? Pourquoi ?", check: null },
    { id: "T2", text: "Atteignez 400 pièces par jour en ajoutant le moins d'opérateurs possible.",
      check: (l) => l.kpis.capacity_per_day >= 400 },
    { id: "T3", text: "Retirez le poste Contrôle, en vérifiant l'impact avant de valider.",
      check: (l) => !l.stations.some((s) => s.name === "Contrôle") },
  ];
  const T1_CHOICES = [
    "Oui, la capacité dépasse la demande",
    "Non : capacité d'environ 222 pièces/jour, limitée par le poste Câblage",
    "Non : capacité d'environ 384 pièces/jour, limitée par le poste Perçage",
  ];
  const T1_RIGHT = 1;
  const LIMIT_S = 300;

  let participant = "", results = [], current = null, timer = null;
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function start() {
    box.innerHTML = `<h3>Test utilisateur</h3>
      <p>3 tâches de 5 minutes maximum. Parlez à voix haute si vous le souhaitez.</p>
      <div class="row"><input id="ut-p" placeholder="Participant (ex. P1)" maxlength="40">
      <button id="ut-go">Commencer</button></div>`;
    box.querySelector("#ut-go").onclick = () => {
      participant = box.querySelector("#ut-p").value.trim();
      if (participant) runTask(0);
    };
  }

  async function runTask(i) {
    const n = parseInt(participant.replace(/\D/g, "") || "1", 10);
    const mode = (i + n) % 2 === 0 ? "guidé" : "libre"; // order alternates between participants
    guided.checked = mode === "guidé";
    guided.disabled = true;
    await window.LDA.resetLine();
    window.LDA.renderSuggestions();
    current = { id: TASKS[i].id, mode, t0: Date.now(), messages: 0, cancelled: 0, approved: 0 };
    box.innerHTML = `<h3>Tâche ${i + 1}/3 (mode ${mode}) <span class="timer" id="ut-t">0:00</span></h3>
      <p>${esc(TASKS[i].text)}</p>
      <div class="row"><button id="ut-done">${TASKS[i].check ? "Je pense avoir terminé" : "J'ai la réponse"}</button>
      <button class="secondary" id="ut-skip">Abandonner</button></div><div id="ut-q"></div>`;
    clearInterval(timer);
    timer = setInterval(() => {
      const s = Math.round((Date.now() - current.t0) / 1000);
      box.querySelector("#ut-t").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
      if (s >= LIMIT_S) finish(i, false, "temps écoulé");
    }, 1000);
    box.querySelector("#ut-skip").onclick = () => finish(i, false, "abandon");
    box.querySelector("#ut-done").onclick = () => {
      if (TASKS[i].check) return finish(i, null, "");
      box.querySelector("#ut-q").innerHTML = T1_CHOICES.map((c, k) =>
        `<label><input type="radio" name="t1" value="${k}"> ${esc(c)}</label>`).join("") +
        `<div class="row"><button id="ut-ans">Valider la réponse</button></div>`;
      box.querySelector("#ut-ans").onclick = () => {
        const v = box.querySelector("input[name=t1]:checked");
        if (v) finish(i, Number(v.value) === T1_RIGHT, `réponse ${v.value}`);
      };
    };
  }

  function finish(i, success, note) {
    if (!current) return;
    clearInterval(timer);
    // success === null: decided from the line actually reached, not from what the participant says
    const ok = success === null ? TASKS[i].check(lastLine) : success;
    results.push({ ...current, seconds: Math.round((Date.now() - current.t0) / 1000), success: ok, note,
      operators: lastLine.kpis.total_operators, capacity: lastLine.kpis.capacity_per_day });
    delete results[results.length - 1].t0;
    current = null;
    if (i + 1 < TASKS.length) runTask(i + 1);
    else questionnaire();
  }

  function scale(id, label) {
    return `<label>${label}</label><div class="scale">${[1, 2, 3, 4, 5].map((v) =>
      `<label><input type="radio" name="${id}" value="${v}"> ${v}</label>`).join("")}</div>`;
  }

  function questionnaire() {
    guided.disabled = false;
    box.innerHTML = `<h3>Questionnaire (1 = pas du tout, 5 = tout à fait)</h3>
      ${scale("q1", "Avant de valider, j'ai compris ce qui allait changer.")}
      ${scale("q2", "Je ferais confiance à l'assistant pour préparer mes modifications.")}
      ${scale("q3", "Les suggestions du mode guidé m'ont aidé.")}
      <label>Qu'est-ce qui vous a manqué ou gêné ?</label><textarea id="q4" maxlength="500"></textarea>
      <div class="row"><button id="ut-send">Envoyer</button></div>`;
    box.querySelector("#ut-send").onclick = async () => {
      const get = (q) => Number((box.querySelector(`input[name=${q}]:checked`) || {}).value) || null;
      const answers = { q1: get("q1"), q2: get("q2"), q3: get("q3"), q4: box.querySelector("#q4").value };
      await window.LDA.api("/api/usertest", { participant, tasks: results, answers });
      box.innerHTML = `<h3>Merci !</h3><p>Résultats enregistrés pour ${esc(participant)}.</p>`;
      results = [];
    };
  }

  let lastLine = null;
  window.addEventListener("lda:line", (e) => (lastLine = e.detail));
  window.addEventListener("lda:ask", () => current && current.messages++);
  window.addEventListener("lda:decision", (e) => current && (e.detail.approve ? current.approved++ : current.cancelled++));
  start();
})();

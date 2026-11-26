/* Check page for an uploaded old paper: the questions are shown exactly as copied from the PDF;
   the student checks marks and answers, can leave out a question that did not copy well, then starts the exam. */
(function () {
  "use strict";
  const root = document.getElementById("up-root");
  if (!root) return;
  const esc = U.esc, pid = root.dataset.pid;
  const TYPE = { mcq: "MCQ", msq: "MSQ", nat: "NAT" };
  let data = null;

  function ansUi(q) {
    const a = q.answer;
    if (q.type === "nat") {
      return '<div class="up-nat"><label>From <input type="text" inputmode="decimal" data-lo value="' + (a ? esc(a.low) : "") + '" placeholder="e.g. 4.5"></label>' +
        '<label>To (optional) <input type="text" inputmode="decimal" data-hi value="' + (a && a.high !== a.low ? esc(a.high) : "") + '" placeholder="same as From"></label></div>';
    }
    return '<div class="up-letters">' + "ABCD".split("").map(function (L) {
      const on = a && a.indexOf(L) >= 0;
      return '<label class="up-letter"><input type="' + (q.type === "mcq" ? "radio" : "checkbox") + '" name="a-' + esc(q.id) + '" value="' + L + '"' + (on ? " checked" : "") + '> ' + L + '</label>';
    }).join("") + '</div>';
  }

  function card(q) {
    const answered = q.answer && (q.type === "nat" ? q.answer.low !== undefined : q.answer.length);
    const notes = (q.needs_review || []).map(function (n) { return '<p class="warn-box small">' + esc(n) + '</p>'; }).join("");
    const bad = !answered || (q.needs_review || []).length;
    return '<details class="up-q' + (q.skip ? " skipped" : "") + '" data-id="' + esc(q.id) + '"' + (bad && !q.skip ? " open" : "") + '>' +
      '<summary><span class="r-no">Q' + q.no + '</span><span class="r-sub">' + TYPE[q.type] + ' · ' + q.marks + ' mark' + (q.marks == 1 ? "" : "s") + ' · page ' + q.page + '</span>' +
      (q.skip ? '<span class="up-tag off">left out</span>' : !answered ? '<span class="up-tag bad">needs answer</span>' : (q.needs_review || []).length ? '<span class="up-tag warn">check</span>' : '<span class="up-tag ok">ok</span>') + '</summary>' +
      '<div class="md up-text">' + U.md(q.text) + '</div>' +
      (q.options ? '<div class="up-opts">' + q.options.map(function (o, k) { return '<div><b>' + "ABCD"[k] + '</b> ' + esc(o) + '</div>'; }).join("") + '</div>' : "") +
      notes +
      '<div class="up-edit"><label>Marks <input type="number" step="0.5" min="0.5" max="20" data-marks value="' + esc(q.marks) + '"></label>' +
      (q.options && q.options.length === 4 ? '<label>Type <select data-type><option value="mcq"' + (q.type === "mcq" ? " selected" : "") + '>MCQ (one answer)</option><option value="msq"' + (q.type === "msq" ? " selected" : "") + '>MSQ (one or more)</option></select></label>' : '<span class="muted small">' + TYPE[q.type] + '</span>') + '</div>' +
      '<details class="up-ans"><summary>Answer' + (q.key_origin === "ai" ? " (worked out by AI: please check)" : q.key_origin === "official" ? " (from the official key)" : "") + ': tap to view or change</summary>' + ansUi(q) +
      (q.explanation ? '<p class="muted small">' + esc(q.explanation) + '</p>' : "") + '</details>' +
      '<label class="up-skip"><input type="checkbox" data-skip' + (q.skip ? " checked" : "") + '> Leave this question out of the exam</label>' +
      '<p class="small"><a href="/exam-pdf/' + encodeURIComponent(pid) + '#page=' + q.page + '" target="_blank" rel="noopener">📄 Open page ' + q.page + ' of the original PDF</a></p></details>';
  }

  function render() {
    const d = data, up = d.uploaded;
    const origin = { official: "✓ Answer key read from your key file (official format)", text: "Answer key read from your key", ai: "⚠ Answers worked out by AI (not official). Check them.", mixed: "Some answers come from the key, some from AI", none: "No answer key found" }[up.key_origin] || "";
    const need = d.questions.filter(function (q) { return !q.skip && !(q.answer && (q.type === "nat" ? q.answer.low !== undefined : q.answer.length)); }).length;
    root.innerHTML =
      '<section class="panel up-head"><label class="field">Title<input type="text" id="u-title" maxlength="120" value="' + esc(d.title) + '"></label>' +
      '<div class="two-fields"><label class="field">Time (minutes)<input type="number" id="u-dur" min="10" max="360" value="' + d.duration_min + '"></label>' +
      '<div class="field">Paper<span class="up-file">' + esc(up.filename) + ' · ' + up.pages + ' pages</span></div></div>' +
      '<p class="muted small">' + d.questions.length + ' questions found · ' + esc(origin) + '</p>' +
      d.warnings.map(function (w) { return '<p class="warn-box">' + esc(w) + '</p>'; }).join("") +
      (need ? '<p class="warn-box">' + need + ' question' + (need === 1 ? " needs" : "s need") + ' an answer before you can start.</p>' : "") +
      '<div class="ex-pdfrow"><a class="btn ghost small" href="/exam-pdf/' + encodeURIComponent(pid) + '" target="_blank" rel="noopener">📄 Open original PDF</a>' +
      '<a class="btn ghost small" href="/exam-pdf/' + encodeURIComponent(pid) + '?dl=1">⬇ Download original</a></div></section>' +
      '<div id="u-list">' + d.questions.map(card).join("") + '</div>' +
      '<p class="error" id="u-error" hidden></p>' +
      '<div class="up-bar"><button type="button" class="btn" id="u-save">💾 Save changes</button><button type="button" class="btn primary" id="u-go">✅ Looks right: start exam</button></div>';
    document.getElementById("u-save").addEventListener("click", function () { save(false); });
    document.getElementById("u-go").addEventListener("click", function () { save(true); });
  }

  function collect() {
    const out = {};
    Array.prototype.forEach.call(document.querySelectorAll("#u-list .up-q"), function (el) {
      const id = el.dataset.id, q = data.questions.filter(function (x) { return x.id === id; })[0];
      const e = { skip: el.querySelector("[data-skip]").checked, marks: el.querySelector("[data-marks]").value };
      const t = el.querySelector("[data-type]"); if (t) e.type = t.value;
      if (q.type === "nat" || (t && false)) {
        const lo = el.querySelector("[data-lo]"), hi = el.querySelector("[data-hi]");
        if (lo && lo.value.trim()) e.answer = lo.value.trim() + (hi && hi.value.trim() ? " to " + hi.value.trim() : "");
      } else {
        const picked = Array.prototype.map.call(el.querySelectorAll(".up-letters input:checked"), function (x) { return x.value; });
        if (picked.length) e.answer = picked;
      }
      out[id] = e;
    });
    return out;
  }
  async function save(go) {
    const err = document.getElementById("u-error"); err.hidden = true;
    const btns = document.querySelectorAll(".up-bar .btn"); btns.forEach(function (b) { b.disabled = true; });
    try {
      data = await U.api("/api/exams/upload/" + encodeURIComponent(pid) + "/save", { json: {
        title: document.getElementById("u-title").value, duration_min: document.getElementById("u-dur").value, questions: collect() } });
      if (go) {
        const res = await U.api("/api/exams/upload/" + encodeURIComponent(pid) + "/finalize", { json: {} });
        window.location.href = res.url; return;
      }
      render(); U.toast("Saved.");
    } catch (e) {
      err.textContent = e.message; err.hidden = false; err.scrollIntoView({ block: "center" });
      btns.forEach(function (b) { b.disabled = false; });
    }
  }

  async function start() {
    for (;;) {                                           // wait while the AI sorts the questions by subject and works out missing answers
      const st = await U.api("/api/exams/paper/" + encodeURIComponent(pid) + "/status", {});
      if (st.status !== "running") break;
      root.innerHTML = '<section class="panel"><h3>✍️ Preparing your paper…</h3><div class="ex-bar"><i style="width:' + Math.max(5, Math.round(100 * st.done / Math.max(1, st.total))) + '%"></i></div>' +
        '<p class="muted">Sorting the questions by subject and topic' + '. ' + st.done + ' of ' + st.total + ' done.</p></section>';
      await new Promise(function (r) { setTimeout(r, 2000); });
    }
    data = await U.api("/api/exams/upload/" + encodeURIComponent(pid), {});
    if (data.status === "ready") { window.location.replace("/exam-hall/" + encodeURIComponent(pid)); return; }
    render();
  }
  start().catch(function (e) { root.innerHTML = '<p class="error">' + esc(e.message) + '</p><p><a href="/exam">← Back to Exam Paper</a></p>'; });
})();

/* Sentiment Analysis page: POSTs the review to /api/predict and shows the result. */
const SCOL = {Positive: "sent-pos", Neutral: "sent-neu", Negative: "sent-neg"};
const esc = s => s.replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("analyse-btn"), box = document.getElementById("result");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    const text = document.getElementById("review-text").value.trim();
    if (!text) { box.innerHTML = '<div class="alert alert-warning">Please type a review first.</div>'; return; }
    btn.disabled = true; btn.textContent = "Analysing...";
    try {
      const res = await fetch("/api/predict", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text})});
      const d = await res.json();
      if (!res.ok) { box.innerHTML = `<div class="alert alert-danger">${esc(d.error || "Error")}</div>`; return; }
      let shown = esc(text);
      d.keywords.forEach(k => k.word.split(" ").forEach(w => {
        shown = shown.replace(new RegExp("\\b" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "gi"), m => `<mark>${m}</mark>`);
      }));
      const bars = Object.entries(d.probabilities).map(([c, p]) => `<div class="small text-muted">${c}: ${(p * 100).toFixed(1)}%</div>
        <div class="progress mb-2" style="height:10px"><div class="progress-bar ${SCOL[c]}" style="width:${p * 100}%"></div></div>`).join("");
      box.innerHTML = `<div class="panel mt-3"><span class="badge ${SCOL[d.sentiment]} fs-6">${d.sentiment}</span>
        <b class="ms-2">${(d.confidence * 100).toFixed(1)}% confidence</b><p class="mt-3">${shown}</p>
        <div class="small text-muted mb-3">Important keywords: ${d.keywords.length ? d.keywords.map(k => `<mark>${esc(k.word)}</mark>`).join(" ") : "none"}</div>${bars}</div>`;
    } catch (e) {
      box.innerHTML = '<div class="alert alert-danger">Could not reach the server.</div>';
    } finally { btn.disabled = false; btn.textContent = "Analyse Sentiment"; }
  });
});

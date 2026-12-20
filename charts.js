/* Dashboard charts - every value comes from /api/analytics and /api/compare (SQLite data). */
const COLORS = {Positive: "#16a34a", Neutral: "#9ca3af", Negative: "#dc2626"};
let charts = {};

function draw(id, config) {
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart(document.getElementById(id), config);
}

async function loadProduct(pid) {
  const box = document.getElementById("rec-box");
  const res = await fetch("/api/analytics/" + encodeURIComponent(pid));
  if (!res.ok) { box.innerHTML = '<div class="alert alert-warning">Product not found.</div>'; return; }
  const d = await res.json();
  const labels = Object.keys(d.sentiment), values = Object.values(d.sentiment), cols = labels.map(l => COLORS[l]);
  box.innerHTML = `<div class="alert alert-${d.recommendation.level} mb-3"><b>${d.name}</b><br>
    <b>${d.recommendation.label}</b> - ${d.recommendation.reason}</div>`;
  draw("chart-pie", {type: "pie", data: {labels, datasets: [{data: values, backgroundColor: cols}]},
    options: {plugins: {legend: {position: "bottom"}}}});
  draw("chart-bar", {type: "bar", data: {labels, datasets: [{label: "Reviews", data: values, backgroundColor: cols}]},
    options: {plugins: {legend: {display: false}}, scales: {y: {beginAtZero: true, ticks: {precision: 0}}}}});
  draw("chart-rating", {type: "bar", data: {labels: ["1 star", "2 stars", "3 stars", "4 stars", "5 stars"],
    datasets: [{label: "Customers", data: d.rating_dist, backgroundColor: "#4F46E5"}]},
    options: {plugins: {legend: {display: false}}, scales: {y: {beginAtZero: true, ticks: {precision: 0}}}}});
  draw("chart-sat", {type: "doughnut", data: {labels: ["Positive", "Not positive"],
    datasets: [{data: [d.pos_pct, +(100 - d.pos_pct).toFixed(1)], backgroundColor: ["#4F46E5", "#A5B4FC66"]}]},
    options: {circumference: 180, rotation: 270, cutout: "70%", plugins: {legend: {position: "bottom"},
      title: {display: true, text: d.pos_pct + "% satisfied", font: {size: 18}}}}});
}

async function loadCompare(ids) {
  const url = "/api/compare" + (ids && ids.length ? "?ids=" + ids.map(encodeURIComponent).join("~") : "");
  const data = await (await fetch(url)).json();
  const short = n => n.length > 28 ? n.slice(0, 26) + "..." : n;
  draw("chart-compare", {type: "bar", data: {labels: data.map(x => short(x.name)), datasets: [
    {label: "Positive %", data: data.map(x => x.pos_pct), backgroundColor: "#16a34a"},
    {label: "Negative %", data: data.map(x => x.neg_pct), backgroundColor: "#dc2626"},
    {label: "Avg rating (x20)", data: data.map(x => +(x.avg_rating * 20).toFixed(1)), backgroundColor: "#4F46E5"}]},
    options: {plugins: {legend: {position: "bottom"}}, scales: {y: {beginAtZero: true, max: 100}}}});
}

document.addEventListener("DOMContentLoaded", () => {
  const sel = document.getElementById("product-select");
  if (!sel) return;
  const cmp = document.getElementById("compare-select");
  sel.addEventListener("change", () => { loadProduct(sel.value); });
  document.getElementById("compare-btn").addEventListener("click", () => {
    loadCompare([...cmp.selectedOptions].map(o => o.value));
  });
  loadProduct(sel.value);
  loadCompare([]);
});

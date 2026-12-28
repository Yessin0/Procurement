"use strict";
/* Shared helpers for every page: DOM, formatting, API calls (session cookie + CSRF), charts. */

const $ = (selector, root = document) => root.querySelector(selector);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const fmt = (n, digits = 2) => (n === null || n === undefined || Number.isNaN(Number(n))) ? "–" : Number(n).toFixed(digits);
const pct = (n, digits = 0) => (n === null || n === undefined) ? "–" : (Number(n) * 100).toFixed(digits) + "%";
const badge = status => `<span class="badge ${esc(status)}">${esc(status)}</span>`;
const kpi = (label, value) => `<div class="card kpi"><div class="value">${esc(typeof value==="number" ? value.toLocaleString("en") : value)}</div><div class="label">${esc(label)}</div></div>`;

function cookie(name) {
  const part = document.cookie.split("; ").find(row => row.startsWith(name + "="));
  return part ? decodeURIComponent(part.split("=")[1]) : "";
}

function showError(message) {
  const box = $("#error-banner");
  if (box) { box.textContent = message; box.hidden = false; } else { console.error(message); }
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: { Accept: "application/json", ...(options.headers || {}) },
  });
  if (!response.ok) {
    let detail = response.statusText, code = "";
    try {
      const body = await response.json();
      detail = body.detail || detail;
      code = body.code || "";
      if (body.errors) detail += " " + Object.values(body.errors).flat().join(" ");   // field errors (400)
    } catch (_) { /* not JSON */ }
    const error = new Error(detail);
    error.status = response.status;
    error.code = code;
    throw error;
  }
  return response.json();
}

const api = {
  /** get("/api/cases/", {status: "pending"}) or get(nextLinkFromThePaginator) */
  get(path, params = {}) {
    const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)).toString();
    return request(query ? `${path}?${query}` : path);
  },
  patch(path, body) {
    return request(path, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
      body: JSON.stringify(body),
    });
  },
    /** upload("/api/admin/import/", formData): the browser sets the multipart Content-Type itself */
  upload(path, formData) {
    return request(path, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") }, body: formData });
  },
};

const charts = {};
function drawChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  if (charts[canvasId]) charts[canvasId].destroy();
  charts[canvasId] = new Chart(canvas, config);
}
document.querySelectorAll("[data-quantity]").forEach(el=>el.textContent=Number(el.textContent).toLocaleString("en"));
Chart.defaults.locale="en";
Chart.defaults.font.family = '"IBM Plex Sans", sans-serif';
Chart.defaults.color = "#52657A";
Chart.defaults.borderColor = "#e2e8f0";
Chart.defaults.animation.duration = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 250;
Chart.defaults.plugins.legend.labels.boxWidth = 12;

const narrow = matchMedia("(max-width: 900px)");
const menu = $("#toggle");
function displayMenu(open) {
  $("#rail").hidden = !open;
  menu.setAttribute("aria-expanded", String(open));
  menu.textContent = open && narrow.matches ? "Close menu" : "Menu";
}
function restoreMenu(){displayMenu(!narrow.matches && localStorage.getItem("rail") !== "closed");}
restoreMenu();
narrow.addEventListener("change", restoreMenu);
menu.onclick = () => {
  displayMenu($("#rail").hidden);
  if(!narrow.matches) localStorage.setItem("rail",$("#rail").hidden ? "closed" : "open");
};
document.addEventListener("keydown",e=>{if(e.key==="Escape" && narrow.matches) displayMenu(false);});
const current = location.pathname === "/alerts/" && new URLSearchParams(location.search).get("watched")
  ? "watchlist" : document.body.className.slice(5);
document.querySelectorAll("nav a").forEach(a=>{if(a.dataset.page===current) a.setAttribute("aria-current","page");});
document.fonts.ready.then(()=>Object.values(charts).forEach(c=>c.update("none")));

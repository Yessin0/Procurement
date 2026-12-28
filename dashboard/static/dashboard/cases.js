"use strict";
(function () {
  const form = $("#filters"), body = $("#cases-body"), prev = $("#prev"), next = $("#next"), count = $("#count");

  async function load(path, params) {
    try {
      const data = await api.get(path, params);
      count.textContent = `${data.count} case${data.count === 1 ? "" : "s"}`;
      body.innerHTML = data.results.map(c => `
        <tr class="clickable" data-href="/cases/${c.id}/">
          <td><a href="/cases/${c.id}/">#${c.id}</a></td>
          <td>${esc(c.source === "model" ? "Contract" : "Cluster")}</td>
          <td>${c.source === "model" ? "Contract #" + c.contract_id : "Cluster #" + c.cluster_id}</td>
          <td>${fmt(c.score)}</td>
          <td>${badge(c.status)}</td>
          <td>${esc(c.assignee || "–")}</td>
          <td>${esc(c.reviewed_by || "–")}</td>
          <td>${esc((c.created_at || "").slice(0, 10))}</td>
        </tr>`).join("") || `<tr><td colspan="8" class="empty">No cases match these filters.</td></tr>`;
      prev.dataset.link = data.previous || "";
      next.dataset.link = data.next || "";
      prev.disabled = !data.previous;
      next.disabled = !data.next;
    } catch (error) {
      showError(`Could not load the cases: ${error.message}`);
    }
  }

  for (const [name,value] of new URLSearchParams(location.search)){
    const field=form.elements.namedItem(name);
    if(field) field.value=value;
  }
  form.addEventListener("submit", event => { event.preventDefault(); load("/api/cases/", Object.fromEntries(new FormData(form))); });
  prev.addEventListener("click", () => load(prev.dataset.link));
  next.addEventListener("click", () => load(next.dataset.link));
  body.addEventListener("click", event => {
    const row = event.target.closest("tr[data-href]");
    if (row) window.location.href = row.dataset.href;
  });
  load("/api/cases/", Object.fromEntries(new FormData(form)));
})();
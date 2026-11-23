"use strict";
(async function () {
  const canReview = $("#page").dataset.canReview === "1";

  async function loadMetrics() {
    let m;
    try {
      m = await api.get("/api/metrics/graph/");
    } catch (error) {
      if (error.status === 404) { $("#no-metrics").hidden = false; } else { showError(`Could not load the metrics: ${error.message}`); }
      return;
    }
    drawChart("chart-graph", {
      type: "bar",
      data: {
        labels: ["NMI", "ARI", "Purity"],
        datasets: [
          { label: "Network communities", data: [m.nmi, m.ari, m.purity], backgroundColor: "#1f4e8c" },
          { label: "Random, same sizes", data: [m.nmi_random, m.ari_random, m.purity_random], backgroundColor: "#b9c2d3" },
        ],
      },
      options: { maintainAspectRatio: false, scales: { y: { min: 0, max: 1 } } },
    });
    $("#graph-note").textContent =
      `${m.n_clusters} clusters, ${m.n_windows} windows (${m.window})` +
      (m.dominant_supplier_excluded ? ", dominant supplier excluded" : "") +
      ". 1.0 = the communities match the real cartels exactly, 0 = no better than chance.";
    $("#windows").innerHTML = `<tr><th>Window</th><th>Suppliers</th><th>Communities</th><th>NMI</th><th>ARI</th><th>Purity</th></tr>` +
      (m.windows || []).map(w => `<tr><td>${esc(w.window)}</td><td>${w.n_suppliers}</td><td>${w.n_communities}</td>
        <td>${fmt(w.nmi)}</td><td>${fmt(w.ari)}</td><td>${fmt(w.purity)}</td></tr>`).join("");
  }

  async function loadClusters() {
    const select = $("#cluster-order");
    try {
      const data = await api.get("/api/clusters/", { ordering: select.value, page_size: 25 });
      $("#clusters-body").innerHTML = data.results.map(c => `
        <tr class="clickable" data-href="/clusters/${c.id}/"><td>${c.id}</td><td>${c.year_from}–${c.year_to}</td>
        <td>${c.size}</td><td>${fmt(c.density)}</td><td>${c.n_buyers}</td><td>${fmt(c.buyer_concentration)}</td>
        <td>${fmt(c.mean_model_risk)}</td><td>${fmt(c.suspicion_score)}</td></tr>`).join("")
        || `<tr><td colspan="8" class="empty">No clusters yet. Run compute_graph.</td></tr>`;
    } catch (error) {
      showError(`Could not load the clusters: ${error.message}`);
    }
  }

  await loadMetrics();
  if (canReview) {
    $("#cluster-order").addEventListener("change", loadClusters);
    $("#clusters-body").addEventListener("click", event => {
      const row = event.target.closest("tr[data-href]");
      if (row) window.location.href = row.dataset.href;
    });
    await loadClusters();
  }
})();
"use strict";
(async function () {
  try {
    const c = await api.get(`/api/clusters/${$("#page").dataset.clusterId}/`);
    $("#cluster-kpis").innerHTML = [
      kpi("Window", `${c.year_from}–${c.year_to}`), kpi("Suppliers", c.size), kpi("Contracts", c.n_contracts),
      kpi("Buyers", c.n_buyers), kpi("Density", fmt(c.density)), kpi("Buyer concentration", fmt(c.buyer_concentration)),
      kpi("Mean model risk", fmt(c.mean_model_risk)), kpi("Suspicion score", fmt(c.suspicion_score)),
    ].join("");
    renderNetwork($("#network"), c.nodes, c.edges);
    $("#members").innerHTML = c.nodes.map(n => `<tr><td>${esc(n.label)}</td><td>${n.contract_count}</td><td>${n.n_buyers}</td></tr>`).join("");
  } catch (error) {
    showError(`Could not load the cluster: ${error.message}`);
  }
})();
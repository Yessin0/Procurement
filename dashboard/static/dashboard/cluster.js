"use strict";
(async function () {
  try {
    const c = await api.get(`/api/clusters/${$("#page").dataset.clusterId}/`);
    $("#cluster-kpis").innerHTML = [
      kpi("Window", `${c.year_from}–${c.year_to}`), kpi("Suppliers", c.size), kpi("Contracts", c.n_contracts),
      kpi("Buyers", c.n_buyers), kpi("Density", fmt(c.density)), kpi("Buyer concentration", fmt(c.buyer_concentration)),
      kpi("Mean model risk", fmt(c.mean_model_risk)), kpi("Suspicion score", fmt(c.suspicion_score)),
    ].join("");
    const net = renderNetwork($("#network"), c.nodes, c.edges);
    const pick = id => {
      const node = c.nodes.find(n => n.id === id);
      $("#selection").innerHTML = node ? `<a href="/suppliers/${node.profile}/">${esc(node.label)} · supplier profile</a> · mean risk ${fmt(node.risk)} · ${net.getConnectedNodes(id).length} connections` : "No matching supplier.";
      if(node) net.selectNodes([node.id]);
      return node;
    };
    $("#suppliers").innerHTML = c.nodes.map(n=>`<option value="${esc(n.id)}"></option>`).join("");
    $("#focus").onclick = () => {
      const n = pick($("#find-node").value.trim());
      if(n) net.focus(n.id,{scale:1.2, animation:true});
    };
    $("#reset").onclick = () => {net.unselectAll();net.fit();$("#selection").textContent="";};
    net.on("click", ({nodes, edges}) => {
      if(nodes.length) pick(nodes[0]);
      else if(edges.length) {
        const e = c.edges[edges[0]];
        $("#selection").textContent = e.source+" and "+e.target+" share "+e.weight+" buyer(s) in this period.";
      }
    });
    $("#members").innerHTML = c.nodes.map(n => `<tr><td><a href="/suppliers/${n.profile}/">${esc(n.label)}</a></td><td>${n.contract_count}</td><td>${n.n_buyers}</td></tr>`).join("");
  } catch (error) {
    showError(`Could not load the cluster: ${error.message}`);
  }
})();
"use strict";
(async function () {
  const caseId = $("#page").dataset.caseId;
  const row = (label, value) => `<tr><th>${esc(label)}</th><td>${esc(value ?? "–")}</td></tr>`;

  function showReview(c) {
    $("#status-badge").innerHTML = badge(c.status);
    $("#comment").value = c.comment || "";
    $("#review-info").textContent = c.reviewed_by
      ? `Reviewed by ${c.reviewed_by} on ${(c.reviewed_at || "").slice(0, 16).replace("T", " ")}.`
      : "Not reviewed yet.";
  }

  async function showContract(contractId) {
    const c = await api.get(`/api/contracts/${contractId}/`);
    $("#subject-title").textContent = `Contract #${c.id}`;
    $("#facts").innerHTML = [
      row("Tender", c.tender_id), row("Country", c.country), row("Year", c.tender_year),
      row("Supplier", c.supplier_id), row("Buyer", c.buyer_id), row("Sector (CPV2)", c.cpv2),
      row("Bids on the lot", c.lot_bids_count), row("Relative value", fmt(c.relative_value, 3)),
    ].join("");
    const p = c.prediction;
    if (!p) { $("#score-line").textContent = "No prediction stored for this contract."; return; }
    $("#score-line").textContent =
      `Risk score ${fmt(p.risk_score)} (flag threshold ${fmt(p.threshold)}). Model ${p.model_version}.`;

    $("#shap-card").hidden = false;
    const features = p.top_features;
    const note = document.createElement("p");
    note.textContent = features.slice(0,3).map(f => f.feature.replaceAll("_", " ") + " (" + fmt(f.value) + ") " + (f.impact > 0 ? "raised" : "lowered") + " the score.").join(" ");
    $("#shap-card").prepend(note);
    drawChart("chart-shap", {
      type: "bar",
      data: {
        labels: features.map(f => f.feature),
        datasets: [{ data: features.map(f => f.impact),
                     backgroundColor: features.map(f => f.impact >= 0 ? "#a12b3a" : "#147d74") }],
      },
      options: {
        indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false },
          tooltip: { callbacks: { label: ctx => `impact ${fmt(ctx.parsed.x, 3)} | value ${fmt(features[ctx.dataIndex].value, 3)}` } } },
      },
    });

    $("#screens-card").hidden = false;
    $("#screens").innerHTML = Object.entries(c.screens || {}).map(([k, v]) => row(k, fmt(v, 4))).join("");
  }

  async function showCluster(clusterId) {
    const c = await api.get(`/api/clusters/${clusterId}/`);
    $("#subject-title").textContent = `Cluster #${c.id} (${c.year_from}–${c.year_to})`;
    $("#facts").innerHTML = [
      row("Suppliers", c.size), row("Contracts", c.n_contracts), row("Buyers", c.n_buyers),
      row("Density", fmt(c.density)), row("Buyer concentration", fmt(c.buyer_concentration)),
      row("Mean model risk", fmt(c.mean_model_risk)),
    ].join("");
    $("#score-line").textContent = `Suspicion score ${fmt(c.suspicion_score)} (a relative ranking, not a probability).`;
    const link = $("#cluster-link");
    link.href = `/clusters/${c.id}/`;
    link.hidden = false;
    $("#network-card").hidden = false;
    renderNetwork($("#network"), c.nodes, c.edges);
  }

  async function decide(status) {
    try {
      if (!confirm("Mark case #" + caseId + " as " + status + "?")) return;
      const updated = await api.patch(`/api/cases/${caseId}/`, { status, comment: $("#comment").value });
      showReview(updated);
      location.reload();
    } catch (error) {
      showError(`Could not save the review: ${error.message}`);
    }
  }
  $("#btn-confirm").addEventListener("click", () => decide("confirmed"));
  $("#btn-dismiss").addEventListener("click", () => decide("dismissed"));

  try {
    const c = await api.get(`/api/cases/${caseId}/`);
    showReview(c);
    if (c.source === "model") await showContract(c.contract_id); else await showCluster(c.cluster_id);
  } catch (error) {
    showError(`Could not load the case: ${error.message}`);
  }
})();
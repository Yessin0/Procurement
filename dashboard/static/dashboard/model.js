"use strict";
(async function () {
  let m;
  try {
    m = await api.get("/api/metrics/model/");
  } catch (error) {
    if (error.status === 404) { $("#no-metrics").hidden = false; } else { showError(`Could not load the metrics: ${error.message}`); }
    return;
  }

  $("#model-kpis").innerHTML = [
    kpi("PR-AUC (mean ± std over folds)", `${fmt(m.pr_auc_mean)} ± ${fmt(m.pr_auc_std)}`),
    kpi("Random-model baseline", fmt(m.baseline_pr_auc)),
    kpi(`Precision, riskiest ${pct(m.flag_rate)}`, fmt(m.precision_pooled)),
    kpi("Lift over base rate", m.lift == null ? "–" : `${fmt(m.lift)}×`),
    kpi("Recall at that point", fmt(m.recall_pooled)),
    kpi("ROC-AUC (mean)", fmt(m.roc_auc_mean)),
  ].join("");

  const folds = m.folds || [];
  drawChart("chart-folds", {
    type: "bar",
    data: {
      labels: folds.map(f => `Fold ${f.fold}`),
      datasets: [
        { label: "PR-AUC", data: folds.map(f => f.pr_auc), backgroundColor: "#1f4e8c" },
        { label: "Random baseline", data: folds.map(f => f.pos_rate), type: "line", borderColor: "#b3261e", pointRadius: 5, borderDash: [6, 4] },
      ],
    },
    options: { maintainAspectRatio: false, scales: { y: { min: 0, max: 1 } } },
  });

  const cm = m.confusion_matrix || {};
  $("#confusion").innerHTML = `
    <tr><th></th><th>Predicted other</th><th>Predicted suspicious</th></tr>
    <tr><th>Actually other</th><td>${cm.tn ?? "–"}</td><td>${cm.fp ?? "–"}</td></tr>
    <tr><th>Actually collusion period</th><td>${cm.fn ?? "–"}</td><td>${cm.tp ?? "–"}</td></tr>`;
  const best = m.f1_optimal;
  $("#operating-text").textContent =
    `Flagging the riskiest ${pct(m.flag_rate)} of contracts (score ≥ ${fmt(m.threshold)}), pooled over all folds. ` +
    (best ? `For reference, the F1-optimal threshold would flag ${pct(best.flagged_share)} of all contracts. ` : "") +
    `Model ${m.model_version}, ${m.n_rows} contracts, ${m.n_folds} folds.`;
})();
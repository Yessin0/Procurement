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
        { label: "PR-AUC", data: folds.map(f => f.pr_auc), backgroundColor: "#176b87" },
        { label: "Random baseline", order:-1, data: folds.map(f => f.pos_rate), type: "line", borderColor: "#a12b3a", pointRadius: 5, borderDash: [6, 4] },
      ],
    },
    options: { maintainAspectRatio: false, scales: { y: { min: 0, max: 1 } } },
  });

  const cm = m.confusion_matrix || {};
  $("#confusion").innerHTML = `
    <tr><th></th><th>Predicted other</th><th>Predicted suspicious</th></tr>
    <tr><th>Actually other</th><td>${cm.tn ?? "–"}</td><td>${cm.fp ?? "–"}</td></tr>
    <tr><th>Actually collusion period</th><td>${cm.fn ?? "–"}</td><td>${cm.tp ?? "–"}</td></tr>`;
  for(const cell of document.querySelectorAll("#confusion td")){
    const share=Number(cell.textContent)/Math.max(1,...Object.values(cm));
    if(Number.isFinite(share))cell.style.backgroundColor="rgba(23,107,135,"+(.04+share*.24)+")";
  }
  const best = m.f1_optimal;
  $("#operating-text").textContent =
    `Flagging the riskiest ${pct(m.flag_rate)} of contracts (score ≥ ${fmt(m.threshold)}), pooled over all folds. ` +
    (best ? `For reference, the F1-optimal threshold would flag ${pct(best.flagged_share)} of all contracts. ` : "") +
    `Model ${m.model_version}, ${m.n_rows} contracts, ${m.n_folds} folds.`;
  if (!m.curve) return;
  $("#monitor").hidden=false;
  $("#audit").textContent=m.group_count+" cartel groups · "+m.group_overlap+" overlaps across training and testing within folds";
  const cut=$("#cut");
  cut.value=Math.round(m.threshold*100);
  cut.oninput=()=>{
    const p=m.curve[Number(cut.value)];
    $("#scenario").innerHTML=`<h2>${p.count} flags at ${fmt(p.threshold)}</h2>Precision ${pct(p.precision,1)} · Recall ${pct(p.recall,1)}`;
  };
  cut.oninput();
  drawChart("curve",{type:"scatter",data:{datasets:[{label:"Out-of-fold",data:m.curve.filter(p=>p.count).map(p=>({x:p.recall,y:p.precision})),borderColor:"#07857d",pointRadius:1,showLine:true}]},
    options:{maintainAspectRatio:false,scales:{x:{min:0,max:1,title:{display:true,text:"Recall"}},y:{min:0,max:1,title:{display:true,text:"Precision"}}}}});
  for(const [selector,rows] of [["#countries",m.countries],["#groups",m.cartel_scores]]) {
    $(selector).innerHTML="<tr><th>Group</th><th>Rows</th><th>Baseline</th><th>PR-AUC</th></tr>"+rows.map((r,i)=>`<tr><td>${esc(r.country||i+1)}</td><td>${r.rows}</td><td>${fmt(r.baseline)}</td><td>${fmt(r.pr_auc)}</td></tr>`).join("");
  }
  $("#versions").innerHTML="<tr><th>Version</th><th>Data</th><th>PR-AUC</th><th>Lift</th></tr>"+m.history.map(v=>`<tr><td>${esc(v.version)}</td><td>${v.dataset}</td><td>${fmt(v.auc)}</td><td>${fmt(v.lift)}</td></tr>`).join("");
})();
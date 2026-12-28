"use strict";
(async function () {
  const form = $("#upload-form"), button = $("#upload-btn"), result = $("#import-result");

  const file = form.elements.file;
  file.onchange = () => {button.disabled = true; $("#sample").textContent = "";};
  const drop = $(".drop");
  drop.ondragover = e => e.preventDefault();
  drop.ondrop = e => {e.preventDefault(); file.files = e.dataTransfer.files; file.onchange();};
  $("#preview").onclick = async () => {
    if (!form.reportValidity()) return;
    const data = new FormData(form), current = file.files[0];
    data.set("preview", "true");
    try {
      const s = await api.upload("/api/admin/import/", data);
      if (current !== file.files[0]) return;
      $("#sample").innerHTML = `<p>${s.valid} valid · ${s.skipped} skipped · ${s.without_buyer} missing buyer</p>
        <table><tr><th>Tender</th><th>Country</th><th>Year</th><th>Supplier</th></tr>${s.sample.map(r=>"<tr>"+Object.values(r).map(v=>"<td>"+esc(v)+"</td>").join("")+"</tr>").join("")}</table>
        <details><summary>Missing values by field</summary><table>${Object.entries(s.missing).map(([column,count])=>`<tr><td>${esc(column)}</td><td>${count}</td></tr>`).join("")}</table></details>`;
      button.disabled = false;
      $("#error-banner").hidden = true;
    } catch(e) { showError(e.message); }
  };
  $("#process").onclick = async () => {
    if (!confirm("Rebuild scores, pending cases and supplier clusters?")) return;
    $("#process").disabled = true;
    try { await api.upload("/api/admin/process/", new FormData()); }
    catch(e) {showError(e.message);}
    await loadStatus();
  };

  async function loadStatus() {
    try {
      const s = await api.get("/api/admin/status/");
      const stages=[["Train model","train_model",!!s.model],
        ["Score contracts","score_contracts",s.predictions===s.contracts && s.contracts>0 && s.prediction_version===s.model?.model_version+"-oof"],
        ["Build supplier network","compute_graph",!!s.graph && s.clusters>0]];
      const running=stages.findIndex(stage=>stage[1]===s.job?.stage);
      let ready=true;
      $("#stages").innerHTML=stages.map(([name,cmd,done],index)=>{
        ready=ready && done;
        const status=s.job?.active ? (index===running?"Running":index<running?"Complete":"Waiting") : ready?"Complete":"Waiting";
        return `<div><span>${name}</span><strong>${status}</strong></div>`;
      }).join("");
      $("#history").innerHTML = "<tr><th>Version</th><th>Date</th><th>By</th><th>Contracts</th><th>Skipped</th><th>SHA-256</th></tr>" + s.history.map(h =>
        `<tr><td>v${h.id}</td><td>${esc(h.created.slice(0,16))}</td><td>${esc(h.actor)}</td><td>${h.rows}</td><td>${h.skipped}</td><td>${esc(h.digest.slice(0,12))}</td></tr>`).join("");
      $("#preview").disabled = !!s.job?.active;
      $("#process").disabled = !!s.job?.active || !s.contracts;
      $("#job").textContent = s.job ? "Last analysis · " + s.job.stage : "Ready for analysis";
      $("#progress").value = s.job?.active ? s.job.progress : ready ? 100 : 0;
      if (s.job?.active) setTimeout(loadStatus, 2500);
      const reviewed = s.cases.confirmed + s.cases.dismissed;
      $("#status-cards").innerHTML = [
        kpi("Contracts", s.contracts), kpi("Suppliers", s.suppliers), kpi("Buyers", s.buyers),
        kpi("Predictions", s.predictions), kpi("Clusters", s.clusters),
        kpi("Pending cases", s.cases.pending), kpi("Reviewed cases", reviewed),
      ].join("");
      $("#model-line").textContent = s.model
        ? `Model ${s.model.model_version}, trained ${(s.model.trained_at || "").slice(0, 10)} on ${s.model.n_rows} contracts (PR-AUC ${fmt(s.model.pr_auc_mean)}).`
        : "No trained model yet.";
      $("#next-steps").innerHTML = s.next_steps.map(step =>
        `<li>${esc(step.title)}${step.command ? ` <code>${esc(step.command)}</code>` : ""}</li>`).join("");
      $("#replace-row").hidden = s.contracts === 0;
      $("#force-row").hidden = !s.protected;
      $("#checksum-line").textContent = s.checksum_check
        ? "Checksum check is on: only the file matching DATASET_SHA256 is accepted."
        : "Checksum check is off. Set DATASET_SHA256 in .env to accept only the team's file.";
    } catch (error) {
      showError(`Could not load the status: ${error.message}`);
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (form.elements.replace.checked && !confirm("Permanently delete existing data and all case records?")) return;
    const data = new FormData(form);
    data.set("replace", form.elements.replace.checked);   // sent as "true" / "false"
    data.set("force", form.elements.force.checked);
    button.disabled = true;
    result.textContent = "Importing… this takes a few seconds.";
    $("#error-banner").hidden = true;
    try {
      const r = await api.upload("/api/admin/import/", data);
      const noBuyer = r.contracts ? pct(r.without_buyer / r.contracts, 1) : "–";
      result.innerHTML = `<div class="banner">Imported <strong>${r.contracts}</strong> contracts
        (${r.suppliers} suppliers, ${r.buyers} buyers). ${r.rows_skipped} rows skipped, ${noBuyer} without a buyer,
        ${pct(r.positive_share, 1)} labelled collusion period. Checksum ${esc(r.checksum.slice(0, 12))}…${r.checksum_verified ? " (verified)" : ""}.
        Run the analysis to update results.</div>`;
      form.reset(); file.onchange();
    } catch (error) {
      result.textContent = "";
      showError(`Import failed: ${error.message}`);
    } finally {
      button.disabled = !file.files.length;
      await loadStatus();
    }
  });

  await loadStatus();
})();
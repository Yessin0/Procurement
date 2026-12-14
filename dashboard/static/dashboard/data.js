"use strict";
(async function () {
  const form = $("#upload-form"), button = $("#upload-btn"), result = $("#import-result");

  async function loadStatus() {
    try {
      const s = await api.get("/api/admin/status/");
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
      $("#force-row").hidden = reviewed === 0;
      $("#checksum-line").textContent = s.checksum_check
        ? "Checksum check is on: only the file matching DATASET_SHA256 is accepted."
        : "Checksum check is off. Set DATASET_SHA256 in .env to accept only the team's file.";
    } catch (error) {
      showError(`Could not load the status: ${error.message}`);
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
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
        Now run the steps on the right.</div>`;
      form.reset();
    } catch (error) {
      result.textContent = "";
      showError(`Import failed: ${error.message}`);
    } finally {
      button.disabled = false;
      await loadStatus();
    }
  });

  await loadStatus();
})();
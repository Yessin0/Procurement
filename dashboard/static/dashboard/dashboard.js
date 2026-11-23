"use strict";
(async function () {
  try {
    const [summary, trends] = await Promise.all([
      api.get("/api/metrics/summary/"),
      api.get("/api/metrics/trends/", { basis: "tender" }),
    ]);
    $("#kpi-total").textContent = summary.flagged_total;
    $("#kpi-pending").textContent = summary.pending;
    $("#kpi-confirmed").textContent = summary.confirmed;
    $("#kpi-dismissed").textContent = summary.dismissed;
    $("#kpi-rate").textContent = pct(summary.confirmation_rate);
    $("#empty-hint").hidden = summary.flagged_total > 0;

    const bar = (id, labels, values, label) => drawChart(id, {
      type: "bar",
      data: { labels, datasets: [{ label, data: values, backgroundColor: "#1f4e8c" }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });
    bar("chart-country", summary.by_country.map(r => r.country), summary.by_country.map(r => r.flagged), "Flagged contracts");
    bar("chart-year", summary.by_year.map(r => r.tender_year), summary.by_year.map(r => r.flagged), "Flagged contracts");

    drawChart("chart-trend", {
      type: "line",
      data: {
        labels: trends.points.map(p => p.period),
        datasets: [
          { label: "Flagged", data: trends.points.map(p => p.flagged), borderColor: "#1f4e8c" },
          { label: "Confirmed", data: trends.points.map(p => p.confirmed), borderColor: "#1b7f4b" },
          { label: "Dismissed", data: trends.points.map(p => p.dismissed), borderColor: "#b3261e" },
        ],
      },
      options: { maintainAspectRatio: false },
    });
  } catch (error) {
    showError(`Could not load the dashboard: ${error.message}`);
  }
})();
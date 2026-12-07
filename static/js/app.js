const HisabCharts = {
  initDashboard() {
    const parse = (id) => JSON.parse(document.getElementById(id)?.textContent || "[]");
    const labels = parse("month-labels");
    const income = parse("income-values");
    const expenses = parse("expense-values");
    const cashflow = document.getElementById("cashflow-chart");
    if (cashflow && window.Chart) new Chart(cashflow, {
      type: "bar",
      data: { labels, datasets: [
        { label: "Income", data: income, backgroundColor: "#4a9b74", borderRadius: 4, maxBarThickness: 18 },
        { label: "Expenses", data: expenses, backgroundColor: "#ef987f", borderRadius: 4, maxBarThickness: 18 },
      ] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { usePointStyle: true, boxWidth: 7, boxHeight: 7, padding: 18, color: "#718078", font: { family: "DM Sans", size: 10 } } }, tooltip: { backgroundColor: "#19352f", padding: 10 } }, scales: { x: { grid: { display: false }, ticks: { color: "#8a9690", font: { family: "DM Sans", size: 10 } }, border: { display: false } }, y: { beginAtZero: true, grid: { color: "#eef1ee" }, ticks: { color: "#8a9690", font: { family: "DM Sans", size: 9 }, maxTicksLimit: 5 }, border: { display: false } } } },
    });
    const spending = parse("spending-values");
    const donut = document.getElementById("spending-chart");
    if (!donut) return;
    const palette = ["#428d6b", "#ef987f", "#e6b64e", "#7198ad", "#91b99d"];
    if (window.Chart) new Chart(donut, { type: "doughnut", data: { labels: spending.map((item) => item.name), datasets: [{ data: spending.map((item) => item.total), backgroundColor: spending.map((item, index) => item.color || palette[index % palette.length]), borderWidth: 0, hoverOffset: 3 }] }, options: { cutout: "77%", maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { backgroundColor: "#19352f", padding: 10 } } } });
    const legend = document.getElementById("dash-spending-legend");
    if (legend) {
      legend.replaceChildren();
      spending.forEach((item, index) => {
        const row = document.createElement("div");
        row.className = "dash-legend-row";
        const swatch = document.createElement("span");
        swatch.className = "dash-legend-swatch";
        swatch.style.backgroundColor = item.color || palette[index % palette.length];
        const label = document.createElement("span");
        label.textContent = item.name;
        const total = document.createElement("strong");
        total.textContent = item.total.toLocaleString();
        row.append(swatch, label, total);
        legend.append(row);
      });
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  const menu = document.querySelector(".mobile-menu");
  const sidebar = document.getElementById("sidebar");
  menu?.addEventListener("click", () => {
    const open = sidebar.classList.toggle("is-open");
    menu.setAttribute("aria-expanded", String(open));
    menu.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  });
  document.addEventListener("click", (event) => {
    if (sidebar?.classList.contains("is-open") && !sidebar.contains(event.target) && !menu?.contains(event.target)) {
      sidebar.classList.remove("is-open");
      menu.setAttribute("aria-expanded", "false");
    }
  });
  document.querySelectorAll(".copy-invite").forEach((button) => button.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(button.dataset.url); button.innerHTML = '<i class="bi bi-check2"></i> Copied'; }
    catch { window.prompt("Copy this invitation link", button.dataset.url); }
  }));
  document.querySelectorAll(".reverse-form").forEach((form) => form.addEventListener("submit", (event) => {
    const reason = window.prompt("Why are you reversing this transaction?");
    if (!reason?.trim()) {
      event.preventDefault();
      return;
    }
    form.querySelector('[name="reason"]').value = reason.trim();
  }));
});
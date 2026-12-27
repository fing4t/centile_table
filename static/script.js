const $ = id => document.getElementById(id);

function todayStr() {
  const d = new Date();
  const p = n => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()}`;
}
$("meas").value = todayStr();

$("btnToday").onclick = () => {
  $("meas").value = todayStr();
  if (typeof measPicker !== "undefined") measPicker.setDate(todayStr(), true);
  updateAgeLine();
};

function parseRuDate(s) {
  s = (s || "").trim();
  const m = s.match(/^(\d{2})\.(\d{2})\.(\d{4})$/);
  if (!m) return null;
  const d = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  if (d.getDate() !== Number(m[1]) || d.getMonth() !== Number(m[2]) - 1) return null;
  return d;
}

const DAYS_PER_MONTH = 30.4375;

function calcAgeMonths(dobStr, measStr) {
  const dob = parseRuDate(dobStr);
  const meas = parseRuDate(measStr);
  if (!dob || !meas) return null;
  if (meas < dob) return null;
  const days = (meas - dob) / 86400000;
  return days / DAYS_PER_MONTH;
}

function updateAgeLine() {
  const m = calcAgeMonths($("dob").value, $("meas").value);
  const ageLine = $("ageLine");
  if (m === null) {
    ageLine.textContent = "Возраст: —";
    return;
  }
  ageLine.textContent =
    `Возраст: ${m.toFixed(1)} мес (${(m / 12).toFixed(2)} лет)`;
}

let chart = null;

const CURVE_STYLE = {
  "1":  {color:"#a5b4fc", dash:[6,4],  width:1},
  "3":  {color:"#60a5fa", dash:[],     width:1},
  "5":  {color:"#38bdf8", dash:[8,4,2,4], width:1},
  "10": {color:"#22d3ee", dash:[4,2],  width:1},
  "15": {color:"#7dd3fc", dash:[2,3],  width:1},
  "25": {color:"#93c5fd", dash:[1,3],  width:1},
  "50": {color:"#1d4ed8", dash:[],     width:2},
  "75": {color:"#93c5fd", dash:[1,3],  width:1},
  "85": {color:"#7dd3fc", dash:[2,3],  width:1},
  "90": {color:"#22d3ee", dash:[4,2],  width:1},
  "95": {color:"#38bdf8", dash:[8,4,2,4], width:1},
  "97": {color:"#60a5fa", dash:[],     width:1},
  "99": {color:"#a5b4fc", dash:[6,4],  width:1},
};

function renderChart(chartData) {
  const ctx = $("chart").getContext("2d");
  if (chart) chart.destroy();

  const datasets = [];

  datasets.push({
    label: "P1", data: chartData.x.map((x,i) => ({x, y: chartData.curves["1"][i]})),
    borderColor: CURVE_STYLE["1"].color, borderDash: CURVE_STYLE["1"].dash,
    borderWidth: 1, pointRadius: 0, tension: 0.3, fill: "+1",
    backgroundColor: "rgba(219,234,254,0.35)"
  });
  datasets.push({
    label: "P99", data: chartData.x.map((x,i) => ({x, y: chartData.curves["99"][i]})),
    borderColor: CURVE_STYLE["99"].color, borderDash: CURVE_STYLE["99"].dash,
    borderWidth: 1, pointRadius: 0, tension: 0.3
  });

  ["3","5","10","15","25","50","75","85","90","95","97"].forEach(p => {
    const st = CURVE_STYLE[p];
    datasets.push({
      label: p === "50" ? "P50 (медиана)" : `P${p}`,
      data: chartData.x.map((x,i) => ({x, y: chartData.curves[p][i]})),
      borderColor: st.color, borderDash: st.dash, borderWidth: st.width,
      pointRadius: 0, tension: 0.3, fill: false
    });
  });

  const pt = chartData.point;
  datasets.push({
    label: "Ребёнок",
    data: [{x: pt.x, y: pt.y}],
    borderColor: "#ef4444", backgroundColor: "#ef4444",
    pointRadius: 7, pointHoverRadius: 9,
    showLine: false,
    pointBorderColor: "#fff", pointBorderWidth: 2
  });

  chart = new Chart(ctx, {
    type: "line",
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      parsing: false,
      interaction: { mode: "nearest", intersect: false },
      scales: {
        x: {
          type: "linear",
          title: { display: true, text: "Возраст, лет" },
          grid: { color: "rgba(0,0,0,0.06)" }
        },
        y: {
          title: { display: true,
                   text: `${chartData.metric_label}, ${chartData.metric_unit}` },
          grid: { color: "rgba(0,0,0,0.06)" }
        }
      },
      plugins: {
        legend: { position: "top", labels: { boxWidth: 14, font: { size: 10 } } },
        tooltip: {
          callbacks: {
            label: c => `${c.dataset.label}: ${c.parsed.y.toFixed(1)}`
          }
        },
        title: {
          display: true,
          text: `${chartData.metric_label} ${chartData.gender_title}`
        }
      }
    }
  });
}

async function calculate() {
  $("errLine").textContent = "";
  const payload = {
    gender: $("gender").value,
    dob: $("dob").value,
    meas: $("meas").value,
    height: $("height").value,
    weight: $("weight").value,
    metric: $("metric").value
  };
  try {
    const res = await fetch("/api/calculate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      $("errLine").textContent = data.error || "Ошибка";
      $("stats").textContent = "—";
      $("verdict").textContent = "";
      return;
    }
    showResult(data);
  } catch (e) {
    $("errLine").textContent = "Ошибка сети: " + e.message;
  }
}

function showResult(r) {
  $("ageLine").textContent =
    `Возраст: ${r.age_months.toFixed(1)} мес (${r.age_years.toFixed(2)} лет)`;

  $("stats").textContent =
`Возраст:      ${r.age_months.toFixed(1)} мес (${r.age_years.toFixed(2)} лет)
------------------------------
РОСТ
Значение:     ${r.height.toFixed(1)} см
Медиана:      ${r.M_h.toFixed(1)} см
Z-score:      ${r.z_h >= 0 ? "+" : ""}${r.z_h.toFixed(2)} (${r.pct_h.toFixed(1)}-й центиль)
Оценка:       ${r.text_h}
Рекомендации: ${r.rec_h}
------------------------------
ИМТ
Значение:     ${r.bmi.toFixed(1)} кг/м²
Медиана:      ${r.M_b.toFixed(1)} кг/м²
Z-score:      ${r.z_b >= 0 ? "+" : ""}${r.z_b.toFixed(2)} (${r.pct_b.toFixed(1)}-й центиль)
Оценка:       ${r.text_b}
Рекомендации: ${r.rec_b}`;

  const v = $("verdict");
  if (r.overall_ok) {
    v.textContent = "Показатели в норме";
    v.className = "verdict ok";
  } else {
    v.textContent = "Внимание: есть отклонения";
    v.className = "verdict bad";
  }

  renderChart(r.chart);
}

$("btnCalc").onclick = calculate;
$("metric").onchange = () => { if ($("dob").value) calculate(); };
$("gender").onchange = () => { if ($("dob").value) calculate(); };

document.querySelectorAll("input").forEach(el => {
  el.addEventListener("keydown", e => { if (e.key === "Enter") calculate(); });
});

document.addEventListener("DOMContentLoaded", () => {
  const common = {
    locale: "ru",
    dateFormat: "d.m.Y",
    maxDate: "today",
    allowInput: true,
    disableMobile: true,
  };

  const dobPicker = flatpickr("#dob", { ...common });
  const measPicker = flatpickr("#meas", { ...common });

  $("meas").value = todayStr();
  measPicker.setDate(todayStr(), true);

  $("btnToday").onclick = () => {
    $("meas").value = todayStr();
    measPicker.setDate(todayStr(), true);
  };

  dobPicker.config.onChange.push((dates) => {
    if (dates[0]) measPicker.set("minDate", dates[0]);
  });

  $("btnCalc").onclick = calculate;
  $("metric").onchange = () => { if ($("dob").value) calculate(); };
  $("gender").onchange = () => { if ($("dob").value) calculate(); };

  document.querySelectorAll("input").forEach(el => {
    el.addEventListener("keydown", e => { if (e.key === "Enter") calculate(); });
  });

  dobPicker.config.onChange.push(() => updateAgeLine());
  measPicker.config.onChange.push(() => updateAgeLine());
});
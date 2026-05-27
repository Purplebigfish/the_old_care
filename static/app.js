const recordCountEl = document.getElementById('record-count');
const sourceEl = document.getElementById('source');
const latestPacketEl = document.getElementById('latest-packet');
const historyBodyEl = document.getElementById('history-body');
const semanticHistoryBodyEl = document.getElementById('semantic-history-body');
const semanticSummaryEl = document.getElementById('semantic-summary');
const semanticFeaturesEl = document.getElementById('semantic-features');
const reasonCodesEl = document.getElementById('reason-codes');

const metrics = {
  heart_rate: document.getElementById('heart-rate'),
  spo2: document.getElementById('spo2'),
  blood_pressure: document.getElementById('blood-pressure'),
  steps: document.getElementById('steps'),
  wrist_temperature: document.getElementById('wrist-temperature'),
  activity_label: document.getElementById('activity-label'),
  sleep_stage: document.getElementById('sleep-stage'),
  anomaly: document.getElementById('anomaly'),
};

const semanticMetrics = {
  activity: document.getElementById('semantic-activity'),
  physical_state: document.getElementById('physical-state'),
  risk_level: document.getElementById('risk-level'),
  confidence: document.getElementById('semantic-confidence'),
};

const CHART_LIMIT = 30;

const vitalsChart = new Chart(document.getElementById('vitals-chart'), {
  type: 'line',
  data: {
    labels: [],
    datasets: [
      { label: 'Heart Rate', data: [], borderColor: '#6dd3ff', tension: 0.25 },
      { label: 'SpO2', data: [], borderColor: '#8cffb8', tension: 0.25 },
      { label: 'Systolic BP', data: [], borderColor: '#ffb86b', tension: 0.25 },
    ],
  },
  options: { responsive: true, maintainAspectRatio: false },
});

const motionChart = new Chart(document.getElementById('motion-chart'), {
  type: 'line',
  data: {
    labels: [],
    datasets: [
      { label: 'Motion Intensity', data: [], borderColor: '#ff7b7b', tension: 0.25 },
      { label: 'Wrist Temperature', data: [], borderColor: '#c392ff', tension: 0.25 },
    ],
  },
  options: { responsive: true, maintainAspectRatio: false },
});

function formatTime(timestamp) {
  const date = new Date(timestamp);
  return `${date.getHours().toString().padStart(2, '0')}:${date.getMinutes().toString().padStart(2, '0')}:${date.getSeconds().toString().padStart(2, '0')}`;
}

function renderHistory(history) {
  historyBodyEl.innerHTML = history.slice(-12).reverse().map((item) => `
    <tr>
      <td>${formatTime(item.timestamp)}</td>
      <td>${item.heart_rate}</td>
      <td>${item.spo2}</td>
      <td>${item.activity_label}</td>
      <td>${item.anomaly}</td>
    </tr>
  `).join('');
}

function renderSemanticHistory(history) {
  semanticHistoryBodyEl.innerHTML = history.slice(-12).reverse().map((item) => `
    <tr>
      <td>${formatTime(item.timestamp)}</td>
      <td>${item.activity}</td>
      <td>${item.physical_state}</td>
      <td>${item.risk_level}</td>
      <td>${item.event_label}</td>
    </tr>
  `).join('');
}

function updateCharts(history) {
  const chartHistory = history.slice(-CHART_LIMIT);
  const labels = chartHistory.map((item) => formatTime(item.timestamp));
  vitalsChart.data.labels = labels;
  vitalsChart.data.datasets[0].data = chartHistory.map((item) => item.heart_rate);
  vitalsChart.data.datasets[1].data = chartHistory.map((item) => item.spo2);
  vitalsChart.data.datasets[2].data = chartHistory.map((item) => item.blood_pressure_systolic);
  vitalsChart.update();

  motionChart.data.labels = labels;
  motionChart.data.datasets[0].data = chartHistory.map((item) => item.motion_intensity);
  motionChart.data.datasets[1].data = chartHistory.map((item) => item.wrist_temperature);
  motionChart.update();
}

function renderLatest(latest) {
  if (!latest) {
    metrics.heart_rate.textContent = '--';
    metrics.spo2.textContent = '--';
    metrics.blood_pressure.textContent = '--';
    metrics.steps.textContent = '--';
    metrics.wrist_temperature.textContent = '--';
    metrics.activity_label.textContent = '--';
    metrics.sleep_stage.textContent = '--';
    metrics.anomaly.textContent = 'none';
    sourceEl.textContent = 'simulator';
    latestPacketEl.textContent = 'Waiting for data...';
    return;
  }
  metrics.heart_rate.textContent = latest.heart_rate;
  metrics.spo2.textContent = latest.spo2;
  metrics.blood_pressure.textContent = `${latest.blood_pressure_systolic}/${latest.blood_pressure_diastolic}`;
  metrics.steps.textContent = latest.steps;
  metrics.wrist_temperature.textContent = latest.wrist_temperature;
  metrics.activity_label.textContent = latest.activity_label;
  metrics.sleep_stage.textContent = latest.sleep_stage;
  metrics.anomaly.textContent = latest.anomaly;
  sourceEl.textContent = latest.source;
  latestPacketEl.textContent = JSON.stringify(latest, null, 2);
}

function renderSemanticState(semanticLatest) {
  if (!semanticLatest) {
    semanticMetrics.activity.textContent = '--';
    semanticMetrics.physical_state.textContent = '--';
    semanticMetrics.risk_level.textContent = '--';
    semanticMetrics.confidence.textContent = '--';
    semanticSummaryEl.textContent = 'Waiting for semantic status...';
    semanticFeaturesEl.textContent = 'Waiting for semantic features...';
    reasonCodesEl.innerHTML = '';
    return;
  }

  semanticMetrics.activity.textContent = semanticLatest.activity;
  semanticMetrics.physical_state.textContent = semanticLatest.physical_state;
  semanticMetrics.risk_level.textContent = semanticLatest.risk_level;
  semanticMetrics.risk_level.className = semanticLatest.risk_level ? `risk-${semanticLatest.risk_level}` : '';
  semanticMetrics.confidence.textContent = `${Math.round((semanticLatest.confidence || 0) * 100)}%`;

  semanticSummaryEl.textContent = semanticLatest.state_summary || 'No summary available.';
  semanticFeaturesEl.textContent = JSON.stringify(semanticLatest.features || {}, null, 2);
  reasonCodesEl.innerHTML = (semanticLatest.reason_codes || []).map((code) => `<span class="chip">${code}</span>`).join('');
}

async function refreshDashboard() {
  const response = await fetch('/api/dashboard');
  const data = await response.json();
  recordCountEl.textContent = data.record_count;
  renderLatest(data.latest);
  renderHistory(data.history);
  updateCharts(data.history);
  renderSemanticState(data.semantic_latest);
  renderSemanticHistory(data.semantic_history || []);
}

refreshDashboard();
setInterval(refreshDashboard, 2000);

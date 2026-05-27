const profileSelectEl = document.getElementById('profile-select');
const anomalySelectEl = document.getElementById('anomaly-select');
const intervalInputEl = document.getElementById('interval-input');
const manualActivitySelectEl = document.getElementById('manual-activity-select');
const manualSleepStageSelectEl = document.getElementById('manual-sleep-stage-select');
const manualAnomalySelectEl = document.getElementById('manual-anomaly-select');
const manualEventLabelSelectEl = document.getElementById('manual-event-label-select');
const applyButtonEl = document.getElementById('apply-button');
const injectOnceButtonEl = document.getElementById('inject-once-button');
const injectTenButtonEl = document.getElementById('inject-ten-button');
const startAutoButtonEl = document.getElementById('start-auto-button');
const stopAutoButtonEl = document.getElementById('stop-auto-button');
const resetManualButtonEl = document.getElementById('reset-manual-button');
const resetButtonEl = document.getElementById('reset-button');
const demoResetButtonEl = document.getElementById('demo-reset-button');
const customPresetNameInputEl = document.getElementById('custom-preset-name-input');
const saveCustomPresetButtonEl = document.getElementById('save-custom-preset-button');
const customPresetListEl = document.getElementById('custom-preset-list');
const presetInjectOnceButtonEl = document.getElementById('preset-inject-once-button');
const presetInjectTenButtonEl = document.getElementById('preset-inject-ten-button');
const presetAutoButtonEl = document.getElementById('preset-auto-button');
const selectedProfileEl = document.getElementById('selected-profile');
const selectedAnomalyEl = document.getElementById('selected-anomaly');
const generatedCountEl = document.getElementById('generated-count');
const autoStatusEl = document.getElementById('auto-status');
const simulatorModeLabelEl = document.getElementById('simulator-mode-label');
const previewPacketEl = document.getElementById('preview-packet');
const latestSemanticStateEl = document.getElementById('latest-semantic-state');
const flowStepsEl = document.getElementById('flow-steps');
const previewHighlightsEl = document.getElementById('preview-highlights');
const injectHistoryBodyEl = document.getElementById('inject-history-body');
const builtInPresetButtons = Array.from(document.querySelectorAll('.preset-card'));

let autoTimer = null;
let previewRequestId = 0;
let workspaceSaveTimer = null;
let activePresetKey = null;
let customPresets = {};
let isHydratingWorkspace = false;
const CHART_LIMIT = 30;

const sliderConfigs = [
  { field: 'battery', inputId: 'battery-slider', valueId: 'battery-value', formatter: (value) => `${Math.round(value)} %`, parser: (value) => Math.round(Number(value)) },
  { field: 'heart_rate', inputId: 'heart-rate-slider', valueId: 'heart-rate-value', formatter: (value) => `${Math.round(value)} bpm`, parser: (value) => Math.round(Number(value)) },
  { field: 'spo2', inputId: 'spo2-slider', valueId: 'spo2-value', formatter: (value) => `${Math.round(value)} %`, parser: (value) => Math.round(Number(value)) },
  { field: 'blood_pressure_systolic', inputId: 'bp-systolic-slider', valueId: 'bp-systolic-value', formatter: (value) => `${Math.round(value)} mmHg`, parser: (value) => Math.round(Number(value)) },
  { field: 'blood_pressure_diastolic', inputId: 'bp-diastolic-slider', valueId: 'bp-diastolic-value', formatter: (value) => `${Math.round(value)} mmHg`, parser: (value) => Math.round(Number(value)) },
  { field: 'wrist_temperature', inputId: 'temperature-slider', valueId: 'temperature-value', formatter: (value) => `${Number(value).toFixed(1)} C`, parser: (value) => Number(value) },
  { field: 'steps', inputId: 'steps-slider', valueId: 'steps-value', formatter: (value) => `${Math.round(value)}`, parser: (value) => Math.round(Number(value)) },
  { field: 'daily_active_minutes', inputId: 'active-minutes-slider', valueId: 'active-minutes-value', formatter: (value) => `${Math.round(value)} min`, parser: (value) => Math.round(Number(value)) },
  { field: 'activity_duration_seconds', inputId: 'activity-duration-slider', valueId: 'activity-duration-value', formatter: (value) => `${Math.round(value)} s`, parser: (value) => Math.round(Number(value)) },
  { field: 'motion_intensity', inputId: 'motion-slider', valueId: 'motion-value', formatter: (value) => Number(value).toFixed(2), parser: (value) => Number(value) },
  { field: 'sleep_duration_hours', inputId: 'sleep-duration-slider', valueId: 'sleep-duration-value', formatter: (value) => `${Number(value).toFixed(2)} h`, parser: (value) => Number(value) },
  { field: 'acc_x', inputId: 'acc-x-slider', valueId: 'acc-x-value', formatter: (value) => Number(value).toFixed(2), parser: (value) => Number(value) },
  { field: 'acc_y', inputId: 'acc-y-slider', valueId: 'acc-y-value', formatter: (value) => Number(value).toFixed(2), parser: (value) => Number(value) },
  { field: 'acc_z', inputId: 'acc-z-slider', valueId: 'acc-z-value', formatter: (value) => Number(value).toFixed(2), parser: (value) => Number(value) },
  { field: 'gyro_x', inputId: 'gyro-x-slider', valueId: 'gyro-x-value', formatter: (value) => Number(value).toFixed(3), parser: (value) => Number(value) },
  { field: 'gyro_y', inputId: 'gyro-y-slider', valueId: 'gyro-y-value', formatter: (value) => Number(value).toFixed(3), parser: (value) => Number(value) },
  { field: 'gyro_z', inputId: 'gyro-z-slider', valueId: 'gyro-z-value', formatter: (value) => Number(value).toFixed(3), parser: (value) => Number(value) },
].map((config) => ({
  ...config,
  inputEl: document.getElementById(config.inputId),
  valueEl: document.getElementById(config.valueId),
}));

const selectConfigs = [
  { field: 'activity_label', el: manualActivitySelectEl, fallback: 'resting' },
  { field: 'sleep_stage', el: manualSleepStageSelectEl, fallback: 'awake' },
  { field: 'anomaly', el: manualAnomalySelectEl, fallback: 'none' },
  { field: 'event_label', el: manualEventLabelSelectEl, fallback: 'none' },
];

const BUILT_IN_PRESETS = {
  normal_resting: {
    profile: 'resting',
    anomaly: 'none',
    overrides: {
      battery: 92,
      heart_rate: 72,
      spo2: 98,
      blood_pressure_systolic: 122,
      blood_pressure_diastolic: 78,
      steps: 180,
      daily_active_minutes: 22,
      activity_duration_seconds: 45,
      motion_intensity: 0.16,
      sleep_duration_hours: 0.0,
      wrist_temperature: 33.5,
      acc_x: 0.02,
      acc_y: 0.01,
      acc_z: 9.81,
      gyro_x: 0.002,
      gyro_y: 0.001,
      gyro_z: 0.000,
      activity_label: 'resting',
      sleep_stage: 'awake',
      anomaly: 'none',
      event_label: 'none',
    },
  },
  walking_exercise: {
    profile: 'walking',
    anomaly: 'none',
    overrides: {
      battery: 88,
      heart_rate: 96,
      spo2: 98,
      blood_pressure_systolic: 132,
      blood_pressure_diastolic: 84,
      steps: 4200,
      daily_active_minutes: 46,
      activity_duration_seconds: 1500,
      motion_intensity: 0.58,
      sleep_duration_hours: 0.0,
      wrist_temperature: 34.2,
      acc_x: 0.72,
      acc_y: 0.43,
      acc_z: 10.1,
      gyro_x: 0.620,
      gyro_y: 0.380,
      gyro_z: 0.290,
      activity_label: 'walking',
      sleep_stage: 'awake',
      anomaly: 'none',
      event_label: 'none',
    },
  },
  night_sleep: {
    profile: 'sleeping',
    anomaly: 'none',
    overrides: {
      battery: 78,
      heart_rate: 59,
      spo2: 97,
      blood_pressure_systolic: 112,
      blood_pressure_diastolic: 70,
      steps: 4300,
      daily_active_minutes: 52,
      activity_duration_seconds: 3200,
      motion_intensity: 0.02,
      sleep_duration_hours: 6.4,
      wrist_temperature: 32.9,
      acc_x: 0.01,
      acc_y: -0.01,
      acc_z: 9.82,
      gyro_x: 0.001,
      gyro_y: 0.000,
      gyro_z: -0.001,
      activity_label: 'sleeping',
      sleep_stage: 'deep_sleep',
      anomaly: 'none',
      event_label: 'none',
    },
  },
  fall_event: {
    profile: 'walking',
    anomaly: 'fall',
    overrides: {
      battery: 84,
      heart_rate: 126,
      spo2: 96,
      blood_pressure_systolic: 146,
      blood_pressure_diastolic: 92,
      steps: 5100,
      daily_active_minutes: 58,
      activity_duration_seconds: 1800,
      motion_intensity: 0.96,
      sleep_duration_hours: 0.0,
      wrist_temperature: 34.6,
      acc_x: 11.2,
      acc_y: -8.8,
      acc_z: 21.4,
      gyro_x: 7.200,
      gyro_y: -6.300,
      gyro_z: 5.700,
      activity_label: 'falling',
      sleep_stage: 'awake',
      anomaly: 'fall',
      event_label: 'fall_detected',
    },
  },
  fever_alert: {
    profile: 'resting',
    anomaly: 'none',
    overrides: {
      battery: 86,
      heart_rate: 128,
      spo2: 97,
      blood_pressure_systolic: 138,
      blood_pressure_diastolic: 88,
      steps: 260,
      daily_active_minutes: 12,
      activity_duration_seconds: 900,
      motion_intensity: 0.05,
      sleep_duration_hours: 0.0,
      wrist_temperature: 38.4,
      acc_x: 0.03,
      acc_y: 0.02,
      acc_z: 9.79,
      gyro_x: 0.010,
      gyro_y: 0.008,
      gyro_z: 0.004,
      activity_label: 'resting',
      sleep_stage: 'awake',
      anomaly: 'none',
      event_label: 'temperature_warning',
    },
  },
  anxiety_state: {
    profile: 'resting',
    anomaly: 'none',
    overrides: {
      battery: 83,
      heart_rate: 118,
      spo2: 98,
      blood_pressure_systolic: 136,
      blood_pressure_diastolic: 86,
      steps: 120,
      daily_active_minutes: 8,
      activity_duration_seconds: 2100,
      motion_intensity: 0.04,
      sleep_duration_hours: 0.0,
      wrist_temperature: 34.7,
      acc_x: 0.04,
      acc_y: 0.03,
      acc_z: 9.80,
      gyro_x: 0.015,
      gyro_y: 0.012,
      gyro_z: 0.011,
      activity_label: 'resting',
      sleep_stage: 'awake',
      anomaly: 'none',
      event_label: 'heart_rate_warning',
    },
  },
  low_spo2_event: {
    profile: 'resting',
    anomaly: 'low_spo2',
    overrides: {
      battery: 80,
      heart_rate: 88,
      spo2: 86,
      blood_pressure_systolic: 126,
      blood_pressure_diastolic: 80,
      steps: 90,
      daily_active_minutes: 6,
      activity_duration_seconds: 1200,
      motion_intensity: 0.05,
      sleep_duration_hours: 0.0,
      wrist_temperature: 33.8,
      acc_x: 0.02,
      acc_y: 0.01,
      acc_z: 9.81,
      gyro_x: 0.004,
      gyro_y: 0.003,
      gyro_z: 0.002,
      activity_label: 'resting',
      sleep_stage: 'awake',
      anomaly: 'low_spo2',
      event_label: 'spo2_warning',
    },
  },
  bradycardia_event: {
    profile: 'resting',
    anomaly: 'bradycardia',
    overrides: {
      battery: 82,
      heart_rate: 45,
      spo2: 97,
      blood_pressure_systolic: 96,
      blood_pressure_diastolic: 60,
      steps: 60,
      daily_active_minutes: 4,
      activity_duration_seconds: 900,
      motion_intensity: 0.03,
      sleep_duration_hours: 0.0,
      wrist_temperature: 33.1,
      acc_x: 0.01,
      acc_y: 0.02,
      acc_z: 9.82,
      gyro_x: 0.003,
      gyro_y: 0.003,
      gyro_z: 0.001,
      activity_label: 'resting',
      sleep_stage: 'awake',
      anomaly: 'bradycardia',
      event_label: 'heart_rate_warning',
    },
  },
  post_fall_stillness: {
    profile: 'resting',
    anomaly: 'none',
    overrides: {
      battery: 76,
      heart_rate: 104,
      spo2: 95,
      blood_pressure_systolic: 134,
      blood_pressure_diastolic: 86,
      steps: 5120,
      daily_active_minutes: 59,
      activity_duration_seconds: 260,
      motion_intensity: 0.01,
      sleep_duration_hours: 0.0,
      wrist_temperature: 34.4,
      acc_x: 0.00,
      acc_y: -0.01,
      acc_z: 9.78,
      gyro_x: 0.001,
      gyro_y: 0.000,
      gyro_z: 0.001,
      activity_label: 'post_fall_stillness',
      sleep_stage: 'awake',
      anomaly: 'fall_recovery',
      event_label: 'post_fall_monitoring',
    },
  },
};

const vitalsChart = new Chart(document.getElementById('simulator-vitals-chart'), {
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

const motionChart = new Chart(document.getElementById('simulator-motion-chart'), {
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

function updateManualValueLabels() {
  sliderConfigs.forEach((config) => {
    config.valueEl.textContent = config.formatter(config.parser(config.inputEl.value));
  });
}

function getManualOverrides() {
  const overrides = {};
  sliderConfigs.forEach((config) => {
    overrides[config.field] = config.parser(config.inputEl.value);
  });
  selectConfigs.forEach((config) => {
    overrides[config.field] = config.el.value;
  });
  return overrides;
}

function getCurrentWorkspacePayload() {
  return {
    profile: profileSelectEl.value,
    anomaly: anomalySelectEl.value,
    overrides: getManualOverrides(),
    active_preset_key: activePresetKey,
  };
}

async function saveWorkspaceState() {
  await fetch('/api/simulator/workspace', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(getCurrentWorkspacePayload()),
  });
}

function scheduleWorkspaceSave() {
  if (isHydratingWorkspace) {
    return;
  }
  if (workspaceSaveTimer) {
    clearTimeout(workspaceSaveTimer);
  }
  workspaceSaveTimer = setTimeout(() => {
    saveWorkspaceState();
  }, 250);
}

function renderFlow(steps) {
  flowStepsEl.innerHTML = steps.map((step, index) => `
    <div class="flow-step">${index + 1}. ${step}</div>
  `).join('');
}

function renderHighlights(highlights) {
  previewHighlightsEl.innerHTML = highlights.map((item) => `
    <div class="highlight-item">
      <span class="label">${item.label}</span>
      <strong>${item.value}</strong>
    </div>
  `).join('');
}

function renderInjectHistory(history) {
  injectHistoryBodyEl.innerHTML = history.slice(-12).reverse().map((item) => `
    <tr>
      <td>${formatTime(item.timestamp)}</td>
      <td>${item.activity_label}</td>
      <td>${item.heart_rate}</td>
      <td>${item.spo2}</td>
      <td>${item.anomaly}</td>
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

function setAutoStatus(isRunning) {
  autoStatusEl.textContent = isRunning ? 'running' : 'stopped';
}

function renderSimulatorStatus(status) {
  if (!status) {
    return;
  }
  selectedProfileEl.textContent = status.profile;
  selectedAnomalyEl.textContent = status.anomaly;
  generatedCountEl.textContent = status.generated_count;
  simulatorModeLabelEl.textContent = `${status.profile} / ${status.anomaly}`;
}

function setPresetActive(presetKey) {
  activePresetKey = presetKey;
  builtInPresetButtons.forEach((button) => {
    button.classList.toggle('is-active', button.dataset.preset === presetKey);
  });
  renderCustomPresets(customPresets);
}

function clearPresetSelection() {
  if (!activePresetKey) {
    return;
  }
  setPresetActive(null);
}

function getPresetDefinition(presetKey) {
  if (!presetKey) {
    return null;
  }
  if (presetKey.startsWith('custom:')) {
    return customPresets[presetKey.replace(/^custom:/, '')] || null;
  }
  return BUILT_IN_PRESETS[presetKey] || null;
}

function renderCustomPresets(presets) {
  const entries = Object.entries(presets || {});
  if (!entries.length) {
    customPresetListEl.innerHTML = '<p class="hint-text">No custom preset saved yet.</p>';
    return;
  }
  customPresetListEl.innerHTML = entries.map(([name, preset]) => {
    const presetKey = `custom:${name}`;
    const activeClass = activePresetKey === presetKey ? ' is-active' : '';
    return `
      <article class="custom-preset-item${activeClass}">
        <div>
          <strong>${name}</strong>
          <p>${preset.profile} / ${preset.anomaly}</p>
        </div>
        <div class="custom-preset-actions">
          <button type="button" class="secondary-button" data-custom-action="load" data-custom-name="${name}">Load</button>
          <button type="button" class="secondary-button" data-custom-action="delete" data-custom-name="${name}">Delete</button>
        </div>
      </article>
    `;
  }).join('');

  Array.from(customPresetListEl.querySelectorAll('button[data-custom-action]')).forEach((button) => {
    button.addEventListener('click', async () => {
      const presetName = button.dataset.customName;
      if (button.dataset.customAction === 'load') {
        await applyScenarioPreset(`custom:${presetName}`);
      } else if (button.dataset.customAction === 'delete') {
        await deleteCustomPreset(presetName);
      }
    });
  });
}

function applyPacketToManualControls(packet) {
  if (!packet) {
    return;
  }
  sliderConfigs.forEach((config) => {
    if (packet[config.field] !== undefined && packet[config.field] !== null) {
      config.inputEl.value = packet[config.field];
    }
  });
  selectConfigs.forEach((config) => {
    const value = packet[config.field];
    config.el.value = value !== undefined && value !== null ? String(value) : config.fallback;
  });
  updateManualValueLabels();
}

async function fetchPreviewPacket(overrides = null) {
  const response = await fetch('/api/simulator/preview-manual', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      profile: profileSelectEl.value,
      anomaly: anomalySelectEl.value,
      count: 1,
      overrides: overrides || getManualOverrides(),
    }),
  });
  return response.json();
}

async function refreshPreview() {
  const requestId = ++previewRequestId;
  const data = await fetchPreviewPacket();
  if (requestId !== previewRequestId) {
    return;
  }
  previewPacketEl.textContent = JSON.stringify(data.packet, null, 2);
  renderFlow(data.flow || []);
  renderHighlights(data.highlights || []);
  scheduleWorkspaceSave();
}

async function applySelection() {
  const response = await fetch('/api/simulator/control/configure', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      profile: profileSelectEl.value,
      anomaly: anomalySelectEl.value,
    }),
  });
  const data = await response.json();
  renderSimulatorStatus(data.simulator);
  applyPacketToManualControls(data.preview);
  clearPresetSelection();
  await refreshPreview();
}

async function injectPackets(count) {
  const response = await fetch('/api/simulator/inject', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      profile: profileSelectEl.value,
      anomaly: anomalySelectEl.value,
      count,
      overrides: getManualOverrides(),
      scenario_jitter: Boolean(activePresetKey),
    }),
  });
  const data = await response.json();
  renderSimulatorStatus(data.simulator);
  previewPacketEl.textContent = JSON.stringify(data.latest_packet, null, 2);
  latestSemanticStateEl.textContent = JSON.stringify(data.latest_result.semantic_state, null, 2);
  scheduleWorkspaceSave();
  await refreshDashboardData();
}

async function refreshDashboardData() {
  const response = await fetch('/api/dashboard');
  const data = await response.json();
  renderInjectHistory(data.history || []);
  updateCharts(data.history || []);
  if (data.semantic_latest) {
    latestSemanticStateEl.textContent = JSON.stringify(data.semantic_latest, null, 2);
  }
}

async function loadState() {
  const response = await fetch('/api/simulator/control/state');
  const data = await response.json();
  renderSimulatorStatus(data.simulator);
  profileSelectEl.value = data.simulator.profile;
  anomalySelectEl.value = data.simulator.anomaly;
  if (data.workspace) {
    applyWorkspaceState(data.workspace);
  }
  return data.workspace || null;
}

async function resetManualControls() {
  const data = await fetchPreviewPacket({});
  isHydratingWorkspace = true;
  applyPacketToManualControls(data.packet);
  isHydratingWorkspace = false;
  previewPacketEl.textContent = JSON.stringify(data.packet, null, 2);
  renderFlow(data.flow || []);
  renderHighlights(data.highlights || []);
  clearPresetSelection();
  scheduleWorkspaceSave();
}

function startAutoInject() {
  stopAutoInject();
  const intervalMs = Math.max(200, Number(intervalInputEl.value || 1000));
  setAutoStatus(true);
  autoTimer = setInterval(() => {
    injectPackets(1);
  }, intervalMs);
}

function stopAutoInject() {
  if (autoTimer) {
    clearInterval(autoTimer);
    autoTimer = null;
  }
  setAutoStatus(false);
}

async function resetSimulator() {
  stopAutoInject();
  const response = await fetch('/api/simulator/control/reset', {
    method: 'POST',
  });
  const data = await response.json();
  renderSimulatorStatus(data.simulator);
  profileSelectEl.value = data.simulator.profile;
  anomalySelectEl.value = data.simulator.anomaly;
  await resetManualControls();
}

async function applyScenarioPreset(presetKey) {
  const preset = getPresetDefinition(presetKey);
  if (!preset) {
    return;
  }
  profileSelectEl.value = preset.profile;
  anomalySelectEl.value = preset.anomaly;

  const response = await fetch('/api/simulator/control/configure', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      profile: preset.profile,
      anomaly: preset.anomaly,
    }),
  });
  const data = await response.json();
  renderSimulatorStatus(data.simulator);

  isHydratingWorkspace = true;
  applyPacketToManualControls({
    ...data.preview,
    ...preset.overrides,
  });
  isHydratingWorkspace = false;
  setPresetActive(presetKey);
  await refreshPreview();
}

async function injectSelectedPreset(count) {
  if (!activePresetKey) {
    return;
  }
  await applyScenarioPreset(activePresetKey);
  await injectPackets(count);
}

async function autoRunSelectedPreset() {
  if (!activePresetKey) {
    return;
  }
  await applyScenarioPreset(activePresetKey);
  startAutoInject();
}

async function loadCustomPresets() {
  const response = await fetch('/api/simulator/presets');
  const data = await response.json();
  customPresets = data.custom_presets || {};
  renderCustomPresets(customPresets);
}

async function saveCurrentAsCustomPreset() {
  const name = customPresetNameInputEl.value.trim();
  if (!name) {
    return;
  }
  const response = await fetch('/api/simulator/presets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name,
      profile: profileSelectEl.value,
      anomaly: anomalySelectEl.value,
      overrides: getManualOverrides(),
    }),
  });
  const data = await response.json();
  customPresets = data.custom_presets || {};
  customPresetNameInputEl.value = '';
  setPresetActive(`custom:${data.name}`);
  renderCustomPresets(customPresets);
  scheduleWorkspaceSave();
}

async function deleteCustomPreset(name) {
  const response = await fetch(`/api/simulator/presets/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  });
  const data = await response.json();
  customPresets = data.custom_presets || {};
  if (activePresetKey === `custom:${name}`) {
    setPresetActive(null);
    scheduleWorkspaceSave();
  } else {
    renderCustomPresets(customPresets);
  }
}

async function resetDemoWorkspace() {
  stopAutoInject();
  const response = await fetch('/api/demo/reset', {
    method: 'POST',
  });
  const data = await response.json();
  renderSimulatorStatus(data.simulator);
  applyWorkspaceState(data.workspace);
  await loadCustomPresets();
  await refreshDashboardData();
}

function applyWorkspaceState(workspace) {
  if (!workspace) {
    return;
  }
  isHydratingWorkspace = true;
  profileSelectEl.value = workspace.profile || 'resting';
  anomalySelectEl.value = workspace.anomaly || 'none';
  if (workspace.overrides) {
    applyPacketToManualControls(workspace.overrides);
  }
  setPresetActive(workspace.active_preset_key || null);
  isHydratingWorkspace = false;
}

applyButtonEl.addEventListener('click', applySelection);
injectOnceButtonEl.addEventListener('click', () => injectPackets(1));
injectTenButtonEl.addEventListener('click', () => injectPackets(10));
startAutoButtonEl.addEventListener('click', startAutoInject);
stopAutoButtonEl.addEventListener('click', stopAutoInject);
resetManualButtonEl.addEventListener('click', resetManualControls);
resetButtonEl.addEventListener('click', resetSimulator);
demoResetButtonEl.addEventListener('click', resetDemoWorkspace);
saveCustomPresetButtonEl.addEventListener('click', saveCurrentAsCustomPreset);
presetInjectOnceButtonEl.addEventListener('click', () => injectSelectedPreset(1));
presetInjectTenButtonEl.addEventListener('click', () => injectSelectedPreset(10));
presetAutoButtonEl.addEventListener('click', autoRunSelectedPreset);
profileSelectEl.addEventListener('change', () => {
  clearPresetSelection();
  resetManualControls();
});
anomalySelectEl.addEventListener('change', () => {
  clearPresetSelection();
  resetManualControls();
});

sliderConfigs.forEach((config) => {
  config.inputEl.addEventListener('input', () => {
    clearPresetSelection();
    updateManualValueLabels();
    refreshPreview();
  });
});

selectConfigs.forEach((config) => {
  config.el.addEventListener('change', () => {
    clearPresetSelection();
    refreshPreview();
  });
});

builtInPresetButtons.forEach((button) => {
  button.addEventListener('click', async () => {
    await applyScenarioPreset(button.dataset.preset);
  });
});

setAutoStatus(false);
Promise.all([loadCustomPresets(), loadState()]).then(async ([, workspace]) => {
  if (!workspace || !workspace.overrides || !Object.keys(workspace.overrides).length) {
    await resetManualControls();
  } else {
    await refreshPreview();
  }
  await refreshDashboardData();
});

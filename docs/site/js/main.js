/**
 * LEPacy 4-Panel Event Display Console Controller
 *
 * Manages HiDPI canvas rendering for OPAL, DELPHI, ALEPH, and L3,
 * late-1980s console toggles (LEP1/LEP2 period switch, event playback,
 * track/calo/muon layers, CRT scanlines, subdetector labels, maximize),
 * live R-Phi coordinate/cluster/track hover probe, and public API (window.LEPacy).
 */

import { OPAL_META, renderOpal } from './displays/opal.js';
import { DELPHI_META, renderDelphi } from './displays/delphi.js';
import { ALEPH_META, renderAleph } from './displays/aleph.js';
import { L3_META, renderL3 } from './displays/l3.js';
import { findNearestObject } from './displays/common.js';

const PANELS = {
  opal: { meta: OPAL_META, render: renderOpal, canvasId: 'canvas-opal', geom: null, event: null },
  delphi: { meta: DELPHI_META, render: renderDelphi, canvasId: 'canvas-delphi', geom: null, event: null },
  aleph: { meta: ALEPH_META, render: renderAleph, canvasId: 'canvas-aleph', geom: null, event: null },
  l3: { meta: L3_META, render: renderL3, canvasId: 'canvas-l3', geom: null, event: null },
};

const state = {
  crt: true,
  showLabels: false,
  showTracks: true,
  showCalo: true,
  showMuons: true,
  maximized: null,
  period: 'lep1',
  eventIndex: 0,
  emptyMode: false,
  indexData: null,
  packCache: new Map(), // key: `${detector}_${period}` -> loaded JSON pack
};

function renderPanel(id) {
  const panel = PANELS[id];
  if (!panel) return;
  const canvas = document.getElementById(panel.canvasId);
  if (!canvas) return;

  const rect = canvas.getBoundingClientRect();
  if (rect.width < 10 || rect.height < 10) return;

  const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
  const pixelW = Math.round(rect.width * dpr);
  const pixelH = Math.round(rect.height * dpr);

  if (canvas.width !== pixelW || canvas.height !== pixelH) {
    canvas.width = pixelW;
    canvas.height = pixelH;
  }

  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  panel.geom = panel.render(
    ctx,
    rect.width,
    rect.height,
    {
      showLabels: state.showLabels,
      showTracks: state.showTracks,
      showCalo: state.showCalo,
      showMuons: state.showMuons,
    },
    panel.event
  );
}

function renderAll() {
  for (const id of Object.keys(PANELS)) {
    renderPanel(id);
  }
}

function updateStatusChrome() {
  const loadedEntries = Object.entries(PANELS).filter(([, p]) => p.event !== null);
  const loadedCount = loadedEntries.length;

  const el = document.getElementById('event-buffer-status');
  if (el) {
    el.textContent = loadedCount === 0 ? '0 LOADED' : `${loadedCount}/4 ACTIVE`;
  }

  for (const [id, panel] of Object.entries(PANELS)) {
    const win = document.querySelector(`.display-window[data-detector="${id}"]`);
    const st = win?.querySelector('.win-state');
    const canvas = document.getElementById(panel.canvasId);
    const bStr = `B=${panel.meta.bfieldT.toFixed(panel.meta.bfieldT === 0.435 ? 3 : 2)}T`;
    if (panel.event) {
      if (st) st.textContent = `${panel.event.period.toUpperCase()} ${panel.event.year} · ${bStr}`;
      if (canvas) {
        canvas.setAttribute(
          'aria-label',
          `${panel.meta.name} detector R-phi cross-section, ${panel.event.period.toUpperCase()} event ${panel.event.event}: ${panel.event.process}`
        );
      }
    } else {
      if (st) st.textContent = `IDLE · ${bStr}`;
      if (canvas) {
        canvas.setAttribute('aria-label', `${panel.meta.name} detector R-phi cross-section, no event loaded`);
      }
    }
  }

  const notice = document.getElementById('console-notice');
  if (notice) {
    if (loadedCount === 0) {
      notice.textContent = 'GEOMETRY STANDBY — EMPTY DETECTOR CROSS-SECTIONS';
    } else {
      const sample = loadedEntries[0][1].event;
      const idxStr = String(sample.event).padStart(2, '0');
      notice.textContent = `${sample.period.toUpperCase()} ${sample.ecmGeV} GeV :: EV #${idxStr} ${sample.process}`;
    }
  }

  const btnClear = document.getElementById('btn-clear');
  if (btnClear) {
    btnClear.classList.toggle('active', state.emptyMode);
  }
}

function lookupSubdetector(meta, rCm) {
  for (const sub of meta.subdetectors) {
    if (rCm >= sub.rMin && rCm <= sub.rMax) {
      return `${sub.code} — ${sub.name} (R=${sub.rMin}–${sub.rMax} cm)`;
    }
  }
  return 'Outside instrumented barrel envelope';
}

function attachProbeHandlers() {
  const probeText = document.getElementById('probe-text');
  const defaultMsg =
    'Move pointer over any detector to inspect R-Φ coordinates, tracks & DBSCAN clusters · Double-click panel to maximize · ←/→ step events';

  if (probeText) probeText.textContent = defaultMsg;

  for (const [id, panel] of Object.entries(PANELS)) {
    const canvas = document.getElementById(panel.canvasId);
    if (!canvas) continue;

    canvas.addEventListener('mousemove', (ev) => {
      if (!panel.geom || !probeText) return;
      const rect = canvas.getBoundingClientRect();
      const px = ev.clientX - rect.left;
      const py = ev.clientY - rect.top;
      const dxCm = (px - panel.geom.cx) * panel.geom.cmPerPx;
      const dyCm = -(py - panel.geom.cy) * panel.geom.cmPerPx; // +Y upward
      const rCm = Math.hypot(dxCm, dyCm);
      const phiRad = Math.atan2(dyCm, dxCm);
      let phiDeg = (phiRad * 180) / Math.PI;
      if (phiDeg < 0) phiDeg += 360;

      const sub = lookupSubdetector(panel.meta, rCm);
      const obj = findNearestObject(panel.event, rCm, phiRad);
      const suffix = obj ? `${obj}  |  ${sub}` : sub;
      probeText.textContent =
        `${panel.meta.name} [${panel.meta.display}]  R=${rCm.toFixed(1)} cm  Φ=${phiDeg.toFixed(1)}°  ::  ${suffix}`;
    });

    canvas.addEventListener('mouseleave', () => {
      if (probeText) probeText.textContent = defaultMsg;
    });

    canvas.addEventListener('dblclick', () => {
      setMaximized(state.maximized === id ? null : id);
    });
  }
}

function setMaximized(detectorId) {
  const grid = document.getElementById('quad-grid');
  const btnQuad = document.getElementById('btn-quad');
  const prefix = document.querySelector('.control-prefix');
  state.maximized = detectorId;

  document.querySelectorAll('.display-window').forEach((win) => {
    const isTarget = win.dataset.detector === detectorId;
    win.classList.toggle('is-maximized', isTarget);
    const btn = win.querySelector('[data-action="maximize"]');
    if (btn) {
      const label = isTarget
        ? 'Return to 4-panel quad view'
        : `Expand ${win.dataset.detector.toUpperCase()} display`;
      btn.textContent = isTarget ? '[QUAD]' : '[MAX]';
      btn.title = label;
      btn.setAttribute('aria-label', label);
    }
  });

  if (prefix) {
    prefix.textContent = detectorId
      ? `DISPLAY::${detectorId.toUpperCase()}_RPHI`
      : 'DISPLAY::QUAD_RPHI';
  }
  if (grid) grid.classList.toggle('has-maximized', Boolean(detectorId));
  if (btnQuad) btnQuad.hidden = !detectorId;

  requestAnimationFrame(renderAll);
}

async function fetchPack(entry) {
  const key = `${entry.detector}_${entry.period}`;
  if (state.packCache.has(key)) return state.packCache.get(key);
  const resp = await fetch(`data/${entry.file}`);
  if (!resp.ok) throw new Error(`HTTP ${resp.status} loading data/${entry.file}`);
  const data = await resp.json();
  state.packCache.set(key, data);
  return data;
}

function populateEventDropdown(processes) {
  const sel = document.getElementById('event-select');
  if (!sel) return;
  sel.innerHTML = '';
  processes.forEach((proc, idx) => {
    const opt = document.createElement('option');
    opt.value = String(idx);
    opt.textContent = `#${String(idx + 1).padStart(2, '0')} ${proc}`;
    sel.appendChild(opt);
  });
  sel.value = String(Math.min(state.eventIndex, Math.max(0, processes.length - 1)));
}

async function loadPeriodAndEvent(period, eventIndex = 0) {
  if (!state.indexData) return;
  state.period = period;
  state.emptyMode = false;

  document.querySelectorAll('[data-period]').forEach((btn) => {
    const active = btn.dataset.period === period;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', String(active));
  });

  const periodPacks = state.indexData.packs.filter((p) => p.period === period);
  if (periodPacks.length === 0) return;

  const refProcesses = periodPacks[0].processes || [];
  const nEvents = refProcesses.length;
  state.eventIndex = nEvents > 0 ? ((eventIndex % nEvents) + nEvents) % nEvents : 0;
  populateEventDropdown(refProcesses);

  const loadedPacks = await Promise.all(
    periodPacks.map(async (entry) => {
      try {
        return [entry.detector, await fetchPack(entry)];
      } catch (err) {
        console.warn(`LEPacy: failed loading ${entry.file}:`, err);
        return [entry.detector, null];
      }
    })
  );

  for (const id of Object.keys(PANELS)) {
    PANELS[id].event = null;
  }
  for (const [det, pack] of loadedPacks) {
    if (pack && PANELS[det] && pack.events[state.eventIndex]) {
      PANELS[det].event = pack.events[state.eventIndex];
    }
  }

  updateStatusChrome();
  renderAll();
}

function applyEventIndex(nextIdx) {
  if (!state.indexData) return;
  const periodPacks = state.indexData.packs.filter((p) => p.period === state.period);
  if (periodPacks.length === 0) return;
  const nEvents = periodPacks[0].nEvents || 1;
  state.eventIndex = ((nextIdx % nEvents) + nEvents) % nEvents;
  state.emptyMode = false;

  const sel = document.getElementById('event-select');
  if (sel) sel.value = String(state.eventIndex);

  for (const id of Object.keys(PANELS)) {
    const pack = state.packCache.get(`${id}_${state.period}`);
    PANELS[id].event = pack?.events?.[state.eventIndex] ?? null;
  }

  updateStatusChrome();
  renderAll();
}

function bindToggle(btnId, stateKey, onChange = null) {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  btn.addEventListener('click', () => {
    state[stateKey] = !state[stateKey];
    btn.classList.toggle('active', state[stateKey]);
    btn.setAttribute('aria-pressed', String(state[stateKey]));
    if (onChange) onChange(state[stateKey]);
    renderAll();
  });
}

function initControls() {
  bindToggle('btn-crt', 'crt', (on) => document.body.classList.toggle('crt-enabled', on));
  bindToggle('btn-labels', 'showLabels');
  bindToggle('btn-tracks', 'showTracks');
  bindToggle('btn-calo', 'showCalo');
  bindToggle('btn-muons', 'showMuons');

  document.querySelectorAll('[data-period]').forEach((btn) => {
    btn.addEventListener('click', () => {
      loadPeriodAndEvent(btn.dataset.period, 0);
    });
  });

  const sel = document.getElementById('event-select');
  if (sel) {
    sel.addEventListener('change', () => {
      if (sel.value !== '') applyEventIndex(Number(sel.value));
    });
  }

  const btnPrev = document.getElementById('btn-prev');
  if (btnPrev) btnPrev.addEventListener('click', () => applyEventIndex(state.eventIndex - 1));

  const btnNext = document.getElementById('btn-next');
  if (btnNext) btnNext.addEventListener('click', () => applyEventIndex(state.eventIndex + 1));

  const btnClear = document.getElementById('btn-clear');
  if (btnClear) {
    btnClear.addEventListener('click', () => {
      if (state.emptyMode) {
        applyEventIndex(state.eventIndex);
      } else {
        state.emptyMode = true;
        window.LEPacy.clearEvents();
      }
    });
  }

  const btnQuad = document.getElementById('btn-quad');
  if (btnQuad) btnQuad.addEventListener('click', () => setMaximized(null));

  document.querySelectorAll('[data-action="maximize"]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const win = btn.closest('.display-window');
      if (!win) return;
      const det = win.dataset.detector;
      setMaximized(state.maximized === det ? null : det);
    });
  });

  window.addEventListener('keydown', (ev) => {
    if (ev.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(ev.target.tagName)) return;
    if (ev.key === 'Escape' && state.maximized) {
      setMaximized(null);
    } else if (ev.key === 'ArrowRight') {
      applyEventIndex(state.eventIndex + 1);
    } else if (ev.key === 'ArrowLeft') {
      applyEventIndex(state.eventIndex - 1);
    }
  });
}

// Public API for programmatic event loading & inspection
window.LEPacy = {
  loadEvent(detectorId, eventData) {
    const key = String(detectorId).toLowerCase();
    if (!PANELS[key]) {
      throw new Error(`Unknown LEP detector "${detectorId}". Expected one of: opal, delphi, aleph, l3.`);
    }
    PANELS[key].event = eventData;
    updateStatusChrome();
    renderPanel(key);
  },
  clearEvents() {
    for (const key of Object.keys(PANELS)) {
      PANELS[key].event = null;
    }
    updateStatusChrome();
    renderAll();
  },
  setPeriod(period, eventIndex = 0) {
    return loadPeriodAndEvent(period, eventIndex);
  },
  setEventIndex(idx) {
    applyEventIndex(idx);
  },
  detectors: Object.keys(PANELS),
};

async function loadArchiveIndex() {
  try {
    const resp = await fetch('data/index.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.indexData = await resp.json();
    await loadPeriodAndEvent('lep1', 0);
  } catch (err) {
    console.info('LEPacy: running in geometry-only standby (no data/index.json loaded):', err);
    updateStatusChrome();
    renderAll();
  }
}

function init() {
  initControls();
  attachProbeHandlers();
  updateStatusChrome();

  const ro = new ResizeObserver(() => renderAll());
  document.querySelectorAll('.viewport-well').forEach((el) => ro.observe(el));

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => renderAll());
  }
  renderAll();
  loadArchiveIndex();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

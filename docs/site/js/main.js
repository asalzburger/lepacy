/**
 * LEPacy 4-Panel Event Display Console Controller
 *
 * Manages HiDPI canvas rendering for OPAL, DELPHI, ALEPH, and L3,
 * late-1980s console toggles (CRT scanlines, subdetector labels, maximize),
 * live R-Phi coordinate/subdetector hover probe, and a clean public API
 * (window.LEPacy) ready to load future Geant4 / EDM4hep simulated events.
 */

import { OPAL_META, renderOpal } from './displays/opal.js';
import { DELPHI_META, renderDelphi } from './displays/delphi.js';
import { ALEPH_META, renderAleph } from './displays/aleph.js';
import { L3_META, renderL3 } from './displays/l3.js';

const PANELS = {
  opal: { meta: OPAL_META, render: renderOpal, canvasId: 'canvas-opal', geom: null, event: null },
  delphi: { meta: DELPHI_META, render: renderDelphi, canvasId: 'canvas-delphi', geom: null, event: null },
  aleph: { meta: ALEPH_META, render: renderAleph, canvasId: 'canvas-aleph', geom: null, event: null },
  l3: { meta: L3_META, render: renderL3, canvasId: 'canvas-l3', geom: null, event: null },
};

const state = {
  crt: true,
  showLabels: false,
  maximized: null,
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
    { showLabels: state.showLabels },
    panel.event
  );
}

function renderAll() {
  for (const id of Object.keys(PANELS)) {
    renderPanel(id);
  }
}

function updateEventCounter() {
  const loadedCount = Object.values(PANELS).filter((p) => p.event !== null).length;
  const el = document.getElementById('event-buffer-status');
  if (el) {
    el.textContent = loadedCount === 0 ? '0 LOADED' : `${loadedCount} ACTIVE`;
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
    'Move pointer over any detector cross-section to inspect R-Φ coordinates and subdetectors · Double-click any panel to maximize';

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
      let phiDeg = (Math.atan2(dyCm, dxCm) * 180) / Math.PI;
      if (phiDeg < 0) phiDeg += 360;

      const sub = lookupSubdetector(panel.meta, rCm);
      probeText.textContent =
        `${panel.meta.name} [${panel.meta.display}]  X=${dxCm.toFixed(1)} cm  Y=${dyCm.toFixed(1)} cm  R=${rCm.toFixed(1)} cm  Φ=${phiDeg.toFixed(1)}°  ::  ${sub}`;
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

function initControls() {
  const btnCrt = document.getElementById('btn-crt');
  const btnLabels = document.getElementById('btn-labels');
  const btnQuad = document.getElementById('btn-quad');

  if (btnCrt) {
    btnCrt.addEventListener('click', () => {
      state.crt = !state.crt;
      document.body.classList.toggle('crt-enabled', state.crt);
      btnCrt.classList.toggle('active', state.crt);
      btnCrt.setAttribute('aria-pressed', String(state.crt));
      btnCrt.textContent = state.crt ? 'CRT: ON' : 'CRT: OFF';
    });
  }

  if (btnLabels) {
    btnLabels.addEventListener('click', () => {
      state.showLabels = !state.showLabels;
      btnLabels.classList.toggle('active', state.showLabels);
      btnLabels.setAttribute('aria-pressed', String(state.showLabels));
      btnLabels.textContent = state.showLabels ? 'SUBDETECTOR LABELS: ON' : 'SUBDETECTOR LABELS: OFF';
      renderAll();
    });
  }

  if (btnQuad) {
    btnQuad.addEventListener('click', () => setMaximized(null));
  }

  document.querySelectorAll('[data-action="maximize"]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const win = btn.closest('.display-window');
      if (!win) return;
      const det = win.dataset.detector;
      setMaximized(state.maximized === det ? null : det);
    });
  });

  window.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && state.maximized) {
      setMaximized(null);
    }
  });
}

// Public API for future Geant4 / EDM4hep event JSON integration
window.LEPacy = {
  loadEvent(detectorId, eventData) {
    const key = String(detectorId).toLowerCase();
    if (!PANELS[key]) {
      throw new Error(`Unknown LEP detector "${detectorId}". Expected one of: opal, delphi, aleph, l3.`);
    }
    PANELS[key].event = eventData;
    updateEventCounter();
    renderPanel(key);
  },
  clearEvents() {
    for (const key of Object.keys(PANELS)) {
      PANELS[key].event = null;
    }
    updateEventCounter();
    renderAll();
  },
  detectors: Object.keys(PANELS),
};

function init() {
  initControls();
  attachProbeHandlers();
  updateEventCounter();

  const ro = new ResizeObserver(() => renderAll());
  document.querySelectorAll('.viewport-well').forEach((el) => ro.observe(el));

  // Re-render once web fonts finish loading so crisp monospace metrics apply immediately
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => renderAll());
  }
  renderAll();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

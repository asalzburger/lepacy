/**
 * ALEPH — DALI_F1 R-Phi Event Display Renderer (Hans Drevermann's Iconic DALI Style)
 *
 * Authentic reproduction of the classic ALEPH DALI display:
 *   - Unmistakable DALI royal/cobalt blue background (#30479a)
 *   - Crisp white top header ("ALEPH", "DALI_F1", standby time, "Run=------") & full-width rule
 *   - 12-sector vermilion-red HCAL iron yoke dodecagon
 *   - 12-sector deep teal ECAL dodecagon
 *   - Jet-black TPC interior with signature white 6-inner + 12-outer pad-sector outlines
 *   - Magenta-purple ITC ring + concentric white/cyan VDET & beam pipe
 *
 * Currently renders empty detector geometry (0 events); ready for future
 * Geant4 / EDM4hep event overlays via renderEvent().
 */

import {
  aggregatePhiTowers,
  drawRadialTower,
  drawTrackPolyline,
  makePiecewiseRadialMap,
  projectXY,
  scaleTowerHeight,
} from './common.js';

export const ALEPH_META = {
  id: 'aleph',
  name: 'ALEPH',
  display: 'DALI_F1',
  bfieldT: 1.50,
  outerRadiusCm: 470,
  subdetectors: [
    { code: 'VDET', name: 'Silicon Vertex Detector', rMin: 0, rMax: 13 },
    { code: 'ITC', name: 'Inner Tracking Chamber', rMin: 13, rMax: 29 },
    { code: 'TPC', name: 'Time Projection Chamber (6+12 sectors)', rMin: 29, rMax: 180 },
    { code: 'ECAL', name: 'Lead/Wire Electromagnetic Calorimeter (12 mod)', rMin: 180, rMax: 226 },
    { code: 'COIL', name: '1.5 T Superconducting Solenoid', rMin: 226, rMax: 292 },
    { code: 'HCAL', name: 'Hadron Calorimeter Iron Yoke (12 mod)', rMin: 292, rMax: 470 },
  ],
};

function traceRegularPolygon(ctx, r, sides, rotation = 0) {
  ctx.beginPath();
  for (let i = 0; i <= sides; i++) {
    const a = (i / sides) * Math.PI * 2 + rotation;
    const x = Math.cos(a) * r;
    const y = Math.sin(a) * r;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
}

export function getAlephGeometry(w, h) {
  const headerH = Math.max(24, Math.round(h * 0.068));
  const cx = w * 0.50;
  const cy = headerH + (h - headerH) * 0.505;
  const maxR = Math.min(w * 0.445, (h - headerH) * 0.465);
  return { headerH, cx, cy, maxR, cmPerPx: ALEPH_META.outerRadiusCm / maxR };
}

export function renderAleph(ctx, w, h, options = {}, eventData = null) {
  const { showLabels = false } = options;
  const geom = getAlephGeometry(w, h);
  const { headerH, cx, cy, maxR } = geom;

  // 1. Unmistakable DALI Royal/Cobalt Blue Background
  ctx.fillStyle = '#30479a';
  ctx.fillRect(0, 0, w, h);

  // 2. Classic DALI Header Strip & Full-Width White Hairline
  ctx.save();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.0;
  ctx.beginPath();
  ctx.moveTo(6, headerH + 0.5);
  ctx.lineTo(w - 6, headerH + 0.5);
  ctx.stroke();

  ctx.fillStyle = '#ffffff';
  const titleSize = Math.max(11, Math.min(16, w * 0.026));
  ctx.font = `700 ${titleSize}px "Georgia", "Times New Roman", serif`;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'bottom';
  ctx.fillText('ALEPH', 10, headerH - 2);

  const metaSize = Math.max(8, Math.min(11, w * 0.018));
  ctx.font = `600 ${metaSize}px "IBM Plex Mono", monospace`;
  ctx.fillText('DALI_F1', Math.max(68, w * 0.14), headerH - Math.max(9, headerH * 0.32));

  ctx.textAlign = 'center';
  const centerLabel = eventData
    ? `${eventData.process}  √s=${eventData.ecmGeV} GeV`
    : 'STANDBY  --:--';
  ctx.fillText(centerLabel, w * 0.56, headerH - 3);

  const runStr = eventData ? String(eventData.run ?? '------') : '------';
  const evtStr = eventData ? ` Evt=${eventData.event}` : '';
  ctx.textAlign = 'right';
  ctx.fillText(`Run=${runStr}${evtStr}`, w - 12, headerH - Math.max(10, headerH * 0.36));
  ctx.restore();

  // 3. ALEPH R-Phi Cross-Section (Flat-Shaded 1989 DALI Geometry)
  const rScale = maxR / ALEPH_META.outerRadiusCm;
  // Slightly tuned visual proportions to match the classic DALI R-phi projection
  const rHCALout = 468 * rScale;
  const rHCALin = 342 * rScale;
  const rCoilOut = 326 * rScale;
  const rECALout = 304 * rScale;
  const rECALin = 250 * rScale;
  const rTPCout = 236 * rScale;
  const rTPCmid = 132 * rScale;
  const rITCout = 72 * rScale;
  const rITCin = 44 * rScale;
  const rVDET2 = 30 * rScale;
  const rVDET1 = 18 * rScale;

  const rot12 = Math.PI / 12; // Flat top/bottom faces for 12-sided dodecagon

  ctx.save();
  ctx.translate(cx, cy);

  // A. HCAL — 12-Sector Vermilion-Red Dodecagonal Iron Yoke
  for (let i = 0; i < 12; i++) {
    const a0 = (i / 12) * Math.PI * 2 + rot12;
    const a1 = ((i + 1) / 12) * Math.PI * 2 + rot12;
    const gap = 0.012; // tiny crisp radial gap between modules

    ctx.beginPath();
    ctx.moveTo(Math.cos(a0 + gap) * rHCALin, Math.sin(a0 + gap) * rHCALin);
    ctx.lineTo(Math.cos(a0 + gap) * rHCALout, Math.sin(a0 + gap) * rHCALout);
    ctx.lineTo(Math.cos(a1 - gap) * rHCALout, Math.sin(a1 - gap) * rHCALout);
    ctx.lineTo(Math.cos(a1 - gap) * rHCALin, Math.sin(a1 - gap) * rHCALin);
    ctx.closePath();

    ctx.fillStyle = '#e53b24';
    ctx.fill();
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 1.25;
    ctx.stroke();
  }

  // B. Solenoid Coil Cryostat Ring
  ctx.fillStyle = '#203274';
  ctx.beginPath();
  ctx.arc(0, 0, rCoilOut, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.1;
  ctx.stroke();

  // C. ECAL — 12-Sector Deep Teal Electromagnetic Calorimeter
  for (let i = 0; i < 12; i++) {
    const a0 = (i / 12) * Math.PI * 2;
    const a1 = ((i + 1) / 12) * Math.PI * 2;

    ctx.beginPath();
    ctx.moveTo(Math.cos(a0) * rECALin, Math.sin(a0) * rECALin);
    ctx.lineTo(Math.cos(a0) * rECALout, Math.sin(a0) * rECALout);
    ctx.lineTo(Math.cos(a1) * rECALout, Math.sin(a1) * rECALout);
    ctx.lineTo(Math.cos(a1) * rECALin, Math.sin(a1) * rECALin);
    ctx.closePath();

    ctx.fillStyle = '#0d5962';
    ctx.fill();
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 1.1;
    ctx.stroke();
  }

  // Inner ECAL structural circle
  ctx.fillStyle = '#18254c';
  ctx.beginPath();
  ctx.arc(0, 0, rECALin, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.1;
  ctx.stroke();

  // D. TPC — Pure Jet-Black Interior + Signature 6-Inner / 12-Outer White Sector Grid
  ctx.fillStyle = '#05070c';
  ctx.beginPath();
  ctx.arc(0, 0, rTPCout, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.3;
  ctx.stroke();

  // Outer ring of 12 keystone TPC sectors (authentic DALI white polygonal pad boundaries!)
  ctx.strokeStyle = '#e8eef8';
  ctx.lineWidth = 1.1;
  const tpcOuterR = rTPCout * 0.965;
  const tpcMidR = rTPCmid;
  const tpcInnerR = rITCout * 1.07;

  // Outer 12-gon boundary & radial divisions
  traceRegularPolygon(ctx, tpcOuterR, 12, rot12);
  ctx.stroke();

  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2 + rot12;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * tpcMidR, Math.sin(a) * tpcMidR);
    ctx.lineTo(Math.cos(a) * tpcOuterR, Math.sin(a) * tpcOuterR);
    ctx.stroke();
  }

  // Mid polygon ring separating 6 inner sectors from 12 outer sectors
  traceRegularPolygon(ctx, tpcMidR, 12, rot12);
  ctx.stroke();

  // Inner ring of 6 TPC sectors (aligned with alternating outer boundaries!)
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2 + rot12;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * tpcInnerR, Math.sin(a) * tpcInnerR);
    ctx.lineTo(Math.cos(a) * tpcMidR, Math.sin(a) * tpcMidR);
    ctx.stroke();
  }
  traceRegularPolygon(ctx, tpcInnerR, 6, rot12);
  ctx.stroke();

  // E. ITC — Magenta-Purple Inner Tracking Chamber Ring
  ctx.fillStyle = '#8f2676';
  ctx.beginPath();
  ctx.arc(0, 0, rITCout, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.1;
  ctx.stroke();

  // Inner dark cavity for VDET
  ctx.fillStyle = '#080b12';
  ctx.beginPath();
  ctx.arc(0, 0, rITCin, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.0;
  ctx.stroke();

  // F. VDET — Silicon Vertex Detector Double Layer + Beam Pipe
  ctx.strokeStyle = '#4ad8e8';
  ctx.lineWidth = 1.0;
  traceRegularPolygon(ctx, rVDET2, 12, 0);
  ctx.stroke();

  ctx.strokeStyle = '#f2df4b';
  ctx.lineWidth = 1.0;
  traceRegularPolygon(ctx, rVDET1, 9, 0);
  ctx.stroke();

  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 0.8;
  ctx.beginPath();
  ctx.arc(0, 0, Math.max(4, 7 * rScale), 0, Math.PI * 2);
  ctx.stroke();

  // Optional Engineering Labels
  if (showLabels) {
    ctx.font = `700 ${Math.max(8, w * 0.0155)}px "IBM Plex Mono", monospace`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#fff59d';
    ctx.fillText('HCAL', 0, -(rHCALin + rHCALout) * 0.5);
    ctx.fillStyle = '#9beeff';
    ctx.fillText('ECAL', 0, -(rECALin + rECALout) * 0.5);
    ctx.fillStyle = '#ffffff';
    ctx.fillText('TPC', 0, -(tpcMidR + tpcOuterR) * 0.5);
    ctx.fillStyle = '#ffaaee';
    ctx.fillText('ITC', 0, -rITCout * 0.80);
  }

  ctx.restore();

  // Subtle bottom-left/right status tags
  ctx.save();
  const footFont = Math.max(7.2, Math.min(9.5, w * 0.0155));
  ctx.font = `500 ${footFont}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = 'rgba(255, 255, 255, 0.85)';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'bottom';
  const s = eventData?.summary;
  const footLeft = s
    ? `TRK=${s.nTracks}  ECAL=${s.ecalSumEGeV.toFixed(1)} GeV (${s.nEcalClusters}cl)  HCAL=${s.hcalSumEGeV.toFixed(1)} GeV`
    : 'NO EVENT LOADED';
  ctx.fillText(footLeft, 10, h - 7);
  ctx.textAlign = 'right';
  ctx.fillText(eventData ? `ALEPH ${eventData.year} DALI` : 'LEPACY / ALEPH DALI', w - 10, h - 7);
  ctx.restore();

  // Geant4 / EDM4hep event overlay
  if (eventData) {
    renderAlephEventOverlay(
      ctx,
      {
        ...geom,
        rVDET2,
        rITCout,
        tpcOuterR,
        rECALin,
        rECALout,
        rHCALin,
        rHCALout,
      },
      eventData,
      options
    );
  }

  return geom;
}

function renderAlephEventOverlay(ctx, g, eventData, options = {}) {
  const { showTracks = true, showCalo = true, showMuons = true } = options;
  const { headerH, cx, cy, rVDET2, rITCout, tpcOuterR, rECALin, rECALout, rHCALin, rHCALout } = g;

  const mapR = makePiecewiseRadialMap([
    [0, 0],
    [13, rVDET2],
    [29, rITCout],
    [180, tpcOuterR],
    [185, rECALin],
    [226, rECALout],
    [292, rHCALin],
    [470, rHCALout],
  ]);

  ctx.save();
  ctx.beginPath();
  ctx.rect(0, headerH + 2, ctx.canvas.clientWidth, ctx.canvas.clientHeight - headerH - 2);
  ctx.clip();

  // 1. ECAL (yellow/gold bars in teal dodecagon) & HCAL (bright white/amber bars in red yoke)
  if (showCalo) {
    const eRef = eventData.ecmGeV > 140 ? 45.0 : 28.0;
    const ecalPhi = aggregatePhiTowers(eventData.ecalTowers, 72);
    for (const tw of ecalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rECALout - rECALin) * 1.15, eRef);
      drawRadialTower(ctx, cx, cy, rECALin, hPx, tw.phi, Math.PI / 76, '#ffe44d', '#fff8c4', 0.6);
    }

    const hcalPhi = aggregatePhiTowers(eventData.hcalTowers, 48);
    for (const tw of hcalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rHCALout - rHCALin) * 0.92, eRef * 0.9);
      drawRadialTower(ctx, cx, cy, rHCALin, hPx, tw.phi, Math.PI / 52, '#ffae2b', '#ffffff', 0.7);
    }
  }

  // 2. Charged-particle TPC helices (iconic DALI bright yellow, cyan, lime, orange tracks)
  if (showTracks) {
    const palette = ['#ffe63b', '#4ff0ff', '#6dff6d', '#ff9b38', '#ff6ef7'];
    for (const trk of eventData.tracks || []) {
      const col = trk.isMuon ? '#55ffff' : palette[trk.id % palette.length];
      const lw = trk.isMuon ? 1.8 : trk.pt > 5 ? 1.55 : 1.15;
      drawTrackPolyline(ctx, trk.points, cx, cy, mapR, col, lw);
    }
  }

  // 3. Muon chamber hits (bright cyan diamonds near outer HCAL/MUON envelope)
  if (showMuons && eventData.muonHits?.length) {
    ctx.save();
    ctx.fillStyle = '#4ff8ff';
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 0.9;
    for (const [xCm, yCm] of eventData.muonHits) {
      const [px, py] = projectXY(xCm, yCm, cx, cy, mapR);
      ctx.beginPath();
      ctx.moveTo(px, py - 3.2);
      ctx.lineTo(px + 3.2, py);
      ctx.lineTo(px, py + 3.2);
      ctx.lineTo(px - 3.2, py);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  }
  ctx.restore();
}

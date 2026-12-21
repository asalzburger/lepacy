/**
 * DELPHI — DELGRA R-Phi Event Display Renderer (Late-1980s X11/HIGZ Style)
 *
 * Authentic reproduction of the classic DELPHI DELGRA display:
 *   - Pure CRT black background
 *   - Iconic silver-gray top header banner with magenta/orchid frame & leaping dolphin crest
 *   - Clean dark inner tracking cavity (VD / ID / TPC)
 *   - Unmistakable 24-sector filled silver-gray HPC/Solenoid annular ring
 *   - Signature 3-layer crimson-red Barrel Muon Chamber (MUB) outer chord rings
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

export const DELPHI_META = {
  id: 'delphi',
  name: 'DELPHI',
  display: 'DELGRA',
  bfieldT: 1.23,
  outerRadiusCm: 500,
  subdetectors: [
    { code: 'VD', name: 'Silicon Vertex Detector', rMin: 0, rMax: 12 },
    { code: 'ID', name: 'Inner Detector', rMin: 12, rMax: 29 },
    { code: 'TPC', name: 'Time Projection Chamber', rMin: 29, rMax: 122 },
    { code: 'RICH', name: 'Barrel Ring Imaging Cherenkov', rMin: 122, rMax: 197 },
    { code: 'HPC', name: 'High-Density Projection Chamber & Solenoid', rMin: 197, rMax: 270 },
    { code: 'HAB', name: 'Hadron Calorimeter Barrel', rMin: 270, rMax: 440 },
    { code: 'MUB', name: 'Barrel Muon Chambers (3 layers)', rMin: 440, rMax: 500 },
  ],
};

function drawDelphiDolphin(ctx, x, y, size) {
  ctx.save();
  ctx.translate(x, y);
  const s = size / 36;
  ctx.scale(s, s);

  // Retro leaping DELPHI dolphin emblem (cyan body, pink belly accent, gold wave)
  // Wave arc underneath
  ctx.strokeStyle = '#3898d8';
  ctx.lineWidth = 2.0;
  ctx.beginPath();
  ctx.moveTo(2, 28);
  ctx.quadraticCurveTo(10, 23, 18, 28);
  ctx.quadraticCurveTo(26, 33, 34, 27);
  ctx.stroke();

  // Dolphin silhouette (cyan)
  ctx.fillStyle = '#36b5e5';
  ctx.strokeStyle = '#1b4f78';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(6, 22);
  ctx.bezierCurveTo(6, 8, 20, 4, 30, 10);
  ctx.bezierCurveTo(33, 12, 34, 15, 29, 15);
  ctx.bezierCurveTo(23, 14, 17, 17, 14, 24);
  ctx.lineTo(17, 29);
  ctx.lineTo(11, 27);
  ctx.lineTo(7, 30);
  ctx.lineTo(9, 24);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Pink dorsal / accent stripe (matching the colorful DELPHI dolphin badge)
  ctx.strokeStyle = '#e04898';
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.moveTo(10, 19);
  ctx.quadraticCurveTo(17, 10, 27, 12);
  ctx.stroke();

  // Yellow crest / eye dot
  ctx.fillStyle = '#f2c830';
  ctx.beginPath();
  ctx.arc(25, 11, 1.5, 0, Math.PI * 2);
  ctx.fill();

  ctx.restore();
}

export function getDelphiGeometry(w, h) {
  const bannerW = Math.min(w * 0.60, 355);
  const bannerH = Math.max(46, Math.min(64, h * 0.118));
  const bannerX = Math.max(10, w * 0.055);
  const bannerY = Math.max(8, h * 0.022);
  const cx = w * 0.50;
  const topAvail = bannerY + bannerH + 6;
  const cy = topAvail + (h - topAvail) * 0.485;
  const maxR = Math.min(w * 0.415, (h - topAvail) * 0.455);
  return { bannerX, bannerY, bannerW, bannerH, cx, cy, maxR, cmPerPx: DELPHI_META.outerRadiusCm / maxR };
}

export function renderDelphi(ctx, w, h, options = {}, eventData = null) {
  const { showLabels = false } = options;
  const geom = getDelphiGeometry(w, h);
  const { bannerX, bannerY, bannerW, bannerH, cx, cy, maxR } = geom;

  // 1. Pure CRT Black Background
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, w, h);

  // 2. Iconic DELGRA Header Banner Box (Silver-Gray fill + Magenta/Orchid Border)
  ctx.save();
  ctx.fillStyle = '#d6d6da';
  ctx.fillRect(bannerX, bannerY, bannerW, bannerH);

  // Magenta outer frame (signature DELGRA HIGZ box!)
  ctx.strokeStyle = '#d45cb0';
  ctx.lineWidth = 2.5;
  ctx.strokeRect(bannerX, bannerY, bannerW, bannerH);

  ctx.strokeStyle = '#f2a4dc';
  ctx.lineWidth = 0.8;
  ctx.strokeRect(bannerX + 2, bannerY + 2, bannerW - 4, bannerH - 4);

  // Dolphin emblem on left of banner
  const dolphinSize = Math.min(bannerH - 12, 40);
  drawDelphiDolphin(ctx, bannerX + 7, bannerY + (bannerH - dolphinSize) * 0.5, dolphinSize);

  // Dark monospace metadata inside banner
  const fontSize = Math.max(7.6, Math.min(10.8, bannerW * 0.031));
  ctx.font = `700 ${fontSize}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = '#141418';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';

  const runStr = eventData ? String(eventData.run ?? '------') : '------';
  const evtStr = eventData ? String(eventData.event ?? '---').padStart(3, ' ') : '---';
  const beamStr = eventData ? `${eventData.eBeamGeV.toFixed(1)} GeV` : '45.6 GeV';
  const procStr = eventData ? eventData.process : 'NO EVENT';
  const s = eventData?.summary;

  const textX = bannerX + dolphinSize + 15;
  const lineH = (bannerH - 10) / 4;
  const y0 = bannerY + 5;
  const maxTextW = Math.max(80, bannerX + bannerW - textX - 6);

  ctx.fillText(`DELPHI   Run: ${runStr}  Evt: ${evtStr}`, textX, y0, maxTextW);
  ctx.font = `600 ${fontSize * 0.94}px "IBM Plex Mono", monospace`;
  ctx.fillText(`Beam:  ${beamStr}     Sim: DD4hep/G4`, textX, y0 + lineH, maxTextW);
  const statsLine = s
    ? `Trk: ${String(s.nTracks).padStart(2, ' ')}  HPC: ${s.ecalSumEGeV.toFixed(1)}  HAB: ${s.hcalSumEGeV.toFixed(1)} GeV`
    : 'DAS:   STANDBY       Scan: LEPACY';
  ctx.fillText(statsLine, textX, y0 + lineH * 2, maxTextW);
  ctx.fillStyle = '#6c1e58';
  ctx.fillText(
    eventData ? `Proc:  ${procStr} (${eventData.year})` : '       --:--:--            NO EVENT',
    textX,
    y0 + lineH * 3,
    maxTextW
  );
  ctx.restore();

  // 3. DELPHI R-Phi Detector Cross-Section
  const rScale = maxR / DELPHI_META.outerRadiusCm;
  const rInnerTPC = 122 * rScale;
  const rHPCin = 197 * rScale;
  const rHPCout = 258 * rScale;
  const rMUB1 = 385 * rScale;
  const rMUB2 = 435 * rScale;
  const rMUB3 = 485 * rScale;

  ctx.save();
  ctx.translate(cx, cy);

  // Subtle dark-gray inner VD / TPC reference rings (very clean dark center)
  ctx.strokeStyle = 'rgba(130, 138, 152, 0.25)';
  ctx.lineWidth = 0.8;
  ctx.beginPath();
  ctx.arc(0, 0, rInnerTPC, 0, Math.PI * 2);
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(0, 0, 14 * rScale, 0, Math.PI * 2);
  ctx.stroke();

  // Signature 24-sector Filled Silver-Gray HPC / Calorimeter Ring
  const nSectors = 24;
  for (let i = 0; i < nSectors; i++) {
    const a0 = (i / nSectors) * Math.PI * 2 - Math.PI / nSectors;
    const a1 = ((i + 1) / nSectors) * Math.PI * 2 - Math.PI / nSectors;

    ctx.beginPath();
    ctx.moveTo(Math.cos(a0) * rHPCin, Math.sin(a0) * rHPCin);
    ctx.lineTo(Math.cos(a0) * rHPCout, Math.sin(a0) * rHPCout);
    ctx.lineTo(Math.cos(a1) * rHPCout, Math.sin(a1) * rHPCout);
    ctx.lineTo(Math.cos(a1) * rHPCin, Math.sin(a1) * rHPCin);
    ctx.closePath();

    // Subtle per-module shading just like DELGRA flat shading
    ctx.fillStyle = i % 2 === 0 ? '#c4c4c8' : '#b8b8be';
    ctx.fill();
    ctx.strokeStyle = '#08080a';
    ctx.lineWidth = 1.25;
    ctx.stroke();
  }

  // Crisp bright inner & outer polygonal outlines of the 24-module gray ring
  ctx.strokeStyle = '#ececf2';
  ctx.lineWidth = 1.1;
  for (const r of [rHPCin, rHPCout]) {
    ctx.beginPath();
    for (let i = 0; i <= nSectors; i++) {
      const a = (i / nSectors) * Math.PI * 2 - Math.PI / nSectors;
      const px = Math.cos(a) * r;
      const py = Math.sin(a) * r;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.stroke();
  }

  // Signature 3 Concentric Layers of Crimson-Red Barrel Muon Chambers (MUB)
  const mubLayers = [
    { r: rMUB1, halfSpan: 0.095, phase: 0 },
    { r: rMUB2, halfSpan: 0.092, phase: Math.PI / 24 },
    { r: rMUB3, halfSpan: 0.088, phase: 0 },
  ];

  ctx.strokeStyle = '#e0261c';
  ctx.lineWidth = Math.max(1.4, w * 0.0028);
  ctx.lineCap = 'butt';

  for (const layer of mubLayers) {
    for (let i = 0; i < nSectors; i++) {
      const mid = (i / nSectors) * Math.PI * 2 + layer.phase;
      const a0 = mid - layer.halfSpan;
      const a1 = mid + layer.halfSpan;
      // Draw straight planar chamber chords (authentic MUB flat drift-chamber planks!)
      ctx.beginPath();
      ctx.moveTo(Math.cos(a0) * layer.r, Math.sin(a0) * layer.r);
      ctx.lineTo(Math.cos(a1) * layer.r, Math.sin(a1) * layer.r);
      ctx.stroke();
    }
  }

  // Tiny origin crosshair
  ctx.strokeStyle = 'rgba(210, 210, 220, 0.45)';
  ctx.lineWidth = 0.8;
  ctx.beginPath();
  ctx.moveTo(-4, 0);
  ctx.lineTo(4, 0);
  ctx.moveTo(0, -4);
  ctx.lineTo(0, 4);
  ctx.stroke();

  // Optional Engineering Labels
  if (showLabels) {
    ctx.font = `600 ${Math.max(8, w * 0.0155)}px "IBM Plex Mono", monospace`;
    ctx.fillStyle = '#ff9be0';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('TPC', rInnerTPC * 0.35, -rInnerTPC * 0.28);
    ctx.fillText('HPC / COIL (24)', rHPCout * 0.65, -rHPCout * 0.86);
    ctx.fillStyle = '#ff6a60';
    ctx.fillText('MUB (3 LAYERS)', rMUB2 * 0.68, -rMUB2 * 0.72);
  }

  ctx.restore();

  // Subtle bottom-right DELGRA footer tag
  ctx.save();
  ctx.font = `500 ${Math.max(7.2, Math.min(9.5, w * 0.0155))}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = '#9292a0';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'bottom';
  ctx.fillText(eventData ? `DELPHI ${eventData.year} DELGRA` : 'LEPACY / DELPHI DELGRA', w - 10, h - 8);
  ctx.restore();

  // Geant4 / EDM4hep event overlay
  if (eventData) {
    renderDelphiEventOverlay(
      ctx,
      { ...geom, rScale, rHPCin, rHPCout, rMUB1, rMUB3 },
      eventData,
      options
    );
  }

  return geom;
}

function renderDelphiEventOverlay(ctx, g, eventData, options = {}) {
  const { showTracks = true, showCalo = true, showMuons = true } = options;
  const { cx, cy, rScale, rHPCin, rHPCout, rMUB1, rMUB3 } = g;

  const mapR = makePiecewiseRadialMap([
    [0, 0],
    [197, rHPCin],
    [258, rHPCout],
    [385, rMUB1],
    [485, rMUB3],
    [500, 500 * rScale],
  ]);

  // 1. HPC (amber/yellow electromagnetic towers) & HAB (crimson/orange hadronic towers)
  if (showCalo) {
    const eRef = eventData.ecmGeV > 140 ? 45.0 : 28.0;
    const ecalPhi = aggregatePhiTowers(eventData.ecalTowers, 72);
    for (const tw of ecalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rMUB1 - rHPCout) * 0.72, eRef);
      drawRadialTower(ctx, cx, cy, rHPCout, hPx, tw.phi, Math.PI / 78, '#ffd43b', '#fff0a6', 0.6);
    }

    const hcalPhi = aggregatePhiTowers(eventData.hcalTowers, 48);
    for (const tw of hcalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rMUB1 - rHPCout) * 0.85, eRef);
      drawRadialTower(ctx, cx, cy, rHPCout + 4, hPx, tw.phi, Math.PI / 52, 'rgba(255, 78, 56, 0.75)', '#ff9e8a', 0.7);
    }
  }

  // 2. Charged tracks (iconic DELGRA golden-yellow, cyan, and magenta helices on pure CRT black)
  if (showTracks) {
    const palette = ['#ffe44d', '#4ce0ff', '#ff7ae5', '#68ff8a', '#ffa440'];
    for (const trk of eventData.tracks || []) {
      const col = trk.isMuon ? '#38ff90' : palette[trk.id % palette.length];
      const lw = trk.isMuon ? 1.8 : trk.pt > 5 ? 1.5 : 1.15;
      drawTrackPolyline(ctx, trk.points, cx, cy, mapR, col, lw);
    }
  }

  // 3. MUB muon hits (bright green/white illuminated crosses in the 3 red muon plank rings)
  if (showMuons && eventData.muonHits?.length) {
    ctx.save();
    ctx.strokeStyle = '#48ff9b';
    ctx.lineWidth = 1.6;
    for (const [xCm, yCm] of eventData.muonHits) {
      const [px, py] = projectXY(xCm, yCm, cx, cy, mapR);
      ctx.beginPath();
      ctx.moveTo(px - 3.5, py - 3.5);
      ctx.lineTo(px + 3.5, py + 3.5);
      ctx.moveTo(px + 3.5, py - 3.5);
      ctx.lineTo(px - 3.5, py + 3.5);
      ctx.stroke();
    }
    ctx.restore();
  }
}

/**
 * OPAL — GROPE R-Phi Event Display Renderer (Late-1980s Vector CRT Style)
 *
 * Authentic reproduction of the classic OPAL GROPE display:
 *   - Pure CRT black background with crisp white vector wireframe & dotted rings
 *   - Dense 3-line top-left telemetry readout + classic circular OPAL emblem
 *   - Right-edge vertical subsystem status column
 *   - Concentric SI/CV/CJ/CZ/EB/HB/MB cross-section + top/bottom MB chamber boxes
 *   - Bottom-left 3D coordinate triad & 200 cm / GeV scale bars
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

export const OPAL_META = {
  id: 'opal',
  name: 'OPAL',
  display: 'GROPE',
  bfieldT: 0.435,
  outerRadiusCm: 500,
  subdetectors: [
    { code: 'BP', name: 'Beam Pipe & Silicon Microvertex (SI)', rMin: 0, rMax: 10 },
    { code: 'CV', name: 'Central Vertex Drift Chamber', rMin: 10, rMax: 24 },
    { code: 'CJ', name: 'Central Jet Chamber (24 sectors)', rMin: 24, rMax: 185 },
    { code: 'CZ', name: 'Z-Chambers & Solenoid Coil', rMin: 185, rMax: 232 },
    { code: 'EB', name: 'Lead-Glass Barrel ECAL', rMin: 232, rMax: 300 },
    { code: 'HB', name: 'Hadron Calorimeter Iron Yoke', rMin: 300, rMax: 430 },
    { code: 'MB', name: 'Barrel Muon Chambers', rMin: 430, rMax: 500 },
  ],
};

function drawOpalEmblem(ctx, cx, cy, r) {
  ctx.save();
  ctx.strokeStyle = '#f4f7ff';
  ctx.fillStyle = '#f4f7ff';
  ctx.lineWidth = Math.max(1.2, r * 0.085);

  // Outer circle of OPAL logo
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.stroke();

  // Inner eccentric decorative arcs (evoking the iconic OPAL crest)
  ctx.lineWidth = Math.max(1.0, r * 0.06);
  ctx.beginPath();
  ctx.arc(cx, cy, r * 0.74, -Math.PI * 0.72, Math.PI * 0.72);
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(cx, cy, r * 0.50, Math.PI * 0.22, Math.PI * 1.78);
  ctx.stroke();

  // Crisp OPAL lettering inside emblem
  ctx.font = `700 ${Math.max(8, r * 0.44)}px "IBM Plex Mono", monospace`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('OPAL', cx, cy + r * 0.03);
  ctx.restore();
}

function drawTriad(ctx, ox, oy, len) {
  ctx.save();
  ctx.strokeStyle = '#e8eef8';
  ctx.fillStyle = '#e8eef8';
  ctx.lineWidth = 1.1;
  ctx.font = `600 ${Math.max(9, len * 0.34)}px "IBM Plex Mono", monospace`;

  // X axis (right)
  ctx.beginPath();
  ctx.moveTo(ox, oy);
  ctx.lineTo(ox + len, oy);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(ox + len, oy);
  ctx.lineTo(ox + len - 5, oy - 3);
  ctx.lineTo(ox + len - 5, oy + 3);
  ctx.closePath();
  ctx.fill();
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText('X', ox + len + 4, oy);

  // Y axis (up)
  ctx.beginPath();
  ctx.moveTo(ox, oy);
  ctx.lineTo(ox, oy - len);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(ox, oy - len);
  ctx.lineTo(ox - 3, oy - len + 5);
  ctx.lineTo(ox + 3, oy - len + 5);
  ctx.closePath();
  ctx.fill();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'bottom';
  ctx.fillText('Y', ox, oy - len - 3);

  // Z axis (into/out of screen angled down-left)
  const zx = ox - len * 0.45;
  const zy = oy + len * 0.45;
  ctx.beginPath();
  ctx.moveTo(ox, oy);
  ctx.lineTo(zx, zy);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(ox, oy, 2.3, 0, Math.PI * 2);
  ctx.stroke();
  ctx.textAlign = 'right';
  ctx.textBaseline = 'top';
  ctx.fillText('Z', zx - 2, zy + 1);
  ctx.restore();
}

export function getOpalGeometry(w, h) {
  const pad = Math.round(Math.min(w, h) * 0.024);
  const headerH = Math.round(h * 0.092);
  const cx = w * 0.468;
  const cy = headerH + (h - headerH - pad * 1.6) * 0.472;
  const maxR = Math.min(w * 0.405, (h - headerH) * 0.405);
  return { pad, headerH, cx, cy, maxR, cmPerPx: OPAL_META.outerRadiusCm / maxR };
}

export function renderOpal(ctx, w, h, options = {}, eventData = null) {
  const { showLabels = false } = options;
  const geom = getOpalGeometry(w, h);
  const { pad, headerH, cx, cy, maxR } = geom;

  // 1. Pure CRT Black Background
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, w, h);

  // 2. Outer crisp white GROPE border & header rule
  ctx.save();
  ctx.strokeStyle = '#dce4f2';
  ctx.lineWidth = 1.1;
  ctx.strokeRect(pad + 0.5, pad + 0.5, w - pad * 2 - 1, h - pad * 2 - 1);

  const ruleY = pad + headerH;
  ctx.beginPath();
  ctx.moveTo(pad, ruleY + 0.5);
  ctx.lineTo(w - pad - Math.max(44, w * 0.105), ruleY + 0.5);
  ctx.stroke();
  ctx.restore();

  // 3. Top-Right Circular OPAL Emblem Geometry (compute early so header text never collides)
  const emblemR = Math.max(15, Math.min(25, w * 0.043));
  const emblemX = w - pad - emblemR - 5;
  const emblemY = pad + emblemR + 4;

  // Dense 3-line OPAL Header Telemetry (empty / standby state)
  ctx.save();
  const fontSize = Math.max(6.8, Math.min(10.0, w * 0.0156));
  ctx.font = `500 ${fontSize}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = '#f0f4fc';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';

  const s = eventData?.summary;
  const runStr = eventData ? String(eventData.run ?? '----') : '----';
  const evtStr = eventData ? String(eventData.event ?? '----') : '----';
  const nTrk = s?.nTracks ?? 0;
  const sumPt = s ? s.sumPtGeV.toFixed(1) : '0.0';
  const nEcl = s?.nEcalClusters ?? 0;
  const sumEc = s ? s.ecalSumEGeV.toFixed(1) : '0.0';
  const nHcl = s?.nHcalClusters ?? 0;
  const eBeam = eventData ? eventData.eBeamGeV.toFixed(3) : '45.600';
  const eVis = s ? s.eVisGeV.toFixed(1) : '0.0';
  const eMiss = s ? s.eMissGeV.toFixed(1) : '0.0';
  const vtx = eventData?.vertexCm ?? [0, 0, 0];
  const nMu = s?.nMuons ?? 0;
  const thrust = s ? s.thrust.toFixed(3) : '-----';
  const statusLine = eventData
    ? `Bz=0.435  Thrust=${thrust}  ${eventData.process} (${eventData.year})  [DD4hep/G4]`
    : 'Bz=0.435  Thrust= -----  Aplan= -----  Oblat= -----  Status: NO EVENT (AWAITING GEANT4)';

  const tx = pad + 6;
  const ty = pad + 4;
  const lh = Math.max(9.5, headerH * 0.305);
  const maxHeaderW = Math.max(120, emblemX - emblemR - tx - 8);

  ctx.fillText(
    `Run:event ${runStr}:${evtStr}  Ctk(N=${String(nTrk).padStart(2, ' ')} Sump=${sumPt.padStart(5, ' ')}) Ecl(N=${String(nEcl).padStart(2, ' ')} SumE=${sumEc.padStart(5, ' ')})`,
    tx,
    ty,
    maxHeaderW
  );
  ctx.fillText(
    `Ebeam ${eBeam} Evis.${eVis.padStart(5, ' ')} Emiss.${eMiss.padStart(5, ' ')} Vtx(${vtx[0].toFixed(2)},${vtx[1].toFixed(2)},${vtx[2].toFixed(2)}) Mu(N=${nMu}) Hcl(N=${String(nHcl).padStart(2, ' ')})`,
    tx,
    ty + lh,
    maxHeaderW
  );
  ctx.fillStyle = eventData ? '#7be6ff' : '#c8d6eb';
  ctx.fillText(statusLine, tx, ty + lh * 2, maxHeaderW);
  ctx.restore();

  // 4. Draw Circular OPAL Emblem + Vertical Subsystem Status Column
  drawOpalEmblem(ctx, emblemX, emblemY, emblemR);

  ctx.save();
  const statusFont = Math.max(6.8, Math.min(9, w * 0.014));
  ctx.font = `500 ${statusFont}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = '#c4d0e4';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'top';
  const sx = w - pad - 5;
  let sy = emblemY + emblemR + 6;
  ctx.fillText('Status', sx, sy);
  sy += statusFont * 1.25;
  ctx.fillText('Det Ht', sx, sy);
  sy += statusFont * 1.5;

  const subCodes = ['SI', 'CV', 'CJ', 'CZ', 'TB', 'PB', 'EB', 'HB', 'MB', 'FD'];
  const hitMap = s?.subdetectorHits || {};
  for (const code of subCodes) {
    const cnt = hitMap[code] ?? 0;
    ctx.fillStyle = cnt > 0 ? '#52ff9a' : '#8d9cb5';
    const label = cnt > 999 ? '999+' : String(cnt).padStart(3, ' ');
    ctx.fillText(`${code} ${label}`, sx, sy);
    sy += statusFont * 1.2;
  }
  ctx.restore();

  // 5. OPAL Concentric Detector Wireframe (R-Phi)
  const rScale = maxR / OPAL_META.outerRadiusCm;
  const rBP = 10 * rScale;
  const rCV = 24 * rScale;
  const rCJin = 28 * rScale;
  const rCJout = 185 * rScale;
  const rCZ = 200 * rScale;
  const rCoil = 228 * rScale;
  const rEBin = 246 * rScale;
  const rEBout = 296 * rScale;
  const rHBin = 315 * rScale;
  const rHBout = 425 * rScale;
  const rMB = 485 * rScale;

  ctx.save();
  ctx.translate(cx, cy);

  // Outer MB dotted circle
  ctx.strokeStyle = '#d0daea';
  ctx.lineWidth = 1.0;
  ctx.setLineDash([2, 3.5]);
  ctx.beginPath();
  ctx.arc(0, 0, rMB, 0, Math.PI * 2);
  ctx.stroke();

  // Iconic top and bottom dotted rectangular muon chamber boxes (from OPAL reference!)
  const boxW = rMB * 0.56;
  const boxH = rMB * 0.30;
  ctx.strokeStyle = '#a8b7ce';
  ctx.setLineDash([2, 3]);
  ctx.strokeRect(-boxW / 2, -rMB - boxH * 0.14, boxW, boxH);
  ctx.strokeRect(-boxW / 2, rMB - boxH * 0.86, boxW, boxH);

  // HB outer iron barrel (24-sided subtle dotted/dashed ring)
  ctx.strokeStyle = '#aebcd4';
  ctx.setLineDash([3, 4]);
  ctx.beginPath();
  ctx.arc(0, 0, rHBout, 0, Math.PI * 2);
  ctx.stroke();

  // HB inner / EB outer dotted ring
  ctx.strokeStyle = '#d4deee';
  ctx.setLineDash([1.5, 3]);
  ctx.beginPath();
  ctx.arc(0, 0, rHBin, 0, Math.PI * 2);
  ctx.stroke();

  // EB inner barrel ring (fine ticks / solid thin circle)
  ctx.setLineDash([]);
  ctx.strokeStyle = '#c4d2e8';
  ctx.lineWidth = 0.9;
  ctx.beginPath();
  ctx.arc(0, 0, rEBin, 0, Math.PI * 2);
  ctx.stroke();

  // Subtle 24-sector lead-glass / HCAL radial tick marks around EB
  ctx.strokeStyle = 'rgba(200, 214, 236, 0.45)';
  ctx.lineWidth = 0.8;
  for (let i = 0; i < 24; i++) {
    const a = (i / 24) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * rEBin, Math.sin(a) * rEBin);
    ctx.lineTo(Math.cos(a) * (rEBin + (rEBout - rEBin) * 0.18), Math.sin(a) * (rEBin + (rEBout - rEBin) * 0.18));
    ctx.stroke();
  }

  // Solenoid / CZ concentric rings
  ctx.strokeStyle = '#b4c2d8';
  ctx.lineWidth = 0.85;
  ctx.beginPath();
  ctx.arc(0, 0, rCoil, 0, Math.PI * 2);
  ctx.stroke();

  ctx.setLineDash([2, 2.5]);
  ctx.beginPath();
  ctx.arc(0, 0, rCZ, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);

  // CJ — Central Jet Chamber (Signature bright crisp white outer & inner drums)
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  ctx.arc(0, 0, rCJout, 0, Math.PI * 2);
  ctx.stroke();

  // Subtle 24-sector cathode wire ticks on CJ outer wall
  ctx.lineWidth = 0.9;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.55)';
  for (let i = 0; i < 24; i++) {
    const a = (i / 24) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * (rCJout - 5), Math.sin(a) * (rCJout - 5));
    ctx.lineTo(Math.cos(a) * rCJout, Math.sin(a) * rCJout);
    ctx.stroke();
  }

  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  ctx.arc(0, 0, rCJin, 0, Math.PI * 2);
  ctx.stroke();

  // CV Vertex Chamber & Beam Pipe / SI
  ctx.lineWidth = 1.0;
  ctx.strokeStyle = '#dce4f4';
  ctx.beginPath();
  ctx.arc(0, 0, rCV, 0, Math.PI * 2);
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(0, 0, rBP, 0, Math.PI * 2);
  ctx.stroke();

  // Tiny center crosshair
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.5)';
  ctx.lineWidth = 0.8;
  ctx.beginPath();
  ctx.moveTo(-4, 0);
  ctx.lineTo(4, 0);
  ctx.moveTo(0, -4);
  ctx.lineTo(0, 4);
  ctx.stroke();

  // Optional Engineering Labels (spaced at distinct azimuths to avoid collisions)
  if (showLabels) {
    ctx.font = `600 ${Math.max(8, w * 0.0155)}px "IBM Plex Mono", monospace`;
    ctx.fillStyle = '#4cd4ff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const labels = [
      { text: 'CV', r: rCV + 10, angle: -Math.PI * 0.25 },
      { text: 'CJ (JET)', r: rCJout * 0.62, angle: -Math.PI * 0.5 },
      { text: 'EB (Pb-GLASS)', r: (rEBin + rEBout) * 0.52, angle: -Math.PI * 0.72 },
      { text: 'HB (IRON)', r: (rHBin + rHBout) * 0.52, angle: Math.PI * 0.16 },
      { text: 'MB (MUON)', r: rMB * 0.94, angle: -Math.PI * 0.15 },
    ];
    for (const l of labels) {
      const lx = Math.cos(l.angle) * l.r;
      const ly = Math.sin(l.angle) * l.r;
      const tw = ctx.measureText(l.text).width + 6;
      ctx.fillStyle = 'rgba(0, 0, 0, 0.82)';
      ctx.fillRect(lx - tw / 2, ly - 6, tw, 12);
      ctx.fillStyle = '#4cd4ff';
      ctx.fillText(l.text, lx, ly);
    }
  }

  ctx.restore();

  // 6. Bottom-Left Coordinate Triad & Center Coordinates
  const triadLen = Math.max(18, Math.min(30, w * 0.052));
  drawTriad(ctx, pad + triadLen * 0.95, h - pad - triadLen * 1.48, triadLen);

  ctx.save();
  const footFont = Math.max(7.0, Math.min(9.2, w * 0.015));
  ctx.font = `500 ${footFont}px "IBM Plex Mono", monospace`;
  ctx.fillStyle = '#d4deee';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'bottom';
  ctx.fillText('Centre of screen is ( 0.0000, 0.0000, 0.0000)', pad + 7, h - pad - 4);

  // 7. Bottom Scale Bar (200. cm.) + Energy Scale (0 10 20 50. GeV)
  const scaleLen = 200 * rScale;
  const sbX = cx - scaleLen * 0.38;
  const sbY = h - pad - 18;
  ctx.strokeStyle = '#e8eef8';
  ctx.lineWidth = 1.1;
  ctx.beginPath();
  ctx.moveTo(sbX, sbY);
  ctx.lineTo(sbX + scaleLen, sbY);
  ctx.moveTo(sbX, sbY - 4);
  ctx.lineTo(sbX, sbY + 4);
  ctx.moveTo(sbX + scaleLen, sbY - 4);
  ctx.lineTo(sbX + scaleLen, sbY + 4);
  ctx.stroke();

  ctx.textAlign = 'center';
  ctx.textBaseline = 'bottom';
  ctx.fillText('200. cm.', sbX + scaleLen * 0.5, sbY - 3);

  const eBarX = sbX + scaleLen + 14;
  const eBarW = Math.max(55, w * 0.14);
  if (eBarX + eBarW < w - pad - 14) {
    ctx.beginPath();
    ctx.moveTo(eBarX, sbY);
    ctx.lineTo(eBarX + eBarW, sbY);
    for (const frac of [0, 0.22, 0.45, 1.0]) {
      ctx.moveTo(eBarX + eBarW * frac, sbY - 3);
      ctx.lineTo(eBarX + eBarW * frac, sbY + 3);
    }
    ctx.stroke();
    ctx.textAlign = 'left';
    ctx.fillText('0  10  20   50. GeV', eBarX, sbY - 3);
  }

  ctx.textAlign = 'right';
  ctx.fillStyle = '#9aa9c2';
  ctx.fillText('LEPACY / OPAL GROPE', w - pad - 6, h - pad - 5);
  ctx.restore();

  // Geant4 / EDM4hep event overlay
  if (eventData) {
    renderOpalEventOverlay(
      ctx,
      { ...geom, rScale, rCJout, rEBin, rEBout, rHBin, rHBout, rMB },
      eventData,
      options
    );
  }

  return geom;
}

function renderOpalEventOverlay(ctx, g, eventData, options = {}) {
  const { showTracks = true, showCalo = true, showMuons = true } = options;
  const { pad, headerH, cx, cy, rScale, rCJout, rEBin, rEBout, rHBin, rHBout, rMB } = g;

  const mapR = makePiecewiseRadialMap([
    [0, 0],
    [185, rCJout],
    [246, rEBin],
    [296, rEBout],
    [315, rHBin],
    [425, rHBout],
    [485, rMB],
    [500, 500 * rScale],
  ]);

  // Clip cleanly inside the GROPE frame below the 3-line header rule
  ctx.save();
  ctx.beginPath();
  ctx.rect(pad + 1, pad + headerH + 2, ctx.canvas.clientWidth - pad * 2 - 2, ctx.canvas.clientHeight - pad * 2 - headerH - 3);
  ctx.clip();

  // 1. Lead-glass EB electromagnetic towers (iconic GROPE magenta/yellow blocks) & HB iron towers (red)
  if (showCalo) {
    const eRef = eventData.ecmGeV > 140 ? 45.0 : 28.0;
    const ecalPhi = aggregatePhiTowers(eventData.ecalTowers, 72);
    for (const tw of ecalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rHBin - rEBin) * 1.12, eRef);
      drawRadialTower(ctx, cx, cy, rEBin, hPx, tw.phi, Math.PI / 76, '#f04ce0', '#ffd0fb', 0.65);
    }

    const hcalPhi = aggregatePhiTowers(eventData.hcalTowers, 48);
    for (const tw of hcalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rHBout - rHBin) * 0.9, eRef);
      drawRadialTower(ctx, cx, cy, rHBin, hPx, tw.phi, Math.PI / 52, 'rgba(255, 86, 54, 0.8)', '#ffbfb0', 0.7);
    }
  }

  // 2. Charged-particle CJ helices (crisp GROPE yellow & cyan vector lines; dashed extension for muons)
  if (showTracks) {
    for (const trk of eventData.tracks || []) {
      const col = trk.isMuon ? '#48ff90' : trk.pt > 6 ? '#ffe640' : '#4cd8ff';
      const lw = trk.isMuon ? 1.75 : trk.pt > 5 ? 1.45 : 1.1;
      drawTrackPolyline(ctx, trk.points, cx, cy, mapR, col, lw);
    }
  }

  // 3. MB Barrel Muon Chamber hits (crisp green vector squares)
  if (showMuons && eventData.muonHits?.length) {
    ctx.save();
    ctx.strokeStyle = '#50ff98';
    ctx.fillStyle = 'rgba(80, 255, 152, 0.35)';
    ctx.lineWidth = 1.2;
    for (const [xCm, yCm] of eventData.muonHits) {
      const [px, py] = projectXY(xCm, yCm, cx, cy, mapR);
      ctx.fillRect(px - 2.8, py - 2.8, 5.6, 5.6);
      ctx.strokeRect(px - 2.8, py - 2.8, 5.6, 5.6);
    }
    ctx.restore();
  }
  ctx.restore();
}

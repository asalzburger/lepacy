/**
 * L3 — REL3 Technical Blueprint / Plotter R-Phi Event Display Renderer
 *
 * Authentic reproduction of the classic L3 white-paper vector plot:
 *   - Crisp pure white background (#ffffff) with thin black frame
 *   - Clean Helvetica/sans-serif "L3" title in upper-left corner
 *   - Concentric octagonal 12 m Magnet Yoke & Muon Spectrometer chambers
 *   - 16-sector radial wedge structure inside the outer octagon
 *   - Support Tube, Hadron Calorimeter, BGO Electromagnetic Calorimeter rings
 *   - Time Expansion Chamber (TEC) with iconic 12-inner / 24-outer wire-plane spokes
 *   - Crisp vermilion-red bottom-right (x, y, z) coordinate triad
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

export const L3_META = {
  id: 'l3',
  name: 'L3',
  display: 'REL3_PLOT',
  bfieldT: 0.50,
  outerRadiusCm: 640,
  subdetectors: [
    { code: 'SMD', name: 'Silicon Microvertex & Beam Pipe', rMin: 0, rMax: 11 },
    { code: 'TEC', name: 'Time Expansion Chamber (12/24 sectors)', rMin: 11, rMax: 47 },
    { code: 'BGO', name: 'BGO Crystal Electromagnetic Calorimeter', rMin: 47, rMax: 85 },
    { code: 'HCAL', name: 'Uranium Hadron Calorimeter', rMin: 85, rMax: 185 },
    { code: 'STUB', name: 'Central Support Tube', rMin: 185, rMax: 225 },
    { code: 'MUCH', name: 'Barrel Muon Spectrometer Octants (MI/MM/MO)', rMin: 225, rMax: 560 },
    { code: 'MAG', name: '0.5 T Solenoid Magnet Return Yoke', rMin: 560, rMax: 640 },
  ],
};

function traceOctagon(ctx, rFlat) {
  // Regular octagon with flat top, bottom, left, right faces (vertices at ±22.5° + k*45°)
  const rVert = rFlat / Math.cos(Math.PI / 8);
  ctx.beginPath();
  for (let i = 0; i <= 8; i++) {
    const a = (i * Math.PI) / 4 + Math.PI / 8;
    const x = Math.cos(a) * rVert;
    const y = Math.sin(a) * rVert;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
}

function drawRedTriad(ctx, ox, oy, len) {
  ctx.save();
  ctx.strokeStyle = '#cc2929';
  ctx.fillStyle = '#cc2929';
  ctx.lineWidth = 1.05;
  ctx.font = `500 ${Math.max(10, len * 0.42)}px "Georgia", "Times New Roman", serif`;

  // +x right
  ctx.beginPath();
  ctx.moveTo(ox, oy);
  ctx.lineTo(ox + len, oy);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(ox + len, oy);
  ctx.lineTo(ox + len - 4.5, oy - 2.3);
  ctx.lineTo(ox + len - 4.5, oy + 2.3);
  ctx.closePath();
  ctx.fill();
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText('x', ox + len + 3, oy);

  // +y up
  ctx.beginPath();
  ctx.moveTo(ox, oy);
  ctx.lineTo(ox, oy - len);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(ox, oy - len);
  ctx.lineTo(ox - 2.3, oy - len + 4.5);
  ctx.lineTo(ox + 2.3, oy - len + 4.5);
  ctx.closePath();
  ctx.fill();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'bottom';
  ctx.fillText('y', ox, oy - len - 2);

  // z origin marker
  ctx.beginPath();
  ctx.arc(ox, oy, 2.0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.textAlign = 'right';
  ctx.textBaseline = 'top';
  ctx.fillText('z', ox - 3, oy + 1);
  ctx.restore();
}

export function getL3Geometry(w, h) {
  const pad = Math.round(Math.min(w, h) * 0.018);
  const cx = w * 0.50;
  const cy = h * 0.505;
  // Slightly wider scale so outer magnet yoke octagon kisses the viewport corners just like the L3 plot!
  const maxR = Math.min(w, h) * 0.525;
  return { pad, cx, cy, maxR, cmPerPx: L3_META.outerRadiusCm / maxR };
}

export function renderL3(ctx, w, h, options = {}, eventData = null) {
  const { showLabels = false } = options;
  const geom = getL3Geometry(w, h);
  const { pad, cx, cy, maxR } = geom;

  // 1. Pure Technical Paper White Background
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, w, h);

  // Clip geometry cleanly inside plotter frame
  ctx.save();
  ctx.beginPath();
  ctx.rect(pad, pad, w - pad * 2, h - pad * 2);
  ctx.clip();

  const rScale = maxR / L3_META.outerRadiusCm;

  // Visual proportions tuned to match the iconic L3 R-Phi central+muon blueprint
  const rMagOut = 655 * rScale;
  const rMagMid = 615 * rScale;
  const rMagIn = 575 * rScale;
  const rMuonOut = 540 * rScale;
  const rMuonMid = 495 * rScale;
  const rMuonRing = 445 * rScale;
  const rSupportOut = 198 * rScale;
  const rSupportIn = 185 * rScale;
  const rHCALin = 148 * rScale;
  const rBGOout = 142 * rScale;
  const rBGOin = 128 * rScale;
  const rTECout = 116 * rScale;
  const rTECmid = 66 * rScale;
  const rTECin = 32 * rScale;
  const rBP = 14 * rScale;

  ctx.translate(cx, cy);

  // 2. Outer Magnet Return Yoke & Muon Octagons (concentric thin technical lines)
  ctx.strokeStyle = '#555555';
  ctx.lineWidth = 0.75;
  for (const r of [rMagOut, rMagMid, rMagIn]) {
    traceOctagon(ctx, r);
    ctx.stroke();
  }

  // Outer circular/octagonal Muon Chamber envelope
  ctx.strokeStyle = '#333333';
  ctx.lineWidth = 0.85;
  ctx.beginPath();
  ctx.arc(0, 0, rMuonOut, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = '#444444';
  ctx.lineWidth = 0.75;
  ctx.beginPath();
  ctx.arc(0, 0, rMuonMid, 0, Math.PI * 2);
  ctx.stroke();

  // 16-Sector Radial Muon / HCAL Annulus (iconic L3 16 radial wedges!)
  const rWedgeOut = rMuonRing;
  ctx.strokeStyle = '#222222';
  ctx.lineWidth = 0.9;

  // 16-sided polygon outer envelope for the 16 wedges
  ctx.beginPath();
  for (let i = 0; i <= 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    const x = Math.cos(a) * rWedgeOut;
    const y = Math.sin(a) * rWedgeOut;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  ctx.stroke();

  // 16 radial divider lines between Support Tube and Muon Octant Ring
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * rSupportOut, Math.sin(a) * rSupportOut);
    ctx.lineTo(Math.cos(a) * rWedgeOut, Math.sin(a) * rWedgeOut);
    ctx.stroke();
  }

  // 3. Support Tube, HCAL, and BGO Concentric Rings
  ctx.strokeStyle = '#1a1a1a';
  ctx.lineWidth = 1.0;
  ctx.beginPath();
  ctx.arc(0, 0, rSupportOut, 0, Math.PI * 2);
  ctx.stroke();

  ctx.lineWidth = 0.75;
  ctx.beginPath();
  ctx.arc(0, 0, rSupportIn, 0, Math.PI * 2);
  ctx.stroke();

  // Subtle concentric calorimeter boundary rings (HCAL & BGO)
  ctx.strokeStyle = '#404040';
  ctx.lineWidth = 0.7;
  for (const r of [rHCALin, rBGOout, rBGOin]) {
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.stroke();
  }

  // 4. TEC — Time Expansion Chamber (signature inner wagon-wheel with 12 inner & 24 outer spokes!)
  ctx.strokeStyle = '#1f1f1f';
  ctx.lineWidth = 0.85;
  ctx.beginPath();
  ctx.arc(0, 0, rTECout, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = '#555555';
  ctx.lineWidth = 0.65;
  ctx.beginPath();
  ctx.arc(0, 0, rTECmid, 0, Math.PI * 2);
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(0, 0, rTECin, 0, Math.PI * 2);
  ctx.stroke();

  // 24 outer TEC sectors
  ctx.strokeStyle = '#4a4a4a';
  ctx.lineWidth = 0.6;
  for (let i = 0; i < 24; i++) {
    const a = (i / 24) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * rTECmid, Math.sin(a) * rTECmid);
    ctx.lineTo(Math.cos(a) * rTECout, Math.sin(a) * rTECout);
    ctx.stroke();
  }

  // 12 inner TEC sectors
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * rTECin, Math.sin(a) * rTECin);
    ctx.lineTo(Math.cos(a) * rTECmid, Math.sin(a) * rTECmid);
    ctx.stroke();
  }

  // Central Beam Pipe & tiny crosshair
  ctx.strokeStyle = '#222222';
  ctx.lineWidth = 0.8;
  ctx.beginPath();
  ctx.arc(0, 0, rBP, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = '#666666';
  ctx.lineWidth = 0.6;
  ctx.beginPath();
  ctx.moveTo(-3.5, 0);
  ctx.lineTo(3.5, 0);
  ctx.moveTo(0, -3.5);
  ctx.lineTo(0, 3.5);
  ctx.stroke();

  // Optional Engineering Labels (with crisp white blueprint knockout backing)
  if (showLabels) {
    ctx.font = `600 ${Math.max(8, w * 0.0155)}px "IBM Plex Mono", monospace`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const l3Labels = [
      { text: 'MAGNET YOKE', x: 0, y: -rMuonOut * 0.87 },
      { text: 'MUON / HCAL (16)', x: 0, y: -(rSupportOut + rWedgeOut) * 0.5 },
      { text: 'BGO', x: rBGOout * 0.72, y: -rBGOout * 0.72 },
      { text: 'TEC', x: 0, y: -(rTECmid + rTECout) * 0.5 },
    ];
    for (const l of l3Labels) {
      const tw = ctx.measureText(l.text).width + 6;
      ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
      ctx.fillRect(l.x - tw / 2, l.y - 6, tw, 12);
      ctx.fillStyle = '#0d5ea8';
      ctx.fillText(l.text, l.x, l.y);
    }
  }

  ctx.restore(); // end clip

  // 5. Crisp Black Outer Plotter Frame
  ctx.save();
  ctx.strokeStyle = '#181818';
  ctx.lineWidth = 1.1;
  ctx.strokeRect(pad + 0.5, pad + 0.5, w - pad * 2 - 1, h - pad * 2 - 1);

  // 6. Iconic Top-Left "L3" Sans-Serif Title
  const l3Font = Math.max(16, Math.min(26, w * 0.044));
  ctx.font = `500 ${l3Font}px "Helvetica Neue", Helvetica, Arial, sans-serif`;
  ctx.fillStyle = '#111111';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillText('L3', pad + 7, pad + 5);

  // 7. Subtle Technical Plotter Status (Bottom-Left with clean paper knockout)
  const footFont = Math.max(7.2, Math.min(9.5, w * 0.015));
  ctx.font = `500 ${footFont}px "IBM Plex Mono", monospace`;
  const s = eventData?.summary;
  const footText = eventData
    ? `L3 ${eventData.year} · Run ${eventData.run} Evt ${eventData.event} · ${eventData.process} · BGO=${s.ecalSumEGeV.toFixed(1)} HCAL=${s.hcalSumEGeV.toFixed(1)} GeV`
    : 'LEPACY / L3 R-PHI · NO EVENT LOADED';
  const footW = Math.min(w - pad * 2 - 70, ctx.measureText(footText).width + 6);
  ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
  ctx.fillRect(pad + 4, h - pad - footFont - 7, footW, footFont + 4);
  ctx.fillStyle = eventData ? '#15397a' : '#4a4a4a';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'bottom';
  ctx.fillText(footText, pad + 7, h - pad - 5, footW - 4);
  ctx.restore();

  // 8. Bottom-Right Vermilion-Red Coordinate Triad (x, y, z)
  const triadLen = Math.max(18, Math.min(30, w * 0.05));
  drawRedTriad(ctx, w - pad - triadLen - 16, h - pad - 16, triadLen);

  // Geant4 / EDM4hep event overlay
  if (eventData) {
    renderL3EventOverlay(
      ctx,
      {
        ...geom,
        rBP,
        rTECin,
        rTECout,
        rBGOin,
        rBGOout,
        rHCALin,
        rSupportIn,
        rSupportOut,
        rWedgeOut,
        rMuonOut,
      },
      eventData,
      options
    );
  }

  return geom;
}

function renderL3EventOverlay(ctx, g, eventData, options = {}) {
  const { showTracks = true, showCalo = true, showMuons = true } = options;
  const {
    pad,
    cx,
    cy,
    rBP,
    rTECin,
    rTECout,
    rBGOin,
    rBGOout,
    rHCALin,
    rSupportIn,
    rSupportOut,
    rWedgeOut,
    rMuonOut,
  } = g;

  const mapR = makePiecewiseRadialMap([
    [0, 0],
    [5.5, rBP],
    [8.5, rTECin],
    [49.5, rTECout],
    [52.0, rBGOin],
    [82.0, rBGOout],
    [88.0, rHCALin],
    [185.0, rSupportIn],
    [225.0, rSupportOut],
    [450.0, rWedgeOut],
    [550.0, rMuonOut],
  ]);

  ctx.save();
  ctx.beginPath();
  ctx.rect(pad, pad, ctx.canvas.clientWidth - pad * 2, ctx.canvas.clientHeight - pad * 2);
  ctx.clip();

  // 1. BGO crystal electromagnetic clusters (crisp green ink bars) & Uranium HCAL towers (vermilion/amber bars)
  if (showCalo) {
    const eRef = eventData.ecmGeV > 140 ? 45.0 : 28.0;
    const ecalPhi = aggregatePhiTowers(eventData.ecalTowers, 72);
    for (const tw of ecalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rSupportIn - rBGOin) * 0.72, eRef);
      drawRadialTower(ctx, cx, cy, rBGOin, hPx, tw.phi, Math.PI / 76, 'rgba(18, 152, 74, 0.85)', '#095c2b', 0.7);
    }

    const hcalPhi = aggregatePhiTowers(eventData.hcalTowers, 48);
    for (const tw of hcalPhi) {
      const hPx = scaleTowerHeight(tw.energyGeV, (rWedgeOut - rSupportOut) * 0.52, eRef);
      drawRadialTower(ctx, cx, cy, rSupportOut, hPx, tw.phi, Math.PI / 52, 'rgba(214, 62, 34, 0.78)', '#7d1808', 0.7);
    }
  }

  // 2. TEC charged tracks (technical blueprint cobalt blue, magenta, and red ink helices)
  if (showTracks) {
    for (const trk of eventData.tracks || []) {
      const col = trk.isMuon ? '#cc1414' : trk.pt > 6 ? '#0d47c8' : '#1b78d0';
      const lw = trk.isMuon ? 1.85 : trk.pt > 5 ? 1.45 : 1.05;
      drawTrackPolyline(ctx, trk.points, cx, cy, mapR, col, lw);
    }
  }

  // 3. Barrel Muon Spectrometer (MI/MM/MO) hits in the 16-wedge octant zone (crisp crimson dots)
  if (showMuons && eventData.muonHits?.length) {
    ctx.save();
    ctx.fillStyle = '#d41c1c';
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 0.7;
    for (const [xCm, yCm] of eventData.muonHits) {
      const [px, py] = projectXY(xCm, yCm, cx, cy, mapR);
      ctx.beginPath();
      ctx.arc(px, py, 2.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  }

  ctx.restore();
}

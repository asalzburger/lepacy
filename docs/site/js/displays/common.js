/**
 * Shared R-Phi physics-to-canvas projection & calorimeter tower helpers
 * for OPAL (GROPE), DELPHI (DELGRA), ALEPH (DALI), and L3 (REL3).
 */

/**
 * Build a piecewise-linear radial mapper: physical R (cm) -> canvas R (px).
 * Control points must be sorted ascending by physical radius: [[rCm, rPx], ...].
 */
export function makePiecewiseRadialMap(points) {
  return function mapR(rCm) {
    if (rCm <= points[0][0]) return points[0][1];
    for (let i = 1; i < points.length; i++) {
      const [r0, p0] = points[i - 1];
      const [r1, p1] = points[i];
      if (rCm <= r1) {
        const t = r1 > r0 ? (rCm - r0) / (r1 - r0) : 0;
        return p0 + t * (p1 - p0);
      }
    }
    const [rPrev, pPrev] = points[points.length - 2];
    const [rLast, pLast] = points[points.length - 1];
    const slope = rLast > rPrev ? (pLast - pPrev) / (rLast - rPrev) : 0;
    return pLast + (rCm - rLast) * slope;
  };
}

/**
 * Project a physics (xCm, yCm) point (+Y upward) into canvas coordinates (+Y downward)
 * using a radial mapper.
 */
export function projectXY(xCm, yCm, cx, cy, mapR) {
  const rCm = Math.hypot(xCm, yCm);
  if (rCm < 1e-6) return [cx, cy];
  const rPx = mapR(rCm);
  const scale = rPx / rCm;
  return [cx + xCm * scale, cy - yCm * scale];
}

/**
 * Collapse (phi, eta) towers into R-Phi azimuthal bars by summing energy per phiBin.
 */
export function aggregatePhiTowers(towers, nPhi = 72) {
  if (!towers || towers.length === 0) return [];
  const buckets = new Map();
  for (const t of towers) {
    const bin = t.phiBin ?? (Math.floor((((t.phi + Math.PI) / (2 * Math.PI)) * nPhi)) % nPhi);
    let b = buckets.get(bin);
    if (!b) {
      b = { phiBin: bin, energyGeV: 0, sinSum: 0, cosSum: 0, maxClusterId: t.clusterId ?? -1 };
      buckets.set(bin, b);
    }
    const e = t.energyGeV || 0;
    b.energyGeV += e;
    b.sinSum += e * Math.sin(t.phi);
    b.cosSum += e * Math.cos(t.phi);
  }
  const out = [];
  for (const b of buckets.values()) {
    if (b.energyGeV <= 0) continue;
    out.push({
      phiBin: b.phiBin,
      phi: Math.atan2(b.sinSum, b.cosSum),
      energyGeV: b.energyGeV,
    });
  }
  return out;
}

/**
 * Draw a radial calorimeter tower wedge protruding outward from rBasePx.
 * Physics phi is counter-clockwise from +X; canvas Y is inverted, so canvas angle = -phi.
 */
export function drawRadialTower(
  ctx,
  cx,
  cy,
  rBasePx,
  heightPx,
  phiRad,
  halfWidthRad,
  fillStyle,
  strokeStyle = null,
  lineWidth = 0.8
) {
  if (heightPx <= 0.5) return;
  const a0 = -(phiRad + halfWidthRad);
  const a1 = -(phiRad - halfWidthRad);
  const rOut = rBasePx + heightPx;

  ctx.beginPath();
  ctx.moveTo(cx + Math.cos(a0) * rBasePx, cy + Math.sin(a0) * rBasePx);
  ctx.lineTo(cx + Math.cos(a0) * rOut, cy + Math.sin(a0) * rOut);
  ctx.lineTo(cx + Math.cos(a1) * rOut, cy + Math.sin(a1) * rOut);
  ctx.lineTo(cx + Math.cos(a1) * rBasePx, cy + Math.sin(a1) * rBasePx);
  ctx.closePath();

  if (fillStyle) {
    ctx.fillStyle = fillStyle;
    ctx.fill();
  }
  if (strokeStyle) {
    ctx.strokeStyle = strokeStyle;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
}

/**
 * Draw a curved charged-particle helix polyline in canvas coordinates.
 */
export function drawTrackPolyline(ctx, points, cx, cy, mapR, strokeStyle, lineWidth = 1.35, dash = null) {
  if (!points || points.length < 2) return;
  ctx.save();
  ctx.strokeStyle = strokeStyle;
  ctx.lineWidth = lineWidth;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  if (dash) ctx.setLineDash(dash);

  ctx.beginPath();
  for (let i = 0; i < points.length; i++) {
    const [px, py] = projectXY(points[i][0], points[i][1], cx, cy, mapR);
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.stroke();
  ctx.restore();
}

/**
 * Sublinear tower height scaling so both 1 GeV soft showers and 45 GeV electrons look crisp.
 */
export function scaleTowerHeight(energyGeV, maxHeightPx, eRefGeV = 35.0) {
  if (energyGeV <= 0) return 0;
  // Blend linear + sqrt response for readable dynamic range
  const norm = Math.min(1.0, Math.pow(energyGeV / eRefGeV, 0.72));
  return Math.max(2.0, norm * maxHeightPx);
}

/**
 * Find the nearest DBSCAN calorimeter cluster or track to the hovered azimuth/radius for PROBE readout.
 */
export function findNearestObject(eventData, rCm, phiRad) {
  if (!eventData) return null;
  const wrapDphi = (a, b) => {
    let d = a - b;
    while (d > Math.PI) d -= 2 * Math.PI;
    while (d < -Math.PI) d += 2 * Math.PI;
    return Math.abs(d);
  };

  let best = null;
  let bestScore = Infinity;

  for (const [label, list] of [
    ['ECAL Cl', eventData.ecalClusters || []],
    ['HCAL Cl', eventData.hcalClusters || []],
  ]) {
    for (const c of list) {
      const dphi = wrapDphi(phiRad, c.phi);
      const dr = Math.abs(rCm - c.rCm);
      if (dphi < 0.14 && dr < 95) {
        const score = dphi * 100 + dr * 0.2;
        if (score < bestScore) {
          bestScore = score;
          best = `${label}#${c.id} E=${c.energyGeV.toFixed(1)} GeV (Et=${c.etGeV.toFixed(1)}, η=${c.eta.toFixed(2)}, ${c.nTowers} twr)`;
        }
      }
    }
  }

  if (best) return best;

  for (const trk of eventData.tracks || []) {
    const dphi = wrapDphi(phiRad, trk.phi);
    if (dphi < 0.08 && rCm < 240) {
      const score = dphi * 100;
      if (score < bestScore) {
        bestScore = score;
        const kind = trk.isMuon ? 'μ' : Math.abs(trk.pdg) === 11 ? 'e' : 'trk';
        const qStr = trk.charge > 0 ? '+' : '-';
        best = `${kind}${qStr}#${trk.id} pT=${trk.pt.toFixed(2)} GeV (p=${trk.p.toFixed(2)}, η=${trk.eta.toFixed(2)}, ${trk.nHits} hits)`;
      }
    }
  }

  return best;
}

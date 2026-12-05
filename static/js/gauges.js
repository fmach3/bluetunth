/**
 * gauges.js — BlueTunth Torque-style canvas gauge library
 * Classes: ArcGauge, BarGauge, GaugeGrid
 */

const _toRad = a => a * Math.PI / 180;

// ─────────────────────────────────────────────────────────────────────────────
// ArcGauge — sweeping arc with animated needle, glow, redline zone
// ─────────────────────────────────────────────────────────────────────────────
class ArcGauge {
  constructor(canvas, opts = {}) {
    this.cv  = typeof canvas === 'string' ? document.getElementById(canvas) : canvas;
    if (!this.cv) return;
    this.ctx = this.cv.getContext('2d');
    this.o   = Object.assign({
      min: 0, max: 100,
      startDeg: 225, sweepDeg: 270,
      warnAt: 0.72, dangerAt: 0.88,
      colNormal: '#00d4ff', colWarn: '#f5a623', colDanger: '#ff3b30',
      bgTrack: '#1c2333', trackW: 14,
      label: '', unit: '', decimals: 0,
      redlineFrom: null, ticks: 9,
      fontScale: 0.145,
    }, opts);
    this._val = this.o.min;
    this._anim = null;
    this.draw();
  }

  setValue(v, animate = true) {
    const clamped = Math.max(this.o.min, Math.min(this.o.max, v));
    if (!animate) { this._val = clamped; this.draw(); return; }
    cancelAnimationFrame(this._anim);
    const step = () => {
      const d = clamped - this._val;
      if (Math.abs(d) < 0.4) { this._val = clamped; this.draw(); return; }
      this._val += d * 0.2;
      this.draw();
      this._anim = requestAnimationFrame(step);
    };
    step();
  }

  draw() {
    if (!this.cv) return;
    const {cv, ctx, o} = this;
    const W = cv.width, H = cv.height;
    const cx = W / 2, cy = H / 2 + H * 0.04;
    const r  = Math.min(W, H) * 0.37;
    ctx.clearRect(0, 0, W, H);

    const sa   = _toRad(o.startDeg);
    const ea   = _toRad(o.startDeg + o.sweepDeg);
    const frac = (this._val - o.min) / (o.max - o.min);
    const col  = frac >= o.dangerAt ? o.colDanger : frac >= o.warnAt ? o.colWarn : o.colNormal;

    // bg track
    ctx.beginPath(); ctx.arc(cx, cy, r, sa, ea);
    ctx.strokeStyle = o.bgTrack; ctx.lineWidth = o.trackW; ctx.lineCap = 'round'; ctx.stroke();

    // redline zone
    if (o.redlineFrom !== null) {
      const rf = (o.redlineFrom - o.min) / (o.max - o.min);
      ctx.beginPath(); ctx.arc(cx, cy, r, sa + (ea-sa)*rf, ea);
      ctx.strokeStyle = 'rgba(255,59,48,0.28)'; ctx.lineWidth = o.trackW; ctx.lineCap = 'butt'; ctx.stroke();
    }

    // value arc + glow
    if (frac > 0.003) {
      const ve = sa + (ea - sa) * frac;
      ctx.beginPath(); ctx.arc(cx, cy, r, sa, ve);
      ctx.strokeStyle = col; ctx.lineWidth = o.trackW + 10; ctx.lineCap = 'round';
      ctx.globalAlpha = 0.15; ctx.stroke(); ctx.globalAlpha = 1;
      ctx.beginPath(); ctx.arc(cx, cy, r, sa, ve);
      ctx.strokeStyle = col; ctx.lineWidth = o.trackW; ctx.lineCap = 'round'; ctx.stroke();
    }

    // ticks
    const tr = r - o.trackW / 2 - 3;
    for (let i = 0; i <= o.ticks; i++) {
      const a = sa + (ea - sa) * (i / o.ticks);
      const major = i % Math.max(1, Math.round(o.ticks / 4)) === 0 || i === o.ticks;
      const len   = major ? 9 : 4;
      ctx.beginPath();
      ctx.moveTo(cx + (tr - len) * Math.cos(a), cy + (tr - len) * Math.sin(a));
      ctx.lineTo(cx + tr * Math.cos(a),          cy + tr * Math.sin(a));
      ctx.strokeStyle = major ? '#3d4f6b' : '#252f40';
      ctx.lineWidth = major ? 1.5 : 1; ctx.stroke();
    }

    // needle
    const na = sa + (ea - sa) * frac;
    const nr = r - o.trackW - 1;
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(na);
    ctx.beginPath(); ctx.moveTo(-6, 0); ctx.lineTo(nr, 0);
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
    ctx.shadowColor = col; ctx.shadowBlur = 8; ctx.lineCap = 'round'; ctx.stroke();
    ctx.restore();

    // center cap
    ctx.beginPath(); ctx.arc(cx, cy, 7, 0, Math.PI*2);
    ctx.fillStyle = '#2d3a50'; ctx.fill();
    ctx.beginPath(); ctx.arc(cx, cy, 3.5, 0, Math.PI*2);
    ctx.fillStyle = col; ctx.fill();

    // value number
    ctx.shadowColor = col; ctx.shadowBlur = 12;
    ctx.fillStyle = col;
    ctx.font = `bold ${Math.round(W * o.fontScale)}px 'Courier New',monospace`;
    ctx.textAlign = 'center';
    ctx.fillText(this._val.toFixed(o.decimals), cx, cy + r * 0.5);
    ctx.shadowBlur = 0;

    // unit
    if (o.unit) {
      ctx.fillStyle = '#5a6a84';
      ctx.font = `${Math.round(W * 0.065)}px sans-serif`;
      ctx.fillText(o.unit, cx, cy + r * 0.5 + Math.round(W * 0.085));
    }

    // label (top arc area)
    if (o.label) {
      ctx.fillStyle = '#8898aa';
      ctx.font = `600 ${Math.round(W * 0.063)}px sans-serif`;
      ctx.fillText(o.label.toUpperCase(), cx, cy - r * 0.68);
    }
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// BarGauge — center-zero horizontal bar (fuel trims, O2, timing)
// ─────────────────────────────────────────────────────────────────────────────
class BarGauge {
  constructor(canvas, opts = {}) {
    this.cv  = typeof canvas === 'string' ? document.getElementById(canvas) : canvas;
    if (!this.cv) return;
    this.ctx = this.cv.getContext('2d');
    this.o   = Object.assign({
      min: -25, max: 25, centerZero: true,
      colOk: '#34d399', colWarn: '#f59e0b', colDanger: '#ff3b30',
      warnAt: 10, dangerAt: 20,
      label: '', unit: '%', decimals: 1,
    }, opts);
    this._val = 0;
    this.draw();
  }

  setValue(v) { this._val = Math.max(this.o.min, Math.min(this.o.max, v)); this.draw(); }

  draw() {
    if (!this.cv) return;
    const {cv, ctx, o} = this;
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);

    const abs  = Math.abs(this._val);
    const col  = abs >= o.dangerAt ? o.colDanger : abs >= o.warnAt ? o.colWarn : o.colOk;
    const pad  = W * 0.07;
    const tw   = W - pad * 2;
    const th   = H * 0.22;
    const ty   = H * 0.44;

    // bg
    ctx.fillStyle = '#1c2333';
    ctx.beginPath();
    ctx.roundRect(pad, ty, tw, th, th/2);
    ctx.fill();

    // fill from center
    if (o.centerZero) {
      const cx = pad + tw * (-o.min) / (o.max - o.min);
      const fw = (abs / (this._val >= 0 ? o.max : -o.min)) * tw * 0.5;
      const fx = this._val >= 0 ? cx : cx - fw;
      if (fw > 1) {
        ctx.fillStyle = col; ctx.globalAlpha = 0.85;
        ctx.beginPath(); ctx.roundRect(fx, ty, fw, th, 2); ctx.fill();
        ctx.globalAlpha = 1;
      }
      // center line
      ctx.beginPath(); ctx.moveTo(cx, ty-2); ctx.lineTo(cx, ty+th+2);
      ctx.strokeStyle = '#3d4f6b'; ctx.lineWidth = 1.5; ctx.stroke();
    } else {
      const fw = tw * (this._val - o.min) / (o.max - o.min);
      ctx.fillStyle = col; ctx.beginPath();
      ctx.roundRect(pad, ty, fw, th, th/2); ctx.fill();
    }

    // value
    const sign = this._val > 0 ? '+' : '';
    ctx.fillStyle = col;
    ctx.font = `bold ${Math.round(H * 0.3)}px 'Courier New',monospace`;
    ctx.textAlign = 'center';
    ctx.shadowColor = col; ctx.shadowBlur = 8;
    ctx.fillText(`${sign}${this._val.toFixed(o.decimals)}${o.unit}`, W/2, ty - 4);
    ctx.shadowBlur = 0;

    // label
    ctx.fillStyle = '#5a6a84';
    ctx.font = `600 ${Math.round(H * 0.155)}px sans-serif`;
    ctx.fillText(o.label.toUpperCase(), W/2, H - 3);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// PID → gauge ID mapping (used by dashboard to route incoming data)
// ─────────────────────────────────────────────────────────────────────────────
const PID_GAUGE_MAP = {
  '010C': 'rpm',    '010D': 'speed',   '0111': 'throttle',
  '0104': 'load',   '010B': 'boost',   '0105': 'coolant',
  '015C': 'oiltemp','0142': 'volts',   '010E': 'timing',
  '0106': 'stft1',  '0107': 'ltft1',   '012F': 'fuel',
  '0110': 'maf',    '010F': 'iat',     '015E': 'fuelrate',
};

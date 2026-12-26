'use strict';
// The timeline under the player: a marker lane (flags you drag to move, double-click to add, select + Delete to remove)
// over a scrub bar with frame ticks, keys (diamonds), failing gate frames (red) and the cursor. Drag on the bar to scrub.
(function () {
  const AF = window.AF;
  const LANE = 22, PAD = 10;
  const MCOL = { Hit: '#ff6b6b', FootL: '#f39acb', FootR: '#6fb6ff', Land: '#ffb547', Release: '#7be0a5', Sound: '#c39bff', VFX: '#ffd24a' };

  class Timeline {
    // opts: {frames, loop, keys: [{f, interp}], bad: {frame: [gate]}, markers: [{name, frame}], editable (bool or () => bool),
    //        onSeek(f), onMarkerMove(m, to), onMarkerAdd(f), onSelect(m|null)}
    constructor(canvas, opts) {
      this.c = canvas; this.o = opts; this.cursor = 0; this.sel = null; this.drag = null; this.highlight = null;
      this.down = this.down.bind(this); this.move = this.move.bind(this); this.up = this.up.bind(this);
      canvas.addEventListener('mousedown', this.down);
      canvas.addEventListener('dblclick', (ev) => this.dbl(ev));
      window.addEventListener('mousemove', this.move);
      window.addEventListener('mouseup', this.up);
    }
    destroy() { window.removeEventListener('mousemove', this.move); window.removeEventListener('mouseup', this.up); }
    set(opts) { Object.assign(this.o, opts); this.draw(); }
    dpr() { return window.devicePixelRatio || 1; }
    editable() { return typeof this.o.editable === 'function' ? !!this.o.editable() : !!this.o.editable; }
    x(f) { const d = this.dpr(); return PAD * d + (f / Math.max(this.o.frames, 1e-6)) * (this.c.width - 2 * PAD * d); }
    f(px) { const d = this.dpr(); return AF.clamp((px - PAD * d) / (this.c.width - 2 * PAD * d) * this.o.frames, 0, this.o.frames); }
    px(ev) { return AF.R.eventPx(this.c, ev); }
    markerAt(px, py) {
      if (py > LANE * this.dpr()) return null;
      let best = null, bd = 9 * this.dpr();
      for (const m of this.o.markers || []) { const d = Math.abs(this.x(m.frame) - px); if (d < bd) { bd = d; best = m; } }
      return best;
    }
    down(ev) {
      if (ev.button !== 0) return;
      const [px, py] = this.px(ev);
      const m = this.markerAt(px, py);
      if (m) {
        this.sel = m;
        if (this.o.onSelect) this.o.onSelect(m);
        if (this.editable()) this.drag = { kind: 'marker', m, from: m.frame, to: m.frame };
        this.draw();
        return;
      }
      this.drag = { kind: 'seek' };
      this.o.onSeek(this.snap(this.f(px), ev));
    }
    snap(f, ev) { return ev.shiftKey ? Math.round(f * 2) / 2 : Math.round(f); }
    move(ev) {
      if (!this.drag) return;
      const [px] = this.px(ev);
      if (this.drag.kind === 'seek') { this.o.onSeek(this.snap(this.f(px), ev)); return; }
      this.drag.to = this.snap(this.f(px), ev);
      this.draw();
    }
    up() {
      const d = this.drag;
      this.drag = null;
      if (d && d.kind === 'marker' && d.to !== d.from && this.o.onMarkerMove) this.o.onMarkerMove(d.m, d.to);
      else if (d && d.kind === 'marker') this.draw();
    }
    dbl(ev) {
      const [px, py] = this.px(ev);
      if (py <= LANE * this.dpr() && this.editable() && this.o.onMarkerAdd && !this.markerAt(px, py)) this.o.onMarkerAdd(Math.round(this.f(px)));
    }
    setCursor(f) { this.cursor = f; this.draw(); }

    draw() {
      const c = this.c;
      AF.R.size(c);
      const g = c.getContext('2d'), d = this.dpr(), W = c.width, H = c.height, o = this.o, n = o.frames;
      g.clearRect(0, 0, W, H);
      g.font = `${Math.round(10 * d)}px system-ui, sans-serif`;
      const lane = LANE * d, top = lane + 2 * d, bot = H - 14 * d;
      g.fillStyle = '#20232b'; g.fillRect(0, 0, W, lane);
      // failing frames
      for (const [fr, gates] of Object.entries(o.bad || {})) {
        const f = +fr, hl = this.highlight && this.highlight.has(f);
        g.fillStyle = hl ? 'rgba(255,93,93,0.85)' : `rgba(255,93,93,${Math.min(0.25 + 0.15 * gates.length, 0.6)})`;
        g.fillRect(this.x(f - 0.5), top, Math.max(this.x(f + 0.5) - this.x(f - 0.5), 2), bot - top);
      }
      // ticks
      const every = n > 120 ? 10 : n > 40 ? 5 : 1;
      g.strokeStyle = '#3a3f4d'; g.fillStyle = '#7d8596'; g.lineWidth = 1;
      for (let k = 0; k <= Math.floor(n); k++) {
        const x = Math.round(this.x(k)) + 0.5, big = k % every === 0;
        g.beginPath(); g.moveTo(x, big ? top : bot - 6 * d); g.lineTo(x, bot); g.stroke();
        if (big) g.fillText(String(k), x - 3 * d, H - 3 * d);
      }
      // keys
      for (const k of o.keys || []) {
        const x = this.x(k.f), y = (top + bot) / 2, r = 4 * d;
        g.beginPath(); g.moveTo(x, y - r); g.lineTo(x + r, y); g.lineTo(x, y + r); g.lineTo(x - r, y); g.closePath();
        g.fillStyle = k.interp === 'linear' ? '#7be0a5' : k.interp === 'constant' ? '#ffb547' : '#c9d1dc';
        g.fill();
      }
      // markers
      for (const m of o.markers || []) {
        const dragging = this.drag && this.drag.kind === 'marker' && this.drag.m === m;
        const f = dragging ? this.drag.to : m.frame, x = this.x(f), col = MCOL[m.name] || '#9fb3c8';
        g.strokeStyle = col; g.lineWidth = (this.sel === m ? 2.5 : 1.5) * d;
        g.beginPath(); g.moveTo(x, 2 * d); g.lineTo(x, bot); g.stroke();
        g.fillStyle = col;
        g.fillRect(x, 2 * d, g.measureText(m.name).width + 6 * d, 12 * d);
        g.fillStyle = '#111'; g.fillText(m.name, x + 3 * d, 11 * d);
        if (dragging) { g.fillStyle = col; g.fillText(String(f), x + 3 * d, lane + 12 * d); }
      }
      // cursor
      const x = this.x(this.cursor);
      g.strokeStyle = '#ffffff'; g.lineWidth = 1.5 * d;
      g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke();
    }
  }
  AF.Timeline = Timeline;
  AF.MARKER_COLORS = MCOL;
})();

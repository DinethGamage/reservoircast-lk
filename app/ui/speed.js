/*
  Keeps the 3D parts smooth on slow computers, for example a laptop on battery.
  It measures the time after every drawing. If drawing is slow, it makes the picture a little less sharp.
*/
class SpeedGuard {
  constructor(renderer, resize, lowest) {
    this.renderer = renderer;
    this.resize = resize;
    this.lowest = lowest;                             // never less sharp than this
    this.best = this.ratio = Math.min(window.devicePixelRatio, 2);
    this.times = [];
    this.start = performance.now() + 1500;            // the first moments are always slow, do not count them
    this.last = null;
    this.slow = false;
    renderer.setPixelRatio(this.ratio);
  }

  /* Call at the start of every frame. drew = did the frame before this one draw anything? */
  frame(time, drew) {
    if (drew && this.last !== null && time > this.start) this.times.push(time - this.last);
    this.last = time;
    if (this.times.length < 8) return;
    const middle = this.times.sort((a, b) => a - b)[4];
    this.times = [];
    if (middle < 45 || this.ratio <= this.lowest) return;   // 45 ms = about 22 pictures in a second
    this.slow = true;
    this.ratio = Math.max(this.lowest, this.ratio * (middle > 120 ? 0.5 : 0.75));
    this.renderer.setPixelRatio(this.ratio);
    this.resize();
  }

  /* When nothing moves, one sharp picture is enough. Returns true if that picture must be drawn now. */
  sharpen(on) {
    if (!this.slow || on === Boolean(this.isSharp)) return false;
    this.isSharp = on;
    this.renderer.setPixelRatio(on ? this.best : this.ratio);
    return on;
  }
}

/* Adapted from Bencho (blocks/wake-slider/WakeSlider.tsx), (c) 2026 Lorenzo Cabra, MIT. See LICENSE. */
import { useEffect, useRef } from "react";
const H = 20; // a bar at rest, px
const GAP = 4; // bar pitch minus its width
const BAR = 3;
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
export function WakeSlider({
  value,
  min,
  max,
  step = 1,
  unit = "",
  label,
  onChange,
  bars = 36,
  wake = 60,
}: {
  value: number;
  min: number;
  max: number;
  step?: number;
  unit?: string;
  label: string;
  onChange: (v: number) => void;
  bars?: number;
  wake?: number;
}) {
  const n = Math.round(clamp(bars, 12, 64));
  const frOf = (v: number) => clamp((v - min) / (max - min), 0, 1);
  const digits = (String(step).split(".")[1] || "").length;
  const track = useRef<HTMLDivElement | null>(null);
  const els = useRef<(HTMLSpanElement | null)[]>([]);
  const st = useRef({
    energy: new Float32Array(n),
    down: false,
    lastX: 0,
    lastT: 0,
    speed: 0,
    raf: 0,
    at: frOf(value), // the value as a fraction, without React in the way
    lastBar: -1,
  });
  st.current.at = frOf(value);
  const knob = useRef(wake);
  knob.current = wake;
  useEffect(() => {
    st.current.energy = new Float32Array(n);
  }, [n]);
  const loop = () => {
    const s = st.current;
    if (s.raf) return;
    let prev = performance.now();
    const run = (now: number) => {
      const dt = Math.min(0.05, (now - prev) / 1000);
      prev = now;
      let live = false;
      const fall = Math.exp(-dt * 6.5);
      for (let i = 0; i < s.energy.length; i++) {
        s.energy[i] *= fall;
        if (s.energy[i] < 0.002) s.energy[i] = 0;
        else live = true;
        const b = els.current[i];
        if (b) b.style.transform = `scaleY(${(1 + s.energy[i] * 1.6).toFixed(3)})`;
      }
      s.raf = live || s.down ? requestAnimationFrame(run) : 0;
    };
    s.raf = requestAnimationFrame(run);
  };
  useEffect(() => () => cancelAnimationFrame(st.current.raf), []);
  const to = (f: number, speed: number) => {
    const s = st.current;
    f = clamp(f, 0, 1);
    const from = s.at;
    s.at = f;
    const a = Math.round(from * (n - 1)), b = Math.round(f * (n - 1));
    const push = (1 - Math.exp(-speed / 900)) * (knob.current / 60);
    const lo = Math.min(a, b), hi = Math.max(a, b);
    for (let i = lo; i <= hi; i++) s.energy[i] = Math.max(s.energy[i], push);
    if (b !== s.lastBar) {
      s.lastBar = b;
    }
    onChange(+(min + Math.round((f * (max - min)) / step) * step).toFixed(digits));
    loop();
  };
  const frac = (clientX: number) => {
    const r = track.current!.getBoundingClientRect();
    return (clientX - r.left) / r.width;
  };
  const lit = Math.round(frOf(value) * (n - 1));
  return (
    <div className="wks">
      <div
        ref={track}
        className="wks-track"
        role="slider"
        tabIndex={0}
        aria-label={label}
        aria-valuemin={min}
        aria-valuemax={max}
        aria-valuenow={value}
        style={{ width: n * (BAR + GAP) - GAP, height: H * 2.6 }}
        onPointerDown={(e) => {
          const s = st.current;
          try { e.currentTarget.setPointerCapture(e.pointerId); } catch {  }
          s.down = true;
          s.lastX = e.clientX;
          s.lastT = performance.now();
          s.speed = 0;
          to(frac(e.clientX), 0);
        }}
        onPointerMove={(e) => {
          const s = st.current;
          if (!s.down) return;
          const now = performance.now();
          const dt = Math.max(0.008, (now - s.lastT) / 1000);
          const v = Math.abs(e.clientX - s.lastX) / dt;
          s.speed = s.speed * 0.5 + v * 0.5;
          s.lastX = e.clientX;
          s.lastT = now;
          to(frac(e.clientX), s.speed);
        }}
        onPointerUp={(e) => {
          st.current.down = false;
          try { e.currentTarget.releasePointerCapture(e.pointerId); } catch {  }
        }}
        onPointerCancel={() => { st.current.down = false; }}
        onKeyDown={(e) => {
          const by = step * (e.shiftKey ? 10 : 1);
          let next: number | null = null;
          if (e.key === "ArrowRight" || e.key === "ArrowUp") next = value + by;
          if (e.key === "ArrowLeft" || e.key === "ArrowDown") next = value - by;
          if (e.key === "Home") next = min;
          if (e.key === "End") next = max;
          if (next === null) return;
          e.preventDefault();
          to(frOf(next), 600);
        }}
      >
        {Array.from({ length: n }, (_, i) => (
          <span
            key={i}
            ref={(b) => { els.current[i] = b; }}
            className="wks-bar"
            data-on={(value > min && i <= lit) || undefined}
            style={{ height: H }}
          />
        ))}
      </div>
      <span className="wks-value">{value.toFixed(digits)}{unit}</span>
    </div>
  );
}

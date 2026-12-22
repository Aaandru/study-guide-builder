/* Adapted from Bencho (blocks/checklist/Checklist.tsx), (c) 2026 Lorenzo Cabra, MIT. See LICENSE.
   The block's box, tick and strike-through, driven by one spring, on a control the page owns. */
import { useEffect, useRef, useState } from "react";

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const springOf = (tune: number) => ({ k: 0.08 + (tune / 100) * 0.16, d: 0.62 + (tune / 100) * 0.2 });
const stillness = () => !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function useSpring(target: number, tune: number, instant: boolean) {
  const [at, setAt] = useState(target);
  const cur = useRef(target);
  const vel = useRef(0);
  useEffect(() => {
    if (instant) { cur.current = target; vel.current = 0; setAt(target); return; }
    if (cur.current === target && vel.current === 0) return;
    const { k, d } = springOf(tune);
    let prev = 0;
    let raf = 0;
    const tick = (t: number) => {
      const dt = prev ? clamp((t - prev) / 16.67, 0, 2.5) : 1;
      prev = t;
      vel.current += (target - cur.current) * k * dt;
      vel.current *= Math.pow(d, dt);
      cur.current += vel.current * dt;
      if (Math.abs(target - cur.current) < 0.002 && Math.abs(vel.current) < 0.002) {
        cur.current = target; vel.current = 0; setAt(target);
        return;
      }
      setAt(cur.current);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, tune, instant]);
  return at;
}

export function Tick({ on, round = false, side = 18 }: { on: boolean; round?: boolean; side?: number }) {
  const t = useSpring(on ? 1 : 0, 50, stillness());
  const held = clamp(t, 0, 1);
  const r = round ? side / 2 : side * 0.32;
  return (
    <span className="chk-box" aria-hidden="true" style={{ width: side, height: side, borderRadius: r }}>
      <span className="chk-fill" style={{ borderRadius: r, transform: `scale(${t.toFixed(4)})` }} />
      <svg className="chk-tick" viewBox="0 0 24 24">
        <path d="M6 12.4 L10.3 16.7 L18 7.6" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - held} />
      </svg>
    </span>
  );
}

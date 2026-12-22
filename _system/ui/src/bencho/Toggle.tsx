/* Adapted from Bencho (blocks/liq-toggle/Toggle.tsx), (c) 2026 Lorenzo Cabra, MIT. See LICENSE. */
import { useEffect, useMemo, useRef, useState } from "react";
import { animate, motion, useMotionValue, useSpring, useTransform, useVelocity } from "framer-motion";
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const TRACK = 46;
const THUMB = 18;
const PAD = (24 - THUMB) / 2;
const SHUT_X = PAD;
const OPEN_X = TRACK - THUMB - PAD;
const MID_X = (SHUT_X + OPEN_X) / 2;
export function Toggle({
  on,
  onChange,
  label,
  stretch = 36,
  speed = 50,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  label: string;
  stretch?: number;
  speed?: number;
}) {
  const [held, setHeld] = useState(false);
  const [hot, setHot] = useState(false);
  const rail = useRef<HTMLButtonElement | null>(null);
  const grip = useRef<{ id: number; grab: number | null; moved: boolean } | null>(null);
  const x = useMotionValue<number>(on ? OPEN_X : SHUT_X);
  const vel = useVelocity(x);
  const eased = useSpring(vel, { stiffness: 380, damping: 34, mass: 0.6 });
  const lengthen = (v: number) =>
    1 + Math.min(0.4, Math.abs(v) / 600) * (clamp(stretch, 0, 100) / 100);
  const swell = useSpring(hot ? 1.035 : 1, {
    stiffness: 380,
    damping: 34,
    mass: 0.6,
  });
  const wide = useTransform([eased, swell], ([v, s]: number[]) => lengthen(v) * s);
  const tall = useTransform([eased, swell], ([v, s]: number[]) => s / lengthen(v));
  const settle = useMemo(
    () => ({
      type: "spring" as const,
      stiffness: 170 - (50 - speed) * 1.1,
      damping: 21.5,
      mass: 0.9,
    }),
    [speed],
  );
  useEffect(() => {
    if (held) return;
    const run = animate(x, on ? OPEN_X : SHUT_X, settle);
    return () => run.stop();
  }, [on, held, x, settle]);
  const local = (clientX: number) => {
    const el = rail.current;
    if (!el) return 0;
    const b = el.getBoundingClientRect();
    const k = b.width / (el.offsetWidth || b.width) || 1;
    return (clientX - b.left) / k;
  };
  const down = (e: React.PointerEvent) => {
    grip.current = { id: e.pointerId, grab: null, moved: false };
    setHeld(true);
    try { rail.current?.setPointerCapture(e.pointerId); } catch {  }
  };
  const move = (e: React.PointerEvent) => {
    const g = grip.current;
    if (!g || g.id !== e.pointerId) return;
    const at = local(e.clientX);
    if (g.grab === null) g.grab = at - x.get();
    const next = clamp(at - g.grab, SHUT_X, OPEN_X);
    if (Math.abs(next - x.get()) > 0.4) g.moved = true;
    x.set(next);
    const past = next > MID_X;
    if (past !== on) { onChange(past); }
  };
  const up = (e: React.PointerEvent) => {
    const g = grip.current;
    if (!g) return;
    grip.current = null;
    try { rail.current?.releasePointerCapture?.(e.pointerId); } catch {  }
    if (!g.moved) { onChange(!on); }
    setHeld(false);
  };
  return (
    <div className="liq-well" style={{ "--liq-thumb": `${THUMB}px` } as React.CSSProperties}>
      <button
        ref={rail}
        className="liq-sw"
        data-on={on}
        role="switch"
        aria-checked={on}
        aria-label={label}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onPointerEnter={() => setHot(true)}
        onPointerLeave={() => setHot(false)}
        onKeyDown={(e) => {
          if (e.key !== " " && e.key !== "Enter") return;
          e.preventDefault();
          onChange(!on);
        }}
      >
        <span className="liq-sw-blobs" aria-hidden="true">
          <motion.span className="liq-thumb" style={{ x, scaleX: wide, scaleY: tall }} />
        </span>
      </button>
    </div>
  );
}

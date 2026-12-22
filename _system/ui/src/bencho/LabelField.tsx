/* Adapted from Bencho (blocks/label-input/LabelInput.tsx), (c) 2026 Lorenzo Cabra, MIT. See LICENSE.
   The block's lifting label and parting outline, drawn round a real input the page owns. */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Eye, EyeOff } from "lucide-react";

const H = 44;
const S = 0.78;
const IN = 0.75;
const R0 = 14;

export function LabelField({ input, label }: { input: HTMLInputElement; label: string }) {
  const always = input.type === "date" || !!input.placeholder;
  const secret = useRef(input.type === "password").current;
  const slot = useRef<HTMLSpanElement | null>(null);
  const box = useRef<HTMLDivElement | null>(null);
  const lab = useRef<HTMLLabelElement | null>(null);
  const [W, setW] = useState(220);
  const [lw, setLw] = useState(40);
  const [focus, setFocus] = useState(false);
  const [filled, setFilled] = useState(input.value.length > 0);
  const [show, setShow] = useState(false);

  useLayoutEffect(() => {
    slot.current!.appendChild(input);
    input.classList.add("lbi-field");
    const sync = () => setFilled(input.value.length > 0);
    const inn = () => setFocus(true);
    const out = () => { setFocus(false); sync(); };
    input.addEventListener("input", sync);
    input.addEventListener("focus", inn);
    input.addEventListener("blur", out);
    const ro = new ResizeObserver(() => {
      setW(box.current!.offsetWidth);
      setLw(lab.current!.offsetWidth);
    });
    ro.observe(box.current!);
    return () => {
      ro.disconnect();
      input.removeEventListener("input", sync);
      input.removeEventListener("focus", inn);
      input.removeEventListener("blur", out);
    };
  }, [input]);
  useEffect(() => { if (secret) input.type = show ? "text" : "password"; }, [show, secret, input]);

  const up = focus || filled || always;
  const lx = R0 + 4;
  const x0 = Math.max(R0 * 0.6, lx - 5);
  const x1 = lx + lw * S + 5;
  const a = R0 - IN, R = W - IN, B = H - IN, mid = W / 2, nm = (x0 + x1) / 2;
  const right = `M${x1},${IN} L${W - R0},${IN} A${a},${a} 0 0 1 ${R},${R0} L${R},${H - R0} A${a},${a} 0 0 1 ${W - R0},${B} L${mid},${B}`;
  const left = `M${x0},${IN} L${R0},${IN} A${a},${a} 0 0 0 ${IN},${R0} L${IN},${H - R0} A${a},${a} 0 0 0 ${R0},${B} L${mid},${B}`;
  return (
    <div className="lbi" data-up={up} data-focus={focus} data-filled={filled}>
      <div ref={box} className="lbi-box" style={{ height: H, borderRadius: R0, "--lbi-x": `${lx}px` } as React.CSSProperties}>
        <svg className="lbi-ring" width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          <path d={right} />
          <path d={left} />
          <path className="lbi-gap" d={`M${nm},${IN} L${x0},${IN}`} pathLength={1} />
          <path className="lbi-gap" d={`M${nm},${IN} L${x1},${IN}`} pathLength={1} />
        </svg>
        <label className="lbi-label" ref={lab} htmlFor={input.id || undefined} onClick={() => input.focus()}>
          {[...label].map((ch, i) => <span key={i} style={{ "--i": i } as React.CSSProperties}>{ch}</span>)}
        </label>
        <span ref={slot} />
        {secret && (
          <button className="lbi-eye" type="button" data-show={show} onPointerDown={(e) => e.preventDefault()}
            onClick={() => setShow((v) => !v)} aria-label={show ? "Hide key" : "Show key"}>
            <Eye size={16} strokeWidth={2} aria-hidden="true" />
            <EyeOff size={16} strokeWidth={2} aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  );
}

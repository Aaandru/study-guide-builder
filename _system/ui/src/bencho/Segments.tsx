/* Adapted from Bencho (the segmented control in blocks/budget-donut/BudgetDonut.tsx),
   (c) 2026 Lorenzo Cabra, MIT. See LICENSE. */
import { useId } from "react";
import { motion } from "framer-motion";

export function Segments({ options, value, label, onPick }: {
  options: { value: string; label: string }[]; value: string; label: string; onPick: (v: string) => void;
}) {
  const uid = useId();
  const move = (e: React.KeyboardEvent, i: number) => {
    const by = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!by) return;
    e.preventDefault();
    const n = (i + by + options.length) % options.length;
    onPick(options[n].value);
    (e.currentTarget.parentElement!.children[n] as HTMLElement).focus();
  };
  return (
    <div className="bdg bdg-bare">
      <div className="bdg-seg" role="radiogroup" aria-label={label}>
        {options.map((o, i) => (
          <button key={o.value} type="button" role="radio" aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1}
            className="bdg-seg-opt" onClick={() => onPick(o.value)} onKeyDown={(e) => move(e, i)}>
            {o.value === value && <motion.span layoutId={`${uid}-thumb`} className="bdg-seg-thumb" transition={{ type: "spring", stiffness: 380, damping: 39 }} />}
            <span className="bdg-seg-text">{o.label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/* The icon of shadcn/ui's "Mode Toggle", MIT, see LICENSE. https://github.com/shadcn-ui/ui
   Sun and Moon are lucide icons (ISC). Tailwind classes written out in shadcn.css. */
import { Moon, Sun } from "lucide-react";

export function ThemeIcon({ dark, size = 19 }: { dark: boolean; size?: number }) {
  return (
    <span className="sc-mode" data-dark={dark || undefined}>
      <Sun size={size} strokeWidth={1.8} />
      <Moon size={size} strokeWidth={1.8} />
    </span>
  );
}

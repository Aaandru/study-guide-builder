/* shadcn/ui "Sonner", MIT, see LICENSE. https://github.com/shadcn-ui/ui
   Built on sonner (MIT). Changed here: theme passed in, colours from app.css, plain messages only. */
import { Toaster as Sonner, type ToasterProps } from "sonner";
import type { CSSProperties } from "react";

export { toast } from "sonner";

export function Toaster(props: ToasterProps) {
  return (
    <Sonner className="toaster" style={{
      "--normal-bg": "var(--fill-on)", "--normal-text": "var(--fill-slab)", "--normal-border": "transparent",
      "--border-radius": "18px",
    } as CSSProperties} toastOptions={{ classNames: { toast: "sc-toast" } }} {...props} />
  );
}

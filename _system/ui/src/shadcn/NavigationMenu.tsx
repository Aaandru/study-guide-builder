/* shadcn/ui "Navigation Menu" (Base UI version), MIT, see LICENSE. https://github.com/shadcn-ui/ui
   Changed here: links only (no drop-down panel), Tailwind classes written out in shadcn.css. */
import { NavigationMenu as NavigationMenuPrimitive } from "@base-ui/react/navigation-menu";
import type { ComponentPropsWithRef } from "react";

const cx = (...names: unknown[]) => names.filter((n) => typeof n === "string" && n).join(" ");

export function NavigationMenu({ className, ...props }: NavigationMenuPrimitive.Root.Props) {
  return <NavigationMenuPrimitive.Root data-slot="navigation-menu" className={cx("sc-nav", className)} {...props} />;
}
export function NavigationMenuList({ className, ...props }: ComponentPropsWithRef<typeof NavigationMenuPrimitive.List>) {
  return <NavigationMenuPrimitive.List data-slot="navigation-menu-list" className={cx("sc-nav-list", className)} {...props} />;
}
export function NavigationMenuItem({ className, ...props }: ComponentPropsWithRef<typeof NavigationMenuPrimitive.Item>) {
  return <NavigationMenuPrimitive.Item data-slot="navigation-menu-item" className={cx("sc-nav-item", className)} {...props} />;
}
export function NavigationMenuLink({ className, ...props }: NavigationMenuPrimitive.Link.Props) {
  return <NavigationMenuPrimitive.Link data-slot="navigation-menu-link" className={cx("sc-nav-link", className)} {...props} />;
}

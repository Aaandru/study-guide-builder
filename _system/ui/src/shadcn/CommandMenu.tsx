/* shadcn/ui "Command" and "Dialog" (Base UI version), MIT, see LICENSE. https://github.com/shadcn-ui/ui
   Built on cmdk (MIT). Changed here: joined into one menu with sub-lists and a Ctrl+K shortcut,
   Tailwind classes written out in shadcn.css. */
import { Dialog } from "@base-ui/react/dialog";
import { Command, defaultFilter } from "cmdk";
import { ChevronRight, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export interface CommandMenuAction {
  id: string;
  label: string;
  group?: string;
  /** Short name of a sub-list, shown above the search box. */
  crumb?: string;
  keywords?: string[];
  action?: () => void;
  children?: CommandMenuAction[];
}

const OPEN_EVENT = "study:open-command-menu";
export function openCommandMenu() { window.dispatchEvent(new Event(OPEN_EVENT)); }

/* The id keeps every row unique; only the words people see are searched. */
const filter = (_id: string, search: string, words?: string[]) => defaultFilter((words || []).join(" "), search);

export function CommandMenu({ actions, placeholder }: { actions: CommandMenuAction[]; placeholder: string }) {
  const [open, setOpen] = useState(false);
  const [parentId, setParentId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const parent = actions.find((a) => a.id === parentId);

  function show(next: boolean) {
    if (next) { setParentId(null); setQuery(""); }
    setOpen(next);
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        show(!open);
      }
    };
    const onOpen = () => show(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener(OPEN_EVENT, onOpen); };
  }, [open]);
  useEffect(() => { list.current?.scrollTo(0, 0); }, [query, parentId]);

  function enter(id: string | null) { setParentId(id); setQuery(""); input.current?.focus(); }
  function pick(a: CommandMenuAction) {
    if (a.children) return enter(a.id);
    setOpen(false);
    a.action?.();
  }

  /* Typing on the first screen also searches inside the sub-lists. */
  const groups: [string, CommandMenuAction[]][] = [];
  const add = (name: string, rows: CommandMenuAction[]) => {
    const group = groups.find((g) => g[0] === name);
    if (group) group[1].push(...rows); else groups.push([name, [...rows]]);
  };
  if (parent) add(parent.crumb || parent.label, parent.children || []);
  else {
    actions.forEach((a) => add(a.group || "", [a]));
    if (query.trim()) actions.forEach((a) => { if (a.children) add(a.crumb || a.label, a.children); });
  }

  return (
    <Dialog.Root open={open} onOpenChange={show}>
      <Dialog.Portal>
        <Dialog.Backdrop data-slot="dialog-overlay" className="sc-overlay" />
        <Dialog.Popup data-slot="dialog-content" className="sc-dialog ui" initialFocus={input}>
          <Dialog.Title className="sc-sr">Go to</Dialog.Title>
          <Dialog.Description className="sc-sr">{placeholder}</Dialog.Description>
          <Command key={parentId || "home"} data-slot="command" className="sc-command" label="Go to" filter={filter} loop
            onKeyDown={(e) => { if (e.key === "Backspace" && !query && parent) { e.preventDefault(); enter(null); } }}>
            {parent && (
              <div className="sc-crumbs">
                <button type="button" onClick={() => enter(null)}>Home</button>
                <ChevronRight size={14} aria-hidden="true" />
                <span>{parent.crumb || parent.label}</span>
              </div>
            )}
            <div data-slot="command-input-wrapper" className="sc-input-row">
              <Search size={18} aria-hidden="true" />
              <Command.Input ref={input} autoFocus data-slot="command-input" className="sc-input" placeholder={placeholder}
                value={query} onValueChange={setQuery} />
              <Dialog.Close className="sc-esc" aria-label="Close">Esc</Dialog.Close>
            </div>
            <Command.List ref={list} data-slot="command-list" className="sc-list">
              <Command.Empty data-slot="command-empty" className="sc-empty">No results found.</Command.Empty>
              {groups.map(([name, rows]) => (
                <Command.Group key={name} heading={name} data-slot="command-group" className="sc-group">
                  {rows.map((a) => (
                    <Command.Item key={a.id} value={a.id} keywords={[a.label, ...(a.keywords || [])]} onSelect={() => pick(a)}
                      data-slot="command-item" className="sc-item">
                      <span>{a.label}</span>
                      {a.children && <ChevronRight size={16} aria-hidden="true" />}
                    </Command.Item>
                  ))}
                </Command.Group>
              ))}
            </Command.List>
          </Command>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

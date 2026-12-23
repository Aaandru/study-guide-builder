/* Study Guides UI layer.
   app.js owns every question, score and saved byte; this file only draws. It finds the native
   controls app.js renders, puts a library component in front of each one, and passes every
   change back to the native control as an ordinary input/change event. If this file fails to
   load, the plain controls are still there and still work. */
import { type ReactElement, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { flushSync } from "react-dom";
import { MotionConfig } from "framer-motion";
import { BorderBeam } from "border-beam";
import { ThinkingOrb, type OrbState } from "thinking-orbs";
import { Toggle } from "./bencho/Toggle";
import { WakeSlider } from "./bencho/WakeSlider";
import { LabelField } from "./bencho/LabelField";
import { Segments } from "./bencho/Segments";
import { Tick } from "./bencho/Tick";
import { ScoreDonut } from "./bencho/ScoreDonut";
import { TestBars } from "./bencho/TestBars";
import { play, type SoundName } from "./bencho/sounds";
import { CommandMenu, openCommandMenu, type CommandMenuAction } from "./shadcn/CommandMenu";
import { NavigationMenu, NavigationMenuItem, NavigationMenuLink, NavigationMenuList } from "./shadcn/NavigationMenu";
import { ThemeIcon } from "./shadcn/ThemeIcon";
import { Toaster, toast } from "./shadcn/Toaster";
import { Search } from "lucide-react";
import "./bencho/Toggle.css";
import "./bencho/WakeSlider.css";
import "./bencho/LabelInput.css";
import "./bencho/Checklist.css";
import "./bencho/ScoreDonut.css";
import "./bencho/TestBars.css";
import "./shadcn/shadcn.css";
import "./ui.css";

const roots = new Map<HTMLElement, Root>();
function mount(host: HTMLElement, el: ReactElement) {
  host.classList.add("ui");
  const root = createRoot(host);
  roots.set(host, root);
  flushSync(() => root.render(<MotionConfig reducedMotion="user">{el}</MotionConfig>));
}
function hostAfter(node: Element, tag = "span") {
  const host = document.createElement(tag);
  node.after(host);
  return host;
}

/* app.js also sets .value and .checked from code, which fires no event. Watch the property on
   this one element so the component in front of it never shows a stale state. */
function watch(input: HTMLInputElement, prop: "value" | "checked", tell: () => void) {
  const d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, prop)!;
  Object.defineProperty(input, prop, {
    configurable: true,
    get() { return d.get!.call(this); },
    set(v) { d.set!.call(this, v); tell(); },
  });
  input.addEventListener("change", tell);
  input.addEventListener("input", tell);
}
function useNative<T>(input: HTMLInputElement, prop: "value" | "checked", read: () => T): T {
  const [v, set] = useState(read);
  useLayoutEffect(() => watch(input, prop, () => set(read())), [input]);
  return v;
}
const textOf = (n: Element | null | undefined) => (n?.textContent || "").trim();
function hide(input: HTMLInputElement) {
  input.classList.add("ui-native");
  input.tabIndex = -1;
  input.setAttribute("aria-hidden", "true");
}

/* ---------- components bound to a native control ---------- */
function NativeToggle({ input, label }: { input: HTMLInputElement; label: string }) {
  const on = useNative(input, "checked", () => input.checked);
  return <Toggle on={on} label={label} onChange={(v) => { if (v !== input.checked) input.click(); }} />;
}
function NativeSlider({ input, label, unit }: { input: HTMLInputElement; label: string; unit: string }) {
  const value = useNative(input, "value", () => Number(input.value) || Number(input.min) || 0);
  return (
    <WakeSlider value={value} min={Number(input.min)} max={Number(input.max)} step={Number(input.step) || 1}
      label={label} unit={unit} onChange={(v) => {
        if (v === Number(input.value)) return;
        input.value = String(v);
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }} />
  );
}
function NativeTick({ input }: { input: HTMLInputElement }) {
  const [on, set] = useState(input.checked);
  useEffect(() => {
    /* a radio is not told when a sibling takes its place, so listen on the document */
    const sync = () => set(input.checked);
    document.addEventListener("change", sync);
    watch(input, "checked", () => document.dispatchEvent(new Event("change")));
    return () => document.removeEventListener("change", sync);
  }, [input]);
  return <Tick on={on} round={input.type === "radio"} />;
}
function NativeSegments({ inputs, label }: { inputs: HTMLInputElement[]; label: string }) {
  const [value, set] = useState(inputs.find((i) => i.checked)?.value || "");
  return (
    <Segments label={label} value={value} options={inputs.map((i) => ({ value: i.value, label: textOf(i.parentElement) }))}
      onPick={(v) => { set(v); inputs.find((i) => i.value === v)!.click(); }} />
  );
}
function PopNumber({ text }: { text: string }) {
  return (
    <span aria-label={text} role="text">
      {[...text].map((ch, i) => (
        <span key={i} className="stb-digit" data-pop="" aria-hidden="true" style={{ "--i": i * 0.5 } as React.CSSProperties}>
          {ch === " " ? "\u00a0" : ch}
        </span>
      ))}
    </span>
  );
}

/* ---------- Libraries.dev: a beam round something the page owns, and the waiting orb ---------- */
function useTheme(): "dark" | "light" {
  const read = () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const [t, set] = useState<"dark" | "light">(read);
  useEffect(() => {
    const mo = new MutationObserver(() => set(read()));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);
  return t;
}
function Beam({ node, size, radius }: { node: HTMLElement; size: "line" | "pulse-inner"; radius: number }) {
  const slot = useRef<HTMLDivElement | null>(null);
  const theme = useTheme();
  useLayoutEffect(() => { slot.current!.appendChild(node); }, [node]);
  return (
    <BorderBeam size={size} theme={theme} borderRadius={radius} colorVariant="ocean" strength={0.8}>
      <div ref={slot} className="ui-slot" />
    </BorderBeam>
  );
}
function beam(node: HTMLElement, size: "line" | "pulse-inner", radius: number, cls: string) {
  const host = document.createElement("div");
  host.className = cls;
  node.replaceWith(host);
  mount(host, <Beam node={node} size={size} radius={radius} />);
}

/* ---------- find and dress ---------- */
const TOGGLES = "#a-weak, #cover-opts, #set-sounds, #set-game, .tech, .tr-sure, .ls-sure, #ar-sure";
const SLIDERS: Record<string, string> = { "a-count": "", "a-mins": " min", npd: "", ret: "" };
const fresh = <T extends HTMLElement>(sel: string) =>
  [...document.querySelectorAll<T>(sel)].filter((n) => !n.dataset.ui && (n.dataset.ui = "1"));

function fieldLabel(input: HTMLInputElement) {
  const lab = input.closest(".field")?.querySelector("label");
  if (lab) { lab.classList.add("ui-native"); return textOf(lab); }
  return input.getAttribute("aria-label") || input.title || input.placeholder || "Your answer";
}
function data<T>(host: HTMLElement): T { return JSON.parse(host.dataset.props || "{}") as T; }

function dress() {
  for (const [host, root] of roots) if (!host.isConnected) { roots.delete(host); queueMicrotask(() => root.unmount()); }

  fresh<HTMLInputElement>(TOGGLES).forEach((i) => {
    const label = textOf(i.closest("label"));
    hide(i);
    mount(hostAfter(i), <NativeToggle input={i} label={label} />);
  });
  fresh<HTMLInputElement>(".mcq-option-label input, .mode-card-label input, .mc").forEach((i) => {
    i.classList.add("ui-native");
    mount(hostAfter(i), <NativeTick input={i} />);
  });
  fresh<HTMLElement>(".pill-group").forEach((g) => {
    const inputs = [...g.querySelectorAll<HTMLInputElement>("input[type=radio]")];
    if (!inputs.length) return;
    g.classList.add("ui-native");
    inputs.forEach((i) => { i.tabIndex = -1; });
    g.setAttribute("aria-hidden", "true");
    mount(hostAfter(g, "div"), <NativeSegments inputs={inputs} label={textOf(g.closest("fieldset")?.querySelector("legend")).replace(/^\d+\.\s*/, "")} />);
  });
  Object.keys(SLIDERS).forEach((id) => fresh<HTMLInputElement>("#" + id).forEach((i) => {
    const label = textOf(i.closest(".field")?.querySelector("label") || i.closest("label"));
    hide(i);
    mount(hostAfter(i), <NativeSlider input={i} label={label} unit={SLIDERS[id]} />);
  }));
  fresh<HTMLInputElement>("#view input[type=text], #view input[type=password], #view input[type=date]").forEach((i) => {
    const label = fieldLabel(i);
    if (i.placeholder === label) i.placeholder = "";
    const host = document.createElement("div");
    host.className = "ui-field";
    host.style.cssText = i.style.cssText;
    i.style.cssText = "";
    const focused = document.activeElement === i;
    i.replaceWith(host);
    mount(host, <LabelField input={i} label={label} />);
    if (focused) i.focus();
  });
  fresh<HTMLElement>(".kpi-value").forEach((n) => {
    if (n.children.length) return;
    const text = n.textContent || "";
    n.textContent = "";
    mount(n, <PopNumber text={text} />);
  });

  fresh<HTMLElement>("[data-widget]").forEach((n) => {
    if (n.dataset.widget === "readiness") mount(n, <ScoreDonut title="Readiness" {...data<{ cats: { name: string; amount: number; of?: number; hue: string }[]; total: number }>(n)} />);
    if (n.dataset.widget === "tests") mount(n, <TestBars {...data<{ runs: { label: string; score: number; total: number; accuracy: number; speed: number }[] }>(n)} />);
    if (n.dataset.widget === "orb") mount(n, <Orb state={(n.dataset.state || "breathing") as OrbState} />);
  });

  fresh<HTMLElement>(".test-topbar").forEach((n) => beam(n, "line", 20, "ui-beam ui-beam-sticky"));
  fresh<HTMLElement>("#dash-test, #hub-new-course").forEach((n) => beam(n, "pulse-inner", 999, "ui-beam ui-beam-button"));

  fresh<HTMLElement>(".feedback-walkthrough").forEach((n) => {
    /* on the review screen every answer is marked at once; one sound for the test is played by app.js */
    if (n.closest(".tr-fb, .drill-sol")) sound(n.classList.contains("is-correct") ? "landed" : "bump");
  });
}
function Orb({ state }: { state: OrbState }) {
  return <ThinkingOrb state={state} size={20} theme={useTheme()} aria-hidden="true" />;
}

let sounds = false;
function sound(name: SoundName) { if (sounds) try { play(name); } catch { /* no audio device */ } }

/* ---------- shadcn/ui: the header and the two things that float over the page ---------- */
/* The links keep their class, href and data-view, so app.js marks the current one as before. */
function Nav({ links }: { links: { href: string; view: string; label: string }[] }) {
  return (
    <NavigationMenu render={<div />}>
      <NavigationMenuList>
        {links.map((l) => (
          <NavigationMenuItem key={l.view}>
            <NavigationMenuLink className="nav-link" href={l.href} data-view={l.view}>{l.label}</NavigationMenuLink>
          </NavigationMenuItem>
        ))}
      </NavigationMenuList>
    </NavigationMenu>
  );
}
function ThemeGlyph() { return <ThemeIcon dark={useTheme() === "dark"} size={19} />; }
let showCommands: (a: CommandMenuAction[]) => void = () => {};
function Floating() {
  const [actions, set] = useState<CommandMenuAction[]>([]);
  useLayoutEffect(() => { showCommands = set; }, []);
  return (
    <>
      <Toaster position="bottom-center" theme={useTheme()} />
      <CommandMenu actions={actions} placeholder="Go to a page, chapter or formula" />
    </>
  );
}
function chrome() {
  const nav = document.getElementById("nav");
  if (nav) {
    const links = [...nav.querySelectorAll<HTMLAnchorElement>("a")].map((a) => ({ href: a.getAttribute("href")!, view: a.dataset.view!, label: textOf(a) }));
    nav.textContent = "";
    mount(nav, <Nav links={links} />);
  }
  const glyph = document.getElementById("theme-toggle-icon");
  if (glyph) { glyph.textContent = ""; mount(glyph, <ThemeGlyph />); }
  const search = document.getElementById("search-btn");
  if (search) {
    search.hidden = false;
    mount(search.querySelector<HTMLElement>("span")!, <Search size={18} strokeWidth={1.8} />);
    search.addEventListener("click", () => openCommandMenu());
  }
  const layer = document.createElement("div");
  document.body.append(layer);
  mount(layer, <Floating />);
}
chrome();

(window as unknown as { StudyUI: unknown }).StudyUI = {
  sound,
  setSounds(on: boolean) { sounds = on; },
  toast(message: string) { toast(message, { duration: Math.max(2800, message.length * 55) }); },
  setCommands(actions: CommandMenuAction[]) { showCommands(actions); },
};

let queued = false;
new MutationObserver(() => {
  if (queued) return;
  queued = true;
  queueMicrotask(() => { queued = false; dress(); });
}).observe(document.getElementById("view")!, { childList: true, subtree: true });
document.addEventListener("click", (e) => {
  const t = e.target as Element;
  if (t.closest(".nav-link")) sound("step");
  else if (t.closest("[role=switch], [role=radio], .mcq-option-label, .choice-pill")) sound("tick");
});
dress();

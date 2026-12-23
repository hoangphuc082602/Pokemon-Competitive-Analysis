// ⓘ next to a heading (#212): one or two sentences on request, with a link to the full text on method.html. It opens on
// click, Enter or Space, never on hover: the bubble holds a link, and a touch screen has no hover.
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";

const EDGE = 16;   // px kept free on each side of the window

export interface InfoTipProps {
  /** What the tip is about: names the button ("About …") and the link ("Details: …"). */
  label: string;
  /** Where the full text is. */
  href: string;
  children: ReactNode;
}

export function InfoTip({ label, href, children }: InfoTipProps) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    // pointerdown: iOS sends no mouse event for a tap on plain text
    const outside = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);

  useLayoutEffect(() => {   // starts at the button, moved left as far as needed to stay inside the window
    const box = bubble.current;
    if (!open || !box) return;
    const place = () => {
      box.style.left = "0px";
      const over = box.getBoundingClientRect().right - (document.documentElement.clientWidth - EDGE);
      if (over > 0) box.style.left = `${-over}px`;
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [open]);

  return (
    <span ref={root} className="relative inline-block"
      onBlur={(e) => { if (e.relatedTarget && !root.current?.contains(e.relatedTarget)) setOpen(false); }}>
      <button ref={button} type="button" aria-label={`About ${label}`} aria-expanded={open} aria-controls={id}
        aria-describedby={`${id}-text`} onClick={() => setOpen((o) => !o)}
        className="flex size-10 cursor-pointer items-center justify-center rounded-full border-0 bg-transparent p-0 text-primary hover:bg-surface-2">
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7v.5" />
        </svg>
      </button>
      {/* always in the page, so aria-describedby has its text while the bubble is closed */}
      <span ref={bubble} id={id} hidden={!open}
        className="absolute top-full z-10 mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-r2 border border-border bg-surface p-3 text-label font-normal text-text shadow-menu">
        <span id={`${id}-text`}>{children}</span>{" "}
        <a className="text-primary" href={href} aria-label={`Details: ${label}`}>Details</a>
      </span>
    </span>
  );
}

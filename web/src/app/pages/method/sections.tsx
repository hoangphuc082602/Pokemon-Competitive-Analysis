// The building blocks of method.html: a page's part, one ⓘ anchor in it, and a titled paragraph group.
import type { ReactNode } from "react";
import type { MethodAnchor } from "../../links";

export const TEXT = "my-2 max-w-[75ch]";
export const B = ({ children }: { children: ReactNode }) => <strong className="text-text">{children}</strong>;

/** A part of the page with its own anchor; the heading takes the focus when a link opens the page there. */
export function Part({ id, title, children }: { id: MethodAnchor; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-10 scroll-mt-20">
      <h2 id={`${id}-title`} tabIndex={-1} className="mb-3 mt-0 text-section font-bold">{title}</h2>
      {children}
    </section>
  );
}

/** One anchor: the heading takes the focus when a link opens the page there. */
export function Topic({ id, title, children }: { id: MethodAnchor; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-6 scroll-mt-20">
      <h3 id={`${id}-title`} tabIndex={-1} className="mb-2 mt-0 text-sub font-bold">{title}</h3>
      {children}
    </section>
  );
}

export const Source = ({ title, children }: { title: string; children: ReactNode }) => (
  <>
    <h3 className="mb-1 mt-5 text-sub font-bold">{title}</h3>
    {children}
  </>
);

// Check&Ship's own hand-made marks, drawn in SVG so they stay sharp and take colour from the tokens.
// The idea: a shipping inspection. Stamps say "checked", tags hang on each agent, a dotted route
// connects the steps, a pen underlines what matters, and a faint pattern of our mark (two cells and the
// wall between them), ticks and crate corners marks each turn of the route through the sections.
import { useEffect } from "react";

// Render <InkFilter /> once per page; the other marks refer to its filters by id.
export function InkFilter() {
  return (
    <svg width="0" height="0" className="ink-defs" aria-hidden="true" focusable="false">
      <filter id="ink-rough">
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="7" result="noise" />
        <feDisplacementMap in="SourceGraphic" in2="noise" scale="2.2" xChannelSelector="R" yChannelSelector="G" result="rough" />
        <feComposite in="rough" in2="noise" operator="in" />
      </filter>
      <filter id="ink-soft">
        <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="1" seed="3" />
        <feDisplacementMap in="SourceGraphic" scale="1.4" />
      </filter>
    </svg>
  );
}

// The inspection route: one dashed line that runs through the background of every section.
// In a section it runs down one side margin; in the gap below it curves across to the other side,
// where the next section picks it up. Each crossing carries a small Check&Ship mark. It stays in the
// margins and gaps, never behind text. Put one inside each section, alternating `from`.
//   start: the hero (only the crossing, starting at a dot)   end: the last one (lands in the centre)
const MOTIFS = [
  // a tick in a circle
  <g key="t"><circle cx="18" cy="18" r="13" /><path d="M11 18.5 l4.5 4.5 l9 -10" /></g>,
  // our mark: two cells and the wall between them
  <g key="m" className="motif-fill"><rect x="7" y="13" width="8" height="10" /><rect x="17" y="9" width="2" height="18" /><rect x="21" y="13" width="8" height="10" /></g>,
  // a stamp ring
  <g key="r"><circle cx="18" cy="18" r="13" /><circle cx="18" cy="18" r="8" /><circle cx="18" cy="18" r="2" className="motif-fill" /></g>,
  // a crate corner (shipping)
  <g key="c"><rect x="7" y="7" width="22" height="22" rx="2" /><path d="M7 15 h22 M15 7 v22" /></g>,
];

export function Thread({ from = "left", start = false, end = false, mark = 0 }) {
  const path = end ? (from === "left" ? "M0 0 C 0 60, 50 40, 50 100" : "M100 0 C 100 60, 50 40, 50 100")
    : from === "left" ? "M0 0 C 0 55, 100 45, 100 100" : "M100 0 C 100 55, 0 45, 0 100";
  return (
    <div className={`thread thread-from-${from} ${start ? "thread-start" : ""} ${end ? "thread-end" : ""}`} aria-hidden="true">
      {!start && <span className="thread-v" />}
      <svg className="thread-x" viewBox="0 0 100 100" preserveAspectRatio="none"><path d={path} /></svg>
      {start && <span className="thread-dot" />}
      {!end && <svg className="thread-mark" viewBox="0 0 36 36">{MOTIFS[mark % MOTIFS.length]}</svg>}
    </div>
  );
}

// A round rubber stamp, slightly rotated, with uneven ink.
export function Stamp({ top, middle, bottom, className = "", id = "s" }) {
  return (
    <svg className={`stamp ${className}`} viewBox="0 0 160 160" role="img" aria-label={`${middle} stamp`}>
      <g filter="url(#ink-rough)">
        <circle cx="80" cy="80" r="74" fill="none" stroke="currentColor" strokeWidth="5" />
        <circle cx="80" cy="80" r="62" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path id={`${id}-top`} d="M 28 80 A 52 52 0 0 1 132 80" fill="none" />
        <path id={`${id}-bottom`} d="M 30 86 A 50 50 0 0 0 130 86" fill="none" />
        <text className="stamp-ring"><textPath href={`#${id}-top`} startOffset="50%" textAnchor="middle">{top}</textPath></text>
        <text className="stamp-ring"><textPath href={`#${id}-bottom`} startOffset="50%" textAnchor="middle">{bottom}</textPath></text>
        <rect x="14" y="66" width="132" height="30" className="stamp-band" stroke="currentColor" strokeWidth="3" />
        <text x="80" y="89" textAnchor="middle" className="stamp-word">{middle}</text>
      </g>
    </svg>
  );
}

// A pen underline under the words that matter. In the hero it draws on load; in a section it draws
// when the section scrolls into view (see .is-seen in landing.css). Without motion it is simply there.
export function Scribble({ children }) {
  return (
    <span className="scribble">
      {children}
      <svg className="scribble-line" viewBox="0 0 300 16" preserveAspectRatio="none" aria-hidden="true">
        <path pathLength="1" filter="url(#ink-soft)" d="M3 11 C 60 4, 120 13, 180 7 S 270 5, 297 9" />
        <path pathLength="1" filter="url(#ink-soft)" d="M18 14 C 90 9, 170 15, 285 11" />
      </svg>
    </span>
  );
}

// A hand-drawn tick.
export function Tick() {
  return (
    <svg className="tick" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path pathLength="1" filter="url(#ink-soft)" d="M3.5 13.2 C 5.5 14.6, 7.4 16.8, 9.2 19 C 12.4 12.6, 16 7.6, 20.8 4.2" />
    </svg>
  );
}

// The dotted inspection route that links the three steps (desktop only).
export function Route() {
  return (
    <svg className="route" viewBox="0 0 1000 60" preserveAspectRatio="none" aria-hidden="true">
      <path className="route-path" pathLength="1" d="M40 40 C 200 0, 300 70, 500 30 S 820 5, 960 38" />
      <circle cx="40" cy="40" r="6" />
      <circle cx="500" cy="30" r="6" />
      <circle cx="960" cy="38" r="6" />
    </svg>
  );
}

// Adds .is-seen to every [data-reveal] element the first time it scrolls into view.
// The hidden start state applies only while .js is set (added by this hook), so without script the page is complete.
export function useReveal(rootRef) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root || !("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    root.classList.add("js");
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("is-seen"); io.unobserve(e.target); }
    }), { rootMargin: "0px 0px -15% 0px", threshold: 0.12 });
    root.querySelectorAll("[data-reveal]").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [rootRef]);
}

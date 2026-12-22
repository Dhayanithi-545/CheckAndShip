// Check&Ship's own hand-made marks, drawn in SVG so they stay sharp and take colour from the tokens.
// The idea: a shipping inspection. Stamps say "checked", tags hang on each agent, a dotted route
// connects the steps, a pen underlines what matters, and a faint pattern of our mark (two cells and the
// wall between them), ticks and route dots sits behind the page.
import { useEffect, useRef } from "react";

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

// The background pattern. Two layers of the same tile: a faint one everywhere, and a stronger one
// seen only through a soft lens that follows the pointer. Both drift very slowly (transform only),
// and stand still for visitors who prefer reduced motion. Purely decorative.
export function Pattern() {
  const lens = useRef(null);
  useEffect(() => {
    const el = lens.current;
    if (!el || !window.matchMedia("(pointer: fine)").matches) return;
    let frame = 0;
    const move = (e) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        el.style.setProperty("--mx", `${e.clientX}px`);
        el.style.setProperty("--my", `${e.clientY}px`);
      });
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => { cancelAnimationFrame(frame); window.removeEventListener("pointermove", move); };
  }, []);
  return (
    <div className="pattern" aria-hidden="true">
      <div className="pattern-layer"><div className="pattern-tile" /></div>
      <div className="pattern-layer pattern-lens" ref={lens}><div className="pattern-tile" /></div>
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

// Check&Ship's own hand-made marks, drawn in SVG so they stay sharp and take colour from the tokens.
// The idea: a shipping inspection. Stamps say "checked", tags hang on each agent, a dotted route
// connects the steps, a pen underlines what matters. The ink edge comes from one SVG filter
// (turbulence + displacement), so each mark looks pressed by hand rather than drawn by a computer.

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

// A round rubber stamp, slightly rotated, with uneven ink.
export function Stamp({ top, middle, bottom, className = "" }) {
  return (
    <svg className={`stamp ${className}`} viewBox="0 0 160 160" role="img" aria-label={`${middle} stamp`}>
      <g filter="url(#ink-rough)">
        <circle cx="80" cy="80" r="74" fill="none" stroke="currentColor" strokeWidth="5" />
        <circle cx="80" cy="80" r="62" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path id="stamp-top" d="M 28 80 A 52 52 0 0 1 132 80" fill="none" />
        <path id="stamp-bottom" d="M 30 86 A 50 50 0 0 0 130 86" fill="none" />
        <text className="stamp-ring"><textPath href="#stamp-top" startOffset="50%" textAnchor="middle">{top}</textPath></text>
        <text className="stamp-ring"><textPath href="#stamp-bottom" startOffset="50%" textAnchor="middle">{bottom}</textPath></text>
        <rect x="14" y="66" width="132" height="30" fill="var(--color-paper)" stroke="currentColor" strokeWidth="3" />
        <text x="80" y="89" textAnchor="middle" className="stamp-word">{middle}</text>
      </g>
    </svg>
  );
}

// A pen underline under the words that matter.
export function Scribble({ children }) {
  return (
    <span className="scribble">
      {children}
      <svg className="scribble-line" viewBox="0 0 300 16" preserveAspectRatio="none" aria-hidden="true">
        <path filter="url(#ink-soft)" d="M3 11 C 60 4, 120 13, 180 7 S 270 5, 297 9" />
        <path filter="url(#ink-soft)" d="M18 14 C 90 9, 170 15, 285 11" opacity="0.55" />
      </svg>
    </span>
  );
}

// A hand-drawn tick.
export function Tick() {
  return (
    <svg className="tick" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path filter="url(#ink-soft)" d="M3.5 13.2 C 5.5 14.6, 7.4 16.8, 9.2 19 C 12.4 12.6, 16 7.6, 20.8 4.2" />
    </svg>
  );
}

// The dotted inspection route that links the three steps (desktop only).
export function Route() {
  return (
    <svg className="route" viewBox="0 0 1000 60" preserveAspectRatio="none" aria-hidden="true">
      <path d="M40 40 C 200 0, 300 70, 500 30 S 820 5, 960 38" />
      <circle cx="40" cy="40" r="6" />
      <circle cx="500" cy="30" r="6" />
      <circle cx="960" cy="38" r="6" />
    </svg>
  );
}

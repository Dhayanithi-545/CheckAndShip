// Check&Ship's own background: a field of characters on an 8 x 16 cell.
// It maps what we do: noisy, dense glyphs on the "raw" side (open rules, data anyone can reach),
// calm ruled rows on the "resolved" side (each row locked to its owner). The left edge stays quiet
// so text never sits on dense cells. 30 fps, a pointer lens, paused off screen, and a single still
// frame when the visitor prefers reduced motion. Colours come only from the CSS tokens.
import { useEffect, useRef } from "react";

const RAMP = " .:-=+*#%@";
const CELL_W = 8;
const CELL_H = 16;
const TONES = {
  paper: ["--color-glyph-1", "--color-glyph-2", "--color-glyph-3", "--color-glyph-4", "--color-accent-deep"],
  graphite: ["--color-graphite-glyph-1", "--color-graphite-glyph-2", "--color-graphite-glyph-3", "--color-accent-2"],
};

const smooth = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

export default function AsciiField({ tone = "paper", quietLeft = 0.42, className = "" }) {
  const ref = useRef(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas.getContext("2d");
    const style = getComputedStyle(canvas);
    const colors = TONES[tone].map((name) => style.getPropertyValue(name).trim());
    const font = style.getPropertyValue("--font-outlier").trim() || "monospace";
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pointer = { x: -9999, y: -9999 };
    let width = 0, height = 0, cols = 0, rows = 0, frame = 0, visible = true, last = 0, time = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const box = canvas.getBoundingClientRect();
      width = box.width;
      height = box.height;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.font = `12px ${font}`;
      ctx.textBaseline = "top";
      cols = Math.ceil(width / CELL_W);
      rows = Math.ceil(height / CELL_H);
    };

    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const u = c / cols;
          const raw = (Math.sin(c * 0.19 + time) * Math.cos(r * 0.41 - time * 0.6) + Math.sin((c + r) * 0.07 + time * 0.4)) / 2;
          let v = (raw + 1) / 2;
          const resolved = smooth(0.78, 0.96, u);                         // right edge: calm, ruled rows
          v = v * (1 - resolved) + (r % 3 === 0 ? 0.42 : 0.08) * resolved;
          v *= 0.12 + 0.88 * smooth(quietLeft - 0.1, quietLeft + 0.2, u); // left: quiet ground for the text
          const lens = Math.max(0, 1 - Math.hypot(c * CELL_W - pointer.x, r * CELL_H - pointer.y) / 150);
          v = Math.min(0.99, v + lens * 0.45);
          const i = Math.floor(v * RAMP.length);
          if (i < 1) continue;
          ctx.fillStyle = colors[Math.min(colors.length - 1, Math.floor(v * colors.length))];
          ctx.fillText(RAMP[i], c * CELL_W, r * CELL_H);
        }
      }
    };

    const loop = (now) => {
      frame = requestAnimationFrame(loop);
      if (!visible || now - last < 1000 / 30) return;
      time += (now - last || 33) / 2200;
      last = now;
      draw();
    };

    const onPointer = (e) => {
      const box = canvas.getBoundingClientRect();
      pointer.x = e.clientX - box.left;
      pointer.y = e.clientY - box.top;
    };

    resize();
    draw();
    const resizer = new ResizeObserver(() => { resize(); draw(); });
    resizer.observe(canvas);
    const watcher = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
    watcher.observe(canvas);
    if (!still) {
      window.addEventListener("pointermove", onPointer, { passive: true });
      frame = requestAnimationFrame(loop);
    }
    return () => {
      cancelAnimationFrame(frame);
      resizer.disconnect();
      watcher.disconnect();
      window.removeEventListener("pointermove", onPointer);
    };
  }, [tone, quietLeft]);

  return <canvas ref={ref} className={`field-canvas ${className}`} aria-hidden="true" />;
}

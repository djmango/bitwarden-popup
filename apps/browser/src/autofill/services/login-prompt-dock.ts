type Box = Pick<DOMRect, "left" | "right" | "top" | "bottom">;

// Reserve room for the open chooser as well as the first match. Try top-center
// first, move to a corner if occupied, then try the bottom edge. Never move the form.
export function loginPromptDock(width: number, height: number, controls: Box[]) {
  const gap = 8;
  const w = Math.min(280, Math.floor(width) - 2 * gap);
  const h = 106;
  if (w < 160 || height < h + 2 * gap) {
    return null;
  }
  for (const top of [12, Math.floor(height - h - 12)]) {
    for (const left of [Math.round((width - w) / 2), Math.floor(width - w - gap), gap]) {
      const clear = controls.every(
        (r) =>
          left + w + gap <= r.left ||
          left >= r.right + gap ||
          top + h + gap <= r.top ||
          top >= r.bottom + gap,
      );
      if (clear) {
        return { top, left, width: w };
      }
    }
  }
  return null;
}

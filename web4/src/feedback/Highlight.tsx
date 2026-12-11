import { X } from "lucide-react";
import { useRef, useState, type PointerEvent } from "react";

export type Box = { x: number; y: number; w: number; h: number };

const clamp = (n: number) => Math.min(1, Math.max(0, n));

/**
 * The picture's thumbnail: drag on it to draw one box around the problem, kept as fractions (0 to 1)
 * of the picture's width and height. × removes the picture; "Clear box" removes only the box.
 */
export function Highlight({ src, box, onBox, onRemove }: { src: string; box: Box | null; onBox: (box: Box | null) => void; onRemove: () => void }) {
  const area = useRef<HTMLDivElement>(null);
  const [start, setStart] = useState<{ x: number; y: number } | null>(null);

  const at = (e: PointerEvent) => {
    const r = area.current!.getBoundingClientRect();
    return { x: clamp((e.clientX - r.left) / r.width), y: clamp((e.clientY - r.top) / r.height) };
  };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    const p = at(e);
    setStart(p);
    onBox({ x: p.x, y: p.y, w: 0, h: 0 });
  };
  const move = (e: PointerEvent) => {
    if (!start) return;
    const p = at(e);
    onBox({ x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), w: Math.abs(p.x - start.x), h: Math.abs(p.y - start.y) });
  };
  const up = () => {
    if (!start) return;
    setStart(null);
    // A click without a drag draws nothing.
    if (box && (box.w < 0.01 || box.h < 0.01)) onBox(null);
  };

  return (
    <div className="space-y-1.5">
      <div className="relative overflow-hidden rounded-lg border border-line bg-surface-2">
        <div
          ref={area}
          data-testid="feedback-thumbnail"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
          className="relative cursor-crosshair touch-none select-none"
        >
          <img src={src} alt="Picture of this page" draggable={false} className="block max-h-48 w-full object-contain object-top" />
          {box && box.w > 0 && box.h > 0 && (
            <span
              aria-hidden
              className="pointer-events-none absolute rounded-sm border-2 border-primary bg-primary-soft"
              style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.w * 100}%`, height: `${box.h * 100}%` }}
            />
          )}
        </div>
        <button
          type="button"
          onClick={onRemove}
          aria-label="Remove the picture"
          className="absolute top-1.5 right-1.5 flex size-7 items-center justify-center rounded-full border border-line bg-surface text-ink-2 shadow-1 hover:text-ink"
        >
          <X className="size-4" aria-hidden />
        </button>
      </div>
      <div className="flex items-center justify-between gap-3 text-small">
        <span className="text-muted">Drag on the picture to point at the problem</span>
        {box && (
          <button type="button" onClick={() => onBox(null)} className="shrink-0 rounded-md px-1 font-medium text-ink hover:underline">
            Clear box
          </button>
        )}
      </div>
    </div>
  );
}

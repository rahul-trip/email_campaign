/**
 * A picture of the page behind the feedback panel, taken in the browser (modern-screenshot, MIT).
 * The library is loaded only when the camera is pressed, so the app's first load does not carry it.
 * The picture is the visible part of the page, at most 1600px wide, as WebP (JPEG where the
 * browser cannot write WebP), and well under the server's 1.5 MB.
 */
const MAX_WIDTH = 1600;
/** The server refuses over 1.5 MB of picture; stay clear of it. */
const MAX_BYTES = 1_200_000;

/** Elements marked with this attribute (the panel, its button) are left out of the picture. */
export const SKIP_ATTR = "data-feedback-skip";

const bytesOf = (dataUrl: string) => Math.floor(((dataUrl.length - dataUrl.indexOf(",") - 1) * 3) / 4);

function encode(canvas: HTMLCanvasElement): string | null {
  for (const quality of [0.85, 0.6, 0.4]) {
    let url = canvas.toDataURL("image/webp", quality);
    if (!url.startsWith("data:image/webp")) url = canvas.toDataURL("image/jpeg", quality);
    if (bytesOf(url) <= MAX_BYTES) return url;
  }
  return null;
}

/** Take the picture. Returns a data URL, or null when it could not be taken. */
export async function capturePage(): Promise<string | null> {
  try {
    const { domToCanvas } = await import("modern-screenshot");
    const width = window.innerWidth;
    const height = window.innerHeight;
    const scale = Math.min(1, MAX_WIDTH / width);
    const full = await domToCanvas(document.body, {
      scale,
      backgroundColor: getComputedStyle(document.body).backgroundColor || null,
      filter: (node) => !(node instanceof Element && node.hasAttribute(SKIP_ATTR)),
    });
    // Keep only what was on the screen: the part of the page from the scroll position down one window.
    const out = document.createElement("canvas");
    out.width = Math.round(width * scale);
    out.height = Math.round(height * scale);
    const ctx = out.getContext("2d");
    if (!ctx) return null;
    const ratio = full.width / document.body.scrollWidth || scale;
    ctx.drawImage(full, window.scrollX * ratio, window.scrollY * ratio, width * ratio, height * ratio, 0, 0, out.width, out.height);
    return encode(out);
  } catch {
    return null;
  }
}

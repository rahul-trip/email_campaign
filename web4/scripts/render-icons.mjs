// Renders the PNG fallbacks of the favicon from public/favicon.svg. Run by `uv run python -m
// scripts.theme` (never by hand): `node scripts/render-icons.mjs <tile colour> <stamp>`, from web4/.
//
// public/favicon-32.png is the mark on a clear ground; public/apple-touch-icon.png is the mark at
// three quarters of a 180px tile in the theme's tile colour (a phone's home screen). Each PNG
// carries the stamp in a `theme` text chunk, so `scripts.theme --check` can tell a stale one.
import { readFileSync, writeFileSync } from "node:fs";
import { crc32 } from "node:zlib";
import { chromium } from "@playwright/test";

const [tile, stamp] = process.argv.slice(2);
if (!tile || !stamp) throw new Error("usage: node scripts/render-icons.mjs <tile colour> <stamp>");
const svg = readFileSync("public/favicon.svg", "utf8");
const src = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;

/** The PNG with a `tEXt` chunk "theme" = stamp before its end. */
function stamped(png) {
  const data = Buffer.concat([Buffer.from("tEXt"), Buffer.from(`theme\0${stamp}`, "latin1")]);
  const chunk = Buffer.alloc(data.length + 8);
  chunk.writeUInt32BE(data.length - 4, 0);
  data.copy(chunk, 4);
  chunk.writeUInt32BE(crc32(data) >>> 0, data.length + 4);
  const end = png.length - 12; // IEND is the last chunk, always 12 bytes
  return Buffer.concat([png.subarray(0, end), chunk, png.subarray(end)]);
}

const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || "chrome" });
try {
  const page = await browser.newPage({ colorScheme: "light", deviceScaleFactor: 1 });
  for (const [file, size, mark, ground] of [
    ["public/favicon-32.png", 32, 32, "transparent"],
    ["public/apple-touch-icon.png", 180, 135, tile],
    ["public/icon-192.png", 192, 144, tile],
    ["public/icon-512.png", 512, 384, tile],
    // Maskable: the mark stays inside the central safe zone (a circle of 80% of the tile).
    ["public/icon-maskable-512.png", 512, 282, tile],
  ]) {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(
      `<body style="margin:0;display:grid;place-items:center;width:${size}px;height:${size}px;background:${ground}">` +
        `<img src="${src}" width="${mark}" height="${mark}"></body>`,
    );
    await page.locator("img").evaluate((img) => img.decode());
    const png = await page.screenshot({ omitBackground: ground === "transparent" });
    writeFileSync(file, stamped(png));
  }
} finally {
  await browser.close();
}

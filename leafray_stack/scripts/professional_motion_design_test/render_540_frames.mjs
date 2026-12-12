/**
 * Full 540-frame (18.000s @ 30fps, 1920x1080) deterministic WebGL2 + GSAP frame capture
 * for LEAFRAY — FROM CHAOS TO CREATION.
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("D:/LeafRayData/ag02/node_stack/node_modules/playwright-core");
const compDir = "D:/LeafRayData/ag02/professional_motion_design_test/chaos_to_creation";
const framesDir = "D:/LeafRayData/temp/motion_design_frames";
fs.mkdirSync(framesDir, { recursive: true });

const MIME = { ".html": "text/html", ".js": "application/javascript", ".ttf": "font/ttf" };
const srv = http.createServer((req, res) => {
  const rel = decodeURIComponent(req.url.split("?")[0].replace(/^\/+/, "") || "index.html");
  if (rel === "favicon.ico") { res.statusCode = 204; res.end(); return; }
  const fp = path.resolve(compDir, rel);
  if (!fp.startsWith(path.resolve(compDir)) || !fs.existsSync(fp)) { res.statusCode = 404; res.end(); return; }
  res.setHeader("Content-Type", MIME[path.extname(fp)] || "application/octet-stream");
  res.end(fs.readFileSync(fp));
});
await new Promise((r) => srv.listen(0, "127.0.0.1", r));
const port = srv.address().port;

const browser = await chromium.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  args: ["--headless=new", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--enable-webgl"],
});
const totalFrames = 540;
const fps = 30;
const tStart = Date.now();
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 7, g: 9, b: 14, a: 255 } });
  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: "load" });
  for (let i = 0; i < totalFrames; i++) {
    const sec = i / fps;
    await page.evaluate(async (t) => {
      await document.fonts.ready;
      window.__timelines.root.seek(t, false);
    }, sec);
    const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
    fs.writeFileSync(path.join(framesDir, `f_${String(i).padStart(4, "0")}.png`), Buffer.from(data, "base64"));
    if (i % 90 === 0 || i === totalFrames - 1) {
      process.stdout.write(`[CAPTURE] frame ${i}/${totalFrames} (${((Date.now() - tStart) / 1000).toFixed(1)}s)\n`);
    }
  }
} finally {
  await browser.close();
  srv.close();
}

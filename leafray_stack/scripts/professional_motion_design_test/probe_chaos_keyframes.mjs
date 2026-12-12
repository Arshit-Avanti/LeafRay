import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("D:/LeafRayData/ag02/node_stack/node_modules/playwright-core");
const compDir = "D:/LeafRayData/ag02/professional_motion_design_test/chaos_to_creation";
const outDir = "D:/LeafRayData/ag02/professional_motion_design_test/preview_frames";
fs.mkdirSync(outDir, { recursive: true });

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
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 6, g: 8, b: 12, a: 255 } });
  page.on("pageerror", (e) => console.error("PAGEERROR:", e));
  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: "load" });
  const times = [0.8, 2.8, 3.85, 5.4, 7.2, 9.2, 11.2, 13.6, 15.2, 17.0];
  for (let i = 0; i < times.length; i++) {
    const t0 = Date.now();
    await page.evaluate(async (t) => {
      await document.fonts.ready;
      window.__timelines.root.seek(t, false);
    }, times[i]);
    const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
    fs.writeFileSync(path.join(outDir, `kf_${i}_${times[i]}s.png`), Buffer.from(data, "base64"));
    process.stdout.write(`kf_${i}_${times[i]}s: ${Date.now() - t0}ms\n`);
  }
} finally {
  await browser.close();
  srv.close();
}

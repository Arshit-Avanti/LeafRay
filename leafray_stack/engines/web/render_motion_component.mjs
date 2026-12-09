/**
 * Deterministic, network-locked Chromium CDP + FFmpeg VP9 Alpha renderer
 * compatible with HyperFrames `<div id="root" data-composition-id="root">` & `window.__timelines.root`.
 */

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const NODE_STACK = "D:/LeafRayData/ag02/node_stack";
const { chromium } = require(path.join(NODE_STACK, "node_modules/playwright-core"));

const CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const FFMPEG_PATH =
  "C:/Users/Arshit Anand/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe";

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".ttf": "font/ttf",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".json": "application/json",
};

export async function renderMotionAlphaWebm({
  componentDir,
  outWebm,
  framesTmpDir,
  props = null,
  enableWebgl = false,
}) {
  fs.mkdirSync(framesTmpDir, { recursive: true });
  fs.mkdirSync(path.dirname(outWebm), { recursive: true });

  const srv = http.createServer((req, res) => {
    const cleanRel = decodeURIComponent(req.url.split("?")[0].replace(/^\/+/, "") || "index.html");
    const safePath = path.resolve(componentDir, cleanRel);
    if (!safePath.startsWith(path.resolve(componentDir)) || !fs.existsSync(safePath) || fs.statSync(safePath).isDirectory()) {
      res.statusCode = 404;
      res.end();
      return;
    }
    const ext = path.extname(safePath).toLowerCase();
    res.setHeader("Content-Type", MIME[ext] || "application/octet-stream");
    res.end(fs.readFileSync(safePath));
  });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const port = srv.address().port;

  const args = [
    "--headless=new",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost",
    "--disable-extensions",
    "--disable-background-networking",
    ...(enableWebgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--enable-webgl"] : ["--disable-gpu"]),
  ];
  const browser = await chromium.launch({
    executablePath: fs.existsSync(CHROME_PATH) ? CHROME_PATH : undefined,
    args,
  });

  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    if (props) {
      await page.addInitScript((p) => {
        window.__LEAFRAY_PROPS = p;
      }, props);
    }
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
    await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: "load" });

    const meta = await page.evaluate(async () => {
      await document.fonts.ready;
      const root = document.getElementById("root");
      return {
        width: Number(root?.dataset.width || 1920),
        height: Number(root?.dataset.height || 1080),
        duration: Number(root?.dataset.duration || 4.0),
        fps: Number(root?.dataset.fps || 30),
      };
    });

    if (meta.width !== 1920 || meta.height !== 1080) {
      await page.setViewportSize({ width: meta.width, height: meta.height });
    }
    const totalFrames = Math.max(1, Math.round(meta.duration * meta.fps));
    for (let i = 0; i < totalFrames; i++) {
      const t = i / meta.fps;
      await page.evaluate((sec) => {
        const tl = window.__timelines && window.__timelines.root;
        if (tl) tl.seek(sec, false);
        else if (window.__hyperframesSeek) window.__hyperframesSeek(sec);
      }, t);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(framesTmpDir, `f_${String(i).padStart(4, "0")}.png`), Buffer.from(data, "base64"));
    }

    const ff = spawnSync(
      FFMPEG_PATH,
      [
        "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", String(meta.fps),
        "-i", path.join(framesTmpDir, "f_%04d.png"),
        "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
        "-crf", "20", "-b:v", "0", "-cpu-used", "6",
        outWebm,
      ],
      { encoding: "utf-8" }
    );
    if (ff.status !== 0) {
      throw new Error(`FFmpeg VP9 alpha encode failed: ${ff.stderr}`);
    }
    return { ...meta, totalFrames, outWebm };
  } finally {
    await browser.close();
    srv.close();
  }
}

if (process.argv[2] === "--cli") {
  const [, , , compDir, outWebm, tmpDir, webglFlag] = process.argv;
  const res = await renderMotionAlphaWebm({
    componentDir: compDir,
    outWebm,
    framesTmpDir: tmpDir,
    enableWebgl: webglFlag === "webgl",
  });
  console.log(JSON.stringify(res));
}

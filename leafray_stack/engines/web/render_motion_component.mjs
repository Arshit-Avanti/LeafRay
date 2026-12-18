/**
 * Deterministic, network-locked Chromium CDP + FFmpeg VP9 Alpha renderer
 * compatible with HyperFrames `<div id="root" data-composition-id="root">` & `window.__timelines.root`.
 */

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { prepareBrowserProfile } from "./browser_profile.mjs";

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const NODE_STACK = process.env.LEAFRAY_NODE_STACK_DIR || "D:/LeafRayData/ag02/node_stack";
const { chromium } = require(path.join(NODE_STACK, "node_modules/playwright-core"));
const sharp = require(path.join(NODE_STACK, "node_modules/sharp"));

const VENDOR_FONTS_DIR = path.resolve(__dirname, "motion/editorial_callout/vendor/fonts");
const VENDOR_VIRTUAL_MAP = {
  "vendor/SplitText.min.js": path.join(NODE_STACK, "node_modules/gsap/dist/SplitText.min.js"),
  "vendor/gsap.min.js": path.join(NODE_STACK, "node_modules/gsap/dist/gsap.min.js"),
  "vendor/three.module.js": path.join(NODE_STACK, "node_modules/three/build/three.module.js"),
  "vendor/three.core.js": path.join(NODE_STACK, "node_modules/three/build/three.core.js"),
  "vendor/anime.umd.min.js": path.join(NODE_STACK, "node_modules/animejs/dist/bundles/anime.umd.min.js"),
  "vendor/svg.min.js": path.join(NODE_STACK, "node_modules/@svgdotjs/svg.js/dist/svg.min.js"),
  "vendor/konva.min.js": path.join(NODE_STACK, "node_modules/konva/konva.min.js"),
  "vendor/p5.min.js": path.join(NODE_STACK, "node_modules/p5/lib/p5.min.js"),
  "vendor/d3.min.js": path.resolve(__dirname, "motion/editorial_callout/vendor/d3.min.js"),
};

const CHROME_PATH = process.env.LEAFRAY_BROWSER_EXE || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const FFMPEG_PATH =
  process.env.LEAFRAY_FFMPEG_EXE ||
  (process.env.LOCALAPPDATA
    ? path.join(
        process.env.LOCALAPPDATA,
        "Microsoft",
        "WinGet",
        "Packages",
        "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe",
        "ffmpeg-9.1-full_build",
        "bin",
        "ffmpeg.exe"
      )
    : "ffmpeg");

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
  probeOnly = false,
  repeatSeek = false,
}) {
  fs.mkdirSync(framesTmpDir, { recursive: true });
  fs.mkdirSync(path.dirname(outWebm), { recursive: true });

  const srv = http.createServer((req, res) => {
    const cleanRel = decodeURIComponent(req.url.split("?")[0].replace(/^\/+/, "") || "index.html");
    if (cleanRel === "favicon.ico") {
      res.statusCode = 204;
      res.end();
      return;
    }
    let safePath = path.resolve(componentDir, cleanRel);
    if (!safePath.startsWith(path.resolve(componentDir)) || !fs.existsSync(safePath) || fs.statSync(safePath).isDirectory()) {
      const mapped = VENDOR_VIRTUAL_MAP[cleanRel];
      if (mapped && fs.existsSync(mapped)) {
        safePath = mapped;
      } else if (cleanRel.startsWith("vendor/fonts/") && !cleanRel.includes("..") && cleanRel.endsWith(".ttf")) {
        const fontCand = path.resolve(VENDOR_FONTS_DIR, path.basename(cleanRel));
        if (fontCand.startsWith(VENDOR_FONTS_DIR) && fs.existsSync(fontCand)) {
          safePath = fontCand;
        } else {
          res.statusCode = 404;
          res.end();
          return;
        }
      } else {
        res.statusCode = 404;
        res.end();
        return;
      }
    }
    const ext = path.extname(safePath).toLowerCase();
    res.setHeader("Content-Type", MIME[ext] || "application/octet-stream");
    res.end(fs.readFileSync(safePath));
  });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const port = srv.address().port;

  const browserProfile = prepareBrowserProfile("pw-motion-");
  const args = [
    "--headless=new",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost",
    "--disable-extensions",
    "--disable-background-networking",
    ...browserProfile.profileArgs,
    ...(enableWebgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--enable-webgl"] : ["--disable-gpu"]),
  ];
  const context = await chromium.launchPersistentContext(browserProfile.userDataDir, {
    executablePath: fs.existsSync(CHROME_PATH) ? CHROME_PATH : undefined,
    headless: true,
    viewport: { width: 1920, height: 1080 },
    env: browserProfile.browserEnv,
    args,
  });

  const runtimeErrors = [];
  try {
    const page = await context.newPage();
    page.on("pageerror", (err) => runtimeErrors.push(`pageerror: ${String(err.message || err).slice(0, 180)}`));
    page.on("console", (msg) => {
      if (msg.type() === "error") runtimeErrors.push(`console.error: ${msg.text().slice(0, 180)}`);
    });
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
    const frameIndices = probeOnly ? [Math.floor(totalFrames * 0.45), Math.max(0, totalFrames - 2)] : Array.from({ length: totalFrames }, (_, idx) => idx);
    let midAlphaFraction = 0.0;
    const midIdx = probeOnly ? frameIndices[0] : frameIndices[Math.floor(frameIndices.length / 2)];

    let midpoint;
    if (repeatSeek && probeOnly) frameIndices.push(midIdx);
    for (const i of frameIndices) {
      const t = i / meta.fps;
      await page.evaluate((sec) => {
        const tl = window.__timelines && window.__timelines.root;
        if (tl) {
          const result = tl.seek(sec, false);
          if (result instanceof Promise) return result;
        }
        else if (window.__hyperframesSeek) window.__hyperframesSeek(sec);
      }, t);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      const pngBuf = Buffer.from(data, "base64");
      if (i === midIdx) {
        const { data: raw, info } = await sharp(pngBuf).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
        if (repeatSeek && midpoint && !raw.equals(midpoint)) throw new Error("Non-deterministic seek");
        midpoint = raw;
        let visible = 0;
        const totalPx = info.width * info.height;
        for (let p = 3; p < raw.length; p += 4) {
          if (raw[p] > 12) visible++;
        }
        midAlphaFraction = visible / Math.max(1, totalPx);
      }
      if (!probeOnly) {
        fs.writeFileSync(path.join(framesTmpDir, `f_${String(i).padStart(4, "0")}.png`), pngBuf);
      }
    }

    if (runtimeErrors.length > 0) {
      throw new Error(runtimeErrors.slice(0, 4).join(" | "));
    }
    if (probeOnly) {
      return { ...meta, totalFrames, outWebm: null, runtimeErrors, midAlphaFraction, repeatSeek };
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
    return { ...meta, totalFrames, outWebm, runtimeErrors, midAlphaFraction };
  } finally {
    await context.close();
    srv.close();
    browserProfile.cleanup();
  }
}

if (process.argv[2] === "--cli") {
  const [, , , compDir, outWebm, tmpDir, ...flags] = process.argv;
  const res = await renderMotionAlphaWebm({
    componentDir: compDir,
    outWebm,
    framesTmpDir: tmpDir,
    enableWebgl: flags.includes("webgl"),
    probeOnly: flags.includes("probe"),
    repeatSeek: flags.includes("repeat"),
  });
  console.log(JSON.stringify(res));
}

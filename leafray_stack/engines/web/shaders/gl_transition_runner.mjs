/**
 * Area B: Headless WebGL GL-Transitions & custom GLSL shader renderer using Node + playwright-core + Chromium.
 * Renders two real input frames (PNG) through gl-transitions / MIT GLSL shaders cleanly offline.
 */

import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { prepareBrowserProfile } from "../browser_profile.mjs";

const NODE_STACK = process.env.LEAFRAY_NODE_STACK_DIR || "D:/LeafRayData/ag02/node_stack";
const require = createRequire(import.meta.url);
const { chromium } = require(path.join(NODE_STACK, "node_modules/playwright-core"));
const glTransitions = require(path.join(NODE_STACK, "node_modules/gl-transitions"));

const CHROME_PATH = process.env.LEAFRAY_BROWSER_EXE || "C:/Program Files/Google/Chrome/Application/chrome.exe";

export function listGlTransitions() {
  return glTransitions.map((t) => ({ name: t.name, author: t.author, paramsTypes: t.paramsTypes }));
}

export async function renderGlTransitionSequence({
  frameADataUrl,
  frameBDataUrl,
  transitionName = "Directional",
  customShaderSource = null,
  uniforms = {},
  width = 1280,
  height = 720,
  frameCount = 12,
  outDir,
}) {
  fs.mkdirSync(outDir, { recursive: true });
  let fragBody;
  if (customShaderSource) {
    fragBody = customShaderSource;
  } else {
    const found = glTransitions.find((t) => t.name.toLowerCase() === transitionName.toLowerCase());
    if (!found) throw new Error(`Unknown gl-transition: ${transitionName}`);
    const uDecls = Object.entries(found.paramsTypes || {})
      .filter(([k]) => !new RegExp(`uniform\\s+\\w+\\s+${k}\\b`).test(found.glsl))
      .map(([k, t]) => `uniform ${t === "ivec2" ? "vec2" : t} ${k};`)
      .join("\n");
    fragBody = `
      precision highp float;
      varying vec2 uv;
      uniform sampler2D from, to;
      uniform float progress;
      uniform float ratio;
      ${uDecls}
      vec4 getFromColor(vec2 p){ return texture2D(from, vec2(p.x, 1.0 - p.y)); }
      vec4 getToColor(vec2 p){ return texture2D(to, vec2(p.x, 1.0 - p.y)); }
      ${found.glsl}
      void main(){ gl_FragColor = transition(uv); }
    `;
    uniforms = { ...(found.defaultParams || {}), ...uniforms };
  }

  const browserProfile = prepareBrowserProfile("pw-gl-");
  const context = await chromium.launchPersistentContext(browserProfile.userDataDir, {
    executablePath: fs.existsSync(CHROME_PATH) ? CHROME_PATH : undefined,
    headless: true,
    viewport: { width, height },
    env: browserProfile.browserEnv,
    args: [
      "--headless=new",
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--enable-unsafe-swiftshader",
      "--enable-webgl",
      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost",
      "--disable-extensions",
      ...browserProfile.profileArgs,
    ],
  });

  try {
    const page = await context.newPage();
    page.on("pageerror", (err) => { throw err; });
    const cdp = await page.context().newCDPSession(page);
    const html = `<!doctype html><html><body style="margin:0;background:#000;overflow:hidden">
      <canvas id="c" width="${width}" height="${height}"></canvas>
      <script>
        const c = document.getElementById("c");
        const gl = c.getContext("webgl2") || c.getContext("webgl");
        const vsSrc = "attribute vec2 p; varying vec2 uv; void main(){ uv = p*0.5+0.5; gl_Position = vec4(p,0.0,1.0); }";
        const fsSrc = ${JSON.stringify(fragBody)};
        function compile(type, src){ const s=gl.createShader(type); gl.shaderSource(s,src); gl.compileShader(s); if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
        const prog = gl.createProgram();
        gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
        gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
        gl.linkProgram(prog);
        gl.useProgram(prog);
        const buf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, buf);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1,1,-1,-1,1,1,1]), gl.STATIC_DRAW);
        const loc = gl.getAttribLocation(prog, "p");
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
        function makeTex(img, unit){
          const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
        }
        window.__ready = (async () => {
          const load = (src) => new Promise((res, rej) => { const i=new Image(); i.onload=()=>res(i); i.onerror=rej; i.src=src; });
          const [ia, ib] = await Promise.all([load(${JSON.stringify(frameADataUrl)}), load(${JSON.stringify(frameBDataUrl)})]);
          makeTex(ia, 0); makeTex(ib, 1);
          gl.uniform1i(gl.getUniformLocation(prog, "from"), 0);
          gl.uniform1i(gl.getUniformLocation(prog, "to"), 1);
          gl.uniform1f(gl.getUniformLocation(prog, "ratio"), ${width / height});
          const uObj = ${JSON.stringify(uniforms)};
          for (const [k, v] of Object.entries(uObj)) {
            const ul = gl.getUniformLocation(prog, k);
            if (!ul) continue;
            if (Array.isArray(v) && v.length === 2) gl.uniform2f(ul, v[0], v[1]);
            else if (typeof v === "boolean") gl.uniform1i(ul, v ? 1 : 0);
            else if (typeof v === "number") gl.uniform1f(ul, v);
          }
        })();
        window.__drawProgress = (p) => {
          gl.uniform1f(gl.getUniformLocation(prog, "progress"), p);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        };
      </script></body></html>`;
    await page.setContent(html);
    await page.evaluate(() => window.__ready);
    const paths = [];
    for (let i = 0; i < frameCount; i++) {
      const p = frameCount === 1 ? 0.5 : i / (frameCount - 1);
      await page.evaluate((prog) => window.__drawProgress(prog), p);
      const outPath = path.join(outDir, `frame_${String(i).padStart(4, "0")}.png`);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(outPath, Buffer.from(data, "base64"));
      paths.push(outPath);
    }
    return paths;
  } finally {
    await context.close();
    browserProfile.cleanup();
  }
}

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, "/")}`) {
  console.log("GL_TRANSITIONS_COUNT:", glTransitions.length);
}

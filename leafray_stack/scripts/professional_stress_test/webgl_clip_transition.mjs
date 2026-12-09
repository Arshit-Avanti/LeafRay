/**
 * Moving-frame WebGL2 GLSL shader transition renderer using LeafRay MIT shaders
 * or gl-transitions across consecutive incoming/outgoing frame pairs (zero static freeze!).
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const NODE_STACK = "D:/LeafRayData/ag02/node_stack";
const require = createRequire(import.meta.url);
const { chromium } = require(path.join(NODE_STACK, "node_modules/playwright-core"));
const glTransitions = require(path.join(NODE_STACK, "node_modules/gl-transitions"));
const CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe";

async function runSequenceTransition(cfg) {
  const {
    framesADir,
    framesBDir,
    outDir,
    width,
    height,
    glslFile,
    glTransitionName,
    uniforms = {},
  } = cfg;
  fs.mkdirSync(outDir, { recursive: true });
  const aFiles = fs.readdirSync(framesADir).filter((f) => f.endsWith(".png")).sort();
  const bFiles = fs.readdirSync(framesBDir).filter((f) => f.endsWith(".png")).sort();
  const n = Math.min(aFiles.length, bFiles.length);
  if (n < 2) throw new Error(`Need >=2 frame pairs, got ${n}`);

  let shaderBody = "";
  let paramDefaults = {};
  if (glslFile) {
    shaderBody = fs.readFileSync(glslFile, "utf-8");
  } else {
    const found = glTransitions.find((t) => t.name.toLowerCase() === (glTransitionName || "DirectionalWarp").toLowerCase());
    if (!found) throw new Error(`Unknown gl-transition ${glTransitionName}`);
    shaderBody = found.glsl;
    paramDefaults = found.defaultParams || {};
  }

  const mergedUniforms = { ...paramDefaults, ...uniforms };
  const uDecls = Object.entries(mergedUniforms)
    .filter(([k]) => !new RegExp(`uniform\\s+\\w+\\s+${k}\\b`).test(shaderBody))
    .map(([k, v]) => `uniform ${Array.isArray(v) ? "vec2" : "float"} ${k};`)
    .join("\n");

  const fragBody = `
    precision highp float;
    varying vec2 uv;
    uniform sampler2D from, to;
    uniform float progress;
    uniform float ratio;
    ${uDecls}
    vec4 getFromColor(vec2 p){ return texture2D(from, vec2(p.x, 1.0 - p.y)); }
    vec4 getToColor(vec2 p){ return texture2D(to, vec2(p.x, 1.0 - p.y)); }
    ${shaderBody}
    void main(){ gl_FragColor = transition(uv); }
  `;

  const browser = await chromium.launch({
    executablePath: fs.existsSync(CHROME_PATH) ? CHROME_PATH : undefined,
    args: [
      "--headless=new",
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--enable-unsafe-swiftshader",
      "--enable-webgl",
      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost",
      "--disable-extensions",
    ],
  });

  try {
    const page = await browser.newPage({ viewport: { width, height } });
    page.on("pageerror", (e) => { throw e; });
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
        const texA = gl.createTexture(), texB = gl.createTexture();
        for (const [unit, t] of [[0, texA], [1, texB]]) {
          gl.activeTexture(gl.TEXTURE0 + unit);
          gl.bindTexture(gl.TEXTURE_2D, t);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        }
        window.__renderPair = async (urlA, urlB, progress, uniforms) => {
          const loadImg = (u) => new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = u; });
          const [imA, imB] = await Promise.all([loadImg(urlA), loadImg(urlB)]);
          gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texA); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, imA);
          gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, imB);
          gl.uniform1i(gl.getUniformLocation(prog, "from"), 0);
          gl.uniform1i(gl.getUniformLocation(prog, "to"), 1);
          gl.uniform1f(gl.getUniformLocation(prog, "progress"), progress);
          gl.uniform1f(gl.getUniformLocation(prog, "ratio"), ${width} / ${height});
          for (const [k, v] of Object.entries(uniforms)) {
            const uLoc = gl.getUniformLocation(prog, k);
            if (!uLoc) continue;
            if (Array.isArray(v)) gl.uniform2f(uLoc, v[0], v[1]);
            else gl.uniform1f(uLoc, Number(v));
          }
          gl.viewport(0, 0, ${width}, ${height});
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        };
      </script></body></html>`;
    await page.setContent(html, { waitUntil: "load" });
    for (let i = 0; i < n; i++) {
      const aUrl = "data:image/png;base64," + fs.readFileSync(path.join(framesADir, aFiles[i])).toString("base64");
      const bUrl = "data:image/png;base64," + fs.readFileSync(path.join(framesBDir, bFiles[i])).toString("base64");
      const progress = (i + 0.5) / n;
      await page.evaluate(
        ([uA, uB, p, u]) => window.__renderPair(uA, uB, p, u),
        [aUrl, bUrl, progress, mergedUniforms]
      );
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(outDir, `t_${String(i).padStart(4, "0")}.png`), Buffer.from(data, "base64"));
    }
    return { renderedFrames: n, outDir };
  } finally {
    await browser.close();
  }
}

const cfgPath = process.argv[2];
const cfg = JSON.parse(fs.readFileSync(cfgPath, "utf-8"));
const res = await runSequenceTransition(cfg);
console.log(JSON.stringify(res));

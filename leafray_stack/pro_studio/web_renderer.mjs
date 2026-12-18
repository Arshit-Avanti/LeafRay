/**
 * LEAFRAY Pro Studio — Windows-Accelerated Headless Edge/Chromium + GSAP + Three.js + GLSL Motion Renderer
 * Renders deterministic, frame-exact 1080p transparent RGBA motion-graphics layers
 * directly piped to pinned FFmpeg (qtrle ARGB .mov) for low-memory, zero-drop compositing.
 */

import fs from 'fs';
import http from 'http';
import path from 'path';
import { execFileSync, spawn } from 'child_process';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';
import { prepareBrowserProfile } from '../engines/web/browser_profile.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..', '..');
const NODE_STACK_MODULES = process.env.LEAFRAY_NODE_MODULES || 'D:\\LeafRayData\\ag02\\node_stack\\node_modules';
const require = createRequire(import.meta.url);
const puppeteer = require(path.join(NODE_STACK_MODULES, 'puppeteer-core'));

const ASSETS_FONT_DIR = process.env.LEAFRAY_FONTS_DIR || 'D:\\LeafRayData\\assets\\fonts';
const LEGACY_FONT_DIR = path.join(
  REPO_ROOT,
  'leafray_stack',
  'engines',
  'web',
  'motion',
  'editorial_callout',
  'vendor',
  'fonts'
);
const GSAP_PATH = path.join(NODE_STACK_MODULES, 'gsap', 'dist', 'gsap.min.js');
const SPLIT_TEXT_PATH = path.join(NODE_STACK_MODULES, 'gsap', 'dist', 'SplitText.min.js');
const THREE_BUILD_DIR = path.join(NODE_STACK_MODULES, 'three', 'build');
const PIXI_BUNDLE_PATH = path.join(NODE_STACK_MODULES, 'pixi.js', 'dist', 'pixi.min.js');
const POSTPROC_BUNDLE_PATH = path.join(NODE_STACK_MODULES, 'postprocessing', 'build', 'postprocessing.min.js');
const MOJS_BUNDLE_PATH = path.join(NODE_STACK_MODULES, '@mojs', 'core', 'dist', 'mo.umd.js');
const PRO_VENDOR_DIR = path.join(__dirname, 'vendor');

const FORBIDDEN_CUSTOM_HTML = [
  /(?:https?|wss?|ftp|file):\/\//i,
  /javascript:/i,
  /data:text\/html/i,
  /\beval\s*\(/,
  /\bnew\s+Function\b/,
  /\b(?:fetch\s*\(|XMLHttpRequest\b|WebSocket\b|document\.cookie|localStorage|sessionStorage)\b/i,
  /<(?:script|iframe|object|embed)\b/i,
  /\bon(?:error|load|click|mouseover)\s*=/i,
];

function sanitizeText(v) {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function sanitizeCustomHtml(raw) {
  const s = String(raw || '');
  if (!s || s.length > 16000) return '';
  for (const rx of FORBIDDEN_CUSTOM_HTML) {
    if (rx.test(s)) return '';
  }
  return s;
}

function resolveBrowserExecutable() {
  const candidates = [
    process.env.LEAFRAY_BROWSER_EXE,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    '/usr/bin/chromium',
    '/usr/bin/google-chrome',
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error('No supported Edge/Chromium browser found.');
}

function resolveLocalChromiumFallback() {
  const shellRoot = 'D:\\LeafRayData\\temp\\pkg_cache\\hyperframes\\chrome\\chrome-headless-shell';
  if (fs.existsSync(shellRoot)) {
    const versions = fs.readdirSync(shellRoot, { withFileTypes: true })
      .filter(entry => entry.isDirectory() && /^win64-[0-9.]+$/.test(entry.name))
      .sort((a, b) => b.name.localeCompare(a.name, undefined, { numeric: true }));
    for (const version of versions) {
      const exe = path.join(shellRoot, version.name, 'chrome-headless-shell-win64', 'chrome-headless-shell.exe');
      if (fs.existsSync(exe)) return exe;
    }
  }
  const chrome = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
  return fs.existsSync(chrome) ? chrome : null;
}

function resolveFfmpegExecutable() {
  const wingetFfmpeg = process.env.LOCALAPPDATA
    ? path.join(
        process.env.LOCALAPPDATA,
        'Microsoft',
        'WinGet',
        'Packages',
        'Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe',
        'ffmpeg-9.1-full_build',
        'bin',
        'ffmpeg.exe'
      )
    : '';
  const candidates = [
    process.env.LEAFRAY_FFMPEG_EXE,
    wingetFfmpeg,
    'ffmpeg',
  ].filter(Boolean);
  for (const c of candidates) {
    if (c === 'ffmpeg' || fs.existsSync(c)) return c;
  }
  return 'ffmpeg';
}

function startLocalAssetServer() {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || '/').split('?')[0];
      let filePath = null;
      let contentType = 'application/octet-stream';
      if (urlPath.startsWith('/fonts/')) {
        const fname = path.basename(urlPath);
        const candAssets = path.join(ASSETS_FONT_DIR, fname);
        const candLegacy = path.join(LEGACY_FONT_DIR, fname);
        if (candAssets.startsWith(ASSETS_FONT_DIR) && fs.existsSync(candAssets)) {
          filePath = candAssets;
          contentType = fname.endsWith('.woff2') ? 'font/woff2' : 'font/ttf';
        } else if (candLegacy.startsWith(LEGACY_FONT_DIR) && fs.existsSync(candLegacy)) {
          filePath = candLegacy;
          contentType = fname.endsWith('.woff2') ? 'font/woff2' : 'font/ttf';
        }
      } else if (urlPath === '/vendor/gsap.min.js' && fs.existsSync(GSAP_PATH)) {
        filePath = GSAP_PATH;
        contentType = 'application/javascript';
      } else if (urlPath === '/vendor/SplitText.min.js' && fs.existsSync(SPLIT_TEXT_PATH)) {
        filePath = SPLIT_TEXT_PATH;
        contentType = 'application/javascript';
      } else if (urlPath === '/vendor/pixi.min.js' && fs.existsSync(PIXI_BUNDLE_PATH)) {
        filePath = PIXI_BUNDLE_PATH;
        contentType = 'application/javascript';
      } else if (urlPath === '/vendor/postprocessing.min.js' && fs.existsSync(POSTPROC_BUNDLE_PATH)) {
        filePath = POSTPROC_BUNDLE_PATH;
        contentType = 'application/javascript';
      } else if (urlPath === '/vendor/mo.umd.js' && fs.existsSync(MOJS_BUNDLE_PATH)) {
        filePath = MOJS_BUNDLE_PATH;
        contentType = 'application/javascript';
      } else if (urlPath.startsWith('/vendor/three.quarks') || urlPath.startsWith('/vendor/spark.module') || urlPath.startsWith('/vendor/lottie')) {
        const fname = path.basename(urlPath);
        const cand = path.join(PRO_VENDOR_DIR, fname);
        if (cand.startsWith(PRO_VENDOR_DIR) && fname.endsWith('.js') && fs.existsSync(cand)) {
          filePath = cand;
          contentType = 'application/javascript';
        }
      } else if (urlPath.startsWith('/vendor/three')) {
        const fname = path.basename(urlPath);
        const cand = path.join(THREE_BUILD_DIR, fname);
        if (cand.startsWith(THREE_BUILD_DIR) && fname.endsWith('.js') && fs.existsSync(cand)) {
          filePath = cand;
          contentType = 'application/javascript';
        }
      } else if (urlPath === '/stage.html') {
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
        res.end('<!doctype html><html><body></body></html>');
        return;
      }
      if (!filePath) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      res.writeHead(200, { 'Content-Type': contentType, 'Cache-Control': 'public, max-age=3600' });
      fs.createReadStream(filePath).pipe(res);
    });
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, baseUrl: `http://127.0.0.1:${addr.port}` });
    });
  });
}

function buildFontCss(baseUrl) {
  const rules = [];
  const coveredFamilies = new Set();
  const manifestPath = path.join(ASSETS_FONT_DIR, 'font_manifest.json');
  if (fs.existsSync(manifestPath)) {
    try {
      const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
      for (const face of (manifest.faces || [])) {
        const srcs = [];
        if (face.woff2_file && fs.existsSync(path.join(ASSETS_FONT_DIR, face.woff2_file))) {
          srcs.push(`url('${baseUrl}/fonts/${face.woff2_file}') format('woff2')`);
        }
        if (face.ttf_file && fs.existsSync(path.join(ASSETS_FONT_DIR, face.ttf_file))) {
          srcs.push(`url('${baseUrl}/fonts/${face.ttf_file}') format('truetype')`);
        }
        if (srcs.length) {
          coveredFamilies.add(face.family);
          rules.push(
            `@font-face { font-family: '${face.family}'; font-style: ${face.style || 'normal'}; font-weight: ${face.weight || 400}; font-display: block; src: ${srcs.join(', ')}; }`
          );
        }
      }
    } catch (e) {
      console.warn('font_manifest.json read warning:', e.message);
    }
  }
  const legacyMappings = [
    ['Instrument Serif', 'InstrumentSerif-Regular.ttf', 'normal'],
    ['Barlow Condensed', 'BarlowCondensed-ExtraBoldItalic.ttf', 'normal'],
    ['Syne', 'Syne-Variable.ttf', 'normal'],
    ['JetBrains Mono', 'JetBrainsMono-Variable.ttf', 'normal'],
    ['Noto Sans Devanagari', 'NotoSansDevanagari-Variable.ttf', 'normal'],
    ['Inter', 'Inter-Variable.ttf', 'normal'],
    ['Cormorant Garamond', 'CormorantGaramond-Variable.ttf', 'normal'],
  ];
  for (const [fam, file, style] of legacyMappings) {
    if (!coveredFamilies.has(fam) && fs.existsSync(path.join(LEGACY_FONT_DIR, file))) {
      rules.push(
        `@font-face { font-family: '${fam}'; font-style: ${style}; font-weight: 100 900; font-display: block; src: url('${baseUrl}/fonts/${file}') format('truetype'); }`
      );
    }
  }
  return rules.join('\n');
}

function _srgbLuma(hexColor) {
  const raw = String(hexColor || '').trim().replace(/^#/, '');
  const full = raw.length === 3 ? raw.split('').map(c => c + c).join('') : raw;
  if (!/^[0-9a-fA-F]{6}$/.test(full)) return 0.5;
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0;
}

function _wcagContrast(hexA, hexB) {
  const rel = (h) => {
    const raw = String(h || '#141312').trim().replace(/^#/, '');
    const full = raw.length === 3 ? raw.split('').map(c => c + c).join('') : raw;
    if (!/^[0-9a-fA-F]{6}$/.test(full)) return 0.05;
    const ch = [0, 2, 4].map(i => {
      const s = parseInt(full.slice(i, i + 2), 16) / 255.0;
      return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  };
  const la = rel(hexA), lb = rel(hexB);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/**
 * 10-Rule Anti-AI-Slop Linter (enforced before rendering).
 */
function lintScene(sceneSpec, designTokens = null, { mutate = true } = {}) {
  const spec = mutate ? sceneSpec : JSON.parse(JSON.stringify(sceneSpec || {}));
  spec.design_system = spec.design_system || {};
  const tok = designTokens || spec.design_system.tokens || {};
  if (mutate) spec.design_system.tokens = tok;
  const pal = spec.design_system.palette || {};
  const archPal = tok.palette || {};
  const darkLifted = (_srgbLuma(tok.surface_dark || archPal.matteBlack) >= 0.04)
    ? (tok.surface_dark || archPal.matteBlack || '#141312') : '#141312';
  const lightLifted = (_srgbLuma(tok.surface_light || archPal.warmPaperWhite || archPal.warmParchment) <= 0.96)
    ? (tok.surface_light || archPal.warmPaperWhite || archPal.warmParchment || '#F4F0EA') : '#F4F0EA';

  const violations = [];
  const clamped = [];
  const rec = (rule, layerId, detail, severity = 'clamped') => {
    const entry = { rule, layerId, severity, detail };
    clamped.push(entry);
    if (severity === 'rejected') violations.push(entry);
  };
  const layers = spec.motion_graphics?.layers || spec.layers || [];

  // Rule 1 (no-slop-fx): Ban text-shadow blur glow, neon halos, metallic gradients, 3D bevels, sparkles, crests
  for (const k of ['textShadow', 'text_shadow', 'textGlow', 'neonHalo', 'metallicGradient', 'bevel3d']) {
    if (tok[k]) {
      delete tok[k];
      rec('no-slop-fx', 'design_tokens', `Stripped slop effect '${k}'.`);
    }
  }
  if (tok.shadow && tok.shadow !== 'none') {
    tok.shadow = 'none';
    rec('no-slop-fx', 'design_tokens', 'Stripped CSS box-shadow glow.');
  }
  for (const lyr of layers) {
    const c = (lyr.content = lyr.content || {});
    const lid = String(lyr.id || lyr.type || 'layer');
    for (const k of ['textShadow', 'text_shadow', 'textGlow', 'neonHalo', 'metallicGradient', 'bevel3d', 'sparkles', 'lensFlare', 'filigree']) {
      if (c[k]) {
        delete c[k];
        rec('no-slop-fx', lid, `Stripped slop fx '${k}'.`);
      }
    }
    if (c.show_rings) {
      c.show_rings = false;
      rec('no-slop-fx', lid, 'Disabled ornamental diamond/rings on end card.');
    }
    if (lyr.type === 'end_card' && c.monogram) {
      delete c.monogram;
      rec('max-frame-density', lid, 'Removed diamond crest monogram from end card.');
    }
  }

  // Rule 2 (no-web-ui-chrome): Ban borderRadius > 2px, backdrop-filter, floating corner tags, stray dots
  if ((tok.radius_px ?? 0) > 2) {
    tok.radius_px = 0;
    rec('no-web-ui-chrome', 'design_tokens', 'Clamped radius_px > 2px to 0px.');
  }
  for (const lyr of layers) {
    const c = (lyr.content = lyr.content || {});
    const lid = String(lyr.id || lyr.type || 'layer');
    if (Number(c.borderRadius ?? c.radius_px ?? 0) > 2) {
      c.borderRadius = 0;
      c.radius_px = 0;
      rec('no-web-ui-chrome', lid, 'Clamped borderRadius > 2px to 0px.');
    }
    if (c.backdropFilter || c.backdrop_filter) {
      delete c.backdropFilter;
      delete c.backdrop_filter;
      rec('no-web-ui-chrome', lid, 'Stripped frosted backdrop-filter pill.');
    }
    if (c.showDot) {
      c.showDot = false;
      rec('no-web-ui-chrome', lid, 'Stripped decorative status dot.');
    }
    if (lyr.type === 'chapter_badge') {
      const cs = String(c.containerStyle || tok.inShotChapter?.containerStyle || 'none');
      if (cs !== 'none' && cs !== 'hairline_rule') {
        c.containerStyle = 'none';
        rec('no-web-ui-chrome', lid, `Replaced '${cs}' badge container with bare editorial text.`);
      }
    }
  }

  // Rule 3 (no-clipped-bw): Ban pure #000000 (luma < 0.04) and #FFFFFF (luma > 0.96)
  for (const [sname, store] of [['design_tokens', tok], ['palette', pal]]) {
    for (const ck of ['primary', 'surface', 'surface_dark', 'surface_light', 'ink', 'matteBlack', 'warmPaperWhite', 'warmParchment']) {
      const val = store[ck];
      if (typeof val === 'string' && val.startsWith('#')) {
        const luma = _srgbLuma(val);
        if (luma < 0.04 || luma > 0.96) {
          const fixed = luma < 0.04 ? darkLifted : lightLifted;
          store[ck] = fixed;
          rec('no-clipped-bw', sname, `Clamped clipped color ${ck}=${val} -> ${fixed}.`);
        }
      }
    }
  }
  for (const lyr of layers) {
    const lc = lyr.content?.local_contrast;
    if (lc && typeof lc === 'object') {
      for (const ck of ['ink', 'scrim', 'accent']) {
        const val = lc[ck];
        if (typeof val === 'string' && val.startsWith('#')) {
          const luma = _srgbLuma(val);
          if (luma < 0.04 || luma > 0.96) {
            const fixed = luma < 0.04 ? darkLifted : lightLifted;
            lc[ck] = fixed;
            rec('no-clipped-bw', String(lyr.id), `Clamped local_contrast.${ck}=${val} -> ${fixed}.`);
          }
        }
      }
    }
  }

  // Rule 4 (no-muddy-radials): Ban CSS radial-gradient() on end cards & intertitles
  for (const lyr of layers) {
    const c = lyr.content || {};
    const lid = String(lyr.id || lyr.type || 'layer');
    for (const bk of ['background', 'bg', 'scrim']) {
      if (typeof c[bk] === 'string' && /radial-gradient\(/i.test(c[bk])) {
        c[bk] = darkLifted;
        rec('no-muddy-radials', lid, `Replaced radial-gradient() in '${bk}' with flat matte plate.`);
      }
    }
  }
  if (typeof tok.background === 'string' && /radial-gradient\(/i.test(tok.background)) {
    tok.background = darkLifted;
    rec('no-muddy-radials', 'design_tokens', 'Stripped radial-gradient() background.');
  }

  // Rule 5 (safe-margins): Enforce >= 6.5% X (125px) and >= 7.5% Y (81px)
  const sm = tok.safeMargins || {};
  const minX = Math.max(0.065, Number(sm.marginXPct ?? 6.5) / 100.0);
  const minY = Math.max(0.075, Number(sm.marginYPct ?? 7.5) / 100.0);
  const portrait = Number(spec.meta?.height || 1080) > Number(spec.meta?.width || 1920);
  const [left, top, right, bottom] = portrait ? [120/1080, 288/1920, 192/1080, 672/1920] : [minX, minY, minX, minY];
  for (const lyr of layers) {
    const c = lyr.content || {};
    const box = c.editorial_box;
    if (Array.isArray(box) && box.length === 4 && lyr.type !== 'end_card' && lyr.type !== 'monumental_behind') {
      const [x1, y1, x2, y2] = box.map(Number);
      const nx1 = Math.min(1-right-0.05, Math.max(left, x1));
      const ny1 = Math.min(1-bottom-0.04, Math.max(top, y1));
      let nx2 = Math.min(1.0 - right, x2);
      let ny2 = Math.min(1.0 - bottom, y2);
      if (nx2 <= nx1 + 0.05) nx2 = Math.min(1.0 - right, nx1 + 0.22);
      if (ny2 <= ny1 + 0.04) ny2 = Math.min(1.0 - bottom, ny1 + 0.12);
      if (nx1 !== x1 || ny1 !== y1 || nx2 !== x2 || ny2 !== y2) {
        c.editorial_box = [Number(nx1.toFixed(4)), Number(ny1.toFixed(4)), Number(nx2.toFixed(4)), Number(ny2.toFixed(4))];
        rec('safe-margins', String(lyr.id || lyr.type), `Clamped editorial_box inside safe margins (${minX.toFixed(3)}, ${minY.toFixed(3)}).`);
      }
    }
  }

  // Rule 6 (max-frame-density): Max 2 font families per project, >= 70% negative space, max 3 elements on end card
  const typo = spec.design_system.typography || {};
  const fams = [...new Set([
    typo.display_font || tok.display_font,
    typo.body_font || tok.body_font,
    typo.mono_font || tok.mono_font,
  ].filter(Boolean))];
  if (fams.length > 2) {
    const displayFamily = typo.display_font || tok.display_font || "Inter";
    tok.body_font = displayFamily;
    typo.body_font = displayFamily;
    rec('max-frame-density', 'design_tokens', 'Unified display and body families.');
  }
  const monoFonts = new Set(['IBM Plex Mono', 'Space Mono', 'JetBrains Mono']);
  for (const fonts of [tok, typo]) {
    if (fonts.mono_font && !monoFonts.has(fonts.mono_font)) fonts.mono_font = 'Space Mono';
  }
  if (Number(sm.minNegativeSpacePct ?? 72) < 70) {
    sm.minNegativeSpacePct = 70;
    rec('max-frame-density', 'safeMargins', 'Clamped minNegativeSpacePct to >= 70%.');
  }

  // Rule 7 (wcag-legibility): >= 4.5:1 sublines/chapters, >= 3.0:1 display >= 48px
  for (const lyr of layers) {
    const lc = lyr.content?.local_contrast;
    if (lc && lc.ink) {
      const minRatio = (lyr.type === 'kinetic_title' && !lyr.content?.subtitle) ? 3.0 : 4.5;
      const bg = lc.scrim || darkLifted;
      const ratio = _wcagContrast(lc.ink, bg);
      if (ratio < minRatio) {
        lc.ink = _wcagContrast(lightLifted, bg) >= _wcagContrast(darkLifted, bg) ? lightLifted : darkLifted;
        lc.ratio = Number(_wcagContrast(lc.ink, bg).toFixed(4));
        rec('wcag-legibility', String(lyr.id), `Adjusted ink contrast to ${lc.ratio}:1 (>= ${minRatio}:1).`);
      }
    }
  }

  // Rule 8 (no-canva-bounce): Ban overshoot bezier (y2>1 or y1<0), elastic/bounce, 3D flips, zoom>1.05, translate>32px, clamp 650-2000ms
  const motion = (tok.motion = tok.motion || {});
  const easeStr = String(tok.easing || motion.easing || '');
  const bez = easeStr.match(/cubic-bezier\(\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*\)/);
  if (bez) {
    const y1 = Number(bez[2]), y2 = Number(bez[4]);
    if (y1 < 0 || y2 > 1.0) {
      tok.easing = 'cubic-bezier(0.16, 1.0, 0.3, 1.0)';
      motion.easing = tok.easing;
      rec('no-canva-bounce', 'motion', `Clamped overshoot bezier (${y1}, ${y2}) -> ${tok.easing}.`);
    }
  } else if (/bounce|elastic|back|overshoot/i.test(easeStr)) {
    tok.easing = 'cubic-bezier(0.16, 1.0, 0.3, 1.0)';
    motion.easing = tok.easing;
    rec('no-canva-bounce', 'motion', `Replaced banned preset '${easeStr}'.`);
  }
  const durMs = Number(motion.durationMs ?? 1400);
  if (durMs < 650 || durMs > 2000) {
    motion.durationMs = Math.max(650, Math.min(2000, durMs));
    rec('no-canva-bounce', 'motion', `Clamped motion.durationMs ${durMs} -> ${motion.durationMs}.`);
  }
  if (motion.inShot && Number(motion.inShot.risePx ?? 0) > 32) {
    motion.inShot.risePx = 32;
    rec('no-canva-bounce', 'motion.inShot', 'Clamped risePx > 32px to 32px.');
  }
  if (motion.inShot && Number(motion.inShot.scaleFrom ?? 1.0) > 1.05) {
    motion.inShot.scaleFrom = 1.05;
    rec('no-canva-bounce', 'motion.inShot', 'Clamped scaleFrom > 1.05x to 1.05x.');
  }
  if (motion.endCard && Number(motion.endCard.scaleFrom ?? 1.0) > 1.05) {
    motion.endCard.scaleFrom = 1.05;
    rec('no-canva-bounce', 'motion.endCard', 'Clamped endCard scaleFrom > 1.05x to 1.05x.');
  }
  for (const lyr of layers) {
    if (lyr.content?.rotateX || lyr.content?.rotateY) {
      delete lyr.content.rotateX;
      delete lyr.content.rotateY;
      rec('no-canva-bounce', String(lyr.id), 'Removed banned 3D flip rotation.');
    }
  }

  // Rule 9 (hierarchy-ratio): brandMark / subline >= 3.0 and uppercase <= 24px tracking >= 0.08em
  const bm = tok.brandMark || {};
  const sl = tok.subline || {};
  const bmPx = Number(bm.fontSizePx ?? 68);
  const slPx = Number(sl.fontSizePx ?? 17);
  if (slPx > 0 && bmPx / slPx < 3.0) {
    sl.fontSizePx = Math.max(14, Math.floor(bmPx / 3.0));
    sl.scaleRatio = Number((bmPx / sl.fontSizePx).toFixed(2));
    rec('hierarchy-ratio', 'subline', `Clamped subline fontSizePx so ratio >= 3.0x (${sl.scaleRatio}x).`);
  }
  for (const secName of ['subline', 'inShotChapter']) {
    const sec = tok[secName];
    if (sec && String(sec.textTransform || '').toLowerCase() === 'uppercase' && Number(sec.fontSizePx ?? 18) <= 24) {
      if (Number(sec.letterSpacingEm ?? 0) < 0.08) {
        sec.letterSpacingEm = 0.08;
        rec('hierarchy-ratio', secName, 'Clamped uppercase small-text tracking to >= 0.08em.');
      }
    }
  }

  // Rule 10 (filmic-finish-guard): Ensure post-composite noise + gradfun filtergraph
  if (tok.ffmpegFiltergraph && (!tok.ffmpegFiltergraph.includes('noise=') || !tok.ffmpegFiltergraph.includes('gradfun='))) {
    if (!tok.ffmpegFiltergraph.includes('noise=')) tok.ffmpegFiltergraph += ',noise=c0s=3:c1s=1:c2s=1:allf=t+u';
    if (!tok.ffmpegFiltergraph.includes('gradfun=')) tok.ffmpegFiltergraph += ',gradfun=strength=1.0:radius=16';
    rec('filmic-finish-guard', 'design_tokens', 'Appended post-composite noise + gradfun filtergraph.');
  }

  return {
    passed: violations.length === 0,
    rulesChecked: 10,
    violations,
    clamped,
  };
}

const OVERLAY_COPY_KEYS = new Set(['headline', 'brand', 'tagline', 'monogram', 'eyebrow', 'kicker', 'subtitle', 'subtext', 'detail', 'desc', 'title', 'label', 'caption', 'footnote', 'metric', 'static_value', 'text', 'name', 'role', 'code', 'value_text', 'lines', 'emphasis_words']);
function cleanOverlayText(value) {
  if (typeof value !== 'string' || /[{}\[\]]|"\s*[:,]|\b(?:null|undefined|nan)\b/i.test(value)) return '';
  return (value.match(/[\p{L}\p{N}]/gu) || []).length >= 2 ? value.trim() : '';
}
function sanitizeOverlayContent(content) {
  for (const [key, value] of Object.entries(content || {})) {
    if (OVERLAY_COPY_KEYS.has(key)) {
      content[key] = Array.isArray(value) ? value.map(cleanOverlayText).filter(Boolean) : cleanOverlayText(value);
    } else if (['bars', 'nodes', 'points'].includes(key) && Array.isArray(value)) {
      value.forEach(sanitizeOverlayContent);
    }
  }
}

function buildHtml(comp, targetZLayer, trackingData, baseUrl) {
  for (const layer of comp.motion_graphics?.layers || []) sanitizeOverlayContent(layer.content);
  lintScene(comp, comp.design_system?.tokens, { mutate: true });
  const { meta, design_system, motion_graphics } = comp;
  const token = design_system.tokens || {};
  const pal = { ...design_system.palette, primary: token.primary || design_system.palette.primary,
    accent: token.accent || design_system.palette.accent };
  const typo = { ...design_system.typography, ...token };
  const scriptFallback = token.script_fallback || 'Noto Sans Devanagari';
  const mat = design_system.materials || {};
  const layers = (motion_graphics?.layers || []).filter(l => l.z_layer === targetZLayer);
  const isPortrait = meta.height > meta.width;
  const sx = meta.width / 1920.0;
  const sy = meta.height / 1080.0;
  const sMin = Math.min(sx, sy);
  const bm = token.brandMark || {};
  const sl = token.subline || {};
  const ch = token.inShotChapter || {};
  const ec = token.endCard || {};
  const sm = token.safeMargins || {};
  const archPal = token.palette || {};
  const matteDark = token.surface_dark || archPal.matteBlack || '#141312';
  const paperLight = token.surface_light || archPal.warmPaperWhite || archPal.warmParchment || '#F4F0EA';
  const ecBg = ec.plateMode === 'footage_hold' ? 'transparent' : matteDark;
  const ecIsLeftCol2 = ec.alignment === 'left-col-2';
  const fontCss = buildFontCss(baseUrl);

  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  ${fontCss}
  :root {
    --surface-dark: ${matteDark};
    --surface-light: ${paperLight};
    --radius: ${Math.min(2, token.radius_px ?? 0)}px;
    --stroke: ${token.stroke_px ?? 1}px;
    --shadow: none;
    --grid: ${token.grid_px ?? 8}px;
  }
  * { font-variant-numeric: ${token.numeric_variant || 'tabular-nums'}; box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: ${meta.width}px;
    height: ${meta.height}px;
    overflow: hidden;
    background: transparent !important;
    font-family: '${typo.body_font}', '${scriptFallback}', sans-serif;
    color: ${pal.ink || paperLight};
    -webkit-font-smoothing: antialiased;
  }
  #webgl-bg {
    position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none;
  }
  #three-stage {
    position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none;
  }
  #stage {
    position: absolute; inset: 0; width: 100%; height: 100%; overflow: hidden;
  }
  .layer { position: absolute; inset: 0; pointer-events: none; opacity: 0; }

  /* Editorial Kinetic Typography (10-Rule Anti-AI-Slop Compliant) */
  .kinetic-hero {
    display: flex; flex-direction: column; justify-content: center;
    padding: ${Math.round((sm.marginYPx ?? 86) * sy)}px ${Math.round((sm.marginXPx ?? 144) * sx)}px;
  }
  .kinetic-hero.align-center { align-items: center; text-align: center; background: transparent; }
  .kinetic-hero.align-left { align-items: flex-start; text-align: left; background: transparent; }
  .kinetic-hero.align-right { align-items: flex-end; text-align: right; background: transparent; }
  .eyebrow {
    font-family: '${sl.fontFamily || typo.mono_font || 'Space Mono'}', '${scriptFallback}', monospace;
    font-size: ${Math.round((sl.fontSizePx || 17) * sMin)}px; font-weight: ${sl.fontWeight || 400};
    letter-spacing: ${Math.max(0.08, sl.letterSpacingEm ?? 0.12)}em; text-transform: uppercase;
    color: ${pal.accent}; margin-bottom: 16px;
    display: flex; align-items: center; gap: 14px;
  }
  .eyebrow-rule {
    display: inline-block; height: 1px; width: 48px; background: ${pal.accent};
  }
  .mask-line { overflow: hidden; display: block; padding-bottom: 4px; }
  .display-word {
    display: inline-block;
    font-family: '${bm.fontFamily || typo.display_font}', '${scriptFallback}', serif;
    font-weight: ${bm.fontWeight || 500};
    line-height: ${bm.lineHeight || 1.05};
    letter-spacing: ${bm.letterSpacingEm ?? (typo.display_tracking_em ?? 0.02)}em;
    text-transform: ${bm.textTransform || 'none'};
  }
  .sub-copy {
    margin-top: 18px;
    font-family: '${sl.fontFamily || typo.body_font}', '${scriptFallback}', monospace;
    font-size: ${Math.round((sl.fontSizePx || 18) * sMin)}px;
    font-weight: ${sl.fontWeight || 400};
    letter-spacing: ${sl.letterSpacingEm ?? 0.10}em;
    text-transform: ${sl.textTransform || 'none'};
    color: ${paperLight}; max-width: 720px; line-height: 1.45;
  }

  /* Bare Editorial Containers (No Web UI Pill Chrome) */
  .editorial-box {
    position: absolute; inset: auto; display: flex; flex-direction: column;
    justify-content: center; align-items: stretch; overflow: hidden;
    border-radius: 0px; padding: calc(1.5 * var(--grid));
    overflow-wrap: anywhere;
  }
  .editorial-box.glass-card, .editorial-box.caption-dock {
    border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
    box-shadow: none; transform: none;
    background-color: var(--surface-dark);
  }
  .editorial-box.chapter-box {
    border: none; box-shadow: none; transform: none;
    background: transparent !important; padding: 0;
  }
  .editorial-box .cap-word { font-size: clamp(18px, 3vw, 38px); }
  .editorial-box.caption-dock, .editorial-box.chapter-box { flex-direction: row; align-items: center; flex-wrap: nowrap; align-content: center; }
  .editorial-box.end-card, .editorial-box.monumental-wrap { align-items: center; }
  .editorial-box.monumental-wrap { text-align: center !important; }
  .editorial-box svg text { fill: currentColor; }
  .editorial-box .glass-metric { font-size: clamp(26px, 6vw, 66px); }
  .editorial-box .display-word { max-width: 100%; }
  .editorial-box .glass-kicker, .editorial-box .eyebrow, .editorial-box .cap-word.active {
    color: var(--local-accent) !important;
  }
  .editorial-box :is(span,div):not(.glass-kicker,.eyebrow,.cap-word.active) { color: inherit; text-shadow: none; }
  .editorial-box .cap-word.emphasis { border-color: var(--local-accent); }
  .editorial-box .display-word.is-accent { color: var(--local-accent) !important; }
  .editorial-box .eyebrow-rule { background: var(--local-accent); }
  .glass-card {
    position: absolute;
    background: ${matteDark};
    border: 1px solid color-mix(in srgb, ${paperLight} 20%, transparent);
    box-shadow: none;
    border-radius: 0px;
    padding: 24px 28px;
    color: ${paperLight};
  }
  .glass-kicker {
    font-family: '${typo.mono_font || 'Space Mono'}', '${scriptFallback}', monospace;
    font-size: 14px; letter-spacing: 0.16em; text-transform: uppercase;
    color: ${pal.accent}; margin-bottom: 10px; font-weight: 400;
  }
  .glass-metric {
    font-family: '${typo.display_font}', '${scriptFallback}', serif;
    font-size: 64px; font-weight: 500; line-height: 1.0; color: ${paperLight};
  }
  .glass-desc {
    margin-top: 8px; font-size: 18px; color: ${paperLight}; letter-spacing: 0.02em; line-height: 1.38;
  }
  .bar-track {
    margin-top: 16px; height: 2px; width: 100%; background: rgba(244,240,234,0.18); border-radius: 0px; overflow: hidden;
  }
  .bar-fill {
    height: 100%; background: ${pal.accent}; width: 0%;
  }

  /* In-Shot Chapter Marker (Bare Editorial Type + Optional 1px Swiss Hairline + Bottom Scrim) */
  .chapter-scrim {
    position: absolute; left: 0; right: 0; bottom: 0; height: 34%; pointer-events: none;
    background: transparent;
  }
  .chapter-editorial {
    position: absolute; display: inline-flex; flex-direction: column; gap: 8px;
    white-space: nowrap; pointer-events: none;
  }
  .chapter-text-row {
    display: inline-flex; align-items: baseline; gap: 12px;
    font-family: '${ch.fontFamily || typo.mono_font || 'Space Mono'}', '${scriptFallback}', monospace;
    font-size: ${Math.round((ch.fontSizePx || 18) * sMin)}px;
    font-weight: ${ch.fontWeight || 400};
    letter-spacing: ${Math.max(ch.fontSizePx <= 24 ? 0.08 : -0.02, ch.letterSpacingEm ?? 0.10)}em;
    text-transform: ${ch.textTransform || 'uppercase'};
    color: ${paperLight};
    line-height: 1.15;
  }
  .chapter-hairline {
    height: 1px; width: 100%; transform-origin: left center;
    background: ${ch.hairlineRuleColor || 'rgba(244,240,234,0.45)'};
  }

  /* Behind-Subject Monumental Architectural Typography */
  .monumental-wrap {
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    width: 100%; height: 100%;
  }
  .monumental-text {
    font-family: '${typo.display_font}', '${scriptFallback}', sans-serif;
    font-size: 270px; font-weight: 800; letter-spacing: 0.08em; line-height: 0.88;
    text-transform: uppercase;
    color: ${paperLight};
  }
  .monumental-sub {
    font-family: '${typo.mono_font || typo.body_font}', '${scriptFallback}', monospace;
    font-size: 22px; font-weight: 500; letter-spacing: 0.24em;
    color: ${pal.accent}; margin-top: 18px; text-transform: uppercase;
  }

  .ground-plane {
    width: 100%; height: 100%; position: relative;
    border-top: 2px solid ${pal.accent};
    border-bottom: 2px solid ${pal.accent};
  }

  /* Broadcast Animated Captions */
  .caption-dock {
    position: absolute; left: 50%; transform: translateX(-50%);
    width: fit-content; height: fit-content;
    max-width: ${isPortrait ? 880 : 1120}px; text-align: center;
    padding: 10px 22px; border-radius: 0px;
    background: rgba(20, 19, 18, 0.84);
    border: 1px solid rgba(244, 240, 234, 0.16);
  }
  .cap-word {
    display: inline-block; margin: 0 9px;
    font-family: '${typo.body_font}', '${scriptFallback}', sans-serif;
    font-size: ${isPortrait ? 34 : 40}px; font-weight: 500; letter-spacing: 0.01em;
    color: rgba(244, 240, 234, 0.62);
  }
  .cap-word.spoken { color: ${paperLight}; }
  .cap-word.active {
    color: ${pal.accent};
    transform: translateY(-2px) scale(1.03);
  }
  .cap-word.emphasis {
    font-weight: 700;
    color: ${paperLight};
    border-bottom: 2px solid ${pal.accent};
  }

  .lower-third {
    position: absolute; left: ${Math.round((sm.marginXPx ?? 144) * sx)}px; bottom: ${Math.round((sm.marginYPx ?? 97) * sy + 36)}px;
    display: flex; align-items: stretch; gap: 16px;
    background: rgba(20, 19, 18, 0.82); padding: 12px 20px 12px 14px; border-radius: 0px;
    border: 1px solid rgba(244, 240, 234, 0.12);
  }
  .lt-bar { width: 2px; background: ${pal.accent}; }
  .lt-name {
    font-family: '${typo.display_font}', '${scriptFallback}', serif; font-size: 34px; font-weight: 500;
    letter-spacing: 0.04em; color: ${paperLight};
  }
  .lt-role {
    font-size: 15px; letter-spacing: 0.16em; text-transform: uppercase;
    color: ${pal.accent}; margin-top: 4px; font-weight: 400;
  }

  .letterbox-top, .letterbox-bot {
    position: absolute; left: 0; right: 0; background: ${matteDark}; z-index: 999;
  }
  .letterbox-top { top: 0; }
  .letterbox-bot { bottom: 0; }

  .end-card {
    position: absolute; inset: 0;
    width: 100%; height: 100%; opacity: 1;
    display: flex; flex-direction: column;
    background: ${ecBg};
    ${ecIsLeftCol2
      ? `align-items: flex-start; justify-content: flex-start; padding-left: ${Math.round((ec.xPx ?? 280) * sx)}px; padding-top: ${Math.round((ec.yPx ?? 490) * sy)}px; padding-right: ${Math.round((sm.marginXPx ?? 144) * sx)}px;`
      : `align-items: center; justify-content: center; padding: ${Math.round((sm.marginYPx ?? 97) * sy)}px ${Math.round((sm.marginXPx ?? 144) * sx)}px; transform: translateY(${Math.round((ec.offsetY ?? 0) * sy)}px);`}
  }
  .end-brand {
    max-width: 88%; overflow-wrap: normal; text-wrap: balance;
    font-family: '${bm.fontFamily || typo.display_font}', '${scriptFallback}', serif;
    font-size: ${Math.round((bm.fontSizePx || (isPortrait ? 56 : 76)) * sMin)}px;
    font-weight: ${bm.fontWeight || 500};
    line-height: ${bm.lineHeight || 1.08};
    letter-spacing: ${bm.letterSpacingEm ?? 0.12}em;
    text-transform: ${bm.textTransform || 'uppercase'};
    color: ${paperLight};
    text-align: ${ecIsLeftCol2 ? 'left' : 'center'};
  }
  .end-rule {
    height: 1px; background: ${ch.hairlineRuleColor || pal.accent};
    margin: ${Math.round((ec.gapPx ?? 24) * sy)}px 0;
    align-self: ${ecIsLeftCol2 ? 'flex-start' : 'center'};
  }
  .end-tag {
    font-family: '${sl.fontFamily || typo.mono_font || 'Space Mono'}', '${scriptFallback}', monospace;
    font-size: ${Math.round((sl.fontSizePx || 18) * sMin)}px;
    font-weight: ${sl.fontWeight || 400};
    letter-spacing: ${Math.max(sl.fontSizePx <= 24 && (sl.textTransform || 'uppercase') === 'uppercase' ? 0.08 : 0.0, sl.letterSpacingEm ?? 0.14)}em;
    text-transform: ${sl.textTransform || 'uppercase'};
    color: ${archPal.mutedInkSecondary || paperLight};
    text-align: ${ecIsLeftCol2 ? 'left' : 'center'};
  }
</style>
</head>
<body>
<canvas id="webgl-bg" width="${meta.width}" height="${meta.height}"></canvas>
<canvas id="fluid-stage" width="${meta.width}" height="${meta.height}" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;"></canvas>
<canvas id="three-stage" width="${meta.width}" height="${meta.height}"></canvas>
<canvas id="pixi-stage" width="${meta.width}" height="${meta.height}" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;"></canvas>
<div id="mojs-stage" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;"></div>
<div id="stage"></div>
<script src="${baseUrl}/vendor/gsap.min.js"></script>
${fs.existsSync(SPLIT_TEXT_PATH) ? `<script src="${baseUrl}/vendor/SplitText.min.js"></script>` : ''}
<script src="${baseUrl}/vendor/lottie.min.js"></script>
${fs.existsSync(PIXI_BUNDLE_PATH) ? `<script src="${baseUrl}/vendor/pixi.min.js"></script>` : ''}
${fs.existsSync(MOJS_BUNDLE_PATH) ? `<script src="${baseUrl}/vendor/mo.umd.js"></script>` : ''}
<script type="module">
import * as THREE from '${baseUrl}/vendor/three.module.js';
window.THREE = THREE;
if (${fs.existsSync(POSTPROC_BUNDLE_PATH) ? 'true' : 'false'}) {
  await new Promise((resolve) => {
    const s = document.createElement('script');
    s.src = '${baseUrl}/vendor/postprocessing.min.js';
    s.onload = resolve;
    s.onerror = resolve;
    document.head.appendChild(s);
  });
}
window.__LEAFRAY_WEBGL_ENGINES = {
  pixi: Boolean(window.PIXI),
  postprocessing: Boolean(window.POSTPROCESSING),
  mojs: Boolean(window.mojs),
};
import { BatchedRenderer, ParticleSystem, SphereEmitter, ConeEmitter, IntervalValue, ConstantValue, ConstantColor, ColorOverLife, SizeOverLife, PiecewiseBezier, Bezier, ColorRange, RenderMode } from '${baseUrl}/vendor/three.quarks.esm.js';
let SparkModule = null;
const needsSpark = ${JSON.stringify(layers)}.some(l => l.type === 'spark_splat');
if (needsSpark) {
  try { SparkModule = await import('${baseUrl}/vendor/spark.module.js'); } catch (e) { console.warn('Spark optional load:', e); }
}

const COMP = ${JSON.stringify(comp)};
const LAYERS = ${JSON.stringify(layers)};
const TRACK = ${JSON.stringify(trackingData || {})};
const W = COMP.meta.width, H = COMP.meta.height;
const PAL = COMP.design_system.palette;
const TOKEN = COMP.design_system.tokens || {};
const MAT = COMP.design_system.materials || {};

const ease = {
  outExpo: t => t >= 1 ? 1 : 1 - Math.pow(2, -10 * t),
  inOutCubic: t => t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3)/2,
  outQuart: t => 1 - Math.pow(1 - Math.min(Math.max(t,0),1), 4),
  outBack: t => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); },
  clamp: (v, a=0, b=1) => Math.max(a, Math.min(b, v))
};

// MotionMaxxing 12 empirically measured curves (fitted to 53 professional motion films)
const _guard = f => t => (t <= 0 ? 0 : t >= 1 ? 1 : f(t));
const _snapRamp = (w, tau) => { const n = w * (1 - Math.exp(-1 / tau)) + (1 - w); return t => (w * (1 - Math.exp(-t / tau)) + (1 - w) * t) / n; };
const _snapOver = (A, ta, td) => { const f = t => (1 + A * Math.exp(-t / td)) * (1 - Math.exp(-t / ta)); const n = f(1); return t => f(t) / n; };
const _spring = (c, om) => { const f = t => 1 - Math.exp(-c * t) * (Math.cos(om * t) + (c / om) * Math.sin(om * t)); const n = f(1); return t => f(t) / n; };
const _smoothP = p => t => { const a = Math.pow(t, p), b = Math.pow(1 - t, p); return a / (a + b); };
const MEASURED_EASE = {
  crashIn: _guard(_snapOver(2.0, 0.19, 0.218)),
  popOver: _guard(_spring(2.67, 4.36)),
  bounceHard: _guard(_spring(1.34, 5.07)),
  snapSettle: _guard(_snapRamp(0.942, 0.118)),
  softLand: _guard(t => (1 - Math.exp(-3.41 * t)) / (1 - Math.exp(-3.41))),
  whip: _guard(t => 1 - Math.pow(1 - t, 2.52)),
  glide: _guard(t => 1 - Math.pow(1 - t, 1.7)),
  cruise: _guard(t => t),
  softInOut: _guard(_smoothP(1.42)),
  gentleIn: _guard(t => Math.pow(t, 2.07)),
  accelExit: _guard(t => Math.pow(t, 2.6)),
  crashOut: _guard(t => Math.pow(t, 3.97)),
};
function _parseCubicBezier(spec) {
  const m = String(spec || '').match(/cubic-bezier\(\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*\)/);
  if (!m) return null;
  const x1 = Number(m[1]), y1 = Math.max(0, Math.min(1, Number(m[2])));
  const x2 = Number(m[3]), y2 = Math.max(0, Math.min(1, Number(m[4])));
  const sample = (a, b, t) => ((1 - 3 * b + 3 * a) * t + (3 * b - 6 * a)) * t * t + 3 * a * t;
  const slope = (a, b, t) => 3 * (1 - 3 * b + 3 * a) * t * t + 2 * (3 * b - 6 * a) * t + 3 * a;
  return _guard((x) => {
    let u = x;
    for (let i = 0; i < 6; i++) {
      const err = sample(x1, x2, u) - x;
      const d = slope(x1, x2, u);
      if (Math.abs(err) < 1e-4 || Math.abs(d) < 1e-5) break;
      u = Math.max(0, Math.min(1, u - err / d));
    }
    return sample(y1, y2, u);
  });
}
const _rawEaseSpec = COMP.design_system.tokens?.easing || COMP.design_system.tokens?.motion?.easing || MAT.motion_ease || 'softLand';
const activeEaseFn = _parseCubicBezier(_rawEaseSpec) || MEASURED_EASE[_rawEaseSpec] || MEASURED_EASE.softLand;

// 1. Native WebGL2 GLSL Volumetric Specular Light Sweep, Dust Motes & Orbital Rings Shader
let gl = null, glProg = null, uTimeLoc = null, uOpLoc = null, uColLoc = null, uRingsLoc = null, uModeLoc = null;
const hasGL = LAYERS.some(l => l.type === 'threejs_shader');
if (hasGL) {
  const canvas = document.getElementById('webgl-bg');
  gl = canvas.getContext('webgl2', { alpha: true, antialias: true, preserveDrawingBuffer: true })
    || canvas.getContext('webgl', { alpha: true, antialias: true, preserveDrawingBuffer: true });
  if (gl) {
    const vsSrc = 'attribute vec2 aPos; varying vec2 vUv; void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }';
    const fsSrc = \`
      precision highp float;
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uColor;
      uniform float uRings;
      uniform float uMode;
      varying vec2 vUv;
      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      void main() {
        vec2 uv = vUv;
        float sweepPos = fract(uTime * 0.19) * 1.8 - 0.4;
        float diag = (uv.x * 0.78 + uv.y * 0.35);
        float beam = exp(-pow((diag - sweepPos) * 5.4, 2.0)) * 0.30;
        float rim = exp(-length((uv - vec2(0.5, 0.48)) * vec2(1.05, 1.55)) * 2.5) * 0.16;
        float motes = 0.0;
        for (int i = 0; i < 22; i++) {
          float fi = float(i);
          vec2 p = vec2(fract(hash(vec2(fi, 1.3)) + uTime * (0.011 + hash(vec2(fi, 2.7)) * 0.018)),
                        fract(hash(vec2(fi, 4.1)) + uTime * (0.015 + hash(vec2(fi, 5.9)) * 0.014)));
          float d = length((uv - p) * vec2(1.777, 1.0));
          motes += smoothstep(0.0055, 0.001, d) * (0.35 + 0.65 * sin(uTime * 2.8 + fi));
        }
        float grid = 0.0;
        if (uMode > 0.5) {
          vec2 g = abs(fract(uv * vec2(16.0, 9.0) - 0.5) - 0.5) / 0.03;
          float line = 1.0 - min(min(g.x, g.y), 1.0);
          grid = line * 0.09 * (0.5 + 0.5 * sin(uTime * 1.4 + uv.x * 4.0));
        }
        float rings = 0.0;
        if (uRings > 0.5) {
          vec2 c = (uv - vec2(0.5, 0.48)) * vec2(1.777, 1.0);
          float r = length(c);
          float ang = atan(c.y, c.x);
          float r1 = smoothstep(0.0045, 0.0008, abs(r - 0.34 - 0.012 * sin(ang * 2.0 + uTime * 1.8)));
          float r2 = smoothstep(0.0032, 0.0006, abs(r - 0.43 + 0.015 * cos(ang * 3.0 - uTime * 1.4)));
          rings = (r1 * 0.55 + r2 * 0.35) * (0.65 + 0.35 * sin(ang + uTime * 2.0));
        }
        float alpha = clamp((beam + rim + motes * 0.34 + rings + grid) * uOpacity, 0.0, 0.90);
        gl_FragColor = vec4(uColor * (1.1 + beam + rings * 0.6), alpha);
      }
    \`;
    const compile = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
    glProg = gl.createProgram();
    gl.attachShader(glProg, compile(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(glProg, compile(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(glProg);
    gl.useProgram(glProg);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(glProg, 'aPos');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    uTimeLoc = gl.getUniformLocation(glProg, 'uTime');
    uOpLoc = gl.getUniformLocation(glProg, 'uOpacity');
    uColLoc = gl.getUniformLocation(glProg, 'uColor');
    uRingsLoc = gl.getUniformLocation(glProg, 'uRings');
    uModeLoc = gl.getUniformLocation(glProg, 'uMode');
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  }
}

// 2. Real Three.js 3D Objects + three.quarks Particle VFX + Spark Gaussian Splatting
let threeCtx = null;
const threeLayers = LAYERS.filter(l => l.type === 'threejs_3d_object' || l.type === 'quarks_vfx' || l.type === 'spark_splat');
if (threeLayers.length > 0) {
  const c3 = document.getElementById('three-stage');
  const renderer = new THREE.WebGLRenderer({ canvas: c3, alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(W, H, false);
  renderer.setClearColor(0x000000, 0);
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(36, W / H, 0.1, 100);
  cam.position.set(0, 0.15, 5.2);
  const key = new THREE.DirectionalLight(0xfff3dc, 2.8); key.position.set(3, 4, 5);
  const rimL = new THREE.DirectionalLight(PAL.accent, 2.2); rimL.position.set(-4, -2, 2);
  scene.add(key, rimL, new THREE.AmbientLight(0xffffff, 0.55));
  const meshes = [];
  let quarksBatch = null;
  const quarkSystems = [];
  const sparkEntries = [];

  for (const l of threeLayers) {
    const c = l.content || {};
    if (l.type === 'threejs_3d_object') {
      const shape = c.geometry || 'orbital_rings';
      const grp = new THREE.Group();
      const matPbr = new THREE.MeshStandardMaterial({ color: c.color || PAL.accent, metalness: 0.82, roughness: 0.18 });
      const wireMat = new THREE.MeshBasicMaterial({ color: c.color || PAL.accent, wireframe: true, transparent: true, opacity: 0.55 });
      if (shape === 'icosahedron_wire') {
        grp.add(new THREE.Mesh(new THREE.IcosahedronGeometry(0.82, 1), wireMat));
        grp.add(new THREE.Mesh(new THREE.OctahedronGeometry(0.42, 0), matPbr));
      } else if (shape === 'torus_knot') {
        grp.add(new THREE.Mesh(new THREE.TorusKnotGeometry(0.58, 0.14, 96, 16), matPbr));
      } else if (shape === 'sculpt_pedestal') {
        // Img2ThreeJS procedural studio rig: rounded core + chamfered rings + floating satellites
        const base = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.72, 0.18, 48), matPbr);
        base.position.y = -0.42;
        const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.48, 2), matPbr);
        const halo = new THREE.Mesh(new THREE.TorusGeometry(0.84, 0.018, 16, 80), wireMat);
        halo.rotation.x = Math.PI * 0.42;
        grp.add(base, core, halo);
      } else {
        const r1 = new THREE.Mesh(new THREE.TorusGeometry(0.88, 0.024, 16, 80), matPbr);
        const r2 = new THREE.Mesh(new THREE.TorusGeometry(0.64, 0.018, 16, 72), wireMat);
        r2.rotation.x = Math.PI * 0.35;
        grp.add(r1, r2);
      }
      grp.position.set((c.x_norm ?? 0.5) * 4.4 - 2.2, (0.5 - (c.y_norm ?? 0.5)) * 2.4, 0);
      grp.scale.setScalar(c.scale ?? 0.72);
      grp.visible = false;
      scene.add(grp);
      meshes.push({ layer: l, grp });
    } else if (l.type === 'quarks_vfx') {
      if (!quarksBatch) {
        quarksBatch = new BatchedRenderer();
        scene.add(quarksBatch);
      }
      const pCanvas = document.createElement('canvas');
      pCanvas.width = 64; pCanvas.height = 64;
      const pCtx = pCanvas.getContext('2d');
      const grad = pCtx.createRadialGradient(32, 32, 0, 32, 32, 32);
      grad.addColorStop(0, 'rgba(255,255,255,1)');
      grad.addColorStop(0.35, 'rgba(255,235,195,0.85)');
      grad.addColorStop(1, 'rgba(255,255,255,0)');
      pCtx.fillStyle = grad; pCtx.fillRect(0, 0, 64, 64);
      const pTex = new THREE.CanvasTexture(pCanvas);
      const tok = Object.assign({}, TOKEN, c.tokens || {});
      const col = new THREE.Color(c.color || tok.accent || PAL.accent);
      const ps = new ParticleSystem({
        duration: Math.max(1.0, l.end_s - l.start_s),
        looping: true,
        startLife: new IntervalValue(0.8, 1.8),
        startSpeed: new IntervalValue(0.4, 1.8),
        startSize: new IntervalValue(0.05, 0.16),
        startColor: new ConstantColor(new THREE.Vector4(col.r, col.g, col.b, 0.9)),
        worldSpace: true,
        emissionOverTime: new ConstantValue(c.rate ?? 38),
        shape: c.emitter === 'cone' ? new ConeEmitter({ radius: 0.45, angle: 0.65 }) : new SphereEmitter({ radius: 1.4 }),
        material: new THREE.MeshBasicMaterial({ map: pTex, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false }),
        renderMode: RenderMode.BillBoard,
        behaviors: [
          new ColorOverLife(new ColorRange(new THREE.Vector4(1, 1, 1, 0.95), new THREE.Vector4(col.r, col.g, col.b, 0.0))),
          new SizeOverLife(new PiecewiseBezier([[new Bezier(0.4, 1.0, 0.9, 0.0), 0]])),
        ],
      });
      ps.emitter.position.set((c.x_norm ?? 0.5) * 4.2 - 2.1, (0.5 - (c.y_norm ?? 0.5)) * 2.2, 0);
      scene.add(ps.emitter);
      quarksBatch.addSystem(ps);
      quarkSystems.push({ layer: l, ps, lastT: -1 });
    } else if (l.type === 'spark_splat' && SparkModule) {
      const spark = new SparkModule.SparkRenderer({ renderer });
      scene.add(spark);
      const tok = Object.assign({}, TOKEN, c.tokens || {});
      const col = new THREE.Color(c.color || tok.accent || PAL.accent);
      const splatMesh = new SparkModule.SplatMesh({
        constructSplats: (splats) => {
          const N = 420;
          for (let i = 0; i < N; i++) {
            const u = (i / N) * Math.PI * 2 * 3.0;
            const rad = 0.6 + 0.9 * (i / N);
            const px = Math.cos(u) * rad;
            const py = Math.sin(u * 0.7) * 0.55;
            const pz = Math.sin(u) * rad * 0.6 - 0.5;
            splats.pushSplat(
              new THREE.Vector3(px, py, pz),
              new THREE.Vector3(0.035, 0.035, 0.035),
              new THREE.Quaternion(),
              0.72,
              col
            );
          }
        },
      });
      splatMesh.visible = false;
      scene.add(splatMesh);
      sparkEntries.push({ layer: l, splatMesh });
    }
  }
  let composer = null;
  if (window.POSTPROCESSING) {
    try {
      const PP = window.POSTPROCESSING;
      composer = new PP.EffectComposer(renderer, { frameBufferType: THREE.HalfFloatType });
      composer.addPass(new PP.RenderPass(scene, cam));
      const bloom = new PP.BloomEffect({ intensity: 0.36, luminanceThreshold: 0.65, mipmapBlur: true });
      const tone = new PP.ToneMappingEffect({ mode: PP.ToneMappingMode.ACES_FILMIC });
      composer.addPass(new PP.EffectPass(cam, bloom, tone));
    } catch (e) {
      composer = null;
    }
  }
  threeCtx = { renderer, composer, scene, cam, meshes, quarksBatch, quarkSystems, sparkEntries };
}

// 2c. PixiJS WebGL2 Crisp 2D Accent Layer & Deterministic Mo.js Beat Bursts (VFX layers only — never on editorial chapter_badge/end_card)
let pixiApp = null, pixiGraphic = null, pixiFallback = null;
const pixiLayers = LAYERS.filter(l => l.type === 'quarks_vfx');
if (pixiLayers.length > 0 && window.PIXI && window.PIXI.Application) {
  try {
    const pc = document.getElementById('pixi-stage');
    const app = new window.PIXI.Application();
    await app.init({
      canvas: pc,
      preference: "webgl",
      width: W,
      height: H,
      backgroundAlpha: 0,
      antialias: true,
      preserveDrawingBuffer: true,
      autoStart: false,
    });
    pixiGraphic = new window.PIXI.Graphics();
    app.stage.addChild(pixiGraphic);
    pixiApp = app;
  } catch (e) {
    pixiApp = null;
  }
}
function usePixiCanvasFallback() {
  const original = document.getElementById('pixi-stage');
  const replacement = original.cloneNode(false);
  original.replaceWith(replacement);
  pixiFallback = replacement.getContext('2d', { alpha: true });
}
if (pixiLayers.length && !pixiApp) usePixiCanvasFallback();
const moBursts = [];
if (window.mojs) {
  const moParent = document.getElementById('mojs-stage');
  for (const l of LAYERS) {
    if (l.type === 'spark_splat') {
      const c = l.content || {};
      const ex = (c.editorial_box ? (c.editorial_box[0] + c.editorial_box[2]) * 0.5 * W : (c.left_px != null ? c.left_px + 60 : W - 140));
      const ey = (c.editorial_box ? c.editorial_box[1] * H + 28 : (c.top_px != null ? c.top_px + 24 : 96));
      try {
        const b = new window.mojs.Burst({
          parent: moParent,
          left: Math.round(ex),
          top: Math.round(ey),
          radius: { 6: 46 },
          count: 6,
          children: { shape: 'circle', radius: { 4: 0 }, fill: PAL.accent || '#e0a964', duration: 480, opacity: { 0.85: 0 } },
        });
        moBursts.push({ layer: l, burst: b });
      } catch (e) {}
    }
  }
}

// 2b. Navier-Stokes WebGL Fluid Simulation Renderer (adapted from PavelDoGreat/WebGL-Fluid-Simulation, MIT)
let fluidCtx = null;
const fluidLayers = LAYERS.filter(l => l.type === 'webgl_fluid');
if (fluidLayers.length > 0) {
  const fc = document.getElementById('fluid-stage');
  const fgl = fc.getContext('webgl2', { alpha: true, preserveDrawingBuffer: true });
  if (fgl) {
    const fvs = 'attribute vec2 aPos; varying vec2 vUv; void main(){ vUv=aPos*0.5+0.5; gl_Position=vec4(aPos,0.0,1.0); }';
    const ffs = \`
      precision highp float;
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      varying vec2 vUv;
      vec2 curlNoise(vec2 p, float t) {
        float a = sin(p.x * 3.1 + t * 0.9) * cos(p.y * 2.7 - t * 0.7);
        float b = cos(p.x * 2.4 - t * 0.8) * sin(p.y * 3.5 + t * 1.1);
        return vec2(a - b, a + b);
      }
      void main() {
        vec2 uv = vUv;
        vec2 q = uv;
        for (int i = 0; i < 4; i++) {
          q += 0.085 * curlNoise(q * (1.4 + float(i) * 0.55), uTime * (0.6 + 0.15 * float(i)));
        }
        float swirl = 0.5 + 0.5 * sin(q.x * 6.5 + q.y * 5.2 - uTime * 1.6);
        float ribbon = smoothstep(0.45, 0.92, swirl) * (1.0 - smoothstep(0.92, 1.0, swirl) * 0.4);
        float edgeMask = smoothstep(0.0, 0.25, uv.x) * smoothstep(1.0, 0.75, uv.x) * smoothstep(0.0, 0.25, uv.y) * smoothstep(1.0, 0.75, uv.y);
        vec3 col = mix(uColorA, uColorB, swirl);
        gl_FragColor = vec4(col * (0.9 + 0.45 * ribbon), ribbon * edgeMask * uOpacity);
      }
    \`;
    const compSh = (tp, sr) => { const s = fgl.createShader(tp); fgl.shaderSource(s, sr); fgl.compileShader(s); return s; };
    const prog = fgl.createProgram();
    fgl.attachShader(prog, compSh(fgl.VERTEX_SHADER, fvs));
    fgl.attachShader(prog, compSh(fgl.FRAGMENT_SHADER, ffs));
    fgl.linkProgram(prog);
    fgl.useProgram(prog);
    const fb = fgl.createBuffer();
    fgl.bindBuffer(fgl.ARRAY_BUFFER, fb);
    fgl.bufferData(fgl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), fgl.STATIC_DRAW);
    const floc = fgl.getAttribLocation(prog, 'aPos');
    fgl.enableVertexAttribArray(floc);
    fgl.vertexAttribPointer(floc, 2, fgl.FLOAT, false, 0, 0);
    fgl.enable(fgl.BLEND);
    fgl.blendFunc(fgl.SRC_ALPHA, fgl.ONE_MINUS_SRC_ALPHA);
    fluidCtx = {
      fgl, prog,
      uTime: fgl.getUniformLocation(prog, 'uTime'),
      uOp: fgl.getUniformLocation(prog, 'uOpacity'),
      uColA: fgl.getUniformLocation(prog, 'uColorA'),
      uColB: fgl.getUniformLocation(prog, 'uColorB'),
    };
  }
}

function hexToRgbNorm(hex) {
  const h = (hex || '#d9a45b').replace('#', '');
  return [parseInt(h.slice(0,2),16)/255, parseInt(h.slice(2,4),16)/255, parseInt(h.slice(4,6),16)/255];
}
const accentRgb = hexToRgbNorm(PAL.accent);

const stage = document.getElementById('stage');

if ('${targetZLayer}' === 'foreground_overlay' && MAT.letterbox_ratio && MAT.letterbox_ratio > 1.78) {
  const activeH = Math.round(W / MAT.letterbox_ratio);
  const barH = Math.max(0, Math.round((H - activeH) / 2));
  if (barH > 2) {
    const top = document.createElement('div'); top.className = 'letterbox-top'; top.style.height = barH + 'px';
    const bot = document.createElement('div'); bot.className = 'letterbox-bot'; bot.style.height = barH + 'px';
    stage.appendChild(top); stage.appendChild(bot);
  }
}

const escAttr = s => esc(s).replace(/"/g,'&quot;');
const esc = s => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

const domLayers = LAYERS.map(layer => {
  const el = document.createElement('div');
  el.className = 'layer';
  el.dataset.id = layer.id;
  const c = layer.content || {};

  if (layer.type === 'kinetic_title') {
    const align = c.align || 'left';
    el.classList.add('kinetic-hero', 'align-' + align);
    if (c.top_offset_px) el.style.paddingTop = c.top_offset_px + 'px';
    const linesHtml = (c.lines || []).map((ln, idx) =>
      \`<span class="mask-line"><span class="display-word \${idx === c.accent_line ? 'is-accent' : ''}" data-line="\${idx}" style="font-size:\${c.font_size || (W < H ? 74 : 116)}px; color:\${idx === c.accent_line ? PAL.accent : PAL.ink}">\${esc(ln)}</span></span>\`
    ).join('');
    el.innerHTML = \`
      \${c.eyebrow ? \`<div class="eyebrow"><span class="eyebrow-rule"></span><span>\${esc(c.eyebrow)}</span></div>\` : ''}
      <div class="title-stack">\${linesHtml}</div>
      \${c.subtitle ? \`<div class="sub-copy">\${esc(c.subtitle)}</div>\` : ''}
    \`;
  } else if (layer.type === 'glass_card') {
    const pos = c.right_px != null ? \`right:\${c.right_px}px;\` : \`left:\${c.x_px ?? 110}px;\`;
    const vpos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.y_px ?? 600}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${pos} \${vpos} width:\${c.width_px ?? 460}px;">
        <div class="glass-kicker">\${esc(c.kicker || '')}</div>
        <div class="glass-metric">\${esc(c.metric || '')}</div>
        <div class="glass-desc">\${esc(c.desc || '')}</div>
        \${c.bar_pct != null ? '<div class="bar-track"><div class="bar-fill"></div></div>' : ''}
      </div>
    \`;
  } else if (layer.type === 'monumental_behind') {
    el.innerHTML = \`
      <div class="monumental-wrap" style="padding-bottom:\${c.bottom_pad_px ?? 240}px; padding-top:\${c.top_pad_px ?? 0}px;">
        <div class="monumental-text" style="font-size:\${c.font_size ?? 285}px; color:\${c.color || 'rgba(248, 245, 238, 0.92)'};">\${esc(c.text || '')}</div>
        \${c.subtext ? \`<div class="monumental-sub">\${esc(c.subtext)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'ground_telemetry') {
    const gtTok = Object.assign({}, TOKEN, c.tokens || {});
    const gtAccent = gtTok.accent || PAL.accent;
    const gtInk = gtTok.surface_light || PAL.ink;
    const gtSurface = gtTok.surface_dark || '#111318';
    const gtStroke = Number(gtTok.stroke_px ?? 1) * 3;
    el.innerHTML = \`
      <svg class="ground-plane" viewBox="0 0 1920 1080" preserveAspectRatio="none" style="border-color:\${gtAccent};">
        <defs>
          <linearGradient id="laneGrad_\${esc(layer.id)}" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="\${gtAccent}" stop-opacity="0.0"/>
            <stop offset="25%" stop-color="\${gtAccent}" stop-opacity="0.72"/>
            <stop offset="75%" stop-color="\${gtAccent}" stop-opacity="0.72"/>
            <stop offset="100%" stop-color="\${gtAccent}" stop-opacity="0.0"/>
          </linearGradient>
        </defs>
        <rect x="60" y="90" width="1800" height="900" rx="\${Number(gtTok.radius_px ?? 16)}" fill="\${gtSurface}29" stroke="url(#laneGrad_\${esc(layer.id)})" stroke-width="\${gtStroke + 1}" />
        <line x1="60" y1="540" x2="1860" y2="540" stroke="url(#laneGrad_\${esc(layer.id)})" stroke-width="\${gtStroke}" stroke-dasharray="28 18" />
        \${Array.from({length: 9}, (_, i) => {
          const x = 180 + i * 195;
          return \`<line x1="\${x}" y1="120" x2="\${x}" y2="210" stroke="\${gtAccent}" stroke-width="\${gtStroke + 1}" opacity="0.65"/>
                  <line x1="\${x}" y1="870" x2="\${x}" y2="960" stroke="\${gtAccent}" stroke-width="\${gtStroke + 1}" opacity="0.65"/>
                  <text x="\${x}" y="275" fill="\${gtInk}" font-family="\${gtTok.mono_font || '${typo.mono_font || 'JetBrains Mono'}'}, ${scriptFallback}, monospace" font-size="38" font-weight="700" text-anchor="middle" opacity="0.72">0\${i+1}M</text>\`;
        }).join('')}
        <text x="960" y="760" fill="\${gtAccent}" font-family="\${gtTok.display_font || '${typo.display_font}'}, ${scriptFallback}, sans-serif" font-size="135" letter-spacing="28" text-anchor="middle" opacity="0.82">\${esc(c.label || 'KINETIC VECTOR // TRACKING')}</text>
      </svg>
    \`;
  } else if (layer.type === 'subject_callout') {
    el.innerHTML = \`
      <svg width="\${W}" height="\${H}" viewBox="0 0 \${W} \${H}">
        <g class="callout-g">
          <circle class="c-ring" cx="0" cy="0" r="14" fill="none" stroke="\${PAL.accent}" stroke-width="2.5" />
          <circle class="c-dot" cx="0" cy="0" r="4" fill="\${PAL.accent}" />
          <polyline class="c-line" points="0,0 -70,-52 -285,-52" fill="none" stroke="\${PAL.accent}" stroke-width="2" />
          <rect x="-310" y="-104" width="256" height="48" rx="6" fill="var(--surface-dark)" fill-opacity="0.86" stroke="\${PAL.accent}" stroke-opacity="0.52" stroke-width="${Number(token.stroke_px ?? 1) * 1.2}" />
          <text class="c-title" x="-294" y="-82" fill="\${PAL.accent}" font-family="${typo.body_font}, ${scriptFallback}, sans-serif" font-size="13" font-weight="700" letter-spacing="2.0">\${esc(c.label || 'TRACKED TELEMETRY')}</text>
          <text class="c-val" x="-294" y="-64" fill="var(--surface-light)" font-family="${typo.mono_font || 'JetBrains Mono'}, ${scriptFallback}, monospace" font-size="15" font-weight="700">\${esc(c.static_value || 'LOCKED')}</text>
        </g>
      </svg>
    \`;
  } else if (layer.type === 'caption_track') {
    const botPx = c.bottom_px ?? (W < H ? 240 : 72);
    el.style.opacity = '0';
    el.innerHTML = \`<div class="caption-dock" style="bottom:\${botPx}px;"></div>\`;
  } else if (layer.type === 'chapter_badge') {
    const chTok = TOKEN.inShotChapter || {};
    const cstyle = String(c.containerStyle || chTok.containerStyle || 'none');
    const defX = Math.round((chTok.xPx ?? (c.align === 'top_left' ? 144 : 154)) * ${sx});
    const defY = Math.round((chTok.yPx ?? 955) * ${sy});
    const isBottomCenter = chTok.anchor === 'bottom-center';
    const posCss = isBottomCenter
      ? \`left:50%; top:\${defY}px; transform:translateX(-50%);\`
      : \`left:\${defX}px; top:\${defY}px;\`;
    const codeTxt = c.code ? esc(c.code) : '';
    const labelTxt = esc(c.label || '');
    const sep = codeTxt && labelTxt ? ' — ' : '';
    const hairlineHtml = cstyle === 'hairline_rule'
      ? \`<div class="chapter-hairline" style="transform:scaleX(0);"></div>\` : '';
    el.innerHTML = \`
      <div class="chapter-scrim"></div>
      <div class="chapter-editorial" style="\${posCss}">
        <div class="chapter-text-row"><span>\${codeTxt}\${sep}\${labelTxt}</span></div>
        \${hairlineHtml}
      </div>
    \`;
  } else if (layer.type === 'lower_third') {
    el.innerHTML = \`
      <div class="lower-third">
        <div class="lt-bar"></div>
        <div>
          <div class="lt-name">\${esc(c.name || '')}</div>
          <div class="lt-role">\${esc(c.role || '')}</div>
        </div>
      </div>
    \`;
  } else if (layer.type === 'emphasis_card') {
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 460}px; border-left: 4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || 'KEY INSIGHT')}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:38px; font-weight:700; line-height:1.12; color:\${PAL.ink};">\${esc(c.headline || '')}</div>
        <div class="glass-desc">\${esc(c.detail || '')}</div>
      </div>
    \`;
  } else if (layer.type === 'infographic_panel') {
    const bars = Array.isArray(c.bars) ? c.bars : [];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 120}px;\`;
    const barsHtml = bars.map((b, idx) => \`
      <div style="margin-top:14px;">
        <div style="display:flex; justify-content:space-between; font-size:15px; font-weight:600; color:var(--surface-light);">
          <span>\${esc(b.label || '')}</span>
          <span style="font-family:'${typo.mono_font || 'JetBrains Mono'}','${scriptFallback}',monospace; color:\${PAL.accent};" class="info-value" data-value="\${escAttr(b.value_text || '')}">\${esc(b.value_text || '')}</span>
        </div>
        <div class="bar-track" style="height:6px; margin-top:6px;">
          <div class="info-bar-fill" data-pct="\${Number(b.value_pct ?? 75)}" style="height:100%; width:0%; background:linear-gradient(90deg,\${PAL.accent},var(--surface-light));"></div>
        </div>
      </div>
    \`).join('');
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 470}px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || 'DATA TELEMETRY')}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:32px; font-weight:700; line-height:1.12;">\${esc(c.title || '')}</div>
        \${barsHtml}
        \${c.footnote ? \`<div class="glass-desc" style="font-size:15px; margin-top:14px;">\${esc(c.footnote)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'custom_svg_diagram' || layer.type === 'fascia_network') {
    const nodes = Array.isArray(c.nodes) ? c.nodes : [
      { x: 110, y: 78, label: 'NODE A' },
      { x: 265, y: 128, label: 'CORE VECTOR' },
      { x: 165, y: 178, label: 'NODE B' },
    ];
    const paths = Array.isArray(c.paths) ? c.paths : [
      'M18,45 C120,92 220,50 405,98',
      'M24,122 C145,88 265,168 412,136',
      'M14,195 C140,152 270,210 408,184',
    ];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 490}px; padding:24px 28px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || 'SYSTEM ARCHITECTURE')}</div>
        <svg width="430" height="220" viewBox="0 0 430 220" style="display:block; margin: 6px 0 8px 0;">
          <g stroke="\${PAL.accent}" fill="none" stroke-linecap="round">
            \${paths.map((d, i) => \`<path d="\${esc(d)}" stroke-width="\${2.2 + (i % 2) * 0.6}" opacity="0.88"/>\`).join('')}
            \${nodes.map(n => \`<circle cx="\${Number(n.x)}" cy="\${Number(n.y)}" r="7" fill="\${PAL.accent}"/>\`).join('')}
          </g>
          \${nodes.map(n => \`<text x="\${Number(n.x) + 14}" y="\${Number(n.y) + 4}" fill="#ffffff" font-family="${typo.body_font}, ${scriptFallback}, sans-serif" font-size="13" font-weight="700" letter-spacing="1.4">\${esc(n.label)}</text>\`).join('')}
        </svg>
        <div class="glass-desc" style="font-size:16px;">\${esc(c.caption || '')}</div>
      </div>
    \`;
  } else if (layer.type === 'vector_math_diagram') {
    // Manim & Motion-Canvas inspired animated SVG path draw-on + nodes
    const nodes = Array.isArray(c.nodes) ? c.nodes : [{ x: 70, y: 150, label: 'T0' }, { x: 220, y: 46, label: 'PEAK' }, { x: 370, y: 120, label: 'END' }];
    const paths = Array.isArray(c.paths) ? c.paths : ['M 32,186 L 408,186', 'M 32,186 L 32,24', 'M 32,165 Q 190,15 395,115'];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 490}px; padding:22px 26px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || 'MATHEMATICAL ANALYSIS')}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:26px; font-weight:700; margin-bottom:6px;">\${esc(c.title || 'KINEMATIC CURVE')}</div>
        <svg class="vmath-svg" width="\${c.svg_width ?? 440}" height="\${c.svg_height ?? 210}" viewBox="0 0 \${c.svg_width ?? 440} \${c.svg_height ?? 210}" style="display:block;">
          \${paths.map((d, idx) => \`<path class="vmath-path" data-idx="\${idx}" d="\${esc(d)}" fill="none" stroke="\${idx < 2 ? 'rgba(255,255,255,0.28)' : PAL.accent}" stroke-width="\${idx < 2 ? 1.5 : 3.2}" stroke-linecap="round"/>\`).join('')}
          \${nodes.map(n => \`<circle cx="\${Number(n.x)}" cy="\${Number(n.y)}" r="5.5" fill="\${PAL.accent}"/><text x="\${Number(n.x) + 10}" y="\${Number(n.y) - 6}" fill="#ffffff" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700">\${esc(n.label)}</text>\`).join('')}
        </svg>
        \${c.caption ? \`<div class="glass-desc" style="font-size:15px; margin-top:4px;">\${esc(c.caption)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'anatomy_reveal' || layer.type === 'teardown_cutaway') {
    // Isometric 4-tone exploded assembly (anatomy-reveal-skill) & mechanical cutaway gauges (teardown)
    const parts = Array.isArray(c.parts) && c.parts.length ? c.parts : [
      { label: 'SHELL', y: 40, w: 130, h: 42, shade: '#f1e6d2' },
      { label: 'CORE DRIVE', y: 94, w: 108, h: 48, shade: PAL.accent },
      { label: 'BASE CHASSIS', y: 154, w: 146, h: 36, shade: '#8fa3b8' },
    ];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 460}px; padding:22px 26px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || (layer.type === 'teardown_cutaway' ? 'SUBSYSTEM CUTAWAY' : 'ISOMETRIC ANATOMY'))}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:28px; font-weight:700; margin-bottom:10px;">\${esc(c.headline || 'STRUCTURAL BREAKDOWN')}</div>
        <svg class="iso-svg" width="400" height="220" viewBox="0 0 400 220" style="display:block;">
          \${parts.map((pt, idx) => \`
            <g class="iso-part" data-idx="\${idx}">
              <polygon points="\${200 - pt.w/2},\${pt.y} 200,\${pt.y - 18} \${200 + pt.w/2},\${pt.y} 200,\${pt.y + 18}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.92" stroke="#111" stroke-width="1.2"/>
              <polygon points="\${200 - pt.w/2},\${pt.y} 200,\${pt.y + 18} 200,\${pt.y + pt.h} \${200 - pt.w/2},\${pt.y + pt.h - 18}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.68" stroke="#111" stroke-width="1.2"/>
              <polygon points="200,\${pt.y + 18} \${200 + pt.w/2},\${pt.y} \${200 + pt.w/2},\${pt.y + pt.h - 18} 200,\${pt.y + pt.h}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.45" stroke="#111" stroke-width="1.2"/>
              <line x1="\${200 + pt.w/2 + 4}" y1="\${pt.y + 4}" x2="310" y2="\${pt.y + 4}" stroke="\${PAL.accent}" stroke-width="1.4" stroke-dasharray="4 3"/>
              <text x="316" y="\${pt.y + 8}" fill="#ffffff" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700">\${esc(pt.label || ('PART ' + (idx+1)))}</text>
            </g>
          \`).join('')}
        </svg>
        \${c.subtext ? \`<div class="glass-desc" style="font-size:15px;">\${esc(c.subtext)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'lip_sync_overlay') {
    // DanielSWolf/rhubarb-lip-sync Preston Blair A-H / X animated mouth shape badge
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:210px; padding:14px 18px; display:flex; align-items:center; gap:14px;">
        <svg class="viseme-svg" width="56" height="44" viewBox="0 0 56 44">
          <rect x="2" y="2" width="52" height="40" rx="10" fill="rgba(255,255,255,0.06)" stroke="\${PAL.accent}" stroke-width="1.5"/>
          <path class="viseme-mouth" d="M 14,22 Q 28,22 42,22" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>
        </svg>
        <div>
          <div class="glass-kicker" style="margin-bottom:2px;">\${esc(c.label || 'VOICE SYNC')}</div>
          <div class="viseme-code" style="font-family:'JetBrains Mono','${scriptFallback}',monospace; font-size:16px; font-weight:700; color:\${PAL.ink};">SHAPE X</div>
        </div>
      </div>
    \`;
  } else if (layer.type === 'lottie_animation') {
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`<div class="lottie-box" style="position:absolute; \${hPos} \${vPos} width:\${c.size_px ?? 180}px; height:\${c.size_px ?? 180}px;"></div>\`;
  } else if (layer.type === 'art_style_overlay') {
    // mg-styles-15 / huashu-art-motion / anidoodle style accents (cel_boil, collage, bauhaus, hud, ink_wash)
    const st = c.style || MAT.art_style || 'kinetic_hud';
    if (st === 'kinetic_hud') {
      el.innerHTML = \`
        <svg width="\${W}" height="\${H}" viewBox="0 0 \${W} \${H}" style="opacity:0.42;">
          <path d="M 48,96 L 48,48 L 96,48 M \${W-96},48 L \${W-48},48 L \${W-48},96 M 48,\${H-96} L 48,\${H-48} L 96,\${H-48} M \${W-96},\${H-48} L \${W-48},\${H-48} L \${W-48},\${H-96}" fill="none" stroke="\${PAL.accent}" stroke-width="2.2"/>
          <circle cx="\${W/2}" cy="\${H/2}" r="4" fill="none" stroke="\${PAL.accent}" stroke-width="1.4"/>
        </svg>\`;
    } else if (st === 'bauhaus_geometric') {
      el.innerHTML = \`
        <svg width="\${W}" height="\${H}" viewBox="0 0 \${W} \${H}" style="opacity:0.28;">
          <rect x="44" y="44" width="12" height="84" fill="\${PAL.accent}"/>
          <circle cx="\${W-76}" cy="76" r="24" fill="none" stroke="\${PAL.accent}" stroke-width="3"/>
        </svg>\`;
    } else {
      el.innerHTML = \`<div style="position:absolute;inset:0;box-shadow:inset 0 0 110px rgba(0,0,0,0.34);pointer-events:none;"></div>\`;
    }
  } else if (layer.type === 'end_card') {
    el.innerHTML = \`
      <div class="end-card">
        <div class="end-brand">\${esc(c.brand ?? COMP.creative_concept.brand_or_subject)}</div>
        <div class="end-rule" style="width:0px;"></div>
        <div class="end-tag">\${esc(c.tagline ?? COMP.creative_concept.tagline ?? '')}</div>
      </div>
    \`;
  } else if (layer.type === 'custom_html_overlay') {
    el.innerHTML = c.__sanitized_html || '';
  }

  if (c.editorial_box && c.local_contrast && layer.type !== 'end_card') {
    const [x1, y1, x2, y2] = c.editorial_box;
    const box = el.querySelector('.glass-card, .caption-dock, .lower-third, .monumental-wrap, .chapter-editorial') || el;
    box.className = box.className.replace(/align-\w+/g, '');
    box.classList.add('editorial-box');
    if (layer.type === 'chapter_badge') box.classList.add('chapter-box');
    const contrast = c.local_contrast;
    box.style.inset = 'auto';
    if (layer.type === 'caption_track') {
      box.style.left = '50%';
      box.style.transform = 'translateX(-50%)';
      box.style.width = 'fit-content';
      box.style.height = 'fit-content';
      box.style.maxWidth = ((x2 - x1) * W) + 'px';
      box.style.bottom = Math.max(48, Math.round((1 - y2) * H)) + 'px';
    } else if (layer.type === 'chapter_badge' || layer.type === 'lower_third' || layer.type === 'emphasis_card' || layer.type === 'glass_card') {
      if (layer.type === 'chapter_badge' && (TOKEN.inShotChapter || {}).anchor === 'bottom-center') {
        box.style.left = '50%';
        box.style.transform = 'translateX(-50%)';
        box.style.top = Math.min(H - Math.round((${sm.marginYPx ?? 86}) * ${sy}) - 36, Math.round(y1 * H)) + 'px';
      } else {
        box.style.left = Math.max(Math.round((${sm.marginXPx ?? 125}) * ${sx}), Math.round(x1 * W)) + 'px';
        box.style.top = Math.max(Math.round((${sm.marginYPx ?? 81}) * ${sy}), Math.round(y1 * H)) + 'px';
      }
      box.style.width = 'fit-content';
      box.style.height = 'fit-content';
      box.style.maxWidth = Math.max(1, (x2 - x1) * W) + 'px';
      box.style.maxHeight = Math.max(1, (y2 - y1) * H) + 'px';
    } else {
      box.style.left = (x1 * W) + 'px';
      box.style.top = (y1 * H) + 'px';
      box.style.width = ((x2 - x1) * W) + 'px';
      box.style.height = ((y2 - y1) * H) + 'px';
      box.style.maxWidth = 'none';
    }
    if (layer.type === 'monumental_behind') box.style.padding = 'var(--grid)';
    box.style.textAlign = 'left';
    if (layer.type === 'chapter_badge') { box.style.flexWrap = 'nowrap'; box.style.overflowWrap = 'normal'; }
    box.style.color = contrast.ink;
    box.style.setProperty('--local-accent', contrast.accent);
    box.style.background = 'transparent';
    for (const copyEl of box.querySelectorAll('div, span')) {
      copyEl.style.color = '';
    }
  }
  stage.appendChild(el);
  let lottieAnim = null;
  if (layer.type === 'lottie_animation' && window.lottie) {
    const box = el.querySelector('.lottie-box');
    const animData = c.animation_data || {
      v: '5.7.4', fr: 30, ip: 0, op: 60, w: 120, h: 120, nm: 'PulseRing', ddd: 0, assets: [],
      layers: [{
        ddd: 0, ind: 1, ty: 4, nm: 'Ring', sr: 1,
        ks: { o: { a: 0, k: 100 }, r: { a: 1, k: [{ t: 0, s: [0] }, { t: 60, s: [360] }] }, p: { a: 0, k: [60, 60, 0] }, a: { a: 0, k: [0, 0, 0] }, s: { a: 1, k: [{ t: 0, s: [75, 75, 100] }, { t: 30, s: [108, 108, 100] }, { t: 60, s: [75, 75, 100] }] } },
        shapes: [{ ty: 'el', p: { a: 0, k: [0, 0] }, s: { a: 0, k: [76, 76] } }, { ty: 'st', c: { a: 0, k: [...accentRgb, 1] }, o: { a: 0, k: 100 }, w: { a: 0, k: 4 } }],
        ip: 0, op: 60, st: 0
      }]
    };
    lottieAnim = window.lottie.loadAnimation({ container: box, renderer: 'svg', loop: true, autoplay: false, animationData: animData });
  }
  return { layer, el, lottieAnim };
});

// Precompute vector_math_diagram SVG stroke lengths for GSAP/deterministic draw-on
domLayers.forEach(({ layer, el }) => {
  if (layer.type === 'vector_math_diagram') {
    el.querySelectorAll('.vmath-path').forEach(p => {
      const len = p.getTotalLength ? p.getTotalLength() : 400;
      p.dataset.len = String(len);
      p.style.strokeDasharray = String(len);
      p.style.strokeDashoffset = String(len);
    });
  }
});

window.__setFrame = function(frameIdx, t) {
  let _stateKey = (hasGL || threeCtx || fluidCtx) ? ('GL:' + frameIdx) : 'ST:';

  if (fluidCtx) {
    const { fgl, prog, uTime, uOp, uColA, uColB } = fluidCtx;
    fgl.viewport(0, 0, W, H);
    fgl.clearColor(0, 0, 0, 0);
    fgl.clear(fgl.COLOR_BUFFER_BIT);
    const fl = fluidLayers.find(l => t >= l.start_s && t <= l.end_s);
    if (fl) {
      const dur = Math.max(0.1, fl.end_s - fl.start_s);
      const local = t - fl.start_s;
      const env = ease.clamp(local / 0.5) * ease.clamp((dur - local) / 0.5);
      const colB = hexToRgbNorm(fl.content?.secondary_color || PAL.secondary || '#1e40af');
      fgl.useProgram(prog);
      fgl.uniform1f(uTime, t);
      fgl.uniform1f(uOp, env * (fl.content?.intensity ?? 0.34));
      fgl.uniform3fv(uColA, accentRgb);
      fgl.uniform3fv(uColB, colB);
      fgl.drawArrays(fgl.TRIANGLE_STRIP, 0, 4);
    }
  }

  if (gl) {
    gl.viewport(0, 0, W, H);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const activeShader = LAYERS.find(l => (l.type === 'threejs_shader' || l.type === 'end_card') && t >= l.start_s && t <= l.end_s);
    if (activeShader) {
      const dur = Math.max(0.1, activeShader.end_s - activeShader.start_s);
      const local = t - activeShader.start_s;
      const env = ease.clamp(local / 0.5) * ease.clamp((dur - local) / 0.5);
      gl.useProgram(glProg);
      gl.uniform1f(uTimeLoc, t);
      const glIntensity = activeShader.type === 'end_card'
        ? Math.min(0.28, activeShader.content?.intensity ?? 0.28)
        : (activeShader.content?.intensity ?? 0.65);
      gl.uniform1f(uOpLoc, env * glIntensity);
      gl.uniform3fv(uColLoc, accentRgb);
      gl.uniform1f(uRingsLoc, activeShader.content?.show_rings ? 1.0 : 0.0);
      gl.uniform1f(uModeLoc, activeShader.content?.style === 'kinetic_grid' ? 1.0 : 0.0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
  }

  if (threeCtx) {
    for (const item of threeCtx.meshes) {
      const l = item.layer;
      if (t >= l.start_s && t <= l.end_s) {
        item.grp.visible = true;
        const local = t - l.start_s;
        item.grp.rotation.y = local * 1.15;
        item.grp.rotation.x = 0.35 + Math.sin(local * 1.4) * 0.25;
      } else {
        item.grp.visible = false;
      }
    }
    if (threeCtx.quarksBatch) {
      for (const q of threeCtx.quarkSystems) {
        const active = t >= q.layer.start_s && t <= q.layer.end_s;
        q.ps.emitter.visible = active;
        if (active) {
          const dt = q.lastT < 0 ? 0.033 : Math.max(0.001, Math.min(0.1, t - q.lastT));
          q.lastT = t;
          q.ps.update(dt);
        }
      }
      threeCtx.quarksBatch.update(0.033);
    }
    for (const sp of (threeCtx.sparkEntries || [])) {
      const active = t >= sp.layer.start_s && t <= sp.layer.end_s;
      sp.splatMesh.visible = active;
      if (active) {
        sp.splatMesh.rotation.y = (t - sp.layer.start_s) * 0.45;
      }
    }
    if (threeCtx.composer) {
      threeCtx.composer.render();
    } else {
      threeCtx.renderer.render(threeCtx.scene, threeCtx.cam);
    }
  }
  if (pixiApp && pixiGraphic) {
    pixiGraphic.clear();
    const accHex = parseInt(String(PAL.accent || '#e0a964').replace('#', ''), 16) || 0xe0a964;
    for (const pl of pixiLayers) {
      if (t >= pl.start_s && t <= pl.end_s) {
        const local = t - pl.start_s;
        const p = ease.clamp(local / 0.45);
        const eb = (pl.content || {}).editorial_box;
        if (eb) {
          const x = eb[0] * W - 6;
          const y = eb[1] * H - 6;
          pixiGraphic.circle(x, y, 4 + 8 * (1 - p)).stroke({ color: accHex, width: 1.5, alpha: 0.72 * p });
        }
      }
    }
    try {
      pixiApp.render();
      const context = pixiApp.renderer.gl;
      if (context) {
        context.finish();
        if (context.isContextLost()) throw new Error('Pixi WebGL context lost');
      }
    } catch (error) {
      console.warn('Pixi canvas fallback:', error);
      pixiApp = null;
      usePixiCanvasFallback();
    }
  }
  if (pixiFallback) {
    pixiFallback.clearRect(0, 0, W, H);
    for (const layer of pixiLayers) {
      const box = layer.content?.editorial_box;
      if (!box || t < layer.start_s || t > layer.end_s) continue;
      const progress = ease.clamp((t - layer.start_s) / 0.45);
      pixiFallback.globalAlpha = 0.72 * progress;
      pixiFallback.strokeStyle = PAL.accent || '#e0a964';
      pixiFallback.lineWidth = 1.5;
      pixiFallback.beginPath();
      pixiFallback.arc(box[0] * W - 6, box[1] * H - 6, 4 + 8 * (1 - progress), 0, Math.PI * 2);
      pixiFallback.stroke();
    }
    pixiFallback.globalAlpha = 1;
  }
  for (const mb of moBursts) {
    const active = t >= mb.layer.start_s && t <= mb.layer.start_s + 0.50;
    if (mb.burst.el) mb.burst.el.style.opacity = active ? '1' : '0';
    if (active) {
      const p = ease.clamp((t - mb.layer.start_s) / 0.48);
      if (typeof mb.burst.setProgress === 'function') mb.burst.setProgress(p);
    }
  }

  for (const { layer, el, lottieAnim } of domLayers) {
    const start = layer.start_s, end = layer.end_s;
    if (t < start || t > end) {
      el.style.opacity = '0';
      continue;
    }
    const local = t - start;
    const dur = Math.max(0.05, end - start);
    const c = layer.content || {};
    const timing = c.timing;
    const localFrame = Math.round(local * COMP.meta.fps);
    const remaining = Math.round((end - t) * COMP.meta.fps);
    const inP = timing ? activeEaseFn(ease.clamp(localFrame / timing.enter_frames))
      : (layer.type === 'end_card' ? ease.clamp(local / 0.28)
        : activeEaseFn(ease.clamp(local / (layer.type === 'monumental_behind' ? 0.45 : 0.65))));
    const outP = timing ? ease.clamp(remaining / timing.exit_frames)
      : (layer.type === 'end_card' ? 1.0 : ease.clamp((dur - local) / 0.45));
    const alpha = layer.type === 'end_card' ? 1 : Math.min(inP, outP);
    el.style.opacity = String(alpha);

    if (layer.type === 'kinetic_title') {
      _stateKey += '|kt:' + layer.id + ':' + ((local < 1.1 || (dur - local) < 0.5) ? frameIdx : 'hold');
      const lines = el.querySelectorAll('.display-word');
      lines.forEach((line, idx) => {
        const parts = line.querySelectorAll('.split-word');
        const units = parts.length ? parts : [line];
        units.forEach((unit, wordIdx) => {
          const p = timing
            ? activeEaseFn(ease.clamp((localFrame - idx * timing.stagger_frames - wordIdx) / timing.enter_frames))
            : ease.outExpo(ease.clamp((local - idx * 0.11) / 0.72));
          unit.style.transform = 'translateY(' + ((1 - p) * 115) + '%) scale(' + (0.96 + 0.04 * p) + ')';
        });
      });
      const sub = el.querySelector('.sub-copy');
      if (sub) sub.style.opacity = String(Math.min(inP, outP));
      if (timing && localFrame <= timing.enter_frames + timing.line_delay_frames) _stateKey += ':' + frameIdx;
      const rule = el.querySelector('.eyebrow-rule');
      if (rule) rule.style.width = (56 * inP) + 'px';

    } else if (layer.type === 'glass_card' || (layer.type === 'emphasis_card' && timing)) {
      _stateKey += '|gc:' + layer.id + ':' + ((local < 1.35 || (dur - local) < 0.5) ? frameIdx : 'hold');
      const card = el.querySelector('.glass-card');
      const transform = c.archetype === 'transient_punch'
        ? 'scale(' + (0.96 + 0.04 * MEASURED_EASE.snapSettle(ease.clamp(localFrame / timing.enter_frames))) + ')'
        : 'translateY(' + ((1 - inP) * 24) + 'px)';
      for (const part of c.editorial_box ? card.children : [card]) part.style.transform = transform;
      const metric = card.querySelector('.glass-metric');
      if (metric && c.archetype === 'odometer_counter') {
        const match = String(c.metric || '').match(/^(\\d+(?:\\.\\d+)?)(.*)$/);
        if (match) {
          const digits = (match[1].split('.')[1] || '').length;
          metric.textContent = (Number(match[1]) * inP).toFixed(digits) + match[2];
        }
      }
      const fill = el.querySelector('.bar-fill');
      if (fill) {
        const bp = timing ? inP : ease.inOutCubic(ease.clamp((local - 0.15) / 1.1));
        fill.style.width = ((c.bar_pct ?? 88) * bp) + '%';
      }

    } else if (layer.type === 'infographic_panel') {
      _stateKey += '|ip:' + layer.id + ':' + ((local < 1.35 || (dur - local) < 0.5) ? frameIdx : 'hold');
      const card = el.querySelector('.glass-card');
      for (const part of c.editorial_box ? card.children : [card]) part.style.transform = 'translateX(' + ((1 - inP) * 28) + 'px)';
      const bp = timing ? inP : ease.inOutCubic(ease.clamp((local - 0.15) / 1.1));
      if (timing) el.querySelectorAll('.info-value').forEach(value => {
        const match = value.dataset.value.match(/^(\\d+(?:\\.\\d+)?)(.*)$/);
        if (match) value.textContent = (Number(match[1]) * inP).toFixed((match[1].split('.')[1] || '').length) + match[2];
      });
      el.querySelectorAll('.info-bar-fill').forEach(b => {
        b.style.width = (Number(b.dataset.pct || 75) * bp) + '%';
      });

    } else if (layer.type === 'monumental_behind') {
      _stateKey += '|mb:' + layer.id + ':' + frameIdx;
      const txt = el.querySelector('.monumental-text');
      const sub = el.querySelector('.monumental-sub');
      const exitEase = 1.0 - outP;
      txt.style.transform = \`translateY(\${((1 - inP) * 52 - exitEase * 26).toFixed(1)}px) scale(\${(0.94 + 0.06 * inP + (local / dur) * 0.025 - exitEase * 0.03).toFixed(4)})\`;
      txt.style.letterSpacing = (0.06 + (local / dur) * 0.045) + 'em';
      if (sub) {
        const subIn = ease.clamp((local - 0.16) / 0.34);
        sub.style.opacity = String(subIn * outP);
        sub.style.transform = \`translateY(\${((1 - subIn) * 14).toFixed(1)}px)\`;
      }

    } else if (layer.type === 'subject_callout') {
      _stateKey += '|sc:' + layer.id + ':' + frameIdx;
      const tr = TRACK[String(frameIdx)];
      const g = el.querySelector('.callout-g');
      let tx = null, ty = null, velText = c.static_value || 'LOCKED';
      if (c.track_mode === 'object' && tr && tr.object_xy) {
        tx = tr.object_xy[0]; ty = tr.object_xy[1];
        velText = c.static_value || 'TRACKED';
      } else if (tr && tr.detected && tr.joints && tr.joints[c.joint || 'right_wrist']) {
        tx = tr.joints[c.joint || 'right_wrist'][0];
        ty = tr.joints[c.joint || 'right_wrist'][1];
        const velMs = ((tr.peak_velocity_px_s || 0) / 145.0).toFixed(1);
        velText = \`\${velMs} M/S // LOCKED\`;
      }
      if (tx !== null && ty !== null) {
        const clampedX = Math.max(330, Math.min(W - 90, tx));
        const clampedY = Math.max(130, Math.min(H - 110, ty));
        g.setAttribute('transform', \`translate(\${clampedX.toFixed(1)}, \${clampedY.toFixed(1)})\`);
        el.querySelector('.c-val').textContent = velText;
        el.style.opacity = String(alpha * 0.95);
      } else {
        el.style.opacity = '0';
      }

    } else if (layer.type === 'caption_track') {
      const dock = el.querySelector('.caption-dock');
      const cues = c.cues || [];
      const activeCue = cues.find(q => t >= q.start_s && t <= q.end_s);
      if (!activeCue) {
        el.style.opacity = '0';
        _stateKey += '|cap:none';
      } else {
        el.style.opacity = '1';
        const actIdx = activeCue.words.findIndex(w => t >= w.start && t <= w.end + 0.06);
        _stateKey += '|cap:' + activeCue.start_s + ':' + actIdx;
        const emphasisSet = new Set((c.emphasis_words || []).map(w => w.toLowerCase()));
        dock.innerHTML = activeCue.words.map(w => {
          const clean = w.word.replace(/[^\\p{L}\\p{M}\\p{N}'-]/gu, '').toLowerCase();
          const isAct = t >= w.start && t <= w.end + 0.06;
          const isSpoken = t > w.end + 0.06;
          const isEmph = emphasisSet.has(clean);
          const cls = ['cap-word', isAct ? 'active' : (isSpoken ? 'spoken' : ''), isEmph ? 'emphasis' : ''].join(' ');
          const step = Math.max(0, frameIdx - Math.ceil(w.start * COMP.meta.fps));
          const spring = isAct && c.archetype === 'active_word_spring_highlight'
            ? MEASURED_EASE.popOver(ease.clamp(step / Math.ceil(0.24 * COMP.meta.fps))) : 1;
          if (isAct && step <= Math.ceil(0.24 * COMP.meta.fps)) _stateKey += ':' + frameIdx;
          const style = isAct ? ' style="transform:translateY(' + (-3 * spring) + 'px) scale(' + (1 + 0.06 * spring) + ')"' : '';
          return \`<span class="\${cls}"\${style}>\${esc(w.word)}</span>\`;
        }).join('');
      }

    } else if (layer.type === 'chapter_badge') {
      _stateKey += '|cb:' + layer.id + ':' + ((local < 1.4 || (dur - local) < 0.7) ? frameIdx : 'hold');
      const mot = TOKEN.motion || {};
      const inShotM = mot.inShot || {};
      const inDur = Math.max(0.35, (inShotM.durationMs ?? 1200) / 1000.0);
      const cp = activeEaseFn(ease.clamp(local / inDur));
      const ed = el.querySelector('.chapter-editorial');
      const hl = el.querySelector('.chapter-hairline');
      const row = el.querySelector('.chapter-text-row');
      if (ed) {
        if (inShotM.clipWipeUp && row) {
          const rise = Math.min(32, Number(inShotM.risePx ?? 16));
          row.style.clipPath = \`inset(\${((1 - cp) * 100).toFixed(1)}% 0% 0% 0%)\`;
          row.style.transform = \`translateY(\${((1 - cp) * rise).toFixed(1)}px)\`;
        } else if (inShotM.blurPxFrom != null) {
          const blurPx = (1 - cp) * Math.min(3.0, Number(inShotM.blurPxFrom));
          ed.style.filter = blurPx > 0.05 ? \`blur(\${blurPx.toFixed(2)}px)\` : 'none';
          el.style.opacity = String(Math.min(Number(inShotM.opacityTo ?? 0.92), cp * Number(inShotM.opacityTo ?? 0.92)) * outP);
        } else if (inShotM.scaleFrom != null) {
          const sc = Number(inShotM.scaleFrom) - (Number(inShotM.scaleFrom) - 1.0) * cp;
          ed.style.transform = ((TOKEN.inShotChapter || {}).anchor === 'bottom-center' ? 'translateX(-50%) ' : '') + \`scale(\${sc.toFixed(4)})\`;
          el.style.opacity = String(Math.min(Number(inShotM.opacityTo ?? 0.94), cp * Number(inShotM.opacityTo ?? 0.94)) * outP);
        }
      }
      if (hl) {
        hl.style.transform = \`scaleX(\${cp.toFixed(4)})\`;
      }
    } else if (layer.type === 'lower_third') {
      _stateKey += '|lt:' + layer.id + ':' + ((local < 0.7 || (dur - local) < 0.5) ? frameIdx : 'hold');
      const lt = el.querySelector('.lower-third');
      lt.style.transform = \`translateX(\${(1 - inP) * -28}px)\`;
    } else if (layer.type === 'custom_svg_diagram' || layer.type === 'fascia_network') {
      _stateKey += '|svg:' + layer.id + ':' + ((local < 0.7 || (dur - local) < 0.5) ? frameIdx : 'hold');
    } else if (layer.type === 'emphasis_card') {
      _stateKey += '|ec:' + layer.id + ':' + ((local < 0.7 || (dur - local) < 0.5) ? frameIdx : 'hold');
      const card = el.querySelector('.glass-card');
      card.style.transform = \`translateX(\${(1 - inP) * 28}px)\`;
    } else if (layer.type === 'vector_math_diagram') {
    // Manim & Motion-Canvas inspired animated SVG path draw-on + nodes
    const nodes = Array.isArray(c.nodes) ? c.nodes : [{ x: 70, y: 150, label: 'T0' }, { x: 220, y: 46, label: 'PEAK' }, { x: 370, y: 120, label: 'END' }];
    const paths = Array.isArray(c.paths) ? c.paths : ['M 32,186 L 408,186', 'M 32,186 L 32,24', 'M 32,165 Q 190,15 395,115'];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 490}px; padding:22px 26px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || 'MATHEMATICAL ANALYSIS')}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:26px; font-weight:700; margin-bottom:6px;">\${esc(c.title || 'KINEMATIC CURVE')}</div>
        <svg class="vmath-svg" width="\${c.svg_width ?? 440}" height="\${c.svg_height ?? 210}" viewBox="0 0 \${c.svg_width ?? 440} \${c.svg_height ?? 210}" style="display:block;">
          \${paths.map((d, idx) => \`<path class="vmath-path" data-idx="\${idx}" d="\${esc(d)}" fill="none" stroke="\${idx < 2 ? 'rgba(255,255,255,0.28)' : PAL.accent}" stroke-width="\${idx < 2 ? 1.5 : 3.2}" stroke-linecap="round"/>\`).join('')}
          \${nodes.map(n => \`<circle cx="\${Number(n.x)}" cy="\${Number(n.y)}" r="5.5" fill="\${PAL.accent}"/><text x="\${Number(n.x) + 10}" y="\${Number(n.y) - 6}" fill="#ffffff" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700">\${esc(n.label)}</text>\`).join('')}
        </svg>
        \${c.caption ? \`<div class="glass-desc" style="font-size:15px; margin-top:4px;">\${esc(c.caption)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'anatomy_reveal' || layer.type === 'teardown_cutaway') {
    // Isometric 4-tone exploded assembly (anatomy-reveal-skill) & mechanical cutaway gauges (teardown)
    const parts = Array.isArray(c.parts) && c.parts.length ? c.parts : [
      { label: 'SHELL', y: 40, w: 130, h: 42, shade: '#f1e6d2' },
      { label: 'CORE DRIVE', y: 94, w: 108, h: 48, shade: PAL.accent },
      { label: 'BASE CHASSIS', y: 154, w: 146, h: 36, shade: '#8fa3b8' },
    ];
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:\${c.width_px ?? 460}px; padding:22px 26px; border-left:4px solid \${PAL.accent};">
        <div class="glass-kicker">\${esc(c.kicker || (layer.type === 'teardown_cutaway' ? 'SUBSYSTEM CUTAWAY' : 'ISOMETRIC ANATOMY'))}</div>
        <div style="font-family:'${typo.display_font}',serif; font-size:28px; font-weight:700; margin-bottom:10px;">\${esc(c.headline || 'STRUCTURAL BREAKDOWN')}</div>
        <svg class="iso-svg" width="400" height="220" viewBox="0 0 400 220" style="display:block;">
          \${parts.map((pt, idx) => \`
            <g class="iso-part" data-idx="\${idx}">
              <polygon points="\${200 - pt.w/2},\${pt.y} 200,\${pt.y - 18} \${200 + pt.w/2},\${pt.y} 200,\${pt.y + 18}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.92" stroke="#111" stroke-width="1.2"/>
              <polygon points="\${200 - pt.w/2},\${pt.y} 200,\${pt.y + 18} 200,\${pt.y + pt.h} \${200 - pt.w/2},\${pt.y + pt.h - 18}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.68" stroke="#111" stroke-width="1.2"/>
              <polygon points="200,\${pt.y + 18} \${200 + pt.w/2},\${pt.y} \${200 + pt.w/2},\${pt.y + pt.h - 18} 200,\${pt.y + pt.h}" fill="\${pt.shade || PAL.accent}" fill-opacity="0.45" stroke="#111" stroke-width="1.2"/>
              <line x1="\${200 + pt.w/2 + 4}" y1="\${pt.y + 4}" x2="310" y2="\${pt.y + 4}" stroke="\${PAL.accent}" stroke-width="1.4" stroke-dasharray="4 3"/>
              <text x="316" y="\${pt.y + 8}" fill="#ffffff" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700">\${esc(pt.label || ('PART ' + (idx+1)))}</text>
            </g>
          \`).join('')}
        </svg>
        \${c.subtext ? \`<div class="glass-desc" style="font-size:15px;">\${esc(c.subtext)}</div>\` : ''}
      </div>
    \`;
  } else if (layer.type === 'lip_sync_overlay') {
    // DanielSWolf/rhubarb-lip-sync Preston Blair A-H / X animated mouth shape badge
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`
      <div class="glass-card" style="\${hPos} \${vPos} width:210px; padding:14px 18px; display:flex; align-items:center; gap:14px;">
        <svg class="viseme-svg" width="56" height="44" viewBox="0 0 56 44">
          <rect x="2" y="2" width="52" height="40" rx="10" fill="rgba(255,255,255,0.06)" stroke="\${PAL.accent}" stroke-width="1.5"/>
          <path class="viseme-mouth" d="M 14,22 Q 28,22 42,22" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>
        </svg>
        <div>
          <div class="glass-kicker" style="margin-bottom:2px;">\${esc(c.label || 'VOICE SYNC')}</div>
          <div class="viseme-code" style="font-family:'JetBrains Mono','${scriptFallback}',monospace; font-size:16px; font-weight:700; color:\${PAL.ink};">SHAPE X</div>
        </div>
      </div>
    \`;
  } else if (layer.type === 'lottie_animation') {
    const hPos = c.left_px != null ? \`left:\${c.left_px}px;\` : \`right:\${c.right_px ?? 84}px;\`;
    const vPos = c.bottom_px != null ? \`bottom:\${c.bottom_px}px;\` : \`top:\${c.top_px ?? 110}px;\`;
    el.innerHTML = \`<div class="lottie-box" style="position:absolute; \${hPos} \${vPos} width:\${c.size_px ?? 180}px; height:\${c.size_px ?? 180}px;"></div>\`;
  } else if (layer.type === 'art_style_overlay') {
    // mg-styles-15 / huashu-art-motion / anidoodle style accents (cel_boil, collage, bauhaus, hud, ink_wash)
    const st = c.style || MAT.art_style || 'kinetic_hud';
    if (st === 'kinetic_hud') {
      el.innerHTML = \`
        <svg width="\${W}" height="\${H}" viewBox="0 0 \${W} \${H}" style="opacity:0.42;">
          <path d="M 48,96 L 48,48 L 96,48 M \${W-96},48 L \${W-48},48 L \${W-48},96 M 48,\${H-96} L 48,\${H-48} L 96,\${H-48} M \${W-96},\${H-48} L \${W-48},\${H-48} L \${W-48},\${H-96}" fill="none" stroke="\${PAL.accent}" stroke-width="2.2"/>
          <circle cx="\${W/2}" cy="\${H/2}" r="4" fill="none" stroke="\${PAL.accent}" stroke-width="1.4"/>
        </svg>\`;
    } else if (st === 'bauhaus_geometric') {
      el.innerHTML = \`
        <svg width="\${W}" height="\${H}" viewBox="0 0 \${W} \${H}" style="opacity:0.28;">
          <rect x="44" y="44" width="12" height="84" fill="\${PAL.accent}"/>
          <circle cx="\${W-76}" cy="76" r="24" fill="none" stroke="\${PAL.accent}" stroke-width="3"/>
        </svg>\`;
    } else {
      el.innerHTML = \`<div style="position:absolute;inset:0;box-shadow:inset 0 0 110px rgba(0,0,0,0.34);pointer-events:none;"></div>\`;
    }
  } else if (layer.type === 'end_card') {
      _stateKey += '|end:' + frameIdx;
      const rule = el.querySelector('.end-rule');
      const brand = el.querySelector('.end-brand');
      const tag = el.querySelector('.end-tag');
      const mot = TOKEN.motion || {};
      const ecM = mot.endCard || {};
      const bmTok = TOKEN.brandMark || {};
      const rp = activeEaseFn(ease.clamp(local / Math.max(0.35, (mot.durationMs ?? 1400) / 1000.0)));
      if (rule) rule.style.width = Math.round(320 * rp) + 'px';
      if (brand) {
        if (ecM.trackingFromEm != null && ecM.trackingToEm != null) {
          const trk = Number(ecM.trackingFromEm) + (Number(ecM.trackingToEm) - Number(ecM.trackingFromEm)) * rp;
          brand.style.letterSpacing = trk.toFixed(4) + 'em';
        } else if (bmTok.letterSpacingEm != null) {
          brand.style.letterSpacing = Number(bmTok.letterSpacingEm).toFixed(4) + 'em';
        }
        const scFrom = Math.min(1.05, Number(ecM.scaleFrom ?? 1.0));
        const scTo = Number(ecM.scaleTo ?? 1.0);
        brand.style.transform = \`scale(\${(scFrom + (scTo - scFrom) * rp).toFixed(4)})\`;
        const baseOp = ((TOKEN.endCard || {}).plateMode === 'footage_hold') ? 0.55 : 0.0;
        brand.style.opacity = String(baseOp + (1.0 - baseOp) * ease.clamp(local / 0.32));
      }
      if (tag) {
        const delayS = Number(ecM.sublineDelayMs ?? 180) / 1000.0;
        tag.style.opacity = String(ease.clamp((local - delayS) / 0.38));
      }
    } else if (layer.type === 'vector_math_diagram') {
      _stateKey += '|vm:' + layer.id + ':' + frameIdx;
      const drawP = activeEaseFn(ease.clamp((local - 0.1) / Math.max(0.6, dur * 0.55)));
      el.querySelectorAll('.vmath-path').forEach((p, idx) => {
        const len = Number(p.dataset.len || 400);
        const staggerP = ease.clamp((drawP - idx * 0.12) / 0.76);
        p.style.strokeDashoffset = String(len * (1.0 - staggerP));
      });
    } else if (layer.type === 'anatomy_reveal' || layer.type === 'teardown_cutaway') {
      _stateKey += '|ar:' + layer.id + ':' + frameIdx;
      const explodeP = Math.sin(Math.min(1, local / Math.max(0.8, dur * 0.7)) * Math.PI);
      el.querySelectorAll('.iso-part').forEach((g, idx) => {
        const dy = (idx - 1) * 16.0 * explodeP;
        g.setAttribute('transform', \`translate(0, \${dy.toFixed(1)})\`);
      });
    } else if (layer.type === 'lip_sync_overlay') {
      const cues = c.cues || [];
      const curCue = cues.find(q => t >= q.start && t <= q.end) || { value: 'X' };
      const shape = curCue.value || 'X';
      _stateKey += '|ls:' + layer.id + ':' + shape;
      const dMap = {
        X: 'M 14,22 Q 28,22 42,22',
        A: 'M 16,22 Q 28,24 40,22',
        B: 'M 14,20 Q 28,26 42,20 M 14,24 Q 28,20 42,24',
        C: 'M 14,19 Q 28,29 42,19 Q 28,15 14,19',
        D: 'M 14,17 Q 28,35 42,17 Q 28,12 14,17',
        E: 'M 18,18 Q 28,31 38,18 Q 28,14 18,18',
        F: 'M 22,19 Q 28,27 34,19 Q 28,13 22,19',
        G: 'M 15,21 Q 28,26 41,21',
        H: 'M 15,19 Q 28,28 41,19',
      };
      const mp = el.querySelector('.viseme-mouth');
      if (mp) mp.setAttribute('d', dMap[shape] || dMap.X);
      const vc = el.querySelector('.viseme-code');
      if (vc) vc.textContent = 'SHAPE ' + shape;
    } else if (layer.type === 'lottie_animation' && lottieAnim) {
      _stateKey += '|lot:' + layer.id + ':' + frameIdx;
      const tot = lottieAnim.totalFrames || 60;
      lottieAnim.goToAndStop((local * 30) % tot, true);
    } else if (layer.type === 'art_style_overlay') {
      _stateKey += '|art:' + layer.id + ':hold';
    } else if (layer.type === 'custom_html_overlay') {
      _stateKey += '|ch:' + layer.id + ':' + ((local < 0.7 || (dur - local) < 0.5) ? frameIdx : 'hold');
      el.style.transform = \`translateY(\${(1 - inP) * 24}px)\`;
    }
  }
  return _stateKey;
};
</script>
</body>
</html>`;
}

async function renderSinglePass({
  browser,
  baseUrl,
  ffmpegExe,
  compPath,
  targetZLayer,
  outMovPath,
  trackingJsonPath,
  runEditorialCheck = true,
}) {
  const comp = JSON.parse(fs.readFileSync(compPath, 'utf8'));
  if (runEditorialCheck && comp.design_system?.tokens) {
    execFileSync(process.env.LEAFRAY_EDITORIAL_PYTHON || (process.platform === 'win32' ? 'python' : 'python3'),
      ['-B', '-m', 'leafray_stack.pro_studio.editorial_graphics', path.resolve(compPath)], { cwd: REPO_ROOT, stdio: 'inherit' });
  }
  // Sanitize any custom_html_overlay fragments before building page
  for (const lyr of (comp.motion_graphics?.layers || [])) {
    if (lyr.type === 'custom_html_overlay' && lyr.content) {
      lyr.content.__sanitized_html = sanitizeCustomHtml(lyr.content.html);
      delete lyr.content.html;
    }
  }
  const trackingData = (trackingJsonPath && fs.existsSync(trackingJsonPath))
    ? JSON.parse(fs.readFileSync(trackingJsonPath, 'utf8'))
    : {};

  const { width, height, fps, duration_s } = comp.meta;
  const totalFrames = Math.round(duration_s * fps);
  const html = buildHtml(comp, targetZLayer, trackingData, baseUrl);

  const page = await browser.newPage();
  try {
    page.on('pageerror', err => console.error('PAGEERROR:', err));
    await page.setViewport({ width, height, deviceScaleFactor: 1 });
    await page.goto(`${baseUrl}/stage.html`, { waitUntil: 'load' });
    await page.setContent(html, { waitUntil: 'load' });
    await page.waitForFunction(() => typeof window.__setFrame === 'function', { timeout: 15000 });
    const fontVerify = await page.evaluate(async (tok) => {
      const wantFams = [...new Set([
        tok?.brandMark?.fontFamily, tok?.subline?.fontFamily, tok?.inShotChapter?.fontFamily,
        tok?.display_font, tok?.body_font, tok?.mono_font,
      ].filter(Boolean))];
      for (const fam of wantFams) {
        try { await document.fonts.load(`400 32px "${fam}"`); } catch {}
        try { await document.fonts.load(`500 32px "${fam}"`); } catch {}
        try { await document.fonts.load(`700 32px "${fam}"`); } catch {}
        try { await document.fonts.load(`800 32px "${fam}"`); } catch {}
      }
      await document.fonts.ready;
      const loaded = [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => f.family))];
      const splitText = window.SplitText?.SplitText || window.SplitText;
      if (splitText?.create) {
        for (const line of document.querySelectorAll('.editorial-box .display-word')) {
          splitText.create(line, { type: 'words', wordsClass: 'split-word' });
        }
      }
      for (const title of document.querySelectorAll('.end-brand')) {
        for (let step = 0; step < 12 && title.scrollWidth > title.clientWidth; step++) {
          title.style.fontSize = (parseFloat(getComputedStyle(title).fontSize) * 0.9) + 'px';
        }
      }
      for (const box of document.querySelectorAll('.editorial-box:not(.caption-dock)')) {
        const text = box.querySelectorAll('.display-word, .glass-metric, .end-brand, .monumental-text');
        for (let step = 0; step < 10 && box.scrollHeight > box.clientHeight; step++) {
          for (const item of text) item.style.fontSize = (parseFloat(getComputedStyle(item).fontSize) * 0.9) + 'px';
        }
      }
      return { wantFams, loaded };
    }, comp.design_system?.tokens || {});
    if (fontVerify?.wantFams?.length) {
      const missing = fontVerify.wantFams.filter(f => !fontVerify.loaded.includes(f));
      if (missing.length) {
        console.warn('Warning: requested fonts not loaded:', missing.join(', '));
      } else {
        console.log('Offline fonts verified loaded:', fontVerify.wantFams.join(', '));
      }
    }

    const ff = spawn(ffmpegExe, [
      '-y', '-loglevel', 'error',
      '-f', 'image2pipe', '-vcodec', 'png', '-r', String(fps), '-i', '-',
      '-c:v', 'qtrle', '-pix_fmt', 'argb',
      outMovPath,
    ], { windowsHide: true });

    let ffErr = '';
    ff.stderr.on('data', d => { ffErr += d.toString(); });

    const passLayers = (comp.motion_graphics?.layers || []).filter(l => l.z_layer === targetZLayer);
    const isPureStaticGround = passLayers.length > 0 && passLayers.every(l => l.type === 'ground_telemetry');
    let cachedStaticPng = null;
    let cachedEmptyPng = null;
    let lastStateKey = null;
    let lastPngBuf = null;

    for (let i = 0; i < totalFrames; i++) {
      const t = i / fps;
      const anyActive = passLayers.some(l => t >= l.start_s && t <= l.end_s);
      let pngBuf;
      if (!anyActive && targetZLayer !== 'foreground_overlay') {
        if (!cachedEmptyPng) {
          await page.evaluate((idx, sec) => window.__setFrame(idx, sec), i, t);
          cachedEmptyPng = await page.screenshot({ type: 'png', omitBackground: true });
        }
        pngBuf = cachedEmptyPng;
      } else if (isPureStaticGround && anyActive && t > passLayers[0].start_s + 0.7 && t < passLayers[0].end_s - 0.5) {
        if (!cachedStaticPng) {
          await page.evaluate((idx, sec) => window.__setFrame(idx, sec), i, t);
          cachedStaticPng = await page.screenshot({ type: 'png', omitBackground: true });
        }
        pngBuf = cachedStaticPng;
      } else {
        const sk = await page.evaluate((idx, sec) => window.__setFrame(idx, sec), i, t);
        if (sk && sk === lastStateKey && lastPngBuf) {
          pngBuf = lastPngBuf;
        } else {
          pngBuf = await page.screenshot({ type: 'png', omitBackground: true });
          lastStateKey = sk;
          lastPngBuf = pngBuf;
        }
      }
      if (!ff.stdin.write(pngBuf)) {
        await new Promise(resolve => ff.stdin.once('drain', resolve));
      }
    }
    ff.stdin.end();
    await new Promise((resolve, reject) => {
      ff.on('close', code => code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}: ${ffErr}`)));
    });
    console.log(`Rendered ${totalFrames} RGBA frames (${targetZLayer}) -> ${outMovPath}`);
  } finally {
    await page.close().catch(() => {});
  }
}

async function main() {
  const argv = process.argv.slice(2);
  let passes = [];
  let skipEditorial = false;
  if (argv[0] === '--batch') {
    const manifestPath = argv[1];
    if (!manifestPath) {
      throw new Error('Usage: node web_renderer.mjs --batch <manifest.json>');
    }
    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
    passes = Array.isArray(manifest.passes) ? manifest.passes : [];
    skipEditorial = Boolean(manifest.skipEditorialCheck);
  } else {
    const [compPath, targetZLayer, outMovPath, trackingJsonPath] = argv;
    if (!compPath || !targetZLayer || !outMovPath) {
      throw new Error('Usage: node web_renderer.mjs <comp.json> <z_layer> <out.mov> [tracking.json]');
    }
    passes = [{ compPath, zLayer: targetZLayer, outMovPath, trackingJsonPath }];
  }

  const { server, baseUrl } = await startLocalAssetServer();
  const exePath = resolveBrowserExecutable();
  const ffmpegExe = resolveFfmpegExecutable();
  // A prior worker can leave inherited paths scoped to another job. Isolate
  // the profile, crashpad, cache and environment home of each renderer batch.
  const profileParent = path.resolve('D:\\LeafRayData\\temp\\browser_profile');
  fs.mkdirSync(profileParent, { recursive: true });
  const batchProfileRoot = fs.mkdtempSync(path.join(profileParent, 'pro-render-'));
  process.env.LEAFRAY_BROWSER_PROFILE_DIR = batchProfileRoot;
  process.env.LEAFRAY_RUNTIME_TMP = path.join(batchProfileRoot, 'runtime_tmp');
  let browserProfile = prepareBrowserProfile('puppeteer-');

  let browser;
  try {
    const launchArgs = [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--enable-webgl',
      ...(process.env.LEAFRAY_BROWSER_DIAGNOSTICS === '1' ? ['--enable-logging=stderr', '--v=1'] : []),
      '--ignore-gpu-blocklist',
      '--disable-dev-shm-usage',
      '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1',
    ];
    if (process.platform === 'win32') {
      launchArgs.push('--use-gl=angle', '--use-angle=d3d11');
    } else {
      launchArgs.push('--use-gl=angle', '--use-angle=swiftshader');
    }

    const fallbackExecutable = process.platform === 'win32' && exePath.toLowerCase().endsWith('msedge.exe')
      ? resolveLocalChromiumFallback() : null;
    const launchBatch = (executablePath, timeout) => puppeteer.launch({
      executablePath,
      headless: executablePath.toLowerCase().endsWith('chrome-headless-shell.exe') ? 'shell' : 'new',
      dumpio: process.env.LEAFRAY_BROWSER_DIAGNOSTICS === '1',
      timeout,
      pipe: executablePath.toLowerCase().endsWith('chrome-headless-shell.exe'),
      userDataDir: browserProfile.userDataDir,
      env: browserProfile.browserEnv,
      args: [...launchArgs, ...browserProfile.profileArgs],
    });
    try {
      browser = await launchBatch(exePath, fallbackExecutable ? 5000 : 30000);
    } catch (error) {
      if (!fallbackExecutable) throw error;
      // Edge can refuse remote debugging before creating a usable session,
      // including on machines with failing Windows known-folder resolution.
      // Recover with one local Chromium batch; never restart Edge repeatedly.
      console.warn('Edge session unavailable; attempting installed Chromium:', error.message);
      browserProfile.cleanup();
      process.env.LEAFRAY_BROWSER_PROFILE_DIR = path.join(batchProfileRoot, 'chromium');
      process.env.LEAFRAY_RUNTIME_TMP = path.join(batchProfileRoot, 'chromium_runtime');
      browserProfile = prepareBrowserProfile('chrome-');
      browser = await launchBatch(fallbackExecutable, 30000);
      console.log('Browser fallback: local Chromium');
    }

    for (const p of passes) {
      await renderSinglePass({
        browser,
        baseUrl,
        ffmpegExe,
        compPath: p.compPath,
        targetZLayer: p.zLayer,
        outMovPath: p.outMovPath,
        trackingJsonPath: p.trackingJsonPath,
        runEditorialCheck: !skipEditorial && (p.runEditorialCheck !== false),
      });
    }
  } finally {
    if (browser) await browser.close();
    server.close();
    browserProfile.cleanup();
    // Remove only the unique directory created by this render batch.
    try {
      const resolved = fs.realpathSync(batchProfileRoot);
      const parent = fs.realpathSync(profileParent);
      if (path.dirname(resolved).toLowerCase() === parent.toLowerCase()
          && path.basename(resolved).startsWith('pro-render-')) {
        fs.rmSync(resolved, { recursive: true, force: true });
      }
    } catch {
      // Browser-owned files can briefly remain locked on Windows.
    }
  }
}

export { buildFontCss, lintScene, renderSinglePass, startLocalAssetServer };

const _isMainModule = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (_isMainModule) {
  main().catch(err => { console.error(err); process.exit(1); });
}

import * as THREE from 'three';

const W = 1920, H = 1080;
const canvas = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: true });
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.24;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x07090e);
scene.fog = new THREE.FogExp2(0x07090e, 0.026);

const camera = new THREE.PerspectiveCamera(36, W / H, 0.1, 80);
camera.position.set(2.4, 1.0, 7.4);

// Rich multi-angle studio lighting so beveled titanium/cobalt/amber edges catch bright specular contours
scene.add(new THREE.HemisphereLight(0x9bc2ff, 0x3b2614, 1.35));
const keyLight = new THREE.DirectionalLight(0xfff4e2, 4.2);
keyLight.position.set(4.5, 6.5, 6.5);
scene.add(keyLight);
const topSculptLight = new THREE.DirectionalLight(0xd9e8ff, 2.4);
topSculptLight.position.set(-4.0, 7.0, 5.0);
scene.add(topSculptLight);
const rimLight = new THREE.PointLight(0x63a6ff, 34, 30, 1.2);
rimLight.position.set(-5.0, 2.2, -3.0);
scene.add(rimLight);
const amberLight = new THREE.PointLight(0xf0ad52, 30, 28, 1.2);
amberLight.position.set(4.2, -2.0, 3.2);
scene.add(amberLight);
const heroRevealLight = new THREE.PointLight(0xffe7c2, 0, 18, 1.2);
heroRevealLight.position.set(0.6, 2.2, 4.2);
scene.add(heroRevealLight);

// Architectural obsidian floor disc reflecting subtle highlight pool
const floor = new THREE.Mesh(
  new THREE.CircleGeometry(18, 64),
  new THREE.MeshStandardMaterial({ color: 0x0b0e14, metalness: 0.72, roughness: 0.28 })
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -2.35;
scene.add(floor);

// Custom GLSL Faceted-Crystal -> Smooth Liquid Gold-Pearl Morph Sphere (uses derivatives in WebGL2!)
const coreVert = `
  uniform float uTime; uniform float uNoiseAmp; uniform float uScale;
  varying vec3 vNorm; varying vec3 vViewPos; varying float vDisp;
  vec3 hash3(vec3 p){
    p = vec3(dot(p,vec3(127.1,311.7,74.7)), dot(p,vec3(269.5,183.3,246.1)), dot(p,vec3(113.5,271.9,124.6)));
    return -1.0 + 2.0 * fract(sin(p)*43758.5453123);
  }
  float snoise(vec3 p){
    vec3 i = floor(p); vec3 f = fract(p); vec3 u = f*f*(3.0-2.0*f);
    return mix(mix(mix(dot(hash3(i+vec3(0,0,0)),f-vec3(0,0,0)), dot(hash3(i+vec3(1,0,0)),f-vec3(1,0,0)),u.x),
                   mix(dot(hash3(i+vec3(0,1,0)),f-vec3(0,1,0)), dot(hash3(i+vec3(1,1,0)),f-vec3(1,1,0)),u.x),u.y),
               mix(mix(dot(hash3(i+vec3(0,0,1)),f-vec3(0,0,1)), dot(hash3(i+vec3(1,0,1)),f-vec3(1,0,1)),u.x),
                   mix(dot(hash3(i+vec3(0,1,1)),f-vec3(0,1,1)), dot(hash3(i+vec3(1,1,1)),f-vec3(1,1,1)),u.x),u.y),u.z);
  }
  void main(){
    float n1 = snoise(position * 2.1 + vec3(uTime * 0.72, -uTime * 0.4, uTime * 0.5));
    float n2 = abs(snoise(position * 4.2 - vec3(uTime * 1.05)));
    float d = (n1 * 0.65 + (n2 - 0.35) * 0.45) * uNoiseAmp;
    vDisp = d;
    vec3 p = (position + normal * d) * uScale;
    vNorm = normalize(normalMatrix * normalize(normal + vec3(d * 0.45)));
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    vViewPos = -mv.xyz;
    gl_Position = projectionMatrix * mv;
  }
`;
const coreFrag = `
  uniform float uOrder; uniform float uOpacity;
  varying vec3 vNorm; varying vec3 vViewPos; varying float vDisp;
  void main(){
    vec3 V = normalize(vViewPos);
    vec3 flatN = normalize(cross(dFdx(-vViewPos), dFdy(-vViewPos)));
    vec3 N = normalize(mix(flatN, normalize(vNorm), uOrder));
    float fres = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 2.4);
    float spec = pow(clamp(dot(reflect(-V, N), normalize(vec3(0.45, 0.75, 0.5))), 0.0, 1.0), 24.0);
    vec3 chaosBase = mix(vec3(0.06, 0.09, 0.16), vec3(0.32, 0.62, 1.0), clamp(vDisp * 2.0 + 0.45, 0.0, 1.0));
    vec3 orderBase = mix(vec3(0.11, 0.11, 0.14), vec3(0.90, 0.72, 0.44), fres * 0.75);
    vec3 col = mix(chaosBase, orderBase, uOrder);
    col += mix(vec3(0.50, 0.78, 1.0), vec3(1.0, 0.86, 0.58), uOrder) * (fres * 1.15 + spec * 0.85);
    gl_FragColor = vec4(col, uOpacity);
  }
`;
const coreUniforms = { uTime: { value: 0 }, uNoiseAmp: { value: 0.44 }, uScale: { value: 1.0 }, uOrder: { value: 0.0 }, uOpacity: { value: 0.96 } };
const coreMesh = new THREE.Mesh(
  new THREE.IcosahedronGeometry(0.92, 5),
  new THREE.ShaderMaterial({ vertexShader: coreVert, fragmentShader: coreFrag, uniforms: coreUniforms, transparent: true, depthWrite: false })
);
scene.add(coreMesh);

// 64 Sculpted Beveled Architectural Shards (per-instance sapphire titanium, obsidian steel & champagne bronze!)
const shardShape = new THREE.Shape();
shardShape.moveTo(-0.08, -0.36); shardShape.lineTo(0.12, -0.26); shardShape.lineTo(0.08, 0.36); shardShape.lineTo(-0.10, 0.24); shardShape.closePath();
const shardGeo = new THREE.ExtrudeGeometry(shardShape, { depth: 0.055, bevelEnabled: true, bevelThickness: 0.018, bevelSize: 0.015, bevelSegments: 2 });
shardGeo.center();

const SHARD_COUNT = 64;
const shardMat = new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: 0.84, roughness: 0.20, emissive: 0x0b101b, emissiveIntensity: 0.45 });
const shards = new THREE.InstancedMesh(shardGeo, shardMat, SHARD_COUNT);
const palette = [new THREE.Color(0x4b77b8), new THREE.Color(0x8a95a8), new THREE.Color(0xdba75e), new THREE.Color(0x2d4368)];
for (let i = 0; i < SHARD_COUNT; i++) shards.setColorAt(i, palette[i % palette.length]);
if (shards.instanceColor) shards.instanceColor.needsUpdate = true;
scene.add(shards);

const seed = (n) => { const x = Math.sin(n * 127.1 + 31.7) * 43758.5453; return x - Math.floor(x); };
const shardMeta = [];
for (let i = 0; i < SHARD_COUNT; i++) {
  const ang = seed(i * 3.1) * Math.PI * 2;
  const rad = 1.60 + seed(i * 7.3) * 3.0;
  const chaosPos = new THREE.Vector3(Math.cos(ang) * rad, (seed(i * 11.7) - 0.5) * 3.5, Math.sin(ang) * rad);
  const chaosRot = new THREE.Euler(seed(i * 2) * 6, seed(i * 5) * 6, seed(i * 9) * 6);
  const strand = i % 3;
  const u = Math.floor(i / 3) / Math.ceil(SHARD_COUNT / 3);
  const hAng = u * Math.PI * 3.2 + (strand * Math.PI * 2) / 3;
  const hRad = 1.75 + Math.sin(u * Math.PI) * 0.85;
  const helixPos = new THREE.Vector3(Math.cos(hAng) * hRad, (u - 0.5) * 3.4, Math.sin(hAng) * hRad);
  const irisAng = (i / SHARD_COUNT) * Math.PI * 2;
  const irisRad = 2.75 + (i % 2) * 0.42;
  const irisPos = new THREE.Vector3(Math.cos(irisAng) * irisRad, Math.sin(irisAng) * irisRad, (i % 4 - 1.5) * 0.25);
  shardMeta.push({ chaosPos, chaosRot, helixPos, irisPos, delay: (i % 16) * 0.02 });
}

// Crisp Single-Sided Architectural Typography Slabs (centered UVs + solid dark back plate -> ZERO mirror bleed!)
function makeSlabMesh(text, sub, wSlab, hSlab) {
  const cv = document.createElement('canvas');
  cv.width = 1600; cv.height = 360;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = '#0c1018';
  ctx.fillRect(0, 0, 1600, 360);
  ctx.strokeStyle = 'rgba(223, 181, 116, 0.55)';
  ctx.lineWidth = 4;
  ctx.strokeRect(8, 8, 1584, 344);
  ctx.textAlign = 'center';
  ctx.fillStyle = '#DFB574';
  ctx.font = '500 28px "JetBrains Mono", monospace';
  ctx.fillText(sub, 800, 96);
  ctx.fillStyle = '#F7F2E8';
  ctx.font = '400 130px "Instrument Serif", serif';
  ctx.fillText(text, 800, 246);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;

  const frontMat = new THREE.MeshStandardMaterial({ map: tex, metalness: 0.30, roughness: 0.28, transparent: true, opacity: 0.98 });
  const sideMat = new THREE.MeshStandardMaterial({ color: 0x181c26, metalness: 0.85, roughness: 0.25, transparent: true, opacity: 0.98 });
  const m = new THREE.Mesh(
    new THREE.BoxGeometry(wSlab, hSlab, 0.055),
    [sideMat, sideMat, sideMat, sideMat, frontMat, sideMat]
  );
  m.userData.mats = [frontMat, sideMat];
  return m;
}
const louvers = [
  { t: 'FRAGMENTED', s: '01  //  DISCONNECTED SIGNAL', x: -0.42, y: 0.98, z: -0.22 },
  { t: 'RECALIBRATED', s: '02  //  SPATIAL CHOREOGRAPHY', x: 0.42, y: 0.04, z: 0.24 },
  { t: 'COHERENT', s: '03  //  SYSTEMIC FORM', x: -0.24, y: -0.90, z: -0.15 },
].map((d) => {
  const m = makeSlabMesh(d.t, d.s, 3.20, 0.72);
  m.position.set(d.x, d.y, d.z);
  m.rotation.y = Math.PI * 0.48;
  m.scale.setScalar(0.001);
  scene.add(m);
  return m;
});

// Refined Optical Caustic Convergence Portal Shader (restrained concentric light filaments, zero blown-out white wheel!)
const portalMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  uniforms: { uTime: { value: 0 }, uIntensity: { value: 0 }, uRadius: { value: 0.1 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    uniform float uTime; uniform float uIntensity; uniform float uRadius;
    varying vec2 vUv;
    void main(){
      float r = length(vUv); float a = atan(vUv.y, vUv.x);
      float filaments = pow(0.5 + 0.5 * cos(a * 6.0 - uTime * 3.0 + r * 8.0), 3.0);
      float ring1 = exp(-pow((r - uRadius) * 18.0, 2.0));
      float ring2 = exp(-pow((r - uRadius * 0.65) * 24.0, 2.0)) * 0.65;
      float glow = exp(-r * r * 12.0) * 0.35;
      vec3 col = mix(vec3(0.32, 0.64, 1.0), vec3(0.95, 0.76, 0.42), filaments) * (ring1 + ring2 + glow);
      gl_FragColor = vec4(col * uIntensity, clamp((ring1 + ring2 + glow) * uIntensity, 0.0, 0.82));
    }
  `
});
const portalPlane = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 7.2), portalMat);
portalPlane.position.set(0, 0.38, -0.35);
scene.add(portalPlane);

// Sculpted 6-Blade LeafRay Optical Aperture Emblem (High-contrast brushed sapphire titanium + antique champagne bronze + amber lens core!)
const bladeShape = new THREE.Shape();
bladeShape.moveTo(0, 0);
bladeShape.bezierCurveTo(0.32, 0.22, 0.62, 0.58, 0.52, 1.05);
bladeShape.bezierCurveTo(0.24, 0.92, -0.02, 0.56, 0, 0);
const bladeGeo = new THREE.ExtrudeGeometry(bladeShape, { depth: 0.085, bevelEnabled: true, bevelThickness: 0.024, bevelSize: 0.022, bevelSegments: 4 });
bladeGeo.center();

const emblemGroup = new THREE.Group();
emblemGroup.position.set(0, 0.56, 0);
emblemGroup.scale.setScalar(0.0001);
const emblemBlades = [];
for (let k = 0; k < 6; k++) {
  const mat = new THREE.MeshStandardMaterial({
    color: k % 2 === 0 ? 0x4876ba : 0xc69658,
    metalness: 0.78, roughness: 0.18,
    emissive: k % 2 === 0 ? 0x162b4f : 0x3b2610, emissiveIntensity: 0.55
  });
  const piv = new THREE.Group();
  piv.rotation.z = (k * Math.PI * 2) / 6;
  const b = new THREE.Mesh(bladeGeo, mat);
  b.position.set(0.20, 0.50, (k % 2 === 0 ? 0.045 : -0.045));
  b.rotation.set(0.18, 0.24, -0.14);
  piv.add(b); emblemGroup.add(piv);
  emblemBlades.push(b);
}
emblemGroup.add(new THREE.Mesh(
  new THREE.TorusGeometry(0.19, 0.015, 24, 120),
  new THREE.MeshStandardMaterial({ color: 0xf4cc87, metalness: 0.90, roughness: 0.14, emissive: 0x422b0c, emissiveIntensity: 0.55 })
));
emblemGroup.add(new THREE.Mesh(
  new THREE.OctahedronGeometry(0.085, 0),
  new THREE.MeshStandardMaterial({ color: 0xfff0d4, metalness: 0.3, roughness: 0.1, emissive: 0xdfb574, emissiveIntensity: 0.85 })
));
scene.add(emblemGroup);

const dummy = new THREE.Object3D();
const vTmp = new THREE.Vector3();
const anim = {
  t: 0, chaosToHelix: 0, anticipationFlare: 0, helixToIris: 0, irisSpin: 0, fibonacciImplode: 0,
  camX: 2.4, camY: 1.0, camZ: 7.4, camFov: 36, lookY: 0.0, emblemScale: 0.0001, emblemOpen: 0, emblemSpin: -1.4,
};

function updateScene(sec) {
  coreUniforms.uTime.value = sec;
  coreMesh.visible = coreUniforms.uOpacity.value > 0.005;
  portalMat.uniforms.uTime.value = sec;
  camera.position.set(anim.camX, anim.camY, anim.camZ);
  if (Math.abs(camera.fov - anim.camFov) > 0.01) { camera.fov = anim.camFov; camera.updateProjectionMatrix(); }
  camera.lookAt(0, anim.lookY, 0);

  const c2h = anim.chaosToHelix, h2i = anim.helixToIris, fib = anim.fibonacciImplode;
  const scaleGlobal = Math.max(0.0001, 1.0 - fib);
  for (let i = 0; i < SHARD_COUNT; i++) {
    const m = shardMeta[i];
    const u1 = THREE.MathUtils.clamp((c2h * 1.32 - m.delay * 1.4), 0, 1);
    const e1 = u1 < 0.5 ? 4 * u1 * u1 * u1 : 1 - Math.pow(-2 * u1 + 2, 3) / 2;
    const curlAngle = sec * 0.55 + i * 0.35;
    const cPos = vTmp.copy(m.chaosPos).multiplyScalar(1.0 + anim.anticipationFlare * 0.22);
    cPos.x += Math.sin(curlAngle) * 0.22 * (1 - e1);
    cPos.y += Math.cos(curlAngle * 0.8) * 0.18 * (1 - e1);
    const hPos = m.helixPos.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), sec * 0.38);
    const pos = new THREE.Vector3().lerpVectors(cPos, hPos, e1);
    if (h2i > 0.001) pos.lerp(m.irisPos.clone().applyAxisAngle(new THREE.Vector3(0, 0, 1), anim.irisSpin + sec * 0.25), h2i);
    if (fib > 0.001) {
      pos.applyAxisAngle(new THREE.Vector3(0, 0, 1), fib * Math.PI * 1.8);
      pos.multiplyScalar(Math.max(0.02, 1.0 - fib * 0.96));
      pos.z -= fib * 0.8;
    }
    dummy.position.copy(pos);
    if (e1 < 0.99) dummy.rotation.set(m.chaosRot.x + sec * 0.9 * (1 - e1), m.chaosRot.y + sec * 0.7 * (1 - e1), m.chaosRot.z);
    else { dummy.lookAt(0, pos.y * 0.3, 0); dummy.rotateZ(0.35); }
    const s = scaleGlobal * (0.82 + 0.36 * e1);
    dummy.scale.set(s, s, s);
    dummy.updateMatrix();
    shards.setMatrixAt(i, dummy.matrix);
  }
  shards.instanceMatrix.needsUpdate = true;
  emblemGroup.scale.setScalar(anim.emblemScale);
  emblemGroup.rotation.z = anim.emblemSpin;
  for (const b of emblemBlades) {
    b.position.y = 0.46 + anim.emblemOpen * 0.14;
    b.rotation.z = -0.14 + anim.emblemOpen * 0.14;
  }
  renderer.render(scene, camera);
}

const glyphSpans = document.querySelectorAll('.glyph');
const spreadOffsets = [-115, -76, -38, 0, 38, 76, 115];

const tl = gsap.timeline({ paused: true, onUpdate: () => updateScene(anim.t) });
tl.to(anim, { t: 18.0, duration: 18.0, ease: 'none' }, 0)
  .to(anim, { camX: 0.45, camY: 0.25, camZ: 5.5, duration: 3.64, ease: 'power2.inOut' }, 0.0)
  .to(anim, { anticipationFlare: 1.0, camZ: 5.95, duration: 0.30, ease: 'power2.in' }, 3.68)

  .to(anim, { anticipationFlare: 0, chaosToHelix: 1.0, camX: -0.6, camY: 0.1, camZ: 5.1, duration: 1.45, ease: 'back.out(1.25)' }, 4.0)
  .to(coreUniforms.uNoiseAmp, { value: 0.03, duration: 2.2, ease: 'power3.inOut' }, 4.05)
  .to(coreUniforms.uOrder, { value: 0.90, duration: 2.4, ease: 'power2.inOut' }, 4.15)
  .to(coreUniforms.uScale, { value: 0.80, duration: 2.0, ease: 'power2.inOut' }, 4.4)
  .to('#reticle-group', { opacity: 1, duration: 0.8 }, 4.4)

  // Act III: Core disperses cleanly BEFORE louvers flip into clear center frame!
  .to(anim, { helixToIris: 1.0, camX: 0.0, camY: 0.05, camZ: 5.8, duration: 1.5, ease: 'power3.inOut' }, 7.9)
  .to(coreUniforms.uOpacity, { value: 0.0, duration: 0.45, ease: 'power2.out' }, 7.85)
  .to(coreUniforms.uScale, { value: 1.65, duration: 0.55, ease: 'power2.out' }, 7.85)
  .to(louvers[0].scale, { x: 1, y: 1, z: 1, duration: 0.65, ease: 'back.out(1.3)' }, 8.2)
  .to(louvers[0].rotation, { y: 0.08, duration: 0.9, ease: 'power3.out' }, 8.2)
  .to(louvers[1].scale, { x: 1, y: 1, z: 1, duration: 0.65, ease: 'back.out(1.3)' }, 8.65)
  .to(louvers[1].rotation, { y: -0.04, duration: 0.9, ease: 'power3.out' }, 8.65)
  .to(louvers[2].scale, { x: 1, y: 1, z: 1, duration: 0.65, ease: 'back.out(1.3)' }, 9.10)
  .to(louvers[2].rotation, { y: 0.02, duration: 0.9, ease: 'power3.out' }, 9.10)
  .to('#thesis', { opacity: 1, duration: 0.6, ease: 'power2.out' }, 9.6)
  .to([louvers[0].rotation, louvers[1].rotation, louvers[2].rotation], { y: 0, duration: 0.6, ease: 'power2.inOut' }, 10.6)
  .to([louvers[0].position, louvers[1].position, louvers[2].position], { x: 0, duration: 0.65, ease: 'power3.out' }, 10.6)
  .to(louvers[0].position, { x: -4.6, duration: 1.05, ease: 'power3.in' }, 11.45)
  .to(louvers[2].position, { x: 4.6, duration: 1.05, ease: 'power3.in' }, 11.45)
  .to(louvers[1].position, { z: 3.4, duration: 1.0, ease: 'power3.in' }, 11.55)
  .to(louvers.flatMap((l) => l.userData.mats), { opacity: 0, duration: 0.5 }, 11.95)
  .to('#thesis', { opacity: 0, duration: 0.45 }, 11.8)

  // Act IV: Restrained Caustic Portal Convergence -> High-contrast LeafRay Sculptural Emblem
  .to(anim, { camZ: 2.45, camFov: 44, irisSpin: 1.9, duration: 2.1, ease: 'power3.in' }, 12.1)
  .to(anim, { fibonacciImplode: 1.0, duration: 2.3, ease: 'power3.inOut' }, 12.35)
  .to(portalMat.uniforms.uIntensity, { value: 0.72, duration: 0.9, ease: 'power2.out' }, 13.0)
  .to(portalMat.uniforms.uRadius, { value: 0.48, duration: 1.4, ease: 'power2.inOut' }, 13.1)
  .to('#reticle-group', { opacity: 0, duration: 0.5 }, 13.5)

  // Act V: Sculpted LeafRay Optical Prism illuminated cleanly + Typography Compression Lockup
  .to(portalMat.uniforms.uIntensity, { value: 0.0, duration: 0.85, ease: 'power2.out' }, 14.90)
  .to(heroRevealLight, { intensity: 36, duration: 1.1, ease: 'power2.out' }, 14.85)
  .to(anim, { camZ: 5.5, camY: 0.16, camFov: 34, lookY: -0.04, duration: 1.65, ease: 'power3.out' }, 14.65)
  .to(anim, { emblemScale: 0.88, emblemOpen: 1.0, emblemSpin: 0.0, duration: 1.35, ease: 'elastic.out(1, 0.72)' }, 15.05)
  .to('#brand-lockup', { opacity: 1, duration: 0.55 }, 15.50)
  .to('#rule-svg', { strokeDashoffset: 0, duration: 0.85, ease: 'power2.out' }, 15.55);

glyphSpans.forEach((el, idx) => {
  tl.fromTo(el, { x: spreadOffsets[idx], opacity: 0 }, { x: spreadOffsets[idx] * 0.28, opacity: 1, duration: 1.15, ease: 'power3.out' }, 15.52 + idx * 0.03);
});
tl.fromTo('#brand-sub', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.65, ease: 'power2.out' }, 16.05);

updateScene(0);
window.__timelines = { root: tl };

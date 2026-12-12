// Adapted from HeyGen hyperframes-community-skills vox-explainer/seam-gate.mjs
// Apache-2.0. LeafRay evaluates rendered alpha bounds instead of live DOM elements.
const VIS = .04;
const visible = (m) => !!m && m.op > VIS && m.w * m.h > 16 && m.onscreen !== false;
function velocity(m1, m2, dt, axis) {
  if (!m1 || !m2) return null;
  if (axis === "x") return (m2.cx - m1.cx) / dt;
  if (axis === "y") return (m2.cy - m1.cy) / dt;
  return (m2.es - m1.es) / dt; // z
}

const pairs = JSON.parse(process.argv[2]);
console.log(JSON.stringify(pairs.map(([a,b]) => ({
  visible: visible(a) && visible(b),
  vx: velocity(a,b,1/12,"x"), vy: velocity(a,b,1/12,"y")
}))));

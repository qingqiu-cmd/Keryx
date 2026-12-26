/* ==========================================================================
   Keryx Kerk 3D — procedural jade kingfisher for the Keryx hero.
   Requires Three.js (loaded by the host via CDN) and a transparent WebGL canvas.
   Low-poly origami body with translucent teal/cyan jade shell, warm yellow
   core, cyan throat highlights, yellow bill and no decorative dashed seams.
   ========================================================================== */
(function (global) {
  'use strict';
// Procedural origami kingfisher ("Kerk") for Three.js.
// Built from a small number of flat-shaded, folding paper planes; no model files.

var KERK_PALETTE = {
  tealBright: ['#1CF9FD', '#22F7FD', '#19E7F6'],
  tealMid: ['#0195BB', '#00A3C4', '#007F9F'],
  tealDark: ['#003F50', '#00485A', '#00323F'],
  chest: ['#FFD525', '#FFDE4D', '#FFC400'],
  chestDeep: ['#E0A900', '#F2B800', '#C99400'],
  cream: ['#E8FEFF', '#D6FCFF', '#FFFFFF'],
  beak: ['#FFD525', '#FFDB3D', '#F2C200'],
  beakLight: ['#FFE66B', '#FFED85', '#FFDC4A'],
  beakBase: ['#D89A00', '#E5A800', '#C98A00'],
  gold: ['#FFD525', '#FFE66B', '#F5C211'],
  wingDark: ['#002E3A', '#003846', '#002530'],
  wingMid: ['#0195BB', '#00A3C4', '#007F9F'],
  wingLight: ['#1CF9FD', '#7DFBFF', '#D9FDFF'],
  eyeDark: '#020609',
  eyeWhite: '#E8FEFF'
};

const hash = (x, y, z) => {
  const n = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453123;
  return n - Math.floor(n);
};
const pick = (arr, x, y, z) => arr[Math.min(arr.length - 1, Math.floor(hash(x, y, z) * arr.length))];

class Part {
  constructor() { this.items = []; }
  add(x, y, z, sx, sy, sz, color, rx = 0, ry = 0, rz = 0) {
    this.items.push({ x, y, z, sx, sy, sz, color, rx, ry, rz });
  }
}

function makeInstanced(THREE, part, material, box, colorCache) {
  if (!part.items.length) return null;
  const mesh = new THREE.InstancedMesh(box, material, part.items.length);
  const m = new THREE.Matrix4();
  const pos = new THREE.Vector3();
  const quat = new THREE.Quaternion();
  const euler = new THREE.Euler();
  const scl = new THREE.Vector3();
  for (let i = 0; i < part.items.length; i++) {
    const it = part.items[i];
    euler.set(it.rx || 0, it.ry || 0, it.rz || 0, 'YXZ');
    quat.setFromEuler(euler);
    pos.set(it.x, it.y, it.z);
    scl.set(it.sx, it.sy, it.sz);
    m.compose(pos, quat, scl);
    mesh.setMatrixAt(i, m);
    let c = colorCache.get(it.color);
    if (!c) { c = new THREE.Color(it.color); colorCache.set(it.color, c); }
    mesh.setColorAt(i, c);
  }
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.frustumCulled = false;
  return mesh;
}

const inside = (x, y, z, cx, cy, cz, rx, ry, rz) => {
  const dx = (x - cx) / rx, dy = (y - cy) / ry, dz = (z - cz) / rz;
  return dx * dx + dy * dy + dz * dz <= 1.00001;
};


const KERK_DEFAULT_MAIN = {
  cyan: '#22d3ee', gold: '#f5b942', text: '#e6f7f8', peach: '#f4b6c2', ink: '#02090d'
};
function kHex(v, fallback) {
  if (typeof v !== 'string') return fallback;
  const s = v.trim();
  if (!/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(s)) return fallback;
  if (s.length === 4) return '#' + s[1] + s[1] + s[2] + s[2] + s[3] + s[3];
  return s.toLowerCase();
}
function kMix(a, b, t) {
  const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
  const ar = (pa >> 16) & 255, ag = (pa >> 8) & 255, ab = pa & 255;
  const br = (pb >> 16) & 255, bg = (pb >> 8) & 255, bb = pb & 255;
  const c = (x, y) => Math.max(0, Math.min(255, Math.round(x + (y - x) * Math.max(0, Math.min(1, t)))));
  return '#' + [c(ar, br), c(ag, bg), c(ab, bb)].map(x => ('0' + x.toString(16)).slice(-2)).join('');
}
function kerkPalette(input) {
  const pal = input || {};
  const c = kHex(pal.cyan, KERK_DEFAULT_MAIN.cyan);
  const g = kHex(pal.gold, KERK_DEFAULT_MAIN.gold);
  const t = kHex(pal.text, KERK_DEFAULT_MAIN.text);
  const p = kHex(pal.peach, KERK_DEFAULT_MAIN.peach);
  const ink = kHex(pal.ink, KERK_DEFAULT_MAIN.ink);
  const isDefault = c === KERK_DEFAULT_MAIN.cyan && g === KERK_DEFAULT_MAIN.gold &&
    t === KERK_DEFAULT_MAIN.text && p === KERK_DEFAULT_MAIN.peach && ink === KERK_DEFAULT_MAIN.ink;
  if (isDefault) return KERK_PALETTE;
  return {
    tealBright: [c, kMix(c, '#ffffff', 0.16), kMix(c, ink, 0.05)],
    tealMid: [kMix(c, ink, 0.28), kMix(c, ink, 0.38), kMix(c, ink, 0.20)],
    tealDark: [kMix(c, ink, 0.58), kMix(c, ink, 0.68), kMix(c, ink, 0.50)],
    chest: ['#FFD525', '#FFDE4D', kMix('#FFC400', t, 0.20)],
    chestDeep: ['#E0A900', '#F2B800', '#C99400'],
    cream: [t, kMix(t, '#ffffff', 0.45), '#ffffff'],
    beak: ['#FFD525', '#FFDB3D', '#F2C200'],
    beakLight: ['#FFE66B', '#FFED85', '#FFDC4A'],
    beakBase: ['#D89A00', '#E5A800', '#C98A00'],
    gold: [g, kMix(g, '#ffffff', 0.35), kMix(g, t, 0.22)],
    wingDark: [kMix(c, ink, 0.55), kMix(c, ink, 0.64), kMix(c, ink, 0.46)],
    wingMid: [kMix(c, ink, 0.25), kMix(c, ink, 0.34), kMix(c, ink, 0.18)],
    wingLight: [c, kMix(c, t, 0.42), kMix(c, '#ffffff', 0.28)],
    eyeDark: ink,
    eyeWhite: '#ffffff'
  };
}

function KerkFaceBuilder(THREE, colorCache) {
  this.positions = [];
  this.colors = [];
  this.tri = function (a, b, c, hex) {
    let col = colorCache.get(hex);
    if (!col) {
      col = new THREE.Color(hex);
      colorCache.set(hex, col);
    }
    this.positions.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
    this.colors.push(col.r, col.g, col.b, col.r, col.g, col.b, col.r, col.g, col.b);
  };
  this.build = function (material) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(this.positions, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(this.colors, 3));
    geo.computeVertexNormals();
    geo.computeBoundingSphere();
    const mesh = new THREE.Mesh(geo, material);
    mesh.frustumCulled = false;
    return mesh;
  };
}

function kerkCentroid(a, b, c) {
  return { x: (a.x + b.x + c.x) / 3, y: (a.y + b.y + c.y) / 3, z: (a.z + b.z + c.z) / 3 };
}

function kerkAddLoft(builder, stations, sides, colorFor, caps) {
  const rings = [];
  for (let si = 0; si < stations.length; si++) {
    const st = stations[si];
    const ring = [];
    for (let j = 0; j < sides; j++) {
      const ang = (j / sides) * Math.PI * 2;
      ring.push({
        x: st.x,
        y: (st.cy || 0) + Math.cos(ang) * st.ry,
        z: Math.sin(ang) * st.rz
      });
    }
    rings.push(ring);
  }
  for (let i = 0; i < rings.length - 1; i++) {
    for (let j = 0; j < sides; j++) {
      const j2 = (j + 1) % sides;
      const a = rings[i][j], b = rings[i + 1][j];
      const c = rings[i][j2], d = rings[i + 1][j2];
      const meta = { kind: 'side', i, r: i / Math.max(1, rings.length - 1) };
      if ((i + j) % 2 === 0) {
        const col1 = colorFor(kerkCentroid(a, c, b), Object.assign({}, meta, { tri: 0 }));
        const col2 = colorFor(kerkCentroid(b, c, d), Object.assign({}, meta, { tri: 1 }));
        builder.tri(a, c, b, col1);
        builder.tri(b, c, d, col2);
      } else {
        const col1 = colorFor(kerkCentroid(a, c, d), Object.assign({}, meta, { tri: 0 }));
        const col2 = colorFor(kerkCentroid(a, d, b), Object.assign({}, meta, { tri: 1 }));
        builder.tri(a, c, d, col1);
        builder.tri(a, d, b, col2);
      }
    }
  }
  if (caps === false) return;
  function cap(ring, center, front) {
    for (let j = 0; j < sides; j++) {
      const j2 = (j + 1) % sides;
      const a = ring[j], b = ring[j2];
      const triA = front ? [center, b, a] : [center, a, b];
      const p = kerkCentroid(triA[0], triA[1], triA[2]);
      const col = colorFor(p, { kind: 'cap', front: !!front });
      builder.tri(triA[0], triA[1], triA[2], col);
    }
  }
  cap(rings[0], { x: rings[0][0].x, y: stations[0].cy || 0, z: 0 }, true);
  cap(rings[rings.length - 1], { x: rings[rings.length - 1][0].x, y: stations[stations.length - 1].cy || 0, z: 0 }, false);
}

function kerkAddBlade(builder, spine, widths, colorFor, camber) {
  const left = [];
  const right = [];
  for (let i = 0; i < spine.length; i++) {
    const p = spine[i];
    const prev = spine[Math.max(0, i - 1)];
    const next = spine[Math.min(spine.length - 1, i + 1)];
    let tx = next.x - prev.x;
    let ty = next.y - prev.y;
    const len = Math.hypot(tx, ty) || 1;
    tx /= len;
    ty /= len;
    const nx = -ty;
    const ny = tx;
    const half = widths[i] * 0.5;
    const zFold = (camber || 0) * half;
    left.push({ x: p.x + nx * half, y: p.y + ny * half, z: p.z + zFold });
    right.push({ x: p.x - nx * half, y: p.y - ny * half, z: p.z - zFold });
  }
  for (let i = 0; i < spine.length - 1; i++) {
    const t = i / Math.max(1, spine.length - 1);
    const c1 = colorFor(kerkCentroid(left[i], left[i + 1], right[i]), { side: 'left', i, t });
    const c2 = colorFor(kerkCentroid(right[i], left[i + 1], right[i + 1]), { side: 'right', i, t });
    builder.tri(left[i], left[i + 1], right[i], c1);
    builder.tri(right[i], left[i + 1], right[i + 1], c2);
  }
}


function kerkAddBladeRim(builder, spine, widths, color, zSign, camber) {
  const outer = [];
  const inner = [];
  for (let i = 0; i < spine.length; i++) {
    const p = spine[i];
    const prev = spine[Math.max(0, i - 1)];
    const next = spine[Math.min(spine.length - 1, i + 1)];
    let tx = next.x - prev.x;
    let ty = next.y - prev.y;
    const len = Math.hypot(tx, ty) || 1;
    tx /= len;
    ty /= len;
    const nx = -ty;
    const ny = tx;
    const half = widths[i] * 0.5;
    const inset = Math.max(0.18, Math.min(0.44, half * 0.75));
    outer.push({ x: p.x + nx * half, y: p.y + ny * half, z: p.z + (camber || 0) * half + zSign * 0.02 });
    inner.push({ x: p.x + nx * (half - inset), y: p.y + ny * (half - inset), z: p.z + (camber || 0) * (half - inset) + zSign * 0.02 });
  }
  for (let i = 0; i < spine.length - 1; i++) {
    builder.tri(outer[i], outer[i + 1], inner[i], color);
    builder.tri(inner[i], outer[i + 1], inner[i + 1], color);
  }
}

function kerkGlowTexture(THREE) {
  if (typeof document === 'undefined') return null;
  const cv = document.createElement('canvas');
  cv.width = cv.height = 96;
  const g = cv.getContext('2d');
  const grad = g.createRadialGradient(48, 48, 0, 48, 48, 48);
  grad.addColorStop(0.0, 'rgba(255,255,255,1)');
  grad.addColorStop(0.22, 'rgba(255,255,255,0.72)');
  grad.addColorStop(0.55, 'rgba(255,255,255,0.18)');
  grad.addColorStop(1.0, 'rgba(255,255,255,0)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 96, 96);
  const tex = new THREE.CanvasTexture(cv);
  if (THREE.SRGBColorSpace) tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function kerkRimMaterial(THREE, cool, warm, intensity, side) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uCool: { value: new THREE.Color(cool) },
      uWarm: { value: new THREE.Color(warm) },
      uIntensity: { value: intensity },
      uScan: { value: 0.12 }
    },
    vertexShader: [
      'attribute vec3 color;',
      'varying vec3 vColor;',
      'varying vec3 vN;',
      'varying vec3 vV;',
      'void main() {',
      '  vColor = color;',
      '  vec4 mv = modelViewMatrix * vec4(position, 1.0);',
      '  vN = normalize(normalMatrix * normal);',
      '  vV = normalize(-mv.xyz);',
      '  gl_Position = projectionMatrix * mv;',
      '}'
    ].join('\n'),
    fragmentShader: [
      'precision highp float;',
      'uniform vec3 uCool;',
      'uniform vec3 uWarm;',
      'uniform float uIntensity;',
      'uniform float uScan;',
      'varying vec3 vColor;',
      'varying vec3 vN;',
      'varying vec3 vV;',
      'void main() {',
      '  vec3 n = normalize(vN);',
      '  vec3 v = normalize(vV);',
      '  float f = pow(1.0 - clamp(abs(dot(n, v)), 0.0, 1.0), 2.1);',
      '  float warm = smoothstep(0.08, 0.48, vColor.r) * (1.0 - smoothstep(0.58, 0.92, vColor.b));',
      '  vec3 c = mix(uCool, uWarm, clamp(warm, 0.0, 1.0));',
      '  float scan = 1.0 - uScan + uScan * (0.5 + 0.5 * sin(gl_FragCoord.y * 1.35));',
      '  float a = f * 0.68 * scan;',
      '  gl_FragColor = vec4(c * uIntensity * (0.32 + f * 1.45), a);',
      '}'
    ].join('\n'),
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: side,
    toneMapped: false
  });
}

function kerkBladeEdge(THREE, spine, widths, camber, zShift) {
  const pts = [];
  for (let i = 0; i < spine.length; i++) {
    const p = spine[i];
    const prev = spine[Math.max(0, i - 1)];
    const next = spine[Math.min(spine.length - 1, i + 1)];
    let tx = next.x - prev.x;
    let ty = next.y - prev.y;
    const len = Math.hypot(tx, ty) || 1;
    tx /= len;
    ty /= len;
    const nx = -ty;
    const ny = tx;
    const half = widths[i] * 0.5;
    pts.push(new THREE.Vector3(
      p.x + nx * half,
      p.y + ny * half,
      p.z + (camber || 0) * half + (zShift || 0)
    ));
  }
  return pts;
}

function buildKerk(THREE, options = {}) {
  const C = kerkPalette(options && options.palette);
  const root = new THREE.Group();
  root.name = 'Kerk';
  const parts = {};
  const colorCache = new Map();
  const jadeBodyMat = new THREE.MeshPhysicalMaterial({
    vertexColors: true, flatShading: true,
    transparent: true, opacity: 0.68, depthWrite: false,
    roughness: 0.34, metalness: 0.015,
    clearcoat: 0.55, clearcoatRoughness: 0.24,
    emissive: new THREE.Color(C.tealMid[0]), emissiveIntensity: 0.20,
    side: THREE.FrontSide
  });
  const jadeWingMat = new THREE.MeshPhysicalMaterial({
    vertexColors: true, flatShading: true,
    transparent: true, opacity: 0.71, depthWrite: false,
    roughness: 0.28, metalness: 0.015,
    clearcoat: 0.68, clearcoatRoughness: 0.20,
    emissive: new THREE.Color(C.tealMid[0]), emissiveIntensity: 0.11,
    side: THREE.DoubleSide
  });
  const beakMat = new THREE.MeshPhysicalMaterial({
    vertexColors: true, flatShading: true,
    roughness: 0.30, metalness: 0.22,
    clearcoat: 0.48, clearcoatRoughness: 0.18
  });
  const eyeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(C.eyeDark),
    roughness: 0.14, metalness: 0.20, clearcoat: 1.0, clearcoatRoughness: 0.06
  });
  const glintMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(C.eyeWhite), toneMapped: false });
  const glowTex = kerkGlowTexture(THREE);
  const rimBodyMat = kerkRimMaterial(THREE, C.tealBright[0], C.chest[0], 1.05, THREE.FrontSide);
  const rimWingMat = kerkRimMaterial(THREE, C.tealBright[0], C.chest[0], 0.88, THREE.DoubleSide);
  const rimBeakMat = kerkRimMaterial(THREE, C.gold[0], C.gold[1], 0.62, THREE.FrontSide);
  function addRim(mesh, material) {
    if (!mesh || !mesh.geometry) return;
    const rim = new THREE.Mesh(mesh.geometry, material);
    rim.name = (mesh.name || 'part') + '-rim';
    rim.scale.setScalar(1.0105);
    rim.renderOrder = 4;
    rim.frustumCulled = false;
    mesh.add(rim);
  }
  const pick = (arr, x, y, z) => arr[Math.min(arr.length - 1, Math.floor(hash(x * 1.27, y * 2.13, z * 3.31) * arr.length))];

  /* ---- body: a faceted, spindle-shaped fuselage ------------------------- */
  const bodyGroup = new THREE.Group();
  bodyGroup.name = 'body';
  root.add(bodyGroup);
  const bodyStations = [
    { x: -12.8, cy: 0.0, ry: 2.45, rz: 1.95 },
    { x: -10.4, cy: 0.08, ry: 3.70, rz: 2.90 },
    { x: -7.2, cy: 0.16, ry: 4.40, rz: 3.35 },
    { x: -2.8, cy: 0.13, ry: 4.15, rz: 3.10 },
    { x: 1.6, cy: 0.09, ry: 3.45, rz: 2.55 },
    { x: 5.8, cy: 0.05, ry: 2.55, rz: 1.90 },
    { x: 9.2, cy: 0.0, ry: 1.65, rz: 1.15 },
    { x: 12.0, cy: 0.0, ry: 0.95, rz: 0.65 }
  ];
  const bodyColor = (p) => {
    if (p.x < -5.7 && p.y < 1.55) {
      return p.y < -1.5 ? C.chest[1] : C.chest[0];
    }
    if (p.x > 10.2 && p.y < 2.8) {
      return p.y < -1.2 ? C.chest[1] : C.chest[0];
    }
    if (p.y > 2.8) return C.tealMid[0];
    if (p.y > -0.8) return C.tealMid[1];
    return C.tealDark[0];
  };
  const bodyBuilder = new KerkFaceBuilder(THREE, colorCache);
  kerkAddLoft(bodyBuilder, bodyStations, 6, bodyColor, true);
  const bodyMesh = bodyBuilder.build(jadeBodyMat);
  bodyMesh.name = 'bodyMesh';
  bodyGroup.add(bodyMesh);
  parts.body = bodyMesh;

  /* ---- head: rounded faceted skull with a crisp throat and cheek -------- */
  const headGroup = new THREE.Group();
  headGroup.name = 'head';
  headGroup.position.set(-9.8, 3.2, 0);
  root.add(headGroup);
  const headCenter = new THREE.Group();
  headCenter.name = 'headCenter';
  headCenter.position.set(-3.2, 0.2, 0);
  headGroup.add(headCenter);
  const headRx = 4.45, headRy = 3.55, headRz = 3.15;
  function headTaper(nx) {
    const nose = Math.max(0, -nx);
    const nape = Math.max(0, nx);
    return 1 - nose * 0.13 - nape * 0.08;
  }
  function headPoint(nx, ny, nz) {
    const t = headTaper(nx);
    return { x: nx * headRx, y: ny * headRy * t, z: nz * headRz * t };
  }
  const headColor = (p) => {
    if (p.y > 2.0) return C.tealBright[0];
    if (p.y > -0.55) return C.tealMid[0];
    return C.tealDark[0];
  };
  const ico = new THREE.IcosahedronGeometry(1, 0);
  const icoGeo = ico.index ? ico.toNonIndexed() : ico;
  const headBuilder = new KerkFaceBuilder(THREE, colorCache);
  const hp = icoGeo.attributes.position;
  for (let i = 0; i < hp.count; i += 3) {
    const a = headPoint(hp.getX(i), hp.getY(i), hp.getZ(i));
    const b = headPoint(hp.getX(i + 1), hp.getY(i + 1), hp.getZ(i + 1));
    const c = headPoint(hp.getX(i + 2), hp.getY(i + 2), hp.getZ(i + 2));
    headBuilder.tri(a, b, c, headColor(kerkCentroid(a, b, c)));
  }
  const headMesh = headBuilder.build(jadeBodyMat);
  headMesh.name = 'headMesh';
  headCenter.add(headMesh);
  parts.head = headMesh;

  // Clean, small color papers instead of a large face mask.
  const headPatchBuilder = new KerkFaceBuilder(THREE, colorCache);
  function headSurface(x, y, side) {
    const t = headTaper(x / headRx);
    const q = 1 - (x / headRx) * (x / headRx) - (y / (headRy * t)) * (y / (headRy * t));
    return { x: x, y: y, z: side * (Math.sqrt(Math.max(0.03, q)) * headRz * t + 0.07) };
  }
  function addHeadPatch(pts, color) {
    for (const side of [1, -1]) {
      headPatchBuilder.tri(headSurface(pts[0][0], pts[0][1], side),
        headSurface(pts[1][0], pts[1][1], side),
        headSurface(pts[2][0], pts[2][1], side), color);
    }
  }
  addHeadPatch([[-1.5, -0.3], [-0.45, -0.55], [-0.9, -1.15]], C.chest[0]);
  addHeadPatch([[1.0, -0.65], [2.2, -0.7], [1.5, -1.45]], C.cream[0]);
  addHeadPatch([[-2.8, -2.1], [-1.5, -1.95], [-2.0, -2.85]], C.cream[0]);
  const headPatches = headPatchBuilder.build(jadeWingMat);
  headPatches.name = 'headPatches';
  headCenter.add(headPatches);

  // Small bright eyes, not the oversized cartoon sockets.
  const eyeGeo = new THREE.SphereGeometry(0.68, 10, 7);
  const glintGeo = new THREE.SphereGeometry(0.24, 8, 6);
  for (const side of [1, -1]) {
    const eye = new THREE.Mesh(eyeGeo, eyeMat);
    eye.position.set(-2.6, 1.0, side * 2.18);
    eye.scale.set(0.92, 1, 0.55);
    headCenter.add(eye);
    const glint = new THREE.Mesh(glintGeo, glintMat);
    glint.position.set(-2.83, 1.23, side * 2.48);
    headCenter.add(glint);
  }

  // A short swept crown, like a wet kingfisher crest, kept as one thin paper blade.
  const crestBuilder = new KerkFaceBuilder(THREE, colorCache);
  kerkAddBlade(crestBuilder,
    [{ x: 0.5, y: 3.25, z: 0.04 }, { x: 1.75, y: 3.95, z: 0.0 }, { x: 3.25, y: 4.30, z: -0.06 }],
    [0.80, 0.48, 0.02],
    (p) => (p.y > 3.95 ? pick(C.tealBright, p.x, p.y, p.z) : pick(C.tealMid, p.x, p.y, p.z)));
  const crest = crestBuilder.build(jadeWingMat);
  crest.name = 'crest';
  headCenter.add(crest);

  /* ---- long dark dagger bill ------------------------------------------- */
  const beakGroup = new THREE.Group();
  beakGroup.name = 'beak';
  beakGroup.position.set(-7.8, 0.1, 0);
  headGroup.add(beakGroup);
  const beakStations = [
    { x: -14.4, cy: -0.70, ry: 0.035, rz: 0.035 },
    { x: -12.0, cy: -0.58, ry: 0.34, rz: 0.28 },
    { x: -8.8, cy: -0.42, ry: 0.78, rz: 0.64 },
    { x: -5.6, cy: -0.26, ry: 1.14, rz: 0.92 },
    { x: -2.6, cy: -0.12, ry: 1.44, rz: 1.17 },
    { x: 0.8, cy: 0.0, ry: 1.68, rz: 1.4 }
  ];
  const beakColor = (p) => {
    if (p.x > -1.9 && p.y > 0.36) return C.beakBase[0];
    if (p.y > 0.36) return C.beakBase[1];
    if (p.y > 0.05) return C.beakLight[0];
    return C.beak[0];
  };
  const beakBuilder = new KerkFaceBuilder(THREE, colorCache);
  kerkAddLoft(beakBuilder, beakStations, 4, beakColor, true);
  const beakMesh = beakBuilder.build(jadeBodyMat);
  beakMesh.material = beakMat;
  beakMesh.name = 'beakMesh';
  beakGroup.add(beakMesh);
  parts.beak = beakMesh;
  const beakTip = new THREE.Object3D();
  beakTip.position.set(-14.4, -0.7, 0);
  beakGroup.add(beakTip);

  /* ---- layered hummingbird-kingfisher wings ----------------------------- */
  /* The arm is a wide curved paper blade; two narrower primary papers extend
     it and fan open for the hover, then collapse into the knife fold. */
  const wingLayers = [
    {
      name: 'arm',
      spine: [
        { x: 0.0, y: 0.0, z: 0 },
        { x: 4.0, y: 3.2, z: 0 },
        { x: 8.8, y: 6.0, z: 0 },
        { x: 13.4, y: 7.8, z: 0 },
        { x: 17.2, y: 7.2, z: 0 }
      ],
      widths: [1.0, 3.6, 4.8, 3.4, 0.03],
      camber: 0.11,
      z: 0.0,
      fan: 0,
      tuck: 0,
      color: (p, meta) => (meta.side === 'left' ? C.tealMid[1] : C.tealMid[0])
    },
    {
      name: 'primary-a',
      spine: [
        { x: 2.8, y: 2.1, z: 0 },
        { x: 8.4, y: 6.6, z: 0 },
        { x: 14.6, y: 10.6, z: 0 },
        { x: 20.0, y: 11.8, z: 0 }
      ],
      widths: [0.7, 1.9, 1.2, 0.03],
      camber: 0.08,
      z: 0.13,
      fan: 0.075,
      tuck: 0.30,
      color: (p, meta) => (meta.side === 'left' ? C.tealBright[0] : C.tealMid[0])
    },
    {
      name: 'primary-b',
      spine: [
        { x: 3.2, y: 1.2, z: 0 },
        { x: 9.0, y: 5.2, z: 0 },
        { x: 14.8, y: 8.8, z: 0 },
        { x: 17.6, y: 10.0, z: 0 }
      ],
      widths: [0.6, 1.5, 0.8, 0.03],
      camber: 0.07,
      z: 0.25,
      fan: -0.055,
      tuck: 0.24,
      color: (p, meta) => (meta.side === 'left' ? C.tealMid[1] : C.wingDark[0])
    }
  ];
  const wingRoots = [];
  for (const side of [1, -1]) {
    const wg = new THREE.Group();
    wg.name = side > 0 ? 'wing-front' : 'wing-back';
    wg.position.set(side > 0 ? -3.2 : -3.6, side > 0 ? 3.05 : 3.45, side > 0 ? 3.55 : -3.4);
    wg.userData.side = side;
    for (const layer of wingLayers) {
      const wb = new KerkFaceBuilder(THREE, colorCache);
      kerkAddBlade(wb, layer.spine, layer.widths, layer.color, layer.camber);
      const wm = wb.build(jadeWingMat);
      wm.name = 'wing-' + layer.name;
      wm.position.z = -side * layer.z;
      wm.userData.fan = layer.fan;
      wm.userData.tuck = layer.tuck || 0;
      wg.add(wm);
    }
    root.add(wg);
    wingRoots.push(wg);
  }
  parts.wings = wingRoots.map((w) => w.children);

  /* ---- short pointed tail, with just a glint of gold -------------------- */
  const tailGroup = new THREE.Group();
  tailGroup.name = 'tail';
  tailGroup.position.set(11.0, 0.30, 0);
  root.add(tailGroup);
  const tailColorA = (p, meta) => {
    if (meta.t > 0.60) return C.tealBright[0];
    if (meta.t > 0.25) return C.tealMid[0];
    return C.chest[0];
  };
  const tailColorB = (p, meta) => {
    if (meta.t > 0.60) return C.tealBright[1];
    if (meta.t > 0.25) return C.tealDark[1];
    return C.chest[1];
  };
  const tailBuilderA = new KerkFaceBuilder(THREE, colorCache);
  kerkAddBlade(tailBuilderA,
    [{ x: -0.6, y: 0.00, z: 0.08 }, { x: 0.9, y: 0.20, z: 0.07 }, { x: 2.4, y: 0.34, z: 0.03 }, { x: 3.5, y: 0.34, z: 0 }],
    [0.58, 0.86, 0.58, 0.02], tailColorA, 0.07);
  const tailMeshA = tailBuilderA.build(jadeWingMat);
  tailMeshA.name = 'tailMeshA';
  tailGroup.add(tailMeshA);
  const tailBuilderB = new KerkFaceBuilder(THREE, colorCache);
  kerkAddBlade(tailBuilderB,
    [{ x: -0.6, y: -0.10, z: -0.1 }, { x: 0.8, y: -0.05, z: -0.08 }, { x: 2.1, y: 0.07, z: -0.03 }, { x: 3.0, y: 0.14, z: 0 }],
    [0.5, 0.72, 0.5, 0.02], tailColorB, 0.07);
  const tailMeshB = tailBuilderB.build(jadeWingMat);
  tailMeshB.name = 'tailMeshB';
  tailGroup.add(tailMeshB);
  parts.tail = tailMeshA;


  /* ---- jade rims, inner warm core and data-spirit seams ---------------- */
  addRim(bodyMesh, rimBodyMat);
  addRim(headMesh, rimBodyMat);
  addRim(headPatches, rimWingMat);
  addRim(crest, rimWingMat);
  for (const w of wingRoots) {
    for (const child of w.children) addRim(child, rimWingMat);
  }
  addRim(tailMeshA, rimWingMat);
  addRim(tailMeshB, rimWingMat);

  const energy = new THREE.Group();
  energy.name = 'energy';
  root.add(energy);

  const coreMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(C.chest[0]), toneMapped: false });
  const coreHotMat = new THREE.MeshBasicMaterial({ color: new THREE.Color('#FFF0A6'), toneMapped: false });
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 1), coreMat);
  core.name = 'warmCore';
  core.position.set(-6.7, -0.05, 0);
  core.scale.set(2.55, 1.62, 1.5);
  energy.add(core);
  const coreHot = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 0), coreHotMat);
  coreHot.position.set(-6.7, -0.05, 0);
  coreHot.scale.set(0.9, 0.6, 0.56);
  energy.add(coreHot);

  const headCore = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshBasicMaterial({ color: new THREE.Color(C.cream[0]), toneMapped: false }));
  headCore.name = 'headCore';
  headCore.position.set(-0.4, 0.0, 0);
  headCore.scale.set(0.95, 0.82, 0.68);
  headCenter.add(headCore);

  function addNode(x, y, z, color, s) {
    const node = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1, 0),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(color), transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })
    );
    node.position.set(x, y, z);
    node.scale.setScalar(s);
    energy.add(node);
    return node;
  }
  addNode(-6.7, 0.15, 0, C.gold[1], 0.42);
  addNode(-3.4, 3.25, 3.52, C.gold[0], 0.28);
  addNode(-3.7, 3.6, -3.38, C.tealBright[0], 0.26);
  addNode(11.2, 0.38, 0, C.gold[0], 0.24);
  addNode(-11.2, 1.7, -0.8, C.cream[0], 0.20);

  /* White throat papers get a restrained luminous ring + points. */
  const neckRing = new THREE.Mesh(
    new THREE.TorusGeometry(2.28, 0.052, 4, 30, Math.PI * 1.32),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(C.cream[0]), transparent: true, opacity: 0.56, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })
  );
  neckRing.name = 'throatRing';
  neckRing.position.set(-11.2, 1.42, 0);
  neckRing.rotation.set(0, Math.PI / 2, 0.28);
  energy.add(neckRing);
  const throatA = headSurface(1.15, -1.1, 1);
  const throatB = headSurface(-1.85, -2.35, 1);
  const throatPoints = [
    { x: throatA.x, y: throatA.y, z: throatA.z + 0.02, color: C.cream[0], s: 0.20 },
    { x: throatB.x, y: throatB.y, z: throatB.z + 0.02, color: C.cream[1], s: 0.15 }
  ];
  for (const p of throatPoints) {
    const tp = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1, 0),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(p.color), transparent: true, opacity: 0.75, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })
    );
    tp.position.set(p.x, p.y, p.z);
    tp.scale.setScalar(p.s);
    headCenter.add(tp);
  }

  /* A dark metal bill with a subtle herald-gold ridge and glowing tip. */
  const beakTipGlow = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1, 0),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(C.gold[1]), toneMapped: false })
  );
  beakTipGlow.name = 'billTipGlow';
  beakTipGlow.position.set(-14.4, -0.7, 0);
  beakTipGlow.scale.setScalar(0.22);
  beakGroup.add(beakTipGlow);

  const tailTipGlow = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1, 0),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(C.tealBright[0]), transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })
  );
  tailTipGlow.name = 'tailTipGlow';
  tailTipGlow.position.set(3.45, 0.34, 0);
  tailTipGlow.scale.setScalar(0.16);
  tailGroup.add(tailTipGlow);

  const coreLight = new THREE.PointLight(0xffc91f, 26, 42, 2);
  coreLight.name = 'warmCoreLight';
  coreLight.position.set(-6.7, 0.2, 0);
  energy.add(coreLight);

  const glows = [];
  function addGlow(x, y, z, color, size, opacity, parent) {
    if (!glowTex) return;
    const mat = new THREE.SpriteMaterial({
      map: glowTex, color: new THREE.Color(color), transparent: true, opacity: opacity,
      blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false, toneMapped: false
    });
    const spr = new THREE.Sprite(mat);
    spr.position.set(x, y, z);
    spr.scale.setScalar(size);
    spr.userData.baseOpacity = opacity;
    (parent || energy).add(spr);
    glows.push(spr);
  }
  addGlow(-6.7, -0.05, 0, C.chest[0], 6.8, 0.26, energy);
  addGlow(-14.4, -0.7, 0, C.gold[1], 2.6, 0.48, beakGroup);
  addGlow(-2.7, 1.15, 4.05, C.cream[0], 1.0, 0.26, headCenter);
  addGlow(11.25, 0.34, 0, C.gold[0], 2.2, 0.22, tailGroup);
  addGlow(-11.2, 1.5, 0, C.cream[0], 2.8, 0.20, energy);

  let coreBase = 24;
  function tick(time) {
    const breath = 0.5 + 0.5 * Math.sin(time * 1.65);
    coreLight.intensity = coreBase + breath * 10;
    for (const spr of glows) {
      spr.material.opacity = spr.userData.baseOpacity * (0.72 + 0.28 * breath);
    }
    coreHot.scale.set(0.86 + breath * 0.06, 0.67 + breath * 0.05, 0.56 + breath * 0.04);
  }

  function setWingOpen(v) {
    const t = Math.max(0, Math.min(1, v));
    for (const w of wingRoots) {
      const side = w.userData.side || 1;
      w.rotation.order = 'YXZ';
      w.rotation.set(0, -side * 0.04 * t, -0.60 + 1.16 * t);
      for (const child of w.children) {
        child.rotation.z = (child.userData.fan || 0) * t;
        var tuck = child.userData.tuck || 0;
        var scale = 1 - tuck * (1 - t);
        child.scale.setScalar(scale);
      }
    }
  }
  setWingOpen(0.16);

  function dispose() {
    root.traverse((obj) => {
      if (obj.geometry && obj.geometry.dispose) obj.geometry.dispose();
    });
    jadeBodyMat.dispose();
    jadeWingMat.dispose();
    beakMat.dispose();
    eyeMat.dispose();
    glintMat.dispose();
    rimBodyMat.dispose();
    rimWingMat.dispose();
    rimBeakMat.dispose();
    if (glowTex) glowTex.dispose();
  }

  return {
    root, bodyGroup, headGroup, headCenter, beakGroup, tailGroup, wingRoots,
    beakTip, parts,
    material: jadeBodyMat, materialGlow: glintMat,
    tick,
    setWingOpen,
    dispose
  };
}

/* --------------------------------------------------------------------------
   Scene wrapper used by the hero. The camera is a fixed orthographic camera
   sized to the stage (1 world unit = 1 CSS pixel). The bird's root group is
   placed in screen coordinates; a rig group supplies the small camera-style
   yaw/pitch, while the model root supplies the larger body yaw/pitch/roll.
   -------------------------------------------------------------------------- */
function createKerk3D(THREE, canvas, options = {}) {
  let width = Math.max(1, options.width || 1);
  let height = Math.max(1, options.height || 1);
  let dpr = Math.min(options.dpr || 1, 2);

  const renderer = new THREE.WebGLRenderer({
    canvas,
    alpha: true,
    antialias: false,
    preserveDrawingBuffer: options.preserveDrawingBuffer === true,
    premultipliedAlpha: true,
    powerPreference: 'high-performance'
  });
  renderer.setClearColor(0x000000, 0);
  renderer.setPixelRatio(dpr);
  renderer.setSize(width, height, false);
  if ('outputColorSpace' in renderer && THREE.SRGBColorSpace) renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-width / 2, width / 2, height / 2, -height / 2, 1, 4000);
  camera.position.set(0, 0, 1200);
  camera.lookAt(0, 0, 0);

  const hemi = new THREE.HemisphereLight(0xb8edf7, 0x041418, 1.30);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffead2, 1.92);
  key.position.set(-4, 6, 8);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x22d3ee, 1.22);
  rim.position.set(7, 2, -5);
  scene.add(rim);
  const coolFill = new THREE.DirectionalLight(0x63dff0, 0.42);
  coolFill.position.set(-7, -3, 6);
  scene.add(coolFill);
  const pondFill = new THREE.DirectionalLight(0xffb99d, 0.36);
  pondFill.position.set(5, -4, 7);
  scene.add(pondFill);

  const model = buildKerk(THREE, options);
  // Camera rig (small camera-style yaw/pitch) -> body root (large bird angles) -> parts.
  const worldRoot = new THREE.Group();
  worldRoot.name = 'KerkWorldRoot';
  const cameraRig = new THREE.Group();
  cameraRig.name = 'KerkCameraRig';
  worldRoot.add(cameraRig);
  cameraRig.add(model.root);
  scene.add(worldRoot);

  /* A restrained code-mote cloud. It follows the bird's position but not its
     body rotation; no orbit rings or dashed seams are drawn. */
  const halo = new THREE.Group();
  halo.name = 'KerkHalo';
  cameraRig.add(halo);
  const haloGlowTex = kerkGlowTexture(THREE);
  const particleCount = options.lowPower ? 8 : 20;
  const pPos = [];
  const pCol = [];
  let seed = 0x51f15e;
  function rand() {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  }
  for (let i = 0; i < particleCount; i += 1) {
    const a = rand() * Math.PI * 2;
    const r = 7 + rand() * 20;
    pPos.push(Math.cos(a) * r, (rand() - 0.5) * 13 + 1.5, Math.sin(a) * r * 0.38);
    const cool = rand() > 0.42;
    const c = new THREE.Color(cool ? 0x67e8f9 : 0xf5b942);
    pCol.push(c.r, c.g, c.b);
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.Float32BufferAttribute(pPos, 3));
  pGeo.setAttribute('color', new THREE.Float32BufferAttribute(pCol, 3));
  const pMat = new THREE.PointsMaterial({
    size: options.lowPower ? 1.8 : 2.5, map: haloGlowTex, transparent: true, opacity: 0.60,
    blending: THREE.AdditiveBlending, depthWrite: false, vertexColors: true, sizeAttenuation: true,
    alphaTest: 0.02
  });
  const motes = new THREE.Points(pGeo, pMat);
  motes.name = 'KerkMotes';
  motes.frustumCulled = false;
  halo.add(motes);

  // Bounds of the wings-open pose at unit scale; used by the hero to choose the
  // bird's scale and by the 2.5D fallback for comparable sizes.
  model.setWingOpen(1);
  model.root.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(model.root);
  const modelSize = bounds.getSize(new THREE.Vector3());
  const boundsMin = bounds.min.clone();
  const boundsMax = bounds.max.clone();
  const _temp = new THREE.Vector3();
  const _q = new THREE.Quaternion();

  let lastPose = null;

  function applyPose(pose) {
    const p = pose || {};
    const px = p.x || 0, py = p.y || 0;
    worldRoot.position.set(px - width / 2, height / 2 - py, p.z || 0);
    cameraRig.rotation.set(p.cameraPitch || 0, p.cameraYaw || 0, 0, 'YXZ');
    model.root.scale.setScalar(p.scale || 1);
    model.root.rotation.set(p.roll || 0, p.yaw || 0, p.pitch || 0, 'YXZ');
    model.headGroup.rotation.set(p.headRoll || 0, p.headYaw || 0, p.headPitch || 0, 'YXZ');
    model.beakGroup.rotation.set(p.beakRoll || 0, p.beakYaw || 0, p.beakPitch || 0, 'YXZ');
    model.tailGroup.rotation.set(p.tailRoll || 0, p.tailYaw || 0, p.tailPitch || 0, 'YXZ');
    model.setWingOpen(p.wingOpen == null ? 0.4 : p.wingOpen);
    worldRoot.visible = p.visible !== false;
    model.root.visible = p.visible !== false;
    halo.visible = p.visible !== false;
    halo.scale.setScalar(p.scale || 1);
  }

  function setPose(pose) {
    lastPose = Object.assign({}, pose);
    applyPose(lastPose);
  }

  function resize(w, h, nextDpr) {
    width = Math.max(1, Math.round(w));
    height = Math.max(1, Math.round(h));
    dpr = Math.min(nextDpr || dpr || 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(width, height, false);
    camera.left = -width / 2;
    camera.right = width / 2;
    camera.top = height / 2;
    camera.bottom = -height / 2;
    camera.updateProjectionMatrix();
  }

  function setDpr(nextDpr) {
    dpr = Math.min(nextDpr || 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(width, height, false);
  }

  function projectBeak(p) {
    applyPose(p);
    worldRoot.updateMatrixWorld(true);
    model.beakTip.getWorldPosition(_temp);
    return { x: _temp.x + width / 2, y: height / 2 - _temp.y, z: _temp.z };
  }

  function solveRootForBeak(pose, targetX, targetY) {
    const p = Object.assign({}, pose);
    p.x = typeof p.x === 'number' ? p.x : 0;
    p.y = typeof p.y === 'number' ? p.y : 0;
    for (let i = 0; i < 3; i++) {
      applyPose(p);
      worldRoot.updateMatrixWorld(true);
      model.beakTip.getWorldPosition(_temp);
      const sx = _temp.x + width / 2;
      const sy = height / 2 - _temp.y;
      p.x += targetX - sx;
      p.y += targetY - sy;
    }
    return { x: p.x, y: p.y };
  }

  function getBeakScreen(pose) {
    return projectBeak(pose || lastPose || {});
  }

  let lastTick = -1;
  function tickScene() {
    const time = performance.now() * 0.001;
    if (time === lastTick) return;
    lastTick = time;
    if (model.tick) model.tick(time);
    halo.rotation.y = Math.sin(time * 0.20) * 0.16;
    motes.rotation.y = time * 0.018;
  }

  function render() {
    tickScene();
    renderer.render(scene, camera);
  }

  function dispose() {
    renderer.dispose();
    if (haloGlowTex && haloGlowTex.dispose) haloGlowTex.dispose();
    scene.traverse(function (obj) {
      if (obj.geometry && obj.geometry !== undefined && obj.geometry.dispose) {
        if (obj.geometry.isBufferGeometry) obj.geometry.dispose();
      }
      if (obj.material) {
        if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose && m.dispose());
        else if (obj.material.dispose) obj.material.dispose();
      }
    });
  }

  return {
    THREE, renderer, scene, camera, worldRoot, cameraRig, model,
    modelSize, boundsMin, boundsMax,
    applyPose, setPose, resize, setDpr, solveRootForBeak, getBeakScreen, render, dispose,
    get pose() { return lastPose; },
    get width() { return width; },
    get height() { return height; },
    get dpr() { return dpr; }
  };
}


  global.KeryxKerk3D = {
    version: '1.6.0',
    create: createKerk3D,
    buildModel: buildKerk
  };
})(window);

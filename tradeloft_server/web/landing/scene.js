// The loft in 3D: a floor of chalk lines, a strip of wood, and the ducks that hold it. One number, the scroll in
// screens, moves everything. Nothing here is loaded from a file: every shape is made in code.
import * as T from "./vendor/three.js";

const { MathUtils: M } = T, clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), lerp = (a, b, k) => a + (b - a) * k;
const ease = (k) => k * k * (3 - 2 * k), step = (a, b, x) => ease(clamp((x - a) / (b - a)));
export const REST = 1.4;                                  // screens from one resting place to the next
const PH = window.matchMedia("(max-width: 760px)");

/** A natural cubic spline: the shape a real strip takes between its weights. */
function spline(xs, ys) {
  const n = xs.length, m = Array(n).fill(0), u = Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) {
    const s = (xs[i] - xs[i - 1]) / (xs[i + 1] - xs[i - 1]), p = s * m[i - 1] + 2; m[i] = (s - 1) / p;
    u[i] = (6 * ((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) - (ys[i] - ys[i - 1]) / (xs[i] - xs[i - 1])) / (xs[i + 1] - xs[i - 1]) - s * u[i - 1]) / p;
  }
  m[n - 1] = 0; for (let k = n - 2; k >= 0; k--) m[k] = m[k] * m[k + 1] + u[k];
  return (x) => {
    if (x <= xs[0]) return ys[0] + (x - xs[0]) * ((ys[1] - ys[0]) / (xs[1] - xs[0]) - (xs[1] - xs[0]) * m[1] / 6);
    if (x >= xs[n - 1]) return ys[n - 1] + (x - xs[n - 1]) * ((ys[n - 1] - ys[n - 2]) / (xs[n - 1] - xs[n - 2]) + (xs[n - 1] - xs[n - 2]) * m[n - 2] / 6);
    let i = 0; while (i < n - 2 && x > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], A = (xs[i + 1] - x) / h, B = (x - xs[i]) / h;
    return A * ys[i] + B * ys[i + 1] + ((A ** 3 - A) * m[i] + (B ** 3 - B) * m[i + 1]) * h * h / 6;
  };
}

// ---------------------------------------------------------------- the pieces

/** A strip of wood standing on its edge, rebuilt along any curve. */
function makeStrip(color) {
  const N = 150, prof = [], r = .028, w = .062, h = .2;
  for (const [cx, cy, a0] of [[w - r, h - r, 0], [-w + r, h - r, 90], [-w + r, r, 180], [w - r, r, 270]]) for (let k = 0; k <= 3; k++) { const a = M.degToRad(a0 + k * 30); prof.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]); }
  const P = prof.length, pos = new Float32Array((N + 1) * P * 3), idx = [];
  for (let i = 0; i < N; i++) for (let j = 0; j < P; j++) { const a = i * P + j, b = i * P + (j + 1) % P, c = a + P, d = b + P; idx.push(a, c, b, b, c, d); }
  const last = N * P; for (let j = 1; j < P - 1; j++) idx.push(0, j, j + 1, last, last + j + 1, last + j);
  const g = new T.BufferGeometry(); g.setAttribute("position", new T.BufferAttribute(pos, 3)); g.setIndex(idx);
  const mesh = new T.Mesh(g, new T.MeshStandardMaterial({ color, roughness: .55, side: 2 })); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false;
  mesh.bend = (f, x0, x1, y = () => 0) => {
    let k = 0;
    for (let i = 0; i <= N; i++) {
      const x = lerp(x0, x1, i / N), z = f(x), dz = (f(x + .02) - f(x - .02)) / .04, l = Math.hypot(1, dz), nx = -dz / l, nz = 1 / l, up = y(x, z);
      for (const [a, b] of prof) { pos[k++] = x + nx * a; pos[k++] = up + b; pos[k++] = z + nz * a; }
    }
    g.attributes.position.needsUpdate = true; g.computeVertexNormals();
  };
  return mesh;
}

/** A duck, about one unit long, looking along +x. */
function makeDuck() {
  const body = new T.SphereGeometry(1, 48, 32), p = body.attributes.position, v = new T.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i); const back = clamp(-v.x), up = clamp(v.y);
    v.y *= v.y < 0 ? .72 : .8; v.x *= 1.05; v.z *= .84 - .3 * back ** 2;
    v.y += back ** 2.4 * .62; v.x -= back ** 3 * .22; if (v.y < -.52) v.y = lerp(v.y, -.52, .86); v.x += up * clamp(v.x) * .05;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  body.computeVertexNormals();
  const yolk = new T.MeshPhysicalMaterial({ color: "#ffd23f", roughness: .34, clearcoat: .55, clearcoatRoughness: .32 }), bill = new T.MeshPhysicalMaterial({ color: "#ff8757", roughness: .4, clearcoat: .4 }), dark = new T.MeshPhysicalMaterial({ color: "#10292f", roughness: .15, clearcoat: 1 });
  const mesh = (g, m, x, y, z, s) => { const o = new T.Mesh(g, m); o.position.set(x, y, z); o.scale.set(...s); o.castShadow = true; return o; }, ball = new T.SphereGeometry(1, 32, 24);
  const duck = new T.Group(), rock = new T.Group(), head = new T.Group(); duck.add(rock);
  const b = mesh(body, yolk, 0, .28, 0, [.52, .52, .52]); b.receiveShadow = true; rock.add(b);
  for (const s of [1, -1]) { const w = mesh(ball, yolk, -.08, .36, .37 * s, [.29, .17, .085]); w.rotation.set(.16 * s, .1 * s, .24); rock.add(w); }
  head.position.set(.3, .66, 0); rock.add(head); head.add(mesh(ball, yolk, .04, .2, 0, [.3, .3, .285]));
  const top = mesh(ball, bill, .345, .165, 0, [.17, .05, .135]), low = mesh(ball, bill, .315, .115, 0, [.13, .034, .105]); top.rotation.z = -.08; low.rotation.z = .06; head.add(top, low);
  for (const s of [1, -1]) { head.add(mesh(ball, dark, .235, .275, .165 * s, [.042, .05, .036])); const g = mesh(ball, new T.MeshBasicMaterial({ color: "#fff" }), .262, .296, .178 * s, [.012, .012, .012]); g.castShadow = false; head.add(g); }
  Object.assign(duck, { rock, head, low, yolk, hop: 0, hopV: 0, squash: 0, quack: 0, yaw: 0 });
  return duck;
}

/** Words written on the floor in chalk. */
function chalk(text, size = .5) {
  const c = document.createElement("canvas"), g = c.getContext("2d"), px = 120; g.font = `560 ${px}px Anek`; const w = Math.ceil(g.measureText(text).width) + 30; c.width = w; c.height = px * 1.4;
  g.font = `560 ${px}px Anek`; g.fillStyle = "#f3ecdc"; g.textBaseline = "alphabetic"; g.fillText(text, 15, px * 1.02);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8;
  const m = new T.Mesh(new T.PlaneGeometry(size * w / c.height, size), new T.MeshBasicMaterial({ map: t, transparent: true, opacity: 0, depthWrite: false })); m.rotation.x = -Math.PI / 2; m.position.y = .012; m.renderOrder = 2; return m;
}

// ---------------------------------------------------------------- the scene

const HX = [-5, -3, -1, 1, 3, 5], X0 = -6.6, X1 = 6.6;
const HERO = [.9, .75, .25, -.35, -1.15, -2.2], VIEW = [.55, .5, .35, .1, -1.15, -1.75], AFTER = [.55, .5, .4, .62, 1.15, .1];
const WORDS = [["A day", ["Leans down", "No edge", "Leans up"]], ["A week", ["Leans down", "No edge", "Leans up"]], ["A month", ["Leans down", "No edge", "Leans up"]], ["A year", ["Leans down", "No edge", "Leans up"]], ["5 years", ["Hard to justify", "Fair, no bargain", "Worth holding"]], ["10 years", ["Hard to justify", "Fair, no bargain", "Worth holding"]]];

export async function start(canvas, { tag, onFirst }) {
  await document.fonts.load("560 40px Anek");
  const phone = () => PH.matches, R = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  R.toneMapping = T.NeutralToneMapping; R.toneMappingExposure = 1.04; R.shadowMap.enabled = true; R.shadowMap.type = T.PCFShadowMap;
  let ratio = Math.min(devicePixelRatio, phone() ? 1.75 : 2);
  const scene = new T.Scene(); scene.background = new T.Color("#14343b");
  const pm = new T.PMREMGenerator(R); scene.environment = pm.fromScene(new T.RoomEnvironment(), .05).texture; scene.environmentIntensity = .42;
  const cam = new T.PerspectiveCamera(30, 1, .1, 90), sun = new T.DirectionalLight("#fff1d6", 2.7); sun.position.set(-6, 11, 3.5); sun.castShadow = true;
  sun.shadow.mapSize.set(phone() ? 1024 : 2048, phone() ? 1024 : 2048); Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 9, bottom: -9, near: 1, far: 30 }); sun.shadow.radius = 5; sun.shadow.bias = -.0004; sun.shadow.normalBias = .03;
  scene.add(sun, new T.HemisphereLight("#bfe3e6", "#14343b", .8));

  // the floor: chalk lines drawn in the shader, and rings of water when the story needs them
  const U = { uT: { value: 0 }, uAmp: { value: 0 }, uC: { value: new T.Vector2(-4.6, 1) }, uFade: { value: new T.Vector3(20 / 255, 52 / 255, 59 / 255) } };
  const WAVE = "float wv(vec2 q){float r=distance(q,uC);return uAmp*sin(2.1*r-2.3*uT)*exp(-.13*r)*smoothstep(0.,.9,r+.35);}";
  const wave = (x, z) => { const r = Math.hypot(x - U.uC.value.x, z - U.uC.value.y); return U.uAmp.value * Math.sin(2.1 * r - 2.3 * U.uT.value) * Math.exp(-.13 * r) * ease(clamp((r + .35) / .9)); };
  const mat = new T.MeshStandardMaterial({ color: "#1b454e", roughness: .82 });
  mat.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, U);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>\nuniform float uT,uAmp;uniform vec2 uC;varying vec3 vW;${WAVE}`)
      .replace("#include <beginnormal_vertex>", "vec3 objectNormal=vec3(0.,0.,1.);vec2 q0=(modelMatrix*vec4(position,1.)).xz;float e0=.05;float dx=(wv(q0+vec2(e0,0.))-wv(q0-vec2(e0,0.)))/(2.*e0),dz=(wv(q0+vec2(0.,e0))-wv(q0-vec2(0.,e0)))/(2.*e0);objectNormal=normalize(vec3(-dx,dz,1.));")
      .replace("#include <begin_vertex>", "vec3 transformed=position;transformed.z+=wv(q0);vW=(modelMatrix*vec4(transformed,1.)).xyz;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vW;uniform vec3 uFade;uniform float uAmp;float ln(float c,float w){float d=abs(fract(c-.5)-.5),f=fwidth(c);return 1.-smoothstep(w,w+f*1.4,d);}")
      .replace("#include <color_fragment>", "#include <color_fragment>\nfloat g1=max(ln(vW.x,.006),ln(vW.z,.006)),g2=max(ln(vW.x/5.,.0022),ln(vW.z/5.,.0022));diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.42,.66,.69),g1*.17+g2*.26);")
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,.2,clamp(uAmp*7.,0.,1.));")
      .replace("#include <colorspace_fragment>", "#include <colorspace_fragment>\nfloat far=smoothstep(8.,20.,length(vW.xz*vec2(.86,1.)));gl_FragColor.rgb=mix(gl_FragColor.rgb,uFade,far);");
  };
  const floor = new T.Mesh(new T.PlaneGeometry(64, 48, phone() ? 170 : 300, phone() ? 130 : 220), mat); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

  const strip = makeStrip("#f3ecdc"), more = [makeStrip("#6db0ff"), makeStrip("#ff9a5c")]; scene.add(strip, ...more);
  const ducks = HX.map((x, i) => { const d = makeDuck(); d.i = i; d.traverse((o) => { o.userData.duck = d; }); scene.add(d); return d; });
  const names = WORDS.map(([w], i) => { const m = chalk(w); m.position.set(HX[i], .012, phone() ? 2.35 : 2.55); if (phone()) m.scale.setScalar(1.35); scene.add(m); return m; });
  const rows = ["First company", "Second company", "Third company"].map((w) => { const m = chalk(w, .46); scene.add(m); return m; });

  // ------------------------------------------------ state
  const z = [...HERO], vz = HX.map(() => 0), own = HX.map(() => 0); let s = 0, goal = 0, px = 0, py = 0, mx = 0, my = 0, held = null, over = null, W = 1, H = 1, last = 0, slow = 0, seen = true, dirty = 3, lifted = 0, liftV = 0;
  const ray = new T.Raycaster(), ndc = new T.Vector2(9, 9), ground = new T.Plane(new T.Vector3(0, 1, 0), -.2), hit = new T.Vector3();
  const size = () => { W = canvas.clientWidth; H = canvas.clientHeight; R.setPixelRatio(ratio); R.setSize(W, H, false); cam.aspect = W / H; dirty = 3; };
  new ResizeObserver(size).observe(canvas); size();

  // where the camera stands at each rest: look-at, turn, height, how much must fit, and how far to push the picture aside
  const CAMS = [
    { at: [0, .1, -.6], az: 0, el: 25, w: 14.8, sx: 0, sy: .235, pw: 9.6, psy: .19, pat: [1.1, .1, -.6] },
    { at: [.2, .1, .4], az: -36, el: 25, w: 15.4, sx: .1, sy: .15, pw: 10.6, psy: .17 },
    { at: [2.6, .8, -.3], az: -20, el: 17, w: 9.4, sx: .19, sy: .1, pw: 5.6, psy: .17 },
    { at: [0, .1, -.4], az: 26, el: 33, w: 16.5, sx: -.1, sy: .13, pw: 11.6, psy: .11 },
    { at: [0, .1, .2], az: -18, el: 23, w: 14.6, sx: .08, sy: .19, pw: 9.8, psy: .2, pat: [-1.2, .1, .2] },
    { at: [0, .35, 0], az: 32, el: 14, w: 13, sx: -.1, sy: .17, pw: 8.6, psy: .1 }];
  const pose = (k) => { const c = CAMS[k], p = phone(); const low = !p && H < 560; return [...(p && c.pat ? c.pat : c.at), c.az, c.el, p ? c.pw : c.w * (low ? 1.28 : 1), p ? 0 : c.sx + (low ? Math.sign(c.sx) * .1 : 0), p ? c.psy : c.sy + (low ? .07 : 0)]; };

  function frame(t) {
    requestAnimationFrame(frame); if (!seen || document.hidden) { last = t; return; }
    const raw = (t - last) / 1000 || .016, dt = Math.min(.033, raw); last = t;
    if (raw > .024 && raw < .2) { if (++slow > 50 && ratio > 1) { ratio = Math.max(1, ratio - .25); slow = 0; size(); } } else slow = Math.max(0, slow - 1);
    s += (goal - s) * (1 - Math.exp(-9 * dt)); mx += (px - mx) * (1 - Math.exp(-5 * dt)); my += (py - my) * (1 - Math.exp(-5 * dt));
    const u = clamp(s / REST, 0, 5), k = Math.min(4, Math.floor(u)), f = step(.22, .8, u - k), T0 = t / 1000, on = (i) => 1 - clamp(Math.abs(u - i) * 1.5 - .2), at = (i) => step(i - .78, i - .22, u);
    const A = pose(k), B = pose(k + 1), c = A.map((v, i) => lerp(v, B[i], f)), az = M.degToRad(c[3] + mx * 3.2), el = M.degToRad(c[4] - my * 1.6), tan = Math.tan(M.degToRad(15)), dist = c[5] / 2 / tan / Math.min(cam.aspect, 2.05);
    cam.position.set(c[0] + Math.sin(az) * Math.cos(el) * dist, c[1] + Math.sin(el) * dist, c[2] + Math.cos(az) * Math.cos(el) * dist); cam.lookAt(c[0], c[1], c[2]); cam.setViewOffset(W, H, -c[6] * W, -c[7] * H, W, H); cam.updateMatrixWorld();

    // stage weights: 1 horizons, 2 a duck lifts, 3 three strips, 4 water, 5 the row
    const h1 = at(1) * (1 - at(3)), h2 = at(2) * (1 - at(3)), h3 = at(3) * (1 - at(4)), h4 = at(4) * (1 - at(5)), h5 = at(5);
    U.uT.value = T0; U.uAmp.value = .17 * h4;
    lifted += liftV * dt; liftV += ((at(2) > .5 && at(3) < .3 ? 1 : 0) - lifted) * 60 * dt - liftV * 9 * dt;
    for (let i = 0; i < 6; i++) {
      let g = lerp(HERO[i], VIEW[i], at(1)); g = lerp(g, i === 4 ? VIEW[4] : AFTER[i], h2 * clamp(lifted)); if (i === 4) g = lerp(g, .75, h2 * clamp(lifted));
      g = lerp(g, [2.3, 2.15, 1.85, 1.75, 1.95, 1.7][i], h3 + h4); own[i] *= held?.i === i ? 1 : 1 - (1 - Math.max(on(0), on(1))) * dt * 5; g += own[i];
      if (ducks[i].still) g = z[i]; vz[i] += ((g - z[i]) * 120 - vz[i] * 13) * dt; z[i] += vz[i] * dt;
    }
    const line = spline(HX, z), out = h5 * 16, wy = (x, q) => wave(x, q); strip.bend((x) => line(x) + Math.sin(x * .6) * 0, X0 - out, X1 - out, wy); strip.visible = out < 15.6;
    const L2 = [(x) => -.35 - .5 * Math.sin((x + 2) * .42), (x) => -2.5 + .32 * Math.cos(x * .5) - .012 * x * x], slide = [step(2.3, 2.75, u), step(2.42, 2.88, u)];
    more.forEach((m, i) => { const o = (1 - slide[i]) * 18 - (h5 + step(3.25, 3.7, u) * (1 - h5)) * 19 * (i ? -1 : 1); m.visible = Math.abs(o) < 17.9; if (m.visible) m.bend((x) => L2[i](x - o), X0 + o, X1 + o, wy); });

    // the ducks
    for (const d of ducks) {
      const i = d.i, x = HX[i], sl = (line(x + .05) - line(x - .05)) / .1, turn = -Math.atan(sl); let X = x - Math.sin(turn) * .74, Zz = z[i] - Math.cos(turn) * .74, Y = 0, yaw = Math.PI / 2 - turn;
      if (i === 4) { Y += lifted * 1.5 * h2; yaw += Math.sin(T0 * 1.6) * .25 * h2; Zz -= .25 * h2 * lifted; }
      // three strips: two ducks each
      if (h3 > 0) { const r = [0, 0, 1, 1, 2, 2][i], fx = [-3.7, 1.3, -2.5, .7, -4, 1.7][i], fz = r ? L2[r - 1](fx) : line(fx); X = lerp(X, fx, h3); Zz = lerp(Zz, fz - .74, h3); yaw = lerp(yaw, Math.PI / 2 - .25, h3); }
      if (h4 > 0) { const q = [[-4.6, 1], [-1.9, -.7], [.3, 1.9], [2, -1.7], [3.9, .9], [5.6, -.9]][i]; X = lerp(X, q[0], h4); Zz = lerp(Zz, q[1], h4); yaw = lerp(yaw, Math.PI / 2 + [-.5, .3, -.7, .5, -.2, .6][i], h4); }
      if (h5 > 0) { X = lerp(X, -3.85 + i * 1.55, h5); Zz = lerp(Zz, .15 * Math.sin(i * 1.7), h5); yaw = lerp(yaw, 0, h5); }
      const wv0 = wave(X, Zz), stepK = Math.sin(T0 * 7 - i * .9) * h5;
      d.hopV += (-d.hop * 170 - d.hopV * 11) * dt; d.hop += d.hopV * dt; d.quack = Math.max(0, d.quack - dt * 3.2); const hov = over === d ? 1 : 0; d.lift = lerp(d.lift || 0, hov * .12 + (held === d ? .16 : 0), 1 - Math.exp(-14 * dt));
      d.position.set(X, Y + wv0 * 1.02 + Math.abs(stepK) * .09 + Math.max(0, d.hop) + d.lift, Zz); d.rotation.y = -yaw; d.yaw = yaw;
      const wx = (wave(X + .3, Zz) - wave(X - .3, Zz)) / .6, wz = (wave(X, Zz + .3) - wave(X, Zz - .3)) / .6, ca = Math.cos(-yaw), sa = Math.sin(-yaw);
      d.rock.rotation.set((wz * ca + wx * sa) * .9 + stepK * .16, 0, (wx * ca - wz * sa) * .9 + (i === 4 ? Math.sin(T0 * 2.1) * .12 * h2 : 0)); const q = 1 - Math.min(.16, Math.max(-.1, -d.hop) * .8); d.rock.scale.set(1 / Math.sqrt(q), q, 1 / Math.sqrt(q));
      // eyes on the pointer
      const face = clamp(1 - h5 * .7), lookY = clamp((mx * 7 - X) * .09, -.6, .6) * face, blink = 0; d.head.rotation.set(0, lerp(d.head.rotation.y, lookY + (i === 0 ? 0 : 0), 1 - Math.exp(-6 * dt)), -my * .16 * face + Math.sin(T0 * .9 + i) * .02 + blink); d.low.rotation.z = .06 - Math.sin(Math.min(1, d.quack) * Math.PI) * .5;
      d.scale.setScalar(phone() ? 1.12 : 1);
    }
    names.forEach((m, i) => { m.material.opacity = .92 * step(.35 + i * .06, .62 + i * .06, u) * (1 - at(3)) * (i === 4 || at(2) < .5 ? 1 : 1 - .65 * h2); m.visible = m.material.opacity > .01; });
    rows.forEach((m, i) => { const r = [line(4.5), L2[0](4.5), L2[1](4.5)][i]; m.position.set(4.5, .012, r + .6); m.material.opacity = .9 * step(2.72, 2.95, u) * (1 - step(3.12, 3.35, u)); m.visible = m.material.opacity > .01; });

    // the label that follows the duck in your hand, or the lifted one
    const td = held || (h2 > .6 && lifted > .5 ? ducks[4] : null); if (td) { hit.copy(td.position); hit.y += 1.35; hit.project(cam); const w = WORDS[td.i], v = VAL(td.i); tag.show(Math.round((hit.x + 1) / 2 * W), Math.max(H < 560 ? 104 : 132, Math.round((1 - hit.y) / 2 * H)), held ? w[0] : "Sales grow over 15% a year", held ? w[1][v] : "No longer true", held ? v : 0); } else tag.hide();
    R.render(scene, cam); if (dirty && !--dirty) onFirst?.();
  }
  const VAL = (i) => { const v = .4 - z[i]; return i < 4 ? v > .95 ? 2 : v < -.9 ? 0 : 1 : v > 1.1 ? 2 : v < -.1 ? 0 : 1; };

  // ------------------------------------------------ hands
  const aim = (e) => { const r = canvas.getBoundingClientRect(); ndc.set((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2); ray.setFromCamera(ndc, cam); };
  const which = () => ray.intersectObjects(ducks, true)[0]?.object.userData.duck || null, quack = (d) => { d.hopV = 3.4; d.quack = 1; };
  addEventListener("pointermove", (e) => { px = e.clientX / innerWidth * 2 - 1; py = e.clientY / innerHeight * 2 - 1; if (held) { aim(e); if (ray.ray.intersectPlane(ground, hit)) { const n = clamp(hit.z + .74 - held.grab, -3, 2.6); own[held.i] += n - z[held.i] - 0; z[held.i] = lerp(z[held.i], n, .6); } return; } if (e.pointerType === "mouse" && e.target === canvas) { aim(e); const d = goal < REST * 1.5 ? which() : null; if (d !== over) { over = d; canvas.style.cursor = d ? "grab" : ""; } } else if (over) { over = null; canvas.style.cursor = ""; } }, { passive: true });
  canvas.addEventListener("pointerdown", (e) => { aim(e); const d = which(); if (!d) return; quack(d); if (goal >= REST * 1.5) return; if (e.pointerType === "mouse") { held = d; ray.ray.intersectPlane(ground, hit); d.grab = hit.z + .74 - z[d.i]; canvas.setPointerCapture(e.pointerId); canvas.style.cursor = "grabbing"; e.preventDefault(); } else { own[d.i] += z[d.i] > -.6 ? -1.2 : 1.6; } });
  const drop = () => { if (held) { quack(held); held = null; canvas.style.cursor = ""; } }; canvas.addEventListener("pointerup", drop); canvas.addEventListener("pointercancel", drop);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(canvas);
  requestAnimationFrame(frame);
  return { scroll(v) { goal = v; }, jump(v) { goal = s = v; dirty = 3; }, quackAll() { ducks.forEach((d, i) => setTimeout(() => quack(d), i * 90)); } };
}

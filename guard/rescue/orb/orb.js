/* Rouh itself on the evolving screen (guard/rescue/page.py, `evolving`): the 3D orb of Rouh's own page,
 * its tentacles moving as they like, and one new yellow one growing.
 *
 * Part of the protected core (guard/README.md, "The evolving screen"). The model is the one Rouh's page draws
 * (rouh/static/app/orb3d.js): the branching rules and the look are read from the same file, orb-branching.json,
 * and the glass, the tubes, the studio light and the white core are made the same way here. What is not Rouh's
 * live work is made up: this Rouh is away, so there is no work to draw. It asks nothing of Rouh's own code, so
 * nothing an update did to that can break it, and the page is whole without it.
 *
 * Added here: every tentacle sways, more towards its tip, in the vertex shader, and what grows from it goes
 * with it; and the new one's length is how long Rouh has been away. It never reaches its end by itself, because
 * nobody knows when Rouh is ready; `finish` is told.
 */

/* ------------------------------------------------ the shape, with no 3D in it (the still picture uses it too) */

const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => mul(a, 1 / (Math.sqrt(dot(a, a)) || 1));

// The seeded numbers of app/orb3d.js, so one name always grows one shape.
function seeded(id) {
  let h = 2166136261;
  for (const c of String(id)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); }
  let a = (h >>> 0) || 1;
  const next = () => {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
  return { next, R: (lo, hi) => lo + (hi - lo) * next() };
}

// One centre line, by the orb's own rule (`branchPath` there).
function line(rules, rng, origin, d, length, radius) {
  const P = rules.path, R = rng.R;
  const side = norm(cross(d, Math.abs(d[2]) < 0.9 ? [0, 0, 1] : [0, 1, 0])), up = norm(cross(d, side));
  const phase = R(0, Math.PI * 2), phase2 = R(0, Math.PI * 2);
  const bend = add(mul(side, R(-P.bendSide, P.bendSide)), up, R(-P.bendUp, P.bendUp));
  const pts = [origin];
  for (let i = 1; i <= P.samples; i++) {
    const t = i / P.samples, k = length * P.wander * t;
    let p = add(add(origin, d, length * t), bend, length * t * t);
    p = add(p, side, (Math.sin(t * P.wanderFreqSide + phase) - Math.sin(phase)) * k);
    pts.push(add(p, up, (Math.sin(t * P.wanderFreqUp + phase2) - Math.sin(phase2)) * k));
  }
  return { pts, side, up, phase, length, radius: Math.max(radius, P.minRadius) };
}

const at = (pts, u) => {
  const x = u * (pts.length - 1), i = Math.min(pts.length - 2, Math.floor(x));
  return add(mul(pts[i], 1 - (x - i)), pts[i + 1], x - i);
};
const along = (pts, u) => norm(add(at(pts, Math.min(1, u + 0.06)), at(pts, Math.max(0, u - 0.06)), -1));

/** Every tube of this Rouh: seven tentacles with their twigs, and the new one, last, with its own. */
export function tree(rules) {
  const A = rules.agent, P = rules.path, Pr = rules.process, tubes = [], dirs = [], fresh = norm([0.5, 0.8, 0.34]), curl = norm([0.85, -0.53, 0]);
  dirs.push(fresh);
  const grow = (id, dir, length, twigs, kinds, isNew) => {
    const rng = seeded(id), r = rng.R;
    const job = { ...line(rules, rng, [0, 0, 0], dir, length, A.radius * (isNew ? 1.15 : 1)), kind: isNew ? 'new' : 'agent', depth: 1, parent: -1, fork: 0, amp: length * r(0.17, 0.24) };
    // The new one curls twice on its way out, so it is told from the others while it is still short.
    if (isNew) job.pts = job.pts.map((p, i) => { const t = i / P.samples; return add(p, curl, 0.21 * Math.sin(t * 5.2) * Math.pow(t, 0.7)); });
    const mine = tubes.push(job) - 1;
    for (let i = 0; i < twigs; i++) {
      const fork = 0.34 + 0.56 * (i + r(0.2, 0.8)) / twigs, tan = along(job.pts, fork);
      const side = norm([-tan[1], tan[0], r(-0.4, 0.4)]), angle = (i % 2 ? 1 : -1) * (Pr.minAngle + r(0, Pr.spread));
      const len = length * r(Pr.length[0], Pr.length[1]) * (isNew ? 0.9 : 1.2);
      tubes.push({ ...line(rules, rng, at(job.pts, fork), norm(add(mul(tan, Math.cos(angle)), side, Math.sin(angle))), len, Pr.radius * (isNew ? 0.9 : 0.8)),
        kind: isNew ? 'new' : kinds[i % kinds.length], depth: 2, parent: mine, fork, amp: len * 0.2 });
    }
  };
  const kinds = [['read', 'shell'], ['api', 'read'], ['shell', 'agent'], ['agent', 'api'], ['read', 'agent'], ['api', 'shell'], ['agent', 'read']];
  for (let n = 0; n < 7; n++) {
    // As far from the others as eight tries find, as the orb places a new job.
    const rng = seeded('place ' + n);
    let best = null, most = -1;
    for (let c = 0; c < 24; c++) {
      const z = rng.R(-1, 1), a = rng.R(0, Math.PI * 2), s = Math.sqrt(1 - z * z);
      const d = norm([Math.cos(a) * s, Math.sin(a) * s, z * A.zSquash]);
      const far = Math.min(...dirs.map((t) => Math.hypot(d[0] - t[0], d[1] - t[1], (d[2] - t[2]) * 0.6)));
      if (far > most) { most = far; best = d; }
    }
    dirs.push(best);
    grow('tentacle ' + n, best, seeded('length ' + n).R(A.length[0], A.length[1]), 2 + n % 3, kinds[n], false);
  }
  grow('the new one', fresh, 0.86, 3, [], true);
  return tubes;
}

/* -------------------------------------------------------------------------------------------- in 3D */

const SEGMENTS = 40, SIDES = 10, YELLOW = '#ffdc48';

function geometry(T, rules, tube) {
  const P = rules.path, curve = new T.CatmullRomCurve3(tube.pts.map((p) => new T.Vector3(...p)), false, 'centripetal');
  const frames = curve.computeFrenetFrames(SEGMENTS, false), n = (SEGMENTS + 1) * SIDES + 1;
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), arc = new Float32Array(n), rad = new Float32Array(n);
  const p = new T.Vector3(), dir = new T.Vector3(), index = [];
  let k = 0;
  for (let i = 0; i <= SEGMENTS; i++) {
    const u = i / SEGMENTS;
    curve.getPointAt(u, p);
    for (let j = 0; j < SIDES; j++, k++) {
      const a = j / SIDES * Math.PI * 2;
      dir.copy(frames.normals[i]).multiplyScalar(Math.cos(a)).addScaledVector(frames.binormals[i], Math.sin(a)).normalize();
      p.toArray(pos, k * 3); dir.toArray(nor, k * 3);
      arc[k] = u; rad[k] = tube.radius * (1 + P.wobble * Math.sin(u * P.wobbleFreq + tube.phase));
    }
  }
  p.toArray(pos, k * 3); frames.tangents[SEGMENTS].toArray(nor, k * 3); arc[k] = 1;
  for (let i = 0; i < SEGMENTS; i++) for (let j = 0; j < SIDES; j++) {
    const a0 = i * SIDES + j, a1 = i * SIDES + (j + 1) % SIDES;
    index.push(a0, a0 + SIDES, a1, a1, a0 + SIDES, a1 + SIDES);
  }
  for (let j = 0; j < SIDES; j++) index.push(SEGMENTS * SIDES + j, k, SEGMENTS * SIDES + (j + 1) % SIDES);
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.BufferAttribute(pos, 3));
  g.setAttribute('normal', new T.BufferAttribute(nor, 3));
  g.setAttribute('orbArc', new T.BufferAttribute(arc, 1));
  g.setAttribute('orbR', new T.BufferAttribute(rad, 1));
  g.setIndex(index);
  return g;
}

// Where a point of a tube is now: at rest, moved by its own sway and by that of the tentacle it grows from.
const moving = (rules, wide) => `
  float orbU = clamp(orbArc / max(uLen, 0.0001), 0.0, 1.0);
  float orbTaper = pow(1.0 - orbU, ${rules.path.taperPower.toFixed(3)}) * ${rules.path.taperScale.toFixed(3)} + ${rules.path.taperFloor.toFixed(3)};
  vec3 transformed = position + normal * orbR * orbTaper * uThick * ${wide.toFixed(2)}
    + orbSway(uSide, uUp, uPhase, uAmp, orbArc) + orbSway(uPSide, uPUp, uPPhase, uPAmp, uFork);
  vOrbArc = orbArc;`;
const HEAD = `
attribute float orbArc; attribute float orbR;
uniform float uTime, uLen, uThick, uPhase, uAmp, uPPhase, uPAmp, uFork;
uniform vec3 uSide, uUp, uPSide, uPUp;
varying float vOrbArc;
vec3 orbSway(vec3 side, vec3 up, float phase, float amp, float a) {
  float w = amp * pow(a, 1.5);
  return side * w * (sin(uTime * 0.83 - a * 2.9 + phase) + 0.35 * sin(uTime * 1.7 - a * 5.0 + phase * 2.3))
       + up * w * (cos(uTime * 0.61 - a * 2.3 + phase * 1.7) + 0.3 * sin(uTime * 1.31 - a * 4.1 + phase));
}`;

function glass(T, rules, colour, kind, u) {
  const G = rules.glass, D = rules.defaults, m = new T.MeshPhysicalMaterial();
  m.color.copy(colour); m.emissive.copy(colour);
  m.emissiveIntensity = kind === 'core' ? D.coreGlow : G.emission * (kind === 'new' ? 3 : 1);
  m.opacity = kind === 'core' ? 1 : G.alpha;
  m.transparent = true; m.premultipliedAlpha = true; m.depthWrite = kind === 'core';
  m.roughness = kind === 'core' ? 0.2 : G.roughness;
  m.clearcoat = 1; m.clearcoatRoughness = G.clearcoatRoughness;
  m.specularIntensity = m.envMapIntensity = D.reflections;
  m.onBeforeCompile = (s) => {
    if (u) {
      Object.assign(s.uniforms, u);
      s.vertexShader = HEAD + '\n' + s.vertexShader.replace('#include <begin_vertex>', moving(rules, 1));
      const rim = G.rim;
      s.fragmentShader = 'uniform float uReveal; varying float vOrbArc;\n' + s.fragmentShader
        .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\n if (vOrbArc > uReveal) discard;')
        .replace('#include <opaque_fragment>', `
          float edge = pow(1.0 - abs(dot(normalize(normal), normalize(vViewPosition))), ${rim.power.toFixed(3)});
          vec3 tint = mix(diffuseColor.rgb, vec3(max(max(diffuseColor.r, diffuseColor.g), diffuseColor.b)), 0.10);
          outgoingLight += tint * pow(edge, ${rim.narrowPower.toFixed(3)}) * ${rim.highlight.toFixed(3)};
          diffuseColor.a = opacity * mix(${rim.centerAlpha.toFixed(3)}, ${rim.rimAlpha.toFixed(3)}, edge) / ${G.alpha.toFixed(3)}${kind === 'new' ? ' * 1.1 + 0.42' : ''};
          #include <opaque_fragment>`);
    }
    s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', `
      outgoingLight /= 1.0 + max(max(outgoingLight.r, outgoingLight.g), outgoingLight.b);
      outgoingLight = sRGBTransferOETF(vec4(outgoingLight, 1.0)).rgb;
      #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'evolving-' + kind + (u ? '-tube' : '');
  return m;
}

// The soft light round a tube, which the orb makes with a bloom over the whole picture: here a wider, fainter
// tube round it, so a phone does not draw the scene twice.
function halo(T, rules, colour, u, strength) {
  return new T.ShaderMaterial({
    uniforms: { ...u, uColour: { value: colour }, uStrength: { value: strength } }, transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    vertexShader: `${HEAD} varying vec3 vN; varying vec3 vP; void main() { ${moving(rules, 4.6)}
      vec4 mv = modelViewMatrix * vec4(transformed, 1.0); vP = -mv.xyz; vN = normalMatrix * normal; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColour; uniform float uStrength, uReveal; varying float vOrbArc; varying vec3 vN; varying vec3 vP;
      void main() { if (vOrbArc > uReveal) discard;
        gl_FragColor = vec4(uColour * uStrength * pow(abs(dot(normalize(vN), normalize(vP))), 3.4), 1.0); }`,
  });
}

/** Draws on `canvas`, with the core in the middle of `stage`, and says so with `drawn` after the first picture.
 *  `grown()` answers how long the new tentacle is, 0 to 1; `still` is a device that asks for less movement.
 *  @returns {{stop: function(): void}} */
export function start(T, rules, { canvas, stage, grown, still, drawn, lost }) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.toneMapping = T.NoToneMapping;
  renderer.outputColorSpace = T.LinearSRGBColorSpace;
  renderer.setClearColor(0, 0);
  const scene = new T.Scene(), group = new T.Group(), camera = new T.PerspectiveCamera(38, 1, 0.01, 50);
  scene.add(group);
  const studio = new T.Scene();
  studio.background = new T.Color(0.035, 0.035, 0.035);
  for (const [where, [w, h], light] of [[[2, 3, 4], [2.2, 4], 8], [[-3, 1, -2], [1.2, 3], 5], [[0, 4, 0], [3, 1], 2]]) {
    const card = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(light, light, light), side: T.DoubleSide }));
    card.position.set(...where); card.lookAt(0, 0, 0); studio.add(card);
  }
  const pmrem = new T.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(studio, 0.04).texture;
  pmrem.dispose();
  const key = new T.DirectionalLight(0xffffff, rules.defaults.light), rim = new T.DirectionalLight(0xffffff, 1.5);
  key.position.set(2, 3, 4); rim.position.set(-3, 1, -2);
  scene.add(key, rim, new T.AmbientLight(0xffffff, 0.2));

  const V = (a) => ({ value: new T.Vector3(...a) }), time = { value: 0 }, tubes = tree(rules);
  const parts = tubes.map((tube) => {
    const p = tubes[tube.parent], isNew = tube.kind === 'new', colour = new T.Color(isNew ? YELLOW : rules.palette[tube.kind]);
    const u = {
      uTime: time, uLen: { value: 1 }, uReveal: { value: 1 }, uThick: { value: isNew ? 1.3 : 1.15 }, uPhase: { value: tube.phase }, uAmp: { value: tube.amp },
      uSide: V(tube.side), uUp: V(tube.up), uPSide: V(p ? p.side : tube.side), uPUp: V(p ? p.up : tube.up),
      uPPhase: { value: p ? p.phase : 0 }, uPAmp: { value: p ? p.amp : 0 }, uFork: { value: tube.fork },
    };
    const g = geometry(T, rules, tube), meshes = [new T.Mesh(g, halo(T, rules, colour, u, isNew ? 0.2 : 0.13)), new T.Mesh(g, glass(T, rules, colour, isNew ? 'new' : 'tube', u))];
    meshes.forEach((m, i) => { m.frustumCulled = false; m.renderOrder = tube.depth + i * 3; group.add(m); });
    return { tube, u, isNew, meshes };
  });

  const white = new T.Color(1, 1, 1), size = rules.core.radius * 1.25;
  const core = new T.Mesh(new T.SphereGeometry(size, 32, 16), glass(T, rules, white, 'core', null));
  core.renderOrder = 8;
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const ink = c.getContext('2d'), fade = ink.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [s, a] of [[0, 1], [0.12, 0.95], [0.25, 0.55], [0.45, 0.16], [0.7, 0.025], [1, 0]]) fade.addColorStop(s, `rgba(255,255,255,${a})`);
  ink.fillStyle = fade; ink.fillRect(0, 0, 128, 128);
  const glow = new T.Sprite(new T.SpriteMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false, depthTest: false }));
  glow.renderOrder = 10;
  group.add(core); scene.add(glow);

  // The whole screen is the canvas, so a tentacle is never cut at the edge of a box; the core is put in the
  // middle of `stage`, and the reach of the tentacles is that box's own size.
  const fit = () => {
    const w = innerWidth, h = innerHeight, box = stage.getBoundingClientRect();
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const reach = Math.min(box.width * (w < 700 ? 1.14 : 1), box.height * 1.1) / 2;
    camera.position.set(0, 0, 0.84 * h / (2 * reach * Math.tan(T.MathUtils.degToRad(19))));
    camera.setViewOffset(w, h, w / 2 - (box.left + box.width / 2), h / 2 - (box.top + box.height / 2), w, h);
  };
  fit();
  addEventListener('resize', fit);
  canvas.addEventListener('webglcontextlost', () => { on = false; lost(); });

  let on = true, first = true, last = 0, shown = 0;
  const began = performance.now();
  const frame = (now) => {
    if (!on) return;
    requestAnimationFrame(frame);
    if (still && !first && now - last < 1000) return;
    const step = Math.min(0.1, (now - last) / 1000 || 0.016);
    last = now;
    const t = still ? 4 : (now - began) / 1000;
    time.value = t + 20;
    group.rotation.set(0.12, still ? 0 : Math.sin(t * 0.07) * 0.5, 0);
    shown = first ? grown() : shown + (grown() - shown) * Math.min(1, step * 4);
    for (const { tube, u, isNew } of parts) {
      if (!isNew) continue;
      // Its twigs come out as it passes them.
      const long = tube.depth === 1 ? shown : Math.max(0, Math.min(1, (shown - tube.fork - 0.04) / 0.4));
      u.uLen.value = Math.max(long, 0.001); u.uReveal.value = long || -1;
    }
    const breath = still ? 1 : 1 + 0.06 * Math.sin(t * 1.1);
    glow.scale.setScalar(size * 9.5 * breath);
    renderer.render(scene, camera);
    if (first) { first = false; drawn(); }
  };
  requestAnimationFrame(frame);
  return { stop() { on = false; } };
}

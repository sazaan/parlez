// Allo — 3D Pip for the Nova-style landing.
// Built entirely in three.js; the only artwork is generated canvases.
import * as THREE from './vendor/three/three.module.js';
import { RoundedBoxGeometry } from './vendor/three/addons/geometries/RoundedBoxGeometry.js';
import { RoomEnvironment } from './vendor/three/addons/environments/RoomEnvironment.js';

const canvas = document.getElementById('pipCanvas');
if (!canvas) throw new Error('pipCanvas is missing');

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, window.innerWidth / window.innerHeight, 0.1, 100);
camera.position.set(0, 1.1, 11.6);
camera.lookAt(0, 0.55, 0);

const pmrem = new THREE.PMREMGenerator(renderer);
const environment = pmrem.fromScene(new RoomEnvironment(), 0.04);
scene.environment = environment.texture;

const hemi = new THREE.HemisphereLight('#fff6ee', '#d9d2c8', 0.7);
scene.add(hemi);
const key = new THREE.DirectionalLight('#fff3e6', 1.7);
key.position.set(-3, 5, 4);
key.castShadow = true;
key.shadow.mapSize.set(1024, 1024);
key.shadow.radius = 6;
key.shadow.bias = -0.0005;
scene.add(key);
const rim = new THREE.DirectionalLight('#fff0e6', 1.2);
rim.position.set(4, 2, -4);
scene.add(rim);
const fill = new THREE.PointLight('#ff9a6a', 2.2, 6);
fill.position.set(-3.2, 1.2, 0.6);
scene.add(fill);

function makeRingTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createConicGradient(-3.49, 256, 256);
  gradient.addColorStop(0, '#ffb347');
  gradient.addColorStop(0.18, '#ff8a3d');
  gradient.addColorStop(0.34, '#ff5a5f');
  gradient.addColorStop(0.5, '#ff3d8b');
  gradient.addColorStop(0.66, '#ff5a5f');
  gradient.addColorStop(0.82, '#ff8a3d');
  gradient.addColorStop(1, '#ffb347');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 512, 512);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

const ringTexture = makeRingTexture();
const faceCanvas = document.createElement('canvas');
faceCanvas.width = 512;
faceCanvas.height = 512;
const faceCtx = faceCanvas.getContext('2d');

function drawFace(faceCtx, quote) {
  faceCtx.fillStyle = '#0a0a0a';
  faceCtx.fillRect(0, 0, 512, 512);
  faceCtx.save();
  faceCtx.fillStyle = '#ffffff';
  faceCtx.shadowColor = '#ffffff';
  faceCtx.shadowBlur = 18;
  if (quote) {
    faceCtx.font = '900 560px "Arial Black", sans-serif';
    faceCtx.textAlign = 'center';
    faceCtx.textBaseline = 'middle';
    faceCtx.fillText('\u201c', 256, 400);
  } else {
    faceCtx.beginPath();
    faceCtx.ellipse(196, 262, 30, 38, 0, 0, Math.PI * 2);
    faceCtx.fill();
    faceCtx.beginPath();
    faceCtx.ellipse(316, 252, 30, 38, 0, 0, Math.PI * 2);
    faceCtx.fill();
  }
  faceCtx.restore();
}
drawFace(faceCtx, false);
const faceTexture = new THREE.CanvasTexture(faceCanvas);
faceTexture.colorSpace = THREE.SRGBColorSpace;

const materials = {
  shell: new THREE.MeshPhysicalMaterial({ color: '#eeebe6', roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
  shellLight: new THREE.MeshPhysicalMaterial({ color: '#f8f6f2', roughness: 0.34, clearcoat: 0.45, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
  wine: new THREE.MeshPhysicalMaterial({ color: '#7C2D3F', roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
  gold: new THREE.MeshPhysicalMaterial({ color: '#C0934A', roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
  sage: new THREE.MeshPhysicalMaterial({ color: '#6E8574', roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.3, envMapIntensity: 0.9 }),
  joints: new THREE.MeshStandardMaterial({ color: '#1b1b1f', roughness: 0.55, metalness: 0.3, envMapIntensity: 0.9 }),
  deep: new THREE.MeshStandardMaterial({ color: '#0f0f12', roughness: 0.55, metalness: 0.3, envMapIntensity: 0.9 }),
  pedestal: new THREE.MeshStandardMaterial({ color: '#2a2928', roughness: 0.9, envMapIntensity: 0.9 }),
  ring: new THREE.MeshPhysicalMaterial({ map: ringTexture, emissiveMap: ringTexture, emissive: '#ffffff', emissiveIntensity: 0.22, roughness: 0.5, clearcoat: 0.35, envMapIntensity: 0.9 }),
  screen: new THREE.MeshPhysicalMaterial({ color: '#000000', roughness: 0.16, clearcoat: 1, emissiveMap: faceTexture, emissive: '#ffffff', emissiveIntensity: 1.6 })
};

function roundedShape(width, height, radius) {
  const shape = new THREE.Shape();
  const x = -width / 2, y = -height / 2;
  shape.moveTo(x + radius, y);
  shape.lineTo(x + width - radius, y);
  shape.quadraticCurveTo(x + width, y, x + width, y + radius);
  shape.lineTo(x + width, y + height - radius);
  shape.quadraticCurveTo(x + width, y + height, x + width - radius, y + height);
  shape.lineTo(x + radius, y + height);
  shape.quadraticCurveTo(x, y + height, x, y + height - radius);
  shape.lineTo(x, y + radius);
  shape.quadraticCurveTo(x, y, x + radius, y);
  const hole = new THREE.Path();
  const iw = 1.08, ih = 1.02, ir = 0.2;
  hole.moveTo(-iw / 2 + ir, -ih / 2);
  hole.lineTo(iw / 2 - ir, -ih / 2);
  hole.quadraticCurveTo(iw / 2, -ih / 2, iw / 2, -ih / 2 + ir);
  hole.lineTo(iw / 2, ih / 2 - ir);
  hole.quadraticCurveTo(iw / 2, ih / 2, iw / 2 - ir, ih / 2);
  hole.lineTo(-iw / 2 + ir, ih / 2);
  hole.quadraticCurveTo(-iw / 2, ih / 2, -iw / 2, ih / 2 - ir);
  hole.lineTo(-iw / 2, -ih / 2 + ir);
  hole.quadraticCurveTo(-iw / 2, -ih / 2, -iw / 2 + ir, -ih / 2);
  shape.holes.push(hole);
  return shape;
}

function frameGeometry() {
  const shape = roundedShape(1.5, 1.44, 0.3);
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: 0.1, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 2, curveSegments: 8 });
  geometry.computeBoundingBox();
  const box = geometry.boundingBox;
  const uv = geometry.attributes.uv;
  const pos = geometry.attributes.position;
  for (let i = 0; i < uv.count; i++) {
    uv.setXY(i, (pos.getX(i) - box.min.x) / (box.max.x - box.min.x), (pos.getY(i) - box.min.y) / (box.max.y - box.min.y));
  }
  uv.needsUpdate = true;
  return geometry;
}

function box(width, height, depth, radius, material) {
  return new THREE.Mesh(new RoundedBoxGeometry(width, height, depth, 4, radius), material);
}

function sphere(radius, material) {
  return new THREE.Mesh(new THREE.SphereGeometry(radius, 20, 14), material);
}

function createPip() {
  const pip = new THREE.Group();
  const body = new THREE.Group();
  pip.add(body);

  const torso = box(1.22, 1.12, 0.92, 0.24, materials.wine);
  torso.position.y = -0.35;
  body.add(torso);

  const chest = box(0.78, 0.6, 0.12, 0.16, materials.shellLight);
  chest.position.set(0, -0.32, 0.47);
  body.add(chest);

  const ledColors = ['#ff8a3d', '#ff5a5f', '#ff3d8b'];
  ledColors.forEach((color, i) => {
    const led = sphere(0.055, new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.4 }));
    led.position.set(-0.22 + i * 0.22, -0.58, 0.55);
    body.add(led);
  });

  for (const side of [-1, 1]) {
    const slot = box(0.12, 0.34, 0.06, 0.04, materials.deep);
    slot.position.set(side * 0.3, -0.12, 0.52);
    body.add(slot);
    const lip = new THREE.Mesh(new THREE.TorusGeometry(0.08, 0.025, 8, 16, Math.PI), materials.joints);
    lip.position.set(side * 0.3, 0.06, 0.55);
    body.add(lip);
  }

  const pelvis = box(0.74, 0.3, 0.7, 0.12, materials.joints);
  pelvis.position.y = -1.02;
  body.add(pelvis);

  const scarf = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.09, 10, 28, Math.PI * 1.35), materials.sage);
  scarf.rotation.set(Math.PI / 2, 0, 0.3);
  scarf.position.set(0, 0.48, 0.1);
  body.add(scarf);

  const headPivot = new THREE.Group();
  headPivot.position.y = 0.78;
  body.add(headPivot);
  const head = new THREE.Group();
  head.position.y = 0.78;
  headPivot.add(head);

  const skull = box(1.5, 1.42, 1.3, 0.2, materials.wine);
  head.add(skull);
  const back = box(1.28, 1.14, 0.9, 0.16, materials.joints);
  back.position.z = -0.32;
  head.add(back);
  for (let i = 0; i < 26; i++) {
    const bar = box(0.05 + (i % 3) * 0.02, 0.012, 0.012, 0.004, materials.deep);
    bar.position.set(-0.5 + (i % 7) * 0.17, -0.42 + Math.floor(i / 7) * 0.28, -0.79);
    back.add(bar);
  }

  const ring = new THREE.Mesh(frameGeometry(), materials.ring);
  ring.position.z = 0.6;
  head.add(ring);
  const bezel = new THREE.Mesh(frameGeometry(), materials.shellLight);
  bezel.scale.set(0.9, 0.9, 0.8);
  bezel.position.z = 0.62;
  head.add(bezel);
  const screen = box(0.9, 0.84, 0.08, 0.14, materials.screen);
  screen.position.z = 0.66;
  head.add(screen);

  [-1, 1].forEach((side) => {
    const ear = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.12, 24), materials.sage);
    ear.rotation.z = Math.PI / 2;
    ear.position.set(side * 0.78, 0.08, 0);
    head.add(ear);
    const cap = sphere(0.12, materials.gold);
    cap.position.set(side * 0.86, 0.08, 0);
    head.add(cap);
  });
  const cable = new THREE.Mesh(new THREE.TorusGeometry(0.26, 0.045, 8, 24, Math.PI), materials.joints);
  cable.position.set(0.86, -0.18, 0.08);
  cable.rotation.set(0, Math.PI / 2, 0.4);
  head.add(cable);

  [[-0.24, 0.78, -0.3], [0, 0.94, 0], [0.24, 0.8, 0.35]].forEach(([x, y, tilt]) => {
    const feather = new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.52, 8), tilt ? materials.gold : materials.shellLight);
    feather.position.set(x, y, -0.08);
    feather.rotation.z = tilt;
    head.add(feather);
  });
  const beak = new THREE.Mesh(new THREE.ConeGeometry(0.19, 0.42, 12), materials.gold);
  beak.rotation.x = Math.PI / 2;
  beak.rotation.z = Math.PI;
  beak.position.set(0, -0.24, 0.82);
  head.add(beak);

  const arms = [];
  for (const side of [-1, 1]) {
    const shoulder = sphere(0.17, materials.joints);
    shoulder.position.set(side * 0.7, 0.05, 0);
    body.add(shoulder);
    const upper = box(0.26, 0.52, 0.3, 0.1, materials.wine);
    upper.position.set(side * 0.8, -0.25, 0);
    shoulder.add(upper);
    const elbow = sphere(0.13, materials.joints);
    elbow.position.set(side * 0.1, -0.5, 0);
    upper.add(elbow);
    const forearm = new THREE.Group();
    forearm.position.y = -0.06;
    elbow.add(forearm);
    const wing = box(0.24, 0.44, 0.26, 0.1, materials.shellLight);
    wing.position.y = -0.22;
    forearm.add(wing);
    const thumb = box(0.12, 0.2, 0.12, 0.05, materials.gold);
    thumb.position.set(side * 0.16, -0.32, 0.08);
    forearm.add(thumb);
    arms.push({ side, shoulder, forearm });
  }

  for (const side of [-1, 1]) {
    const hip = sphere(0.15, materials.joints);
    hip.position.set(side * 0.3, -1.12, 0);
    body.add(hip);
    const leg = box(0.32, 0.5, 0.34, 0.1, materials.wine);
    leg.position.y = -0.3;
    hip.add(leg);
    const ankle = sphere(0.12, materials.joints);
    ankle.position.y = -0.58;
    leg.add(ankle);
    const foot = box(0.38, 0.18, 0.56, 0.08, materials.shellLight);
    foot.position.set(0, -0.1, 0.14);
    ankle.add(foot);
  }

  pip.traverse((node) => { if (node.isMesh) { node.castShadow = true; node.receiveShadow = true; } });

  const pedestal = box(1.7, 1.6, 1.7, 0.12, materials.pedestal);
  pedestal.position.y = -2.22;
  pedestal.castShadow = false;
  pedestal.receiveShadow = true;
  pip.add(pedestal);

  return { pip, body, headPivot, head, arms };
}

const built = createPip();
scene.add(built.pip);

function onResize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}
window.addEventListener('resize', onResize);

(function loop() {
  renderer.render(scene, camera);
  requestAnimationFrame(loop);
})();

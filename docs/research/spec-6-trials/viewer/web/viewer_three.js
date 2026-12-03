// Spec 6 trial: three.js renders the same surface from a .glb (bundled with esbuild).
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

async function main() {
  const t0 = performance.now();
  const el = document.getElementById("view");
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(el.clientWidth, el.clientHeight);
  el.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xffffff);
  scene.add(new THREE.AmbientLight(0xffffff, 1.0));
  const gltf = await new GLTFLoader().loadAsync("surface_0.glb");
  scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene);
  const c = box.getCenter(new THREE.Vector3());
  const r = box.getSize(new THREE.Vector3()).length();
  const camera = new THREE.PerspectiveCamera(30, el.clientWidth / el.clientHeight, r / 100, r * 10);
  camera.position.set(c.x + r, c.y + r, c.z + r);
  camera.lookAt(c);
  renderer.render(scene, camera);
  let tris = 0;
  gltf.scene.traverse((o) => { if (o.isMesh) tris += o.geometry.index ? o.geometry.index.count / 3 : 0; });
  window.result = { ok: true, ms: Math.round(performance.now() - t0), triangles: tris,
    gl: renderer.capabilities.isWebGL2 ? "webgl2" : "webgl1" };
}
main().catch((e) => { window.result = { ok: false, error: String(e) }; });

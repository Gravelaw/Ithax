// Spec 6 trial: open each viewer bundle in headless Chromium and WebKit with Playwright and
// report whether WebGL rendered the surface (time, size, coloured pixels in a screenshot).
// Usage: python3 ../run_web.py <folder with the bundles, page.html, surface_0.vtp, surface_0.glb>
// (the driver runs this file under docs/research/trial_children.py; review of #303)
import { chromium, webkit } from "playwright";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";

const dir = process.argv[2];
const types = { ".html": "text/html", ".js": "text/javascript", ".vtp": "application/octet-stream",
  ".glb": "model/gltf-binary" };
const server = http.createServer((req, res) => {
  const [file, bundle] = req.url.slice(1).split("?b=");
  const p = path.join(dir, file);
  let body = fs.readFileSync(p);
  if (file === "page.html") body = Buffer.from(String(body).replace("BUNDLE", bundle));
  res.writeHead(200, { "content-type": types[path.extname(p)] || "application/octet-stream" });
  res.end(body);
}).listen(0);
const port = server.address().port;

function colouredPixels(png) {
  // Count non-white, non-grey pixels in the PNG screenshot (decode IDAT with zlib).
  let off = 8, w = 0, h = 0; const idat = [];
  while (off < png.length) {
    const len = png.readUInt32BE(off); const type = png.toString("ascii", off + 4, off + 8);
    if (type === "IHDR") { w = png.readUInt32BE(off + 8); h = png.readUInt32BE(off + 12); }
    if (type === "IDAT") idat.push(png.subarray(off + 8, off + 8 + len));
    off += 12 + len;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat)); const bpp = (raw.length / h - 1) / w;
  const out = Buffer.alloc(w * h * bpp); let prev = Buffer.alloc(w * bpp);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (w * bpp + 1)]; const line = raw.subarray(y * (w * bpp + 1) + 1, (y + 1) * (w * bpp + 1));
    const cur = Buffer.alloc(w * bpp);
    for (let i = 0; i < w * bpp; i++) {
      const a = i >= bpp ? cur[i - bpp] : 0, b = prev[i], c = i >= bpp ? prev[i - bpp] : 0;
      const pa = Math.abs(b - c), pb = Math.abs(a - c), pc = Math.abs(a + b - 2 * c);
      const pr = f === 0 ? 0 : f === 1 ? a : f === 2 ? b : f === 3 ? (a + b) >> 1 : (pa <= pb && pa <= pc ? a : pb <= pc ? b : c);
      cur[i] = (line[i] + pr) & 255;
    }
    cur.copy(out, y * w * bpp); prev = cur;
  }
  let n = 0;
  for (let i = 0; i < out.length; i += bpp) {
    const r = out[i], g = out[i + 1], b = out[i + 2];
    if (Math.max(r, g, b) - Math.min(r, g, b) > 20) n++;
  }
  return n;
}

for (const [name, type] of [["chromium", chromium], ["webkit", webkit]]) {
  const browser = await type.launch();
  const page = await browser.newPage({ viewport: { width: 800, height: 400 } });
  const probe = await page.evaluate(() => {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    if (!gl) return "no WebGL";
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    return `${gl instanceof WebGL2RenderingContext ? "WebGL2" : "WebGL1"} renderer=${ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)}`;
  });
  console.log(`${name} ${browser.version()}: ${probe}`);
  for (const bundle of ["bundle_vtkjs.js", "bundle_three.js"]) {
    await page.goto(`http://127.0.0.1:${port}/page.html?b=${bundle}`);
    await page.waitForFunction(() => window.result, null, { timeout: 60000 });
    const result = await page.evaluate(() => window.result);
    const shot = await page.screenshot();
    console.log(`  ${bundle}: ${JSON.stringify(result)} coloured pixels=${colouredPixels(shot)}`);
  }
  await browser.close();
}
server.close();

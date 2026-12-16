// Puts the Python side of the web app into public/, where Vite serves and ships it
// (MOBILE-SPEC sections 4 and 8, stage M1):
//
//   public/pyodide/   Pyodide's runtime from the pinned npm package, and the wheels of
//                     Thrums's runtime dependencies and theirs, from Pyodide's lock file
//   public/python/    the thrums wheel, built from this checkout, and manifest.json
//
// Everything is served by the app itself, never by a CDN, so it can work offline.
// Package wheels are downloaded once from Pyodide's CDN, checked against the sha256 in
// pyodide-lock.json, and kept in web/.pyodide-cache/ (npm ci empties node_modules).
//
// With no network and nothing cached, it writes public/python/offline.json instead of
// the manifest, and the Pyodide tests are skipped with "no network" in their names.
//
//   node scripts/prepare-python.mjs
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = join(WEB, "..");
const PYODIDE = join(WEB, "node_modules", "pyodide");
const CACHE = join(WEB, ".pyodide-cache");
const OUT_PYODIDE = join(WEB, "public", "pyodide");
const OUT_PYTHON = join(WEB, "public", "python");
// Pyodide's runtime: what loadPyodide needs from its folder.
const RUNTIME = [
  "pyodide.mjs",
  "pyodide.mjs.map",
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
];

const version = JSON.parse(readFileSync(join(PYODIDE, "package.json"), "utf8")).version;
const CDN = `https://cdn.jsdelivr.net/pyodide/v${version}/full/`;
const lock = JSON.parse(readFileSync(join(PYODIDE, "pyodide-lock.json"), "utf8"));

/** Thrums's runtime dependencies, from pyproject.toml's [project] dependencies. */
export function runtimeDependencies(pyproject) {
  const block = /^dependencies\s*=\s*\[([^\]]*)\]/m.exec(pyproject);
  if (!block) throw new Error("pyproject.toml has no dependencies list");
  return [...block[1].matchAll(/"([A-Za-z0-9_.-]+)/g)].map((m) => m[1].toLowerCase());
}

function lockKey(name) {
  const wanted = name.toLowerCase().replace(/[-_.]+/g, "-");
  const key = Object.keys(lock.packages).find(
    (k) => k.toLowerCase().replace(/[-_.]+/g, "-") === wanted,
  );
  if (!key) throw new Error(`Pyodide ${version} has no package ${name}`);
  return key;
}

/** The packages to load, dependencies first, by their lock file names. */
function withDependencies(names) {
  const order = [];
  const visit = (name) => {
    const key = lockKey(name);
    if (order.includes(key)) return;
    for (const dep of lock.packages[key].depends) visit(dep);
    order.push(key);
  };
  names.forEach(visit);
  return order;
}

function sha256(data) {
  return createHash("sha256").update(data).digest("hex");
}

async function cachedWheel(key) {
  const { file_name: file, sha256: expected } = lock.packages[key];
  const cached = join(CACHE, file);
  if (existsSync(cached) && sha256(readFileSync(cached)) === expected) return cached;
  const response = await fetch(CDN + file, { signal: AbortSignal.timeout(60_000) });
  if (!response.ok) throw new Error(`${CDN + file}: ${response.status}`);
  const data = Buffer.from(await response.arrayBuffer());
  if (sha256(data) !== expected) throw new Error(`${file}: sha256 does not match the lock file`);
  mkdirSync(CACHE, { recursive: true });
  writeFileSync(cached, data);
  return cached;
}

function buildThrumsWheel() {
  const out = mkdtempSync(join(tmpdir(), "thrums-wheel-"));
  try {
    execFileSync("uv", ["build", "--wheel", "--quiet", "--out-dir", out], {
      cwd: ROOT,
      stdio: ["ignore", "inherit", "inherit"],
    });
    const wheel = readdirSync(out).find((f) => f.endsWith(".whl"));
    if (!wheel) throw new Error("uv build made no wheel");
    return { name: wheel, data: readFileSync(join(out, wheel)) };
  } finally {
    rmSync(out, { recursive: true, force: true });
  }
}

function downloadBytes() {
  let total = 0;
  for (const dir of [OUT_PYODIDE, OUT_PYTHON]) {
    for (const file of readdirSync(dir)) {
      if (file.endsWith(".mjs") || file.endsWith(".map") || file === "manifest.json") continue;
      total += statSync(join(dir, file)).size;
    }
  }
  return total;
}

async function main() {
  const names = runtimeDependencies(readFileSync(join(ROOT, "pyproject.toml"), "utf8"));
  const packages = withDependencies(names);
  rmSync(OUT_PYODIDE, { recursive: true, force: true });
  rmSync(OUT_PYTHON, { recursive: true, force: true });
  mkdirSync(OUT_PYODIDE, { recursive: true });
  mkdirSync(OUT_PYTHON, { recursive: true });

  const wheels = [];
  try {
    for (const key of packages) wheels.push(await cachedWheel(key));
  } catch (error) {
    const reason = `no network: Pyodide's packages could not be downloaded from ${CDN}`;
    writeFileSync(join(OUT_PYTHON, "offline.json"), JSON.stringify({ reason }, null, 2) + "\n");
    console.warn(`prepare-python: ${reason} (${String(error)})`);
    return;
  }
  for (const file of RUNTIME) copyFileSync(join(PYODIDE, file), join(OUT_PYODIDE, file));
  for (const wheel of wheels) copyFileSync(wheel, join(OUT_PYODIDE, wheel.split(/[\\/]/).pop()));

  const thrums = buildThrumsWheel();
  writeFileSync(join(OUT_PYTHON, thrums.name), thrums.data);
  const manifest = {
    _note: "Written by web/scripts/prepare-python.mjs; do not edit.",
    pyodide: version,
    packages,
    wheel: thrums.name,
    wheelSha256: sha256(thrums.data),
    // What the worker fetches on a first visit, for its progress bar: everything here
    // but the loader modules (imported, not fetched) and the source map.
    downloadBytes: downloadBytes(),
  };
  writeFileSync(join(OUT_PYTHON, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
  console.log(`prepare-python: Pyodide ${version}, ${packages.length} packages, ${thrums.name}`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) await main();
